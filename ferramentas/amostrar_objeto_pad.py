"""Vigia, SO LENDO, o objeto do controle 1 do GTA VI (01.002.001) enquanto o usuario anda com o P1.

Descoberto em 03/12/2026 no codigo da funcao de atualizacao do controle (RVA 0x84123B0): o jogo
converte os bytes dos analogicos em floats e guarda tudo num objeto fixo, com o handle do
controle em +0x5B0. Pelos deslocamentos usados no codigo, o objeto do controle 1 comeca em
RVA 0xE063630. A ferramenta le ~8 KB desse objeto varias vezes por segundo e procura campos
que acompanham o analogico: floats que passam por positivo e negativo (eixo X/Y), floats de 0 a 1
(tamanho do movimento) e bytes que varrem 0..255 (cru).
Nada e escrito. As amostras brutas so vao para --salvar-amostras (scratchpad, fora do projeto);
o log do projeto guarda apenas deslocamentos e faixas de valores.
Uso: py ferramentas/amostrar_objeto_pad.py --ps5 ENDERECO [--duracao 40] [--salvar-amostras ARQ]
"""
import argparse
import datetime
import json
import math
import os
import pickle
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ps5debug_leitura import ClienteLeitura, ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import Recusa, encontrar_jogo, localizar_eboot  # noqa: E402

RVA_OBJETO_PAD = 0x0E063630
DESLOC_HANDLE = 0x5B0
TAMANHO_AMOSTRA = 0x2000
PERIODO_S = 0.05
DURACAO_MAX = 90.0
MIN_AMOSTRAS = 20
MAX_CANDIDATOS = 60


def analisar(amostras):
    """Campos do objeto que variam como um analogico. Devolve (floats, bytes_crus)."""
    n, tam = len(amostras), len(amostras[0])
    por_amostra = [struct.unpack("<%df" % (tam // 4), s[:tam // 4 * 4]) for s in amostras]
    floats = []
    for i, coluna in enumerate(zip(*por_amostra)):
        if not all(math.isfinite(v) for v in coluna):
            continue
        passos = [b - a for a, b in zip(coluna, coluna[1:])]
        if all(d >= -1e-6 for d in passos) or all(d <= 1e-6 for d in passos):
            continue                                   # so sobe ou so desce: relogio, nao analogico
        mn, mx = min(coluna), max(coluna)
        distintos = len({round(v, 4) for v in coluna})
        if mx - mn >= 0.4 and mn >= -1.6 and mx <= 1.6 and distintos >= 6:
            floats.append({"desloc": hex(i * 4), "min": round(mn, 3), "max": round(mx, 3),
                           "distintos": distintos, "tem_negativo": mn < -0.2,
                           "_ordem": (mx - mn) * min(distintos, 50)})
    cru = []
    for off, coluna in enumerate(zip(*amostras)):
        sobe = sum(1 for a, b in zip(coluna, coluna[1:]) if 0 < (b - a) % 256 <= 8)
        if sobe >= 0.9 * (n - 1):
            continue                                   # contador de quadros (da a volta em 255)
        mn, mx = min(coluna), max(coluna)
        distintos = len(set(coluna))
        if mx - mn >= 0x60 and distintos >= 12:
            cru.append({"desloc": hex(off), "min": mn, "max": mx, "distintos": distintos,
                        "_ordem": (mx - mn) * min(distintos, 50)})
    for lista in (floats, cru):
        lista.sort(key=lambda c: -c["_ordem"])
        for c in lista:
            del c["_ordem"]
    return floats[:MAX_CANDIDATOS], cru[:MAX_CANDIDATOS]


def amostrar(cliente, pid, endereco, duracao, dormir=time.sleep, relogio=time.monotonic):
    amostras, inicio = [], relogio()
    while relogio() - inicio < duracao:
        t0 = relogio()
        amostras.append(cliente.ler(pid, endereco, TAMANHO_AMOSTRA))
        espera = PERIODO_S - (relogio() - t0)
        if espera > 0:
            dormir(espera)
    return amostras


def executar(cliente, pid, base, duracao, dormir=time.sleep, relogio=time.monotonic,
             aviso=print, salvar=None):
    if not 5 <= duracao <= DURACAO_MAX:
        raise Recusa("duracao deve ficar entre 5 e %d s" % DURACAO_MAX)
    endereco = base + RVA_OBJETO_PAD
    handle = struct.unpack("<i", cliente.ler(pid, endereco + DESLOC_HANDLE, 4))[0]
    if handle < 0:                      # o proprio jogo trata handle negativo como "sem controle"
        raise Recusa("o handle em +0x%X vale %d (negativo): sem controle neste objeto; nada amostrado"
                     % (DESLOC_HANDLE, handle))
    aviso("objeto do controle 1 achado (handle %d). Amostrando por %.0f s: ANDE COM O P1 (so o "
          "analogico esquerdo)..." % (handle, duracao))
    amostras = amostrar(cliente, pid, endereco, duracao, dormir, relogio)
    reg = {"base": hex(base), "objeto_rva": hex(RVA_OBJETO_PAD), "handle": handle,
           "amostras": len(amostras), "duracao_s": duracao}
    if len(amostras) < MIN_AMOSTRAS:
        reg["resultado"] = "amostras_de_menos"
        return reg
    if salvar:
        with open(salvar, "wb") as f:
            pickle.dump(amostras, f)
        reg["amostras_salvas"] = True
    reg["floats"], reg["bytes_crus"] = analisar(amostras)
    reg["resultado"] = "ok"
    return reg


def principal(argv=None):
    p = argparse.ArgumentParser(description="Vigia so de leitura do objeto do controle 1")
    p.add_argument("--ps5", required=True, help="endereco do PS5 (nao e salvo)")
    p.add_argument("--duracao", type=float, default=40.0)
    p.add_argument("--salvar-amostras", help="arquivo temporario (scratchpad, fora do projeto)")
    a = p.parse_args(argv)
    registro = {"data": datetime.datetime.now().isoformat(timespec="seconds"), "somente_leitura": True}
    cliente = ClienteLeitura.conectar(a.ps5)
    try:
        pid, _ = encontrar_jogo(cliente)
        base, _ = localizar_eboot(cliente.mapas(pid))
        registro.update(executar(cliente, pid, base, a.duracao, salvar=a.salvar_amostras))
    except (Recusa, ErroPs5Debug, OSError) as erro:
        registro["resultado"], registro["motivo"] = "parou", str(erro)
    finally:
        cliente.fechar()
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "amostra_objeto_pad_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(registro, f, indent=1, ensure_ascii=False)
    print("resultado=%s %s amostras=%s" % (registro["resultado"], registro.get("motivo", ""),
                                           registro.get("amostras")))
    for c in registro.get("floats", [])[:25]:
        print("   float +%s  %s .. %s  (%d valores)" % (c["desloc"], c["min"], c["max"], c["distintos"]))
    for c in registro.get("bytes_crus", [])[:10]:
        print("   byte  +%s  %s .. %s  (%d valores)" % (c["desloc"], c["min"], c["max"], c["distintos"]))
    print("Log:", nome)
    return 0 if registro["resultado"] == "ok" else 2


if __name__ == "__main__":
    sys.exit(principal())
