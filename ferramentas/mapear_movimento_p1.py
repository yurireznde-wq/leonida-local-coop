"""SO LEITURA: acha no ped do P1 os campos que seguem o analogico do controle 1 (base da logica propria).

Objetivo (04/12/2026, decisao do usuario: "vamos fazer uma logica propria"): o clone andar como
jogador, sem ordens de IA. Para isso o modulo precisa escrever no clone o que o controle escreve
no P1 (provavel "velocidade desejada" 0/1/2/3 e "direcao desejada"). Esta ferramenta:
  1. a cada ~25 ms le o ped do P1 (os primeiros TAM_PED bytes), o analogico esquerdo do
     controle 1 (+0x38/+0x3C) e a posicao do P1;
  2. no fim, para cada float do ped mede a correlacao com a forca do analogico e com a
     velocidade real, e mostra a media do campo parado / andando / correndo.
O usuario, no controle 1: fica parado, anda devagar, corre, para (repete 2 vezes).
Nada e escrito no PS5. Log em logs/movimento_p1_*.json (so dados, sem codigo do jogo).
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
from ps5debug_leitura import ClienteLeitura, ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import RVA_PED_JOGADOR, Recusa, encontrar_jogo, localizar_eboot  # noqa: E402

RVA_PADS = 0xE063630
TAM_PED = 0x2000
SEGUNDOS_MAX = 120
FAIXAS = (("parado", 0.0, 0.2), ("andando", 0.2, 0.75), ("correndo", 0.75, 1.01))


def correlacao(xs, ys):
    n = len(xs)
    if n < 3:
        return 0.0
    mx, my = sum(xs) / n, sum(ys) / n
    sxy = sum((a - mx) * (b - my) for a, b in zip(xs, ys))
    sxx = sum((a - mx) ** 2 for a in xs)
    syy = sum((b - my) ** 2 for b in ys)
    if sxx <= 1e-12 or syy <= 1e-12:
        return 0.0
    return sxy / math.sqrt(sxx * syy)


def pontuar(amostras, minimo=20):
    """amostras [(forca_analogico, velocidade_m_s, bytes_ped)] -> lista de campos float
    {desl, r_analogico, r_velocidade, medias por faixa}, do mais ligado ao analogico ao menos."""
    if len(amostras) < minimo:
        return []
    forca = [f for f, _, _ in amostras]
    vel = [v for _, v, _ in amostras]
    saida = []
    for d in range(0, len(amostras[0][2]) - 3, 4):
        vals = [struct.unpack_from("<f", b, d)[0] for _, _, b in amostras]
        if not all(math.isfinite(v) and abs(v) < 1e6 for v in vals):
            continue
        if max(vals) - min(vals) < 1e-4:
            continue
        r_f = correlacao(vals, forca)
        r_v = correlacao(vals, vel)
        medias = {}
        for nome, lo, hi in FAIXAS:
            sel = [v for v, f in zip(vals, forca) if lo <= f < hi]
            medias[nome] = round(sum(sel) / len(sel), 3) if sel else None
        saida.append({"desl": d, "r_analogico": round(r_f, 3), "r_velocidade": round(r_v, 3), "medias": medias,
                      "min": round(min(vals), 3), "max": round(max(vals), 3)})
    return sorted(saida, key=lambda x: -abs(x["r_analogico"]))


def principal(argv=None, dormir=time.sleep, relogio=time.monotonic):
    p = argparse.ArgumentParser(description="So leitura: campos do ped do P1 que seguem o analogico")
    p.add_argument("--ps5", required=True, help="endereco do PS5 (nao e salvo)")
    p.add_argument("--segundos", type=float, default=45)
    a = p.parse_args(argv)
    if not 5 <= a.segundos <= SEGUNDOS_MAX:
        p.error("segundos 5..%d" % SEGUNDOS_MAX)
    reg = {"data": datetime.datetime.now().isoformat(timespec="seconds"), "somente_leitura": True}
    c = None
    try:
        c = ClienteLeitura.conectar(a.ps5, tempo=30.0)
        pid, _ = encontrar_jogo(c)
        if c.info(pid)["titulo"] != "PPSA38500":
            raise Recusa("titulo inesperado")
        base, _ = localizar_eboot(c.mapas(pid))
        ped, = struct.unpack("<Q", c.ler(pid, base + RVA_PED_JOGADOR, 8))
        if not ped:
            raise Recusa("ped do P1 nulo")
        print("Lendo por %.0f s. Controle 1: parado, anda devagar, corre, para (2 vezes)." % a.segundos)
        amostras, ant_pos, ant_t = [], None, None
        t0 = relogio()
        while relogio() - t0 < a.segundos:
            bruto = c.ler(pid, ped, TAM_PED)
            lx, ly = struct.unpack("<2f", c.ler(pid, base + RVA_PADS + 0x38, 8))
            t = relogio()
            pos = struct.unpack_from("<3f", bruto, 0x70)
            v = math.dist(pos[:2], ant_pos[:2]) / (t - ant_t) if ant_pos and t > ant_t else 0.0
            ant_pos, ant_t = pos, t
            f = math.hypot(lx, ly) if math.isfinite(lx) and math.isfinite(ly) else 0.0
            amostras.append((min(f, 1.0), v, bruto))
            dormir(0.025)
        reg["amostras"] = len(amostras)
        reg["faixas_amostras"] = {n: sum(lo <= f < hi for f, _, _ in amostras) for n, lo, hi in FAIXAS}
        ranking = pontuar(amostras)
        reg["campos"] = [dict(x, desl=hex(x["desl"])) for x in ranking[:40]]
        print("amostras %d %s" % (len(amostras), reg["faixas_amostras"]))
        for x in reg["campos"][:15]:
            print("   ", x)
        reg["resultado"] = "ok"
    except (Recusa, ErroPs5Debug, OSError) as erro:
        reg["resultado"], reg["motivo"] = "parou", str(erro)
    finally:
        if c:
            c.fechar()
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "movimento_p1_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=1, ensure_ascii=False)
    print("resultado=%s %s\nLog: %s" % (reg["resultado"], reg.get("motivo", ""), nome))
    return 0 if reg["resultado"] == "ok" else 2


if __name__ == "__main__":
    sys.exit(principal())
