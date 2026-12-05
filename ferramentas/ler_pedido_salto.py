"""SO LEITURA: o "pedido de salto" no componente 0x2C do P1 e dos clones do Leonida.

Achado de 04/12/2026 (leitura de codigo, .agents/messages/claude-005.md): o no 0x5811B90 cria a
tarefa de salto (construtor 0x75C5760) quando `comp+0x1BD0 == 2`, com parametros copiados de
`comp+0x1BE4`; `comp` vem de 0x11500(identificador da entidade), que esta ferramenta refaz lendo
as mesmas tabelas do jogo. Ela:
  1. calcula o componente do P1 (identificador em ped+0x9C) e de cada clone/seguranca do menu
     (tenta cada dword do identificador de 16 bytes que tenha a classe de entidade 0x60000);
  2. mostra o pedido (+0x1BD0) e os primeiros bytes de parametros de cada um;
  3. acompanha o componente do P1 por --segundos, guardando toda mudanca do pedido: o usuario
     aperta X no DualSense do P1 para tentar pegar o pedido 2 e os parametros.
Nada e escrito no PS5. Log em logs/pedido_salto_*.json (so dados, sem codigo do jogo).
Uso: py ferramentas/ler_pedido_salto.py --ps5 ENDERECO --loader LeonidaLoader.elf [--segundos 20]
"""
import argparse
import datetime
import json
import os
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import menu_leonida_tabelas as mt  # noqa: E402
from ps5debug_leitura import ClienteLeitura, ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import Recusa, encontrar_jogo, localizar_eboot  # noqa: E402

RVA_PED_P1 = 0xDCDBCB0
RVA_COMP_PASSO_LINHA = 0xDCECE4C     # dword: colunas por entidade na tabela de indices
RVA_COMP_TABELA = 0xDCECE58          # qword: tabela de indices (word por coluna)
RVA_COMP_ARMAZEM = 0xDCECE68         # qword: armazem; +0x2C0 inicio, +0x2C8 passo do componente 0x2C
COLUNA = 0x2C
CLASSE_MASCARA, CLASSE_PED = 0x3E0000, 0x60000
PEDIDO = 0x1BD0
JANELA = (0x1BC0, 0x100)             # +0x1BC0..+0x1CC0: pedido, parametros (0xC0 a partir de +0x1BE4)
SEGUNDOS_MAX = 60


def componente(c, pid, base, ident):
    """Endereco do componente 0x2C da entidade `ident` (mesma conta de 0x11500) ou None."""
    if ident & CLASSE_MASCARA != CLASSE_PED:
        return None
    linha = struct.unpack("<I", c.ler(pid, base + RVA_COMP_PASSO_LINHA, 4))[0]
    tabela = struct.unpack("<Q", c.ler(pid, base + RVA_COMP_TABELA, 8))[0]
    pos = (((ident & 0x1FFFF) * linha) & 0xFFFFFFFF) + COLUNA
    slot = struct.unpack("<H", c.ler(pid, tabela + pos * 2, 2))[0]
    if slot == 0xFFFF:
        return None
    armazem = struct.unpack("<Q", c.ler(pid, base + RVA_COMP_ARMAZEM, 8))[0]
    inicio, passo = struct.unpack("<2Q", c.ler(pid, armazem + 0x2C0, 16))
    return (slot * passo + inicio) & 0xFFFFFFFFFFFFFFFF


def resumo(c, pid, comp):
    bruto = c.ler(pid, comp + JANELA[0], JANELA[1])
    pedido = struct.unpack_from("<i", bruto, PEDIDO - JANELA[0])[0]
    return pedido, bruto


def acompanhar(c, pid, comp, segundos, dormir=time.sleep, relogio=time.monotonic, aviso=print):
    """Le a janela do P1 repetidamente; guarda as mudancas do pedido (com os bytes da janela)."""
    inicio, ant, mudancas, leituras = relogio(), None, [], 0
    while relogio() - inicio < segundos:
        pedido, bruto = resumo(c, pid, comp)
        leituras += 1
        if pedido != ant:
            t = round(relogio() - inicio, 3)
            mudancas.append({"t": t, "pedido": pedido, "janela_hex": bruto.hex()})
            aviso("%6.2fs pedido=%d" % (t, pedido))
            ant = pedido
        dormir(0.005)
    return leituras, mudancas


def principal(argv=None, dormir=time.sleep, relogio=time.monotonic):
    p = argparse.ArgumentParser(description="So leitura: pedido de salto (componente 0x2C)")
    p.add_argument("--ps5", required=True, help="endereco do PS5 (nao e salvo)")
    p.add_argument("--loader", required=True, help="LeonidaLoader .elf (so lido, para achar as tabelas)")
    p.add_argument("--segundos", type=float, default=20)
    a = p.parse_args(argv)
    if not 0 <= a.segundos <= SEGUNDOS_MAX:
        p.error("segundos 0..%d" % SEGUNDOS_MAX)
    with open(a.loader, "rb") as f:
        menu = mt.extrair_menu(f.read())
    reg = {"data": datetime.datetime.now().isoformat(timespec="seconds"), "somente_leitura": True}
    c = None
    try:
        c = ClienteLeitura.conectar(a.ps5, tempo=30.0)
        pid, _ = encontrar_jogo(c)
        if c.info(pid)["titulo"] != "PPSA38500":
            raise Recusa("titulo inesperado")
        mapas = c.mapas(pid)
        base, _ = localizar_eboot(mapas)
        ped = struct.unpack("<Q", c.ler(pid, base + RVA_PED_P1, 8))[0]
        if not ped:
            raise Recusa("ped do P1 nulo")
        ident_p1 = struct.unpack("<I", c.ler(pid, ped + 0x9C, 4))[0]
        comp_p1 = componente(c, pid, base, ident_p1)
        reg["p1"] = {"ident": hex(ident_p1), "tem_componente": comp_p1 is not None}
        if comp_p1 is None:
            raise Recusa("P1 sem componente 0x2C: a conta de 0x11500 nao bateu")
        pedido, bruto = resumo(c, pid, comp_p1)
        reg["p1"].update({"pedido": pedido, "janela_hex": bruto.hex()})
        print("P1 ident=0x%x pedido=%d" % (ident_p1, pedido))
        base_menu = mt.achar_base(c, pid, mapas, menu)
        reg["clones"] = []
        for alvo in mt.ler_alvos(c, pid, base_menu, menu):
            item = {"tipo": alvo["tipo"], "indice": alvo["indice"], "handle_hex": alvo["handle"].hex()}
            for k in range(4):
                ident = struct.unpack_from("<I", alvo["handle"], k * 4)[0]
                comp = componente(c, pid, base, ident)
                if comp is not None:
                    pedido, bruto = resumo(c, pid, comp)
                    item.update({"dword": k, "ident": hex(ident), "pedido": pedido, "janela_hex": bruto.hex(),
                                 "mesmo_componente_do_p1": comp == comp_p1})
                    break
            item.setdefault("pedido", None)
            reg["clones"].append(item)
            print("%s %d: ident=%s pedido=%s" % (item["tipo"], item["indice"], item.get("ident"), item["pedido"]))
        if a.segundos:
            print("Acompanhando o P1 por %.0f s: aperte X no controle do P1 algumas vezes." % a.segundos)
            reg["leituras"], reg["mudancas_p1"] = acompanhar(c, pid, comp_p1, a.segundos, dormir, relogio)
        reg["resultado"] = "ok"
    except (Recusa, ErroPs5Debug, OSError) as erro:
        reg["resultado"], reg["motivo"] = "parou", str(erro)
    finally:
        if c:
            c.fechar()
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "pedido_salto_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=1, ensure_ascii=False)
    print("resultado=%s %s\nLog: %s" % (reg["resultado"], reg.get("motivo", ""), nome))
    return 0 if reg["resultado"] == "ok" else 2


if __name__ == "__main__":
    sys.exit(principal())
