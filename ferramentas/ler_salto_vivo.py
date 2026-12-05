"""SO LEITURA: pega a tarefa de salto viva (vtabela 0xA2269C8) e acha o clone pelo entorno do P1.

Motivo (04/12/2026): o pedido `comp+0x1BD0 = 2` dura menos de um quadro (1623 leituras em 30 s
nao o viram enquanto o P1 pulava). A tarefa criada pelo construtor 0x75C5760 dura o salto todo, e
os parametros do pedido sao passados a ela: lendo a tarefa viva da para ver o que o pulo leva.
Faz:
  1. le a reserva de tarefas (RVA 0xD827100); os donos (tarefa+0x10) sao peds; os que estao a
     0,3-40 m do P1 (posicao em ped+0x70) e tem identificador da classe 0x60000 (ped+0x9C) sao
     candidatos a clone; para cada um calcula o componente 0x2C e le o pedido (+0x1BD0);
  2. por --segundos, a cada volta procura vagas novas na reserva; toda tarefa nova com a
     vtabela do salto e copiada (0xC00 bytes) para o log, com o dono e o X do DS1 na hora.
Nada e escrito no PS5. Log em logs/salto_vivo_*.json (so dados, sem codigo do jogo).
"""
import argparse
import datetime
import json
import math
import os
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ler_pedido_salto import componente, resumo  # noqa: E402
from ler_tarefas_p1 import CAP_MAX, DESL_PED, PEDACO, RVA_CONTROLES, RVA_RESERVA, TAM_MAX_TAREFA, ocupadas  # noqa: E402
from ps5debug_leitura import ClienteLeitura, ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import RVA_PED_JOGADOR, TAMANHO_IMAGEM, Recusa, encontrar_jogo, localizar_eboot  # noqa: E402

VT_SALTO = 0xA2269C8
COPIA = 0xC00
MAX_COPIAS = 12
SEGUNDOS_MAX = 90
PERTO = (0.3, 40.0)


def abrir_reserva(c, pid, base):
    """(armazem, tamanho da vaga, capacidade, marcadores) da reserva de tarefas, conferidos."""
    ptr, = struct.unpack("<Q", c.ler(pid, base + RVA_RESERVA, 8))
    cab = c.ler(pid, ptr, 0x30)
    armazem, tam, cap = struct.unpack_from("<QII", cab)
    marc, = struct.unpack_from("<Q", cab, 0x20)
    if not armazem or not marc or not 0x20 <= tam <= TAM_MAX_TAREFA or not 0 < cap <= CAP_MAX:
        raise Recusa("reserva de tarefas com formato inesperado (tam 0x%x, cap %d)" % (tam, cap))
    return armazem, tam, cap, marc


def marcadores(c, pid, marc, cap):
    return ocupadas(b"".join(c.ler(pid, marc + o, min(PEDACO, cap * 4 - o)) for o in range(0, cap * 4, PEDACO)))


def posicao(c, pid, ped):
    return struct.unpack("<3f", c.ler(pid, ped + 0x70, 12))


def candidatos_clone(c, pid, base, armazem, tam, vagas, ped_p1):
    """Peds donos de tarefas, a 0,3-40 m do P1, com identificador de ped e componente 0x2C."""
    p1 = posicao(c, pid, ped_p1)
    donos = set()
    for i in vagas:
        _, _, dono = struct.unpack("<QQQ", c.ler(pid, armazem + i * tam, 0x18))
        if dono and dono != ped_p1 and dono % 0x10 == 0:
            donos.add(dono)
    saida = []
    for dono in sorted(donos):
        try:
            pos = posicao(c, pid, dono)
            ident, = struct.unpack("<I", c.ler(pid, dono + 0x9C, 4))
        except ErroPs5Debug:
            continue
        if not all(map(math.isfinite, pos)):
            continue
        dist = math.dist(pos, p1)
        if not PERTO[0] <= dist <= PERTO[1]:
            continue
        comp = componente(c, pid, base, ident)
        item = {"ped_desl_p1": hex(dono - ped_p1 & 0xFFFFFFFFFFFFFFFF), "ident": hex(ident),
                "dist_m": round(dist, 2), "tem_componente": comp is not None}
        if comp is not None:
            item["pedido"], bruto = resumo(c, pid, comp)
            item["janela_hex"] = bruto.hex()
        saida.append(item)
    return sorted(saida, key=lambda x: x["dist_m"])


def principal(argv=None, dormir=time.sleep, relogio=time.monotonic):
    p = argparse.ArgumentParser(description="So leitura: tarefa de salto viva + candidatos a clone")
    p.add_argument("--ps5", required=True, help="endereco do PS5 (nao e salvo)")
    p.add_argument("--segundos", type=float, default=30)
    a = p.parse_args(argv)
    if not 0 <= a.segundos <= SEGUNDOS_MAX:
        p.error("segundos 0..%d" % SEGUNDOS_MAX)
    reg = {"data": datetime.datetime.now().isoformat(timespec="seconds"), "somente_leitura": True}
    c = None
    try:
        c = ClienteLeitura.conectar(a.ps5, tempo=30.0)
        pid, _ = encontrar_jogo(c)
        if c.info(pid)["titulo"] != "PPSA38500":
            raise Recusa("titulo inesperado")
        base, _ = localizar_eboot(c.mapas(pid))
        ped_p1, = struct.unpack("<Q", c.ler(pid, base + RVA_PED_JOGADOR, 8))
        if not ped_p1:
            raise Recusa("ped do P1 nulo")
        armazem, tam, cap, marc = abrir_reserva(c, pid, base)
        reg["reserva"] = {"tam": hex(tam), "cap": cap}
        vagas = marcadores(c, pid, marc, cap)
        reg["candidatos_clone"] = candidatos_clone(c, pid, base, armazem, tam, vagas, ped_p1)
        for x in reg["candidatos_clone"]:
            print("candidato: %.1f m ident=%s componente=%s pedido=%s" % (
                x["dist_m"], x["ident"], x["tem_componente"], x.get("pedido")))
        copias, voltas, ant = [], 0, vagas
        if a.segundos:
            print("Por %.0f s: pule com o P1 (X no controle 1), 1 pulo a cada ~3 s." % a.segundos)
        t0 = relogio()
        while relogio() - t0 < a.segundos and len(copias) < MAX_COPIAS:
            atual = marcadores(c, pid, marc, cap)
            voltas += 1
            for i, m in atual.items():
                if ant.get(i) == m:
                    continue
                vt, = struct.unpack("<Q", c.ler(pid, armazem + i * tam, 8))
                if vt != base + VT_SALTO:
                    continue
                bruto = c.ler(pid, armazem + i * tam, min(COPIA, tam))
                dono, = struct.unpack_from("<Q", bruto, DESL_PED)
                bt, = struct.unpack("<I", c.ler(pid, base + RVA_CONTROLES + 0x30, 4))
                t = round(relogio() - t0, 2)
                copias.append({"t": t, "vaga": i, "dono_e_p1": dono == ped_p1, "x_ds1": bool(bt & 0x40),
                               "tarefa_hex": bruto.hex()})
                print("%6.2fs tarefa de salto nova (dono P1=%s)" % (t, dono == ped_p1))
            ant = atual
            dormir(0.02)
        reg.update(voltas=voltas, copias_salto=copias, resultado="ok")
    except (Recusa, ErroPs5Debug, OSError) as erro:
        reg["resultado"], reg["motivo"] = "parou", str(erro)
    finally:
        if c:
            c.fechar()
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "salto_vivo_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=1, ensure_ascii=False)
    print("resultado=%s %s | voltas=%s\nLog: %s" % (reg["resultado"], reg.get("motivo", ""), reg.get("voltas"), nome))
    return 0 if reg["resultado"] == "ok" else 2


if __name__ == "__main__":
    sys.exit(principal())
