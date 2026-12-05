"""SO LEITURA: acha em quais campos dos objetos jogador J0/J1 (RVA 0xC373810 + i*0x338) aparece o X.

A cada ~20 ms le J0+J1 inteiros (0x670 bytes) e os botoes crus dos controles 0 e 1 (+0x30).
Depois, para cada dword de J0 (e de J1), mede o quanto "o dword mudou do valor de repouso"
coincide com "X segurado no controle correspondente" (controle 0 -> J0, controle 1 -> J1).
O usuario aperta X no controle 1 e depois no controle 2. Nada e escrito no PS5.
Log em logs/botao_jogador_*.json (so dados).
"""
import argparse
import collections
import datetime
import json
import os
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ps5debug_leitura import ClienteLeitura, ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import Recusa, encontrar_jogo, localizar_eboot  # noqa: E402

RVA_J0, PASSO_J = 0xC373810, 0x338
RVA_PADS, PASSO_PAD = 0xE063630, 0x5C0
X = 0x40
SEGUNDOS_MAX = 120


def pontuar(amostras, minimo_apertos=3):
    """amostras [(x_segurado, bytes_J)] -> [(desl, acerto, valor_repouso, valores_com_x)] por dword.
    acerto = fracao das amostras em que (dword != repouso) == x_segurado; repouso = valor mais comum sem X."""
    sem = [b for x, b in amostras if not x]
    com = [b for x, b in amostras if x]
    if len(com) < minimo_apertos or not sem:
        return []
    saida = []
    for d in range(0, len(amostras[0][1]) - 3, 4):
        vals_sem = [struct.unpack_from("<I", b, d)[0] for b in sem]
        repouso = collections.Counter(vals_sem).most_common(1)[0][0]
        vals_com = [struct.unpack_from("<I", b, d)[0] for b in com]
        acertos = sum(v == repouso for v in vals_sem) + sum(v != repouso for v in vals_com)
        acerto = acertos / (len(sem) + len(com))
        if any(v != repouso for v in vals_com):
            saida.append((d, round(acerto, 3), repouso, sorted(set(vals_com))[:6]))
    return sorted(saida, key=lambda x: -x[1])


def principal(argv=None, dormir=time.sleep, relogio=time.monotonic):
    p = argparse.ArgumentParser(description="So leitura: campo do X nos objetos jogador J0/J1")
    p.add_argument("--ps5", required=True, help="endereco do PS5 (nao e salvo)")
    p.add_argument("--segundos", type=float, default=40)
    a = p.parse_args(argv)
    if not 1 <= a.segundos <= SEGUNDOS_MAX:
        p.error("segundos 1..%d" % SEGUNDOS_MAX)
    reg = {"data": datetime.datetime.now().isoformat(timespec="seconds"), "somente_leitura": True}
    c = None
    try:
        c = ClienteLeitura.conectar(a.ps5, tempo=30.0)
        pid, _ = encontrar_jogo(c)
        if c.info(pid)["titulo"] != "PPSA38500":
            raise Recusa("titulo inesperado")
        base, _ = localizar_eboot(c.mapas(pid))
        print("Lendo por %.0f s: X no controle 1 (~5 vezes), depois X no controle 2 (~5 vezes)." % a.segundos)
        am0, am1, eventos = [], [], []
        ant = (False, False)
        t0 = relogio()
        while relogio() - t0 < a.segundos:
            j = c.ler(pid, base + RVA_J0, 2 * PASSO_J)
            b0, = struct.unpack("<I", c.ler(pid, base + RVA_PADS + 0x30, 4))
            b1, = struct.unpack("<I", c.ler(pid, base + RVA_PADS + PASSO_PAD + 0x30, 4))
            x0, x1 = bool(b0 & X), bool(b1 & X)
            am0.append((x0, j[:PASSO_J]))
            am1.append((x1, j[PASSO_J:]))
            if (x0, x1) != ant:
                t = round(relogio() - t0, 2)
                eventos.append({"t": t, "x_controle1": x0, "x_controle2": x1})
                print("%6.2fs X controle1=%s controle2=%s" % (t, x0, x1))
                ant = (x0, x1)
            dormir(0.02)
        reg["amostras"] = len(am0)
        reg["eventos"] = eventos
        for nome, am in (("J0_controle1", am0), ("J1_controle2", am1)):
            ranking = pontuar(am)
            reg[nome] = [{"desl": hex(d), "acerto": s, "repouso": hex(r), "com_x": [hex(v) for v in vs]}
                         for d, s, r, vs in ranking[:15]]
            print("%s (amostras com X: %d):" % (nome, sum(x for x, _ in am)))
            for item in reg[nome][:8]:
                print("   ", item)
        reg["resultado"] = "ok"
    except (Recusa, ErroPs5Debug, OSError) as erro:
        reg["resultado"], reg["motivo"] = "parou", str(erro)
    finally:
        if c:
            c.fechar()
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "botao_jogador_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=1, ensure_ascii=False)
    print("resultado=%s %s\nLog: %s" % (reg["resultado"], reg.get("motivo", ""), nome))
    return 0 if reg["resultado"] == "ok" else 2


if __name__ == "__main__":
    sys.exit(principal())
