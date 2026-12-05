"""SO LEITURA: descobre o codigo de cada botao do DualSense 2 no objeto de controle do jogo.

Le o controle `indice` (RVA 0xE063630 + i*0x5C0) por alguns segundos e anota cada bit que
liga em +0x30 (botoes) e cada palavra de 4 bytes que muda em +0x00..+0x60 fora dos
analogicos (gatilhos L2/R2 podem ser analogicos). O usuario aperta os botoes na ordem
combinada, um de cada vez, com uma pausa entre eles. Nao escreve nada no PS5.
"""
import argparse
import datetime
import json
import os
import struct
import time

from ps5debug_leitura import ClienteLeitura, ErroPs5Debug
from sonda_leitura_p1 import Recusa, encontrar_jogo, localizar_eboot

RVA_CONTROLES = 0xE063630
PASSO_CONTROLE = 0x5C0
TAM = 0x60
ANALOGICOS = (0x38, 0x3C, 0x40, 0x44)
ORDEM = ["X", "Circulo", "Quadrado", "Triangulo", "L1", "R1", "L2", "R2", "L3", "R3",
         "Cima", "Baixo", "Esquerda", "Direita", "Options", "Touchpad"]


def eventos(amostras):
    """[(t, bruto)] -> lista de eventos {t, bit} na ordem em que cada bit de +0x30 ligou
    e {t, campo, de, para} para outras palavras que mudaram."""
    saida, vistos = [], set()
    anterior = None
    for t, bruto in amostras:
        bt, = struct.unpack_from("<I", bruto, 0x30)
        if anterior is not None:
            bt0, = struct.unpack_from("<I", anterior, 0x30)
            novos = bt & ~bt0
            for b in range(32):
                if novos >> b & 1:
                    saida.append({"t": round(t, 2), "bit": "0x%08x" % (1 << b), "novo": (1 << b) not in vistos})
                    vistos.add(1 << b)
            for off in range(0, TAM, 4):
                if off in ANALOGICOS or off == 0x30:
                    continue
                a, = struct.unpack_from("<I", anterior, off)
                b2, = struct.unpack_from("<I", bruto, off)
                if a != b2:
                    saida.append({"t": round(t, 2), "campo": "+0x%02x" % off, "de": "0x%08x" % a, "para": "0x%08x" % b2})
        anterior = bruto
    return saida


def bits_na_ordem(evs):
    return [e["bit"] for e in evs if "bit" in e and e["novo"]]


def principal(argv=None, dormir=None, relogio=None):
    dormir = dormir or (lambda s: time.sleep(s))
    relogio = relogio or (lambda: time.monotonic())
    p = argparse.ArgumentParser(description="So leitura: codigos dos botoes do DS2")
    p.add_argument("--ps5", required=True, help="endereco atual; nao e gravado")
    p.add_argument("--indice", type=int, default=1)
    p.add_argument("--segundos", type=float, default=40)
    a = p.parse_args(argv)
    reg = {"data": datetime.datetime.now().isoformat(timespec="seconds"), "ordem_pedida": ORDEM}
    c = None
    try:
        c = ClienteLeitura.conectar(a.ps5, tempo=15.0)
        pid, _ = encontrar_jogo(c)
        if c.info(pid)["titulo"] != "PPSA38500":
            raise Recusa("titulo inesperado")
        base, _ = localizar_eboot(c.mapas(pid))
        end = base + RVA_CONTROLES + a.indice * PASSO_CONTROLE
        print("Lendo por %.0f s. Aperte, um de cada vez, com 1 s de pausa: %s" % (a.segundos, ", ".join(ORDEM)))
        t0, amostras = relogio(), []
        while relogio() - t0 < a.segundos:
            amostras.append((relogio() - t0, c.ler(pid, end, TAM)))
            dormir(0.05)
        evs = eventos(amostras)
        reg.update(amostras=len(amostras), eventos=evs, bits_na_ordem=bits_na_ordem(evs), resultado="ok")
    except (Recusa, ErroPs5Debug, OSError) as exc:
        reg.update(resultado="parou", motivo="%s: %s" % (type(exc).__name__, exc))
    finally:
        if c is not None:
            c.fechar()
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "botoes_ds2_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=1, ensure_ascii=False)
    print("bits na ordem:", reg.get("bits_na_ordem"), "| resultado:", reg["resultado"], reg.get("motivo", ""))
    print("Log:", nome)
    return 0 if reg["resultado"] == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(principal())
