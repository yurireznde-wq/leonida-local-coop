"""Busca limitada de candidatos a clone perto do P1; somente leitura.

Nao atribui controle, nao confirma identidade sozinho e nao grava dados brutos.
"""
import argparse
import math
import struct

from ps5debug_leitura import ClienteLeitura, ErroPs5Debug
from sonda_leitura_p1 import encontrar_jogo, localizar_eboot, Recusa, RVA_PED_JOGADOR

MAX_BYTES = 4 * 1024 * 1024
CHUNK = 0x10000
PED_MIN = 0xA0


def candidatos(bloco, inicio, assinatura, p1, posicao, raio=20.0):
    achados = []
    for off in range(0, len(bloco) - PED_MIN + 1, 16):
        addr = inicio + off
        if addr == p1 or bloco[off:off + 8] != assinatura:
            continue
        xyz = struct.unpack_from("<3f", bloco, off + 0x70)
        if not all(math.isfinite(x) for x in xyz):
            continue
        distancia = math.dist(xyz, posicao)
        if not 0.2 < distancia <= raio:
            continue
        handle = struct.unpack_from("<I", bloco, off + 0x9C)[0]
        if handle == 0 or handle == 0xFFFFFFFF:
            continue
        achados.append((addr, handle, xyz, distancia))
    return achados


def varrer(cliente, raio=20.0):
    """Acha P1 e examina ate 4 MiB perto dele; devolve tudo o que foi visto."""
    pid, _ = encontrar_jogo(cliente)
    base, _ = localizar_eboot(cliente.mapas(pid))
    p1 = struct.unpack("<Q", cliente.ler(pid, base + RVA_PED_JOGADOR, 8))[0]
    if not p1:
        raise Recusa("P1 nao encontrado")
    amostra = cliente.ler(pid, p1, PED_MIN)
    assinatura = amostra[:8]
    posicao = struct.unpack_from("<3f", amostra, 0x70)
    if not all(math.isfinite(x) for x in posicao):
        raise Recusa("posicao P1 invalida")
    mapa = next((m for m in cliente.mapas(pid)
                 if m["inicio"] <= p1 < m["fim"] and m["prot"] & 1), None)
    if mapa is None:
        raise Recusa("regiao P1 nao encontrada")
    inicio = max(mapa["inicio"], (p1 - MAX_BYTES // 2) & ~0xFFFF)
    fim = min(mapa["fim"], inicio + MAX_BYTES)
    vistos = {}
    for addr in range(inicio, fim, CHUNK):
        tamanho = min(CHUNK, fim - addr)
        try:
            bloco = cliente.ler(pid, addr, tamanho)
        except ErroPs5Debug:
            continue
        for item in candidatos(bloco, addr, assinatura, p1, posicao, raio):
            vistos[item[0]] = item
    return {"pid": pid, "p1": p1, "assinatura": assinatura, "posicao_p1": posicao,
            "bytes": fim - inicio, "candidatos": sorted(vistos.values(), key=lambda x: x[3])}


def principal(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--ps5", required=True)
    args = parser.parse_args(argv)
    cliente = ClienteLeitura.conectar(args.ps5)
    try:
        v = varrer(cliente)
        posicao = v["posicao_p1"]
        ordenados = v["candidatos"][:10]
        print("bytes_examinados=", v["bytes"])
        print("posicao_p1=", tuple(round(x, 2) for x in posicao))
        print("candidatos=", len(v["candidatos"]))
        for addr, handle, xyz, distancia in ordenados:
            print("candidato endereco=%#x handle=%#x distancia=%.2f posicao=%s" %
                  (addr, handle, distancia, tuple(round(x, 2) for x in xyz)))
        print("resultado=candidatos_nao_confirmados" if ordenados else "resultado=inconclusivo")
        return 0
    except (Recusa, ErroPs5Debug, OSError) as erro:
        print("resultado=inconclusivo:", erro)
        return 2
    finally:
        cliente.fechar()


if __name__ == "__main__":
    raise SystemExit(principal())
