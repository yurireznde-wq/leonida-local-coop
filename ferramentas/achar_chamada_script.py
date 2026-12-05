"""Acha, SO LENDO, de onde o interpretador de scripts do GTA VI chama os comandos (nativas).

Os scripts chamam funcoes do jogo ("handlers") de comandos como PLAYER_PED_ID e
GET_ENTITY_COORDS (enderecos da lista publica, relativos a imagem). A ferramenta arma um vigia de
hardware de EXECUCAO no inicio desses handlers (nao escreve no codigo). Quando um script chama o
comando, o PS5 para a thread ANTES da primeira instrucao e manda os registradores: o endereco de
retorno no topo da pilha e o ponto do interpretador que fez a chamada, e o nome da thread diz se e a
thread de scripts. Esse ponto e a ancora para, no futuro, rodar comandos NOSSOS na thread certa.

Seguranca: so arma vigia em entradas cujos bytes batem com `push rbp; mov rbp, rsp`; no maximo
2 vigias; coleta curta (poucos segundos); PARA SOZINHA se o mesmo ponto se repetir 3 vezes seguidas
(possivel re-disparo no mesmo lugar); desarma e desanexa SEMPRE no fim; nao escreve na memoria.
Uso: py ferramentas/achar_chamada_script.py --ps5 ENDERECO [--duracao 6] [--listagem ARQ.txt]
"""
import argparse
import collections
import datetime
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mapear_entrada_pad import capstone, desmontar, linha  # noqa: E402
from ps5debug_leitura import ErroPs5Debug  # noqa: E402
from ps5debug_vigia import ClienteVigia, PararColeta, vigiar_acessos  # noqa: E402
from sonda_leitura_p1 import TAMANHO_IMAGEM, Recusa, encontrar_jogo, localizar_eboot  # noqa: E402
from vigiar_leitura_pad import abrir_escuta  # noqa: E402

HANDLERS = {"PLAYER_PED_ID": 0x06C7C1D0, "GET_ENTITY_COORDS": 0x06B5D2E0}   # RVA, lista publica
PROLOGO = b"\x55\x48\x89\xe5"
DURACAO_MIN, DURACAO_MAX = 3.0, 15.0
EVENTOS_MIN, EVENTOS_MAX = 5, 80
REPETICOES_PARA_PARAR = 3
MAX_JANELAS = 6


def dentro_da_imagem(base, v):
    return base <= v < base + TAMANHO_IMAGEM


def executar(cliente, escuta, pid, base, duracao=6.0, max_eventos=40, aviso=print, listagem=None,
             relogio=None, handlers=HANDLERS):
    if not DURACAO_MIN <= duracao <= DURACAO_MAX:
        raise Recusa("duracao deve ficar entre %g e %g s" % (DURACAO_MIN, DURACAO_MAX))
    if not EVENTOS_MIN <= max_eventos <= EVENTOS_MAX:
        raise Recusa("max de eventos deve ficar entre %d e %d" % (EVENTOS_MIN, EVENTOS_MAX))
    entradas = {}
    for nome, rva in handlers.items():
        try:
            confere = cliente.ler(pid, base + rva, 4) == PROLOGO
        except ErroPs5Debug:
            confere = False                              # ilegivel conta como "nao confere"
        if confere:
            entradas[base + rva] = nome
        else:
            aviso("%s (RVA 0x%X): inicio nao confere com o esperado; nao sera vigiado" % (nome, rva))
    if not entradas:
        raise Recusa("nenhum handler com o inicio esperado; nada armado")
    cliente.definir_entradas(entradas)
    vigias = {i: (endereco, 0, "execucao") for i, endereco in enumerate(entradas)}
    ultimos = collections.deque(maxlen=REPETICOES_PARA_PARAR)
    estado = {"repeticao": False}

    def ao_evento(e):
        nome = entradas.get(e["rip"])
        e["nome"] = nome
        if nome is None:
            return
        rsp, rdi = e["regs"]["rsp"], e["regs"]["rdi"]
        try:
            e["retorno"] = struct.unpack("<Q", cliente.ler(pid, rsp, 8))[0]
        except ErroPs5Debug:
            e["retorno"] = None
        try:
            e["ctx_contagem"] = struct.unpack_from("<I", cliente.ler(pid, rdi, 0x18), 0x10)[0]
        except ErroPs5Debug:
            e["ctx_contagem"] = None
        # repeticao = mesmo ponto, mesma pilha E mesmo retorno: chamadas em sequencia de lugares
        # diferentes tem a mesma pilha mas retornos diferentes, e nao contam
        ultimos.append((e["rip"], rsp, e["retorno"]))
        if len(ultimos) == REPETICOES_PARA_PARAR and len(set(ultimos)) == 1:
            estado["repeticao"] = True
            raise PararColeta()

    extra = {} if relogio is None else {"relogio": relogio}
    eventos = vigiar_acessos(cliente, escuta, pid, vigias, duracao, max_eventos, aviso,
                             ao_evento=ao_evento, **extra)
    uteis = [e for e in eventos if e.get("nome")]
    grupos = collections.defaultdict(lambda: {"vezes": 0, "threads": set(), "contagens": set()})
    for e in uteis:
        ret = e.get("retorno")
        rva = ret - base if ret and dentro_da_imagem(base, ret) else None
        g = grupos[(e["nome"], rva if rva is not None else (hex(ret) if ret else None))]
        g["vezes"] += 1
        g["threads"].add("%s#%d" % (e["thread"], e["lwpid"]))
        g["contagens"].add(e.get("ctx_contagem"))
    resumo = []
    for (nome, ret), g in sorted(grupos.items(), key=lambda kv: -kv[1]["vezes"]):
        item = {"comando": nome, "retorno": hex(ret) if isinstance(ret, int) else ret,
                "na_imagem": isinstance(ret, int),
                "vezes": g["vezes"], "threads": sorted(g["threads"]),
                "n_argumentos": sorted(c for c in g["contagens"] if c is not None)}
        if isinstance(ret, int) and capstone is not None:
            for ins in desmontar(cliente, pid, base + ret, antes=0x20, depois=0x10):
                if ins.address + ins.size == base + ret:
                    item["instrucao_da_chamada"] = ins.mnemonic
        resumo.append(item)
    reg = {"base": hex(base), "handlers_vigiados": sorted(entradas.values()), "eventos": len(eventos),
           "eventos_dos_handlers": len(uteis), "repeticao_no_mesmo_ponto": estado["repeticao"],
           "resumo": resumo}
    if listagem is not None and resumo:
        with open(listagem, "w", encoding="utf-8") as f:
            for item in resumo[:MAX_JANELAS]:
                if not item["na_imagem"]:
                    continue
                ret = base + int(item["retorno"], 16)
                f.write("\n=== retorno em RVA %s (%s, %dx, threads %s) ===\n" % (
                    item["retorno"], item["comando"], item["vezes"], item["threads"]))
                for ins in desmontar(cliente, pid, ret, antes=0x80, depois=0x60):
                    f.write(linha(ins, base) + "\n")
        reg["listagem_gravada"] = True
    reg["resultado"] = "ok" if uteis else "sem_eventos"
    return reg


def principal(argv=None):
    p = argparse.ArgumentParser(description="Acha de onde o interpretador de scripts chama os comandos")
    p.add_argument("--ps5", required=True, help="endereco do PS5 (nao e salvo)")
    p.add_argument("--duracao", type=float, default=6.0)
    p.add_argument("--max-eventos", type=int, default=40)
    p.add_argument("--listagem", help="arquivo de texto (fora do projeto) para a listagem de codigo")
    a = p.parse_args(argv)
    registro = {"data": datetime.datetime.now().isoformat(timespec="seconds")}
    cliente, escuta = None, None
    try:
        cliente = ClienteVigia.conectar(a.ps5, tempo=15.0)
        pid, _ = encontrar_jogo(cliente)
        base, _ = localizar_eboot(cliente.mapas(pid))
        escuta = abrir_escuta()
        registro.update(executar(cliente, escuta, pid, base, a.duracao, a.max_eventos, listagem=a.listagem))
    except (Recusa, ErroPs5Debug, OSError) as erro:
        registro["resultado"], registro["motivo"] = "parou", str(erro)
    finally:
        if escuta is not None:
            escuta.close()
        if cliente is not None:
            cliente.fechar()
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "chamada_script_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(registro, f, indent=1, ensure_ascii=False)
    print("resultado=%s %s eventos=%s dos_handlers=%s repeticao=%s" % (
        registro["resultado"], registro.get("motivo", ""), registro.get("eventos"),
        registro.get("eventos_dos_handlers"), registro.get("repeticao_no_mesmo_ponto")))
    for item in registro.get("resumo", [])[:15]:
        print("   %s: retorno em RVA %s  %dx  %s  threads %s  argumentos %s" % (
            item["comando"], item["retorno"], item["vezes"], item.get("instrucao_da_chamada", ""),
            item["threads"], item["n_argumentos"]))
    print("Log:", nome)
    return 0 if registro["resultado"] in ("ok", "sem_eventos") else 2


if __name__ == "__main__":
    sys.exit(principal())
