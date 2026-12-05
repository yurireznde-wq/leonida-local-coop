"""SO LEITURA: fotografa todas as tarefas vivas do jogo e mostra a arvore do P1.

Caminho escolhido pelo usuario em 04/12/2026: o clone deve usar o MESMO controle de jogador do
P1. Para achar esse controle: as classes de tarefa que o P1 tem e nenhum outro ped tem, e os
ponteiros entre as tarefas do P1 (pai/filho).

Le: marcadores das 2500 vagas da reserva (RVA 0xD827100), os primeiros 0x18 bytes de cada tarefa
ocupada (tabela virtual + dono em +0x10) e, so das tarefas do P1, os primeiros 0x200 bytes
(procura ponteiros para outras tarefas do P1). Repete `--vezes` (padrao 3) com 2 s entre elas,
para separar o que e permanente do que e passageiro. Nao escreve nada no PS5.
"""
import argparse
import collections
import datetime
import json
import os
import struct
import time

from ler_tarefas_p1 import CAP_MAX, PEDACO, RVA_RESERVA, TAM_MAX_TAREFA, ocupadas
from ps5debug_leitura import ClienteLeitura, ErroPs5Debug
from sonda_leitura_p1 import RVA_PED_JOGADOR, TAMANHO_IMAGEM, Recusa, encontrar_jogo, localizar_eboot

BYTES_P1 = 0x200


def ligacoes(bruto, armazem, tam, cap, vagas_p1):
    """bytes de uma tarefa -> [(deslocamento, vaga)] para ponteiros que apontam ao inicio de outra tarefa do P1."""
    saida = []
    for d in range(0x18, len(bruto) - 7, 8):
        v, = struct.unpack_from("<Q", bruto, d)
        if armazem <= v < armazem + tam * cap and (v - armazem) % tam == 0:
            k = (v - armazem) // tam
            if k in vagas_p1:
                saida.append((d, k))
    return saida


def resumir(fotos):
    """fotos: [{vaga: (vt, dono)}], p1 -> classes do P1, quantas vezes, e se outro ped tambem tem."""
    do_p1, de_outros = collections.Counter(), set()
    for f in fotos:
        for vt, dono, e_p1 in f["tarefas"].values():
            if e_p1:
                do_p1[vt] += 1
            else:
                de_outros.add(vt)
    return [{"vtabela": "0x%X" % vt, "fotos": n, "so_do_jogador": vt not in de_outros}
            for vt, n in sorted(do_p1.items(), key=lambda x: (-x[1], x[0]))]


def fotografar(c, pid, base):
    ped, = struct.unpack("<Q", c.ler(pid, base + RVA_PED_JOGADOR, 8))
    ptr, = struct.unpack("<Q", c.ler(pid, base + RVA_RESERVA, 8))
    cab = c.ler(pid, ptr, 0x30)
    armazem, tam, cap = struct.unpack_from("<QII", cab)
    marc_ptr, = struct.unpack_from("<Q", cab, 0x20)
    if not ped or not armazem or not marc_ptr or not 0x20 <= tam <= TAM_MAX_TAREFA or not 0 < cap <= CAP_MAX:
        raise Recusa("formato inesperado (ped 0x%x, tam 0x%x, cap %d)" % (ped, tam, cap))
    marc = b"".join(c.ler(pid, marc_ptr + o, min(PEDACO, cap * 4 - o)) for o in range(0, cap * 4, PEDACO))
    tarefas = {}
    for i in ocupadas(marc):
        vt, _, dono = struct.unpack("<QQQ", c.ler(pid, armazem + i * tam, 0x18))
        if base <= vt < base + TAMANHO_IMAGEM:
            tarefas[i] = (vt - base, dono, dono == ped)
    vagas_p1 = {i for i, t in tarefas.items() if t[2]}
    arvore = {}
    for i in sorted(vagas_p1):
        bruto = c.ler(pid, armazem + i * tam, BYTES_P1)
        arvore[i] = {"vtabela": "0x%X" % tarefas[i][0],
                     "aponta_para": [{"desl": "0x%X" % d, "vaga": k, "vtabela": "0x%X" % tarefas[k][0]}
                                     for d, k in ligacoes(bruto, armazem, tam, cap, vagas_p1)]}
    donos = collections.Counter(t[1] for t in tarefas.values())
    return {"tarefas": tarefas, "arvore_p1": arvore, "peds_com_tarefas": len(donos), "total": len(tarefas)}


def principal(argv=None, dormir=None):
    dormir = dormir or (lambda s: time.sleep(s))
    p = argparse.ArgumentParser(description="So leitura: arvore de tarefas do P1")
    p.add_argument("--ps5", required=True, help="endereco atual; nao e gravado")
    p.add_argument("--vezes", type=int, default=3)
    a = p.parse_args(argv)
    reg = {"data": datetime.datetime.now().isoformat(timespec="seconds"), "modo": "so_leitura"}
    c = None
    try:
        c = ClienteLeitura.conectar(a.ps5, tempo=15.0)
        pid, _ = encontrar_jogo(c)
        if c.info(pid)["titulo"] != "PPSA38500":
            raise Recusa("titulo inesperado")
        base, _ = localizar_eboot(c.mapas(pid))
        fotos = []
        for k in range(max(1, min(a.vezes, 10))):
            if k:
                dormir(2.0)
            fotos.append(fotografar(c, pid, base))
            print("foto %d: %d tarefas de %d peds; do P1: %d" % (
                k + 1, fotos[-1]["total"], fotos[-1]["peds_com_tarefas"], len(fotos[-1]["arvore_p1"])))
        reg["classes_do_p1"] = resumir(fotos)
        reg["arvore_p1"] = [f["arvore_p1"] for f in fotos]
        reg["resultado"] = "ok"
        for x in reg["classes_do_p1"]:
            print("  %s em %d/%d fotos %s" % (x["vtabela"], x["fotos"], len(fotos),
                                               "<- SO DO JOGADOR" if x["so_do_jogador"] else ""))
    except (Recusa, ErroPs5Debug, OSError) as exc:
        reg.update(resultado="parou", motivo="%s: %s" % (type(exc).__name__, exc))
    finally:
        if c is not None:
            c.fechar()
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "arvore_p1_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=1, ensure_ascii=False, default=str)
    print("resultado:", reg["resultado"], reg.get("motivo", ""))
    print("Log:", nome)
    return 0 if reg["resultado"] == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(principal())
