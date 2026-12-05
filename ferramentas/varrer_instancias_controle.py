"""Somente leitura: procura instancias de uma vtable nos dados RW da imagem.

Escopo declarado: NAO examina heap nem mapas externos a imagem. Usa o ponteiro
conhecido do P1 como controle positivo. Requer aviso e pronto antes do PS5.
"""
import argparse
import concurrent.futures
import datetime
import json
import os
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ps5debug_leitura import ClienteLeitura, ErroPs5Debug
from sonda_leitura_p1 import RVA_PED_JOGADOR, Recusa, encontrar_jogo, localizar_eboot
from varrer_ponteiros_controles_pc import BLOCO, LIMITE_DADOS, regioes_dados

VTABLE_RVA = 0x9FB0470
TEMPO_MAX_S = 300
MAX_ACHADOS = 2000


def analisar_bloco(dados, inicio, vtable, ped):
    """Retorna enderecos qword alinhados que igualam vtable ou ped."""
    hits = []
    primeiro = (8 - inicio % 8) % 8
    for off in range(primeiro, len(dados) - 7, 8):
        valor, = struct.unpack_from("<Q", dados, off)
        if valor == vtable:
            hits.append((inicio + off, "vtable"))
        elif valor == ped:
            hits.append((inicio + off, "P1"))
    return hits


def varrer(clientes, pid, regioes, base, vtable, ped, relogio=time.monotonic,
           tempo_max=TEMPO_MAX_S):
    blocos = [(a, min(BLOCO, m["fim"] - a))
              for m in regioes for a in range(m["inicio"], m["fim"], BLOCO)]
    positivo = base + RVA_PED_JOGADOR
    blocos.sort(key=lambda item: (0 if item[0] <= positivo < item[0] + item[1] else 1, item[0]))
    resultados = [None] * len(blocos)
    limite = relogio() + tempo_max

    def parte(j):
        for i in range(j, len(blocos), len(clientes)):
            if relogio() >= limite:
                break
            a, n = blocos[i]
            try:
                resultados[i] = analisar_bloco(clientes[j].ler(pid, a, n), a, vtable, ped)
            except (ErroPs5Debug, OSError):
                resultados[i] = "falha"

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(clientes)) as ex:
        list(ex.map(parte, range(len(clientes))))
    falhas = sum(r == "falha" for r in resultados)
    omitidos = [a for (a, _), r in zip(blocos, resultados) if r is None]
    hits = [x for r in resultados if isinstance(r, list) for x in r]
    return hits, falhas, len(blocos), omitidos


def principal(argv=None):
    ap = argparse.ArgumentParser(description="Procura vtable somente na area RW da imagem")
    ap.add_argument("--ps5", required=True, help="IP atual, sem porta; nunca salvo")
    a = ap.parse_args(argv)
    reg = {"data": datetime.datetime.now().isoformat(timespec="seconds"),
           "somente_leitura": True, "escopo": "mapas RW dentro da imagem; heap excluido",
           "vtable_rva": hex(VTABLE_RVA)}
    clientes = []
    try:
        clientes = [ClienteLeitura.conectar(a.ps5, tempo=20) for _ in range(2)]
        pid, _ = encontrar_jogo(clientes[0])
        if clientes[0].info(pid)["titulo"] != "PPSA38500":
            raise Recusa("titulo inesperado")
        mapas = clientes[0].mapas(pid)
        base, tamanho = localizar_eboot(mapas)
        ped, = struct.unpack("<Q", clientes[0].ler(pid, base + RVA_PED_JOGADOR, 8))
        if not ped:
            raise Recusa("P1 nulo")
        regioes, total = regioes_dados(mapas, base, tamanho)
        hits, falhas, blocos, omitidos = varrer(clientes, pid, regioes, base,
                                                base + VTABLE_RVA, ped)
        ped_depois, = struct.unpack("<Q", clientes[0].ler(pid, base + RVA_PED_JOGADOR, 8))
        controle_positivo = (base + RVA_PED_JOGADOR, "P1") in hits
        instancias = [a for a, tipo in hits if tipo == "vtable"]
        reg.update(bytes_planejados=total, mapas_incluidos=len(regioes), blocos=blocos,
                   blocos_lidos=blocos - falhas - len(omitidos), falhas=falhas,
                   blocos_omitidos=len(omitidos), primeiros_omitidos_rva=[hex(x - base) for x in omitidos[:30]],
                   ped_estavel=ped == ped_depois, controle_positivo=controle_positivo,
                   instancias_na_imagem=len(instancias),
                   primeiras_instancias_rva=[hex(x - base) for x in instancias[:MAX_ACHADOS]],
                   instancias_truncadas=len(instancias) > MAX_ACHADOS)
        reg["resultado"] = ("ok" if not falhas and not omitidos and controle_positivo
                            and ped == ped_depois else "incompleto")
    except (Recusa, ErroPs5Debug, OSError) as exc:
        reg.update(resultado="parou", motivo="%s: %s" % (type(exc).__name__, exc))
    finally:
        for c in clientes:
            c.fechar()
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "instancias_controle_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=1, ensure_ascii=False)
    print("resultado=%s instancias_na_imagem=%s positivo=%s falhas=%s omitidos=%s" %
          (reg["resultado"], reg.get("instancias_na_imagem"), reg.get("controle_positivo"),
           reg.get("falhas"), reg.get("blocos_omitidos")))
    print("Log:", nome)
    return 0 if reg["resultado"] == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(principal())
