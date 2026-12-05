"""Descobre, com os vigias do depurador, QUAIS instrucoes do GTA VI leem o analogico do P1.

Os campos do analogico esquerdo ficam no objeto do controle 1 (RVA 0xE063630): X em +0x38, Y em
+0x3C e uma copia em +0x43C/+0x440 (ver REGISTRO_PS5.md, 03/12/2026 18:35). A ferramenta arma ate
4 vigias de hardware nesses campos, deixa o jogo rodar por poucos segundos e anota o RIP de cada
acesso. A funcao de atualizacao do controle (RVA 0x84123B0) ESCREVE neles a cada quadro; as outras
instrucoes que aparecem LEEM: sao o codigo que transforma o analogico em movimento.

Seguranca: anexa o depurador ao jogo so durante a coleta (poucos segundos), no maximo 200 eventos,
e SEMPRE desarma os vigias e desanexa no fim, mesmo com erro. Cada evento para uma thread do jogo
por um instante, entao o jogo pode engasgar durante a coleta. Nao escreve na memoria do jogo.
O PC escuta a porta 755 (o PS5 conecta de volta); o Windows pode pedir permissao ao Python.
Uso: py ferramentas/vigiar_leitura_pad.py --ps5 ENDERECO [--duracao 8] [--listagem ARQ.txt]
     py ferramentas/vigiar_leitura_pad.py --ps5 ENDERECO --so-desanexar     (limpeza de emergencia)
"""
import argparse
import collections
import datetime
import json
import os
import socket
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from amostrar_objeto_pad import RVA_OBJETO_PAD  # noqa: E402
from mapear_entrada_pad import capstone, desmontar, inicio_da_funcao, linha  # noqa: E402
from ps5debug_leitura import ErroPs5Debug  # noqa: E402
from ps5debug_vigia import PORTA_EVENTOS, ClienteVigia, vigiar_acessos  # noqa: E402
from sonda_leitura_p1 import Recusa, encontrar_jogo, localizar_eboot  # noqa: E402

# Regiao vigiavel padrao: os objetos de controle, a partir da base do controle 0 (RVA 0xE063630),
# em passos de 0x5C0 (a regiao toda tem 0x2998 bytes; so os 4 primeiros passos sao controles).
# Os objetos de JOGADOR (entrada logica) ficam de RVA 0xC373810 em passos de 0x338 (achados em
# 03/12/2026 pelo registrador rbx no RIP 0x8B8D59; um palpite anterior em 0xE064D68 estava errado).
# Outra regiao pode ser pedida com --regiao/--tamanho-regiao; o PS5 so vigia dentro dela.
TAMANHO_OBJETO = 0x2998
CAMPOS_PADRAO = (0x38, 0x3C, 0x43C, 0x440)
RVA_LOGICOS = 0xC373810
POOLS = (("controle", RVA_OBJETO_PAD, 0x5C0, 4), ("jogador", RVA_LOGICOS, 0x338, 4))
TAMANHO_REGIAO_MAX = 0x4000
DURACAO_MIN, DURACAO_MAX = 3.0, 20.0
EVENTOS_MIN, EVENTOS_MAX = 10, 200
MAX_LINHAS_RESUMO = 40
MAX_JANELAS = 10


def rotulo(rva):
    """Nome legivel de um RVA dentro dos objetos de entrada: 'controle1+0x38', 'jogador0+0x254'."""
    for nome, inicio, passo, n in POOLS:
        if inicio <= rva < inicio + passo * n:
            i, desl = divmod(rva - inicio, passo)
            return "%s%d+0x%X" % (nome, i, desl)
    return hex(rva)


def instrucao_antes(cliente, pid, rip):
    """A instrucao que termina em `rip`: o PS5 avisa DEPOIS do acesso, entao e ela que acessou."""
    for ins in desmontar(cliente, pid, rip, antes=0x20, depois=0x10, detalhe=True):
        if ins.address + ins.size == rip:
            return ins
    return None


def endereco_do_acesso(ins, regs):
    """(endereco, 'le' ou 'escreve') do operando de memoria da instrucao, usando os registradores do
    evento. Pode errar se a propria instrucao alterou o registrador-base (raro)."""
    for op in ins.operands:
        if op.type != capstone.CS_OP_MEM:
            continue
        m = op.mem
        fim = m.disp
        if m.base:
            nome = ins.reg_name(m.base)
            if nome == "rip":
                fim += ins.address + ins.size
            elif nome in regs:
                fim += regs[nome]
            else:
                return None
        if m.index:
            nome = ins.reg_name(m.index)
            if nome not in regs:
                return None
            fim += regs[nome] * m.scale
        return fim & 0xFFFFFFFFFFFFFFFF, ("escreve" if op.access & capstone.CS_AC_WRITE else "le")
    return None


def enriquecer_acessos(cliente, pid, eventos):
    """Acrescenta a cada evento o endereco acessado, se foi leitura ou escrita e a instrucao."""
    if capstone is None:
        return
    cache = {}
    for e in eventos:
        rip = e["rip"]
        if rip not in cache:
            try:
                cache[rip] = instrucao_antes(cliente, pid, rip)
            except ErroPs5Debug:
                cache[rip] = None
        ins = cache[rip]
        e["mnemonico"] = ins.mnemonic if ins is not None else None
        achado = endereco_do_acesso(ins, e["regs"]) if ins is not None and "regs" in e else None
        if achado:
            e["acesso"], e["tipo"] = achado


REGS_RESUMO = ("rdi", "rsi", "rbx", "r12", "r13", "r14", "r15")
MAX_VALORES_POR_REG = 4
TAMANHO_IMAGEM = 0x0E7C8000


def formatar_valor(base, v):
    return "RVA 0x%X" % (v - base) if base <= v < base + TAMANHO_IMAGEM else hex(v)


def resumir(eventos, base, campos):
    """Agrupa os eventos por (RIP, vigias que dispararam, endereco acessado, leitura/escrita).

    Cada grupo guarda tambem alguns valores distintos de registradores-chave (rdi, rbx, r14...):
    em geral um deles e o `this` do objeto que a funcao esta usando."""
    grupos = collections.defaultdict(lambda: {"vezes": 0, "threads": set(),
                                              "regs": collections.defaultdict(set)})
    for e in eventos:
        acesso = e["acesso"] - base if "acesso" in e else None
        g = grupos[(e["rip"] - base, tuple(e["indices"]), acesso, e.get("tipo"), e.get("mnemonico"))]
        g["vezes"] += 1
        g["threads"].add(e["thread"])
        if e.get("regs"):
            for nome in REGS_RESUMO:
                if len(g["regs"][nome]) < MAX_VALORES_POR_REG:
                    g["regs"][nome].add(e["regs"][nome])
    linhas = []
    for (rip_rva, indices, acesso, tipo, mnemonico), g in sorted(grupos.items(),
                                                                key=lambda kv: -kv[1]["vezes"]):
        item = {"rip_rva": hex(rip_rva), "vezes": g["vezes"],
                "campos": [hex(campos[i]) for i in indices if i < len(campos)],
                "threads": sorted(g["threads"])}
        if acesso is not None:
            item.update({"acesso": rotulo(acesso), "tipo": tipo, "instrucao": mnemonico})
        if g["regs"]:
            item["regs"] = {n: [formatar_valor(base, v) for v in sorted(vs)] for n, vs in g["regs"].items()}
        linhas.append(item)
    return linhas[:MAX_LINHAS_RESUMO]


def executar(cliente, escuta, pid, base, campos=CAMPOS_PADRAO, duracao=8.0, max_eventos=80,
             aviso=print, listagem=None, relogio=None, rva_regiao=RVA_OBJETO_PAD,
             tamanho_regiao=TAMANHO_OBJETO):
    if not DURACAO_MIN <= duracao <= DURACAO_MAX:
        raise Recusa("duracao deve ficar entre %g e %g s" % (DURACAO_MIN, DURACAO_MAX))
    if not EVENTOS_MIN <= max_eventos <= EVENTOS_MAX:
        raise Recusa("max de eventos deve ficar entre %d e %d" % (EVENTOS_MIN, EVENTOS_MAX))
    if not 0 < tamanho_regiao <= TAMANHO_REGIAO_MAX or rva_regiao % 4:
        raise Recusa("regiao invalida (no maximo 0x%X bytes, alinhada em 4)" % TAMANHO_REGIAO_MAX)
    if not 1 <= len(campos) <= 4 or any(c % 4 or not 0 <= c <= tamanho_regiao - 4 for c in campos):
        raise Recusa("campos invalidos (de 1 a 4, alinhados em 4, dentro da regiao)")
    objeto = base + rva_regiao
    cliente.definir_faixa(objeto, objeto + tamanho_regiao)
    vigias = {i: (objeto + c, 4) for i, c in enumerate(campos)}
    extra = {} if relogio is None else {"relogio": relogio}
    eventos = vigiar_acessos(cliente, escuta, pid, vigias, duracao, max_eventos, aviso, **extra)
    enriquecer_acessos(cliente, pid, eventos)
    reg = {"base": hex(base), "objeto_rva": hex(rva_regiao), "campos": [hex(c) for c in campos],
           "eventos": len(eventos), "resumo": resumir(eventos, base, campos)}
    for item in reg["resumo"]:
        rip = base + int(item["rip_rva"], 16)
        f = inicio_da_funcao(cliente, pid, rip)
        item["funcao_rva"] = hex(f - base) if f else None
    if listagem is not None and eventos:
        with open(listagem, "w", encoding="utf-8") as f:
            for item in reg["resumo"][:MAX_JANELAS]:
                rip = base + int(item["rip_rva"], 16)
                f.write("\n=== RIP RVA %s (%d vez(es); campos %s; funcao %s) ===\n" % (
                    item["rip_rva"], item["vezes"], item["campos"], item["funcao_rva"]))
                for ins in desmontar(cliente, pid, rip, antes=0x40, depois=0x60):
                    f.write(linha(ins, base) + "\n")
        reg["listagem_gravada"] = True
    reg["resultado"] = "ok" if eventos else "sem_eventos"
    return reg


def abrir_escuta(porta=PORTA_EVENTOS, tempo=20.0):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("0.0.0.0", porta))
    s.listen(1)
    s.settimeout(tempo)
    return s


def principal(argv=None):
    p = argparse.ArgumentParser(description="Vigia de acessos ao analogico (depurador do ps5debug)")
    p.add_argument("--ps5", required=True, help="endereco do PS5 (nao e salvo)")
    p.add_argument("--duracao", type=float, default=8.0)
    p.add_argument("--max-eventos", type=int, default=80)
    p.add_argument("--campos", default=",".join(hex(c) for c in CAMPOS_PADRAO),
                   help="deslocamentos (hex) dentro da regiao vigiada, de 1 a 4")
    p.add_argument("--regiao", default=hex(RVA_OBJETO_PAD),
                   help="RVA (hex) do inicio da regiao vigiavel (padrao: objeto do controle 0)")
    p.add_argument("--tamanho-regiao", default=hex(TAMANHO_OBJETO), help="tamanho (hex) da regiao vigiavel")
    p.add_argument("--listagem", help="arquivo de texto (fora do projeto) para a listagem de codigo")
    p.add_argument("--so-desanexar", action="store_true", help="so manda desanexar (limpeza de emergencia)")
    a = p.parse_args(argv)
    registro = {"data": datetime.datetime.now().isoformat(timespec="seconds")}
    cliente, escuta = None, None
    try:
        cliente = ClienteVigia.conectar(a.ps5, tempo=15.0)
        if a.so_desanexar:
            cliente.desanexar()
            print("resultado=desanexado")
            return 0
        pid, _ = encontrar_jogo(cliente)
        base, _ = localizar_eboot(cliente.mapas(pid))
        escuta = abrir_escuta()
        registro.update(executar(cliente, escuta, pid, base,
                                 campos=tuple(int(x, 16) for x in a.campos.split(",")),
                                 duracao=a.duracao, max_eventos=a.max_eventos, listagem=a.listagem,
                                 rva_regiao=int(a.regiao, 16), tamanho_regiao=int(a.tamanho_regiao, 16)))
    except (Recusa, ErroPs5Debug, OSError) as erro:
        registro["resultado"], registro["motivo"] = "parou", str(erro)
    finally:
        if escuta is not None:
            escuta.close()
        if cliente is not None:
            cliente.fechar()
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "vigia_leitura_pad_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(registro, f, indent=1, ensure_ascii=False)
    print("resultado=%s %s eventos=%s" % (registro["resultado"], registro.get("motivo", ""),
                                          registro.get("eventos")))
    for item in registro.get("resumo", [])[:25]:
        print("   RIP RVA %s  %dx  funcao %s  %s %s %s" % (
            item["rip_rva"], item["vezes"], item.get("funcao_rva"), item.get("instrucao", ""),
            item.get("tipo", ""), item.get("acesso", "")))
        for nome in ("rbx", "r14", "rdi"):
            if item.get("regs", {}).get(nome):
                print("        %s = %s" % (nome, ", ".join(item["regs"][nome])))
    print("Log:", nome)
    return 0 if registro["resultado"] in ("ok", "sem_eventos") else 2


if __name__ == "__main__":
    sys.exit(principal())
