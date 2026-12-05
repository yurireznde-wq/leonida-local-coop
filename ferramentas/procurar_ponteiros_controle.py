"""SO LEITURA: onde o jogo guarda ponteiros para os objetos de controle e para o ped do P1.

Caminho do "jogador de verdade" (decisao do usuario em 04/12/2026): o codigo do jogador nao usa o
objeto de controle direto (so 3 funcoes citam RVA 0xE063630); ele deve pegar um PONTEIRO guardado
em algum lugar. Quem guarda o ponteiro do controle 0 (e perto dele, o do ped do P1) e o que liga o
P1 ao DS1. Esta ferramenta pede ao PS5 a busca de valor exato de 8 bytes (CMD_PROC_SCAN, so
leitura) para: o inicio de cada um dos 4 objetos de controle e o ped do P1. Para cada achado diz a
regiao (e o RVA, se for dentro do jogo) e le 0x40 bytes em volta. Nao escreve nada no PS5.
"""
import argparse
import datetime
import json
import os
import struct

from ps5debug_leitura import ClienteLeitura, ErroPs5Debug
from sonda_leitura_p1 import RVA_PED_JOGADOR, TAMANHO_IMAGEM, Recusa, encontrar_jogo, localizar_eboot

RVA_CONTROLES = 0xE063630
PASSO_CONTROLE = 0x5C0
MAX_ITENS = 60


def regiao(mapas, endereco, base):
    for m in mapas:
        if m["inicio"] <= endereco < m["fim"]:
            r = {"nome": m["nome"], "prot": m["prot"]}
            if base <= endereco < base + TAMANHO_IMAGEM:
                r["rva"] = "0x%X" % (endereco - base)
            return r
    return {"nome": "?"}


def vizinhos(bruto, base, alvos):
    """qwords em volta que tambem sao ponteiros conhecidos (controle i / ped do P1)."""
    saida = []
    for k in range(0, len(bruto) - 7, 8):
        v, = struct.unpack_from("<Q", bruto, k)
        if v in alvos:
            saida.append({"desl": k - 0x20, "e": alvos[v]})
    return saida


def principal(argv=None):
    p = argparse.ArgumentParser(description="So leitura: quem guarda ponteiros para os controles e para o P1")
    p.add_argument("--ps5", required=True, help="endereco atual; nao e gravado")
    a = p.parse_args(argv)
    reg = {"data": datetime.datetime.now().isoformat(timespec="seconds"), "modo": "so_leitura"}
    c = None
    try:
        c = ClienteLeitura.conectar(a.ps5, tempo=120.0)
        pid, _ = encontrar_jogo(c)
        if c.info(pid)["titulo"] != "PPSA38500":
            raise Recusa("titulo inesperado")
        mapas = c.mapas(pid)
        base, _ = localizar_eboot(mapas)
        ped, = struct.unpack("<Q", c.ler(pid, base + RVA_PED_JOGADOR, 8))
        alvos = {base + RVA_CONTROLES + i * PASSO_CONTROLE: "controle%d" % i for i in range(4)}
        alvos[ped] = "ped_P1"
        for valor, nome in alvos.items():
            print("buscando %s..." % nome, flush=True)
            achados = c.buscar_u64(pid, valor)
            itens = []
            for e in achados[:MAX_ITENS]:
                bruto = c.ler(pid, e - 0x20, 0x60)
                itens.append({"regiao": regiao(mapas, e, base), "vizinhos": vizinhos(bruto, base, alvos),
                              "endereco_rel_ped": ("0x%X" % (e - ped)) if 0 <= e - ped < 0x4000 else None})
            reg[nome] = {"achados": len(achados), "itens": itens}
            print("  %s: %d lugares" % (nome, len(achados)))
            for it in itens[:25]:
                print("    %-28s %-8s %s %s" % (it["regiao"].get("nome", "?")[:28], it["regiao"].get("rva", ""),
                                             ("ped+" + it["endereco_rel_ped"]) if it["endereco_rel_ped"] else "",
                                             ", ".join("%+d:%s" % (v["desl"], v["e"]) for v in it["vizinhos"]
                                                       if v["desl"] != 0)))
        reg["resultado"] = "ok"
    except (Recusa, ErroPs5Debug, OSError) as exc:
        reg.update(resultado="parou", motivo="%s: %s" % (type(exc).__name__, exc))
    finally:
        if c is not None:
            c.fechar()
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "ponteiros_controle_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=1, ensure_ascii=False)
    print("resultado:", reg["resultado"], reg.get("motivo", ""))
    print("Log:", nome)
    return 0 if reg["resultado"] == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(principal())
