"""Procura, SO LENDO, o "ritmo do passo" comparando pedestres (GTA VI 01.002.001).

Pedido do usuario (03/12/2026): achar sem roteiro de movimento, "por conta
propria", como a fonte da posicao. Os pedestres em volta do P1 tem a mesma
estrutura (mesma assinatura) e estao em estados diferentes ao mesmo tempo:
parados, andando, correndo. Esta ferramenta:
  1. varre 4 MiB perto do P1 e pega ate 30 estruturas de personagem a ate 60 m;
  2. le a posicao de todos 2 vezes (0,5 s) -> velocidade antes;
  3. le de cada um: estrutura (0x3000) + 2 niveis de ponteiros (0x1000 / 0x400,
     so regioes de dados, ate 200 blocos por personagem), em paralelo;
  4. le a posicao 2 vezes de novo -> velocidade depois; so conta quem ficou na
     mesma classe (parado < 0,3; andando 0,7-2,5; correndo 3-7 m/s; acima de
     7 m/s e veiculo e fica fora);
  5. por caminho ("[[ped+0x38]+0x20]+0xc0" etc.), procura valores ~0 nos
     parados e 0,5-1,7 nos que andam (correndo, se houver, maior).
Nada e escrito (cliente so de leitura) e nenhum dado bruto e salvo.
Uso: py ferramentas/procurar_ritmo_npcs.py --ps5 ENDERECO
"""
import argparse
import collections
import concurrent.futures
import datetime
import json
import math
import os
import statistics
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from localizar_clone import varrer  # noqa: E402
from procurar_fonte_posicao import faixas_dados, ponteiros  # noqa: E402
from ps5debug_leitura import ClienteLeitura, ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import Recusa  # noqa: E402

RAIO = 60.0
MAX_PEDS = 30
TAM_PED, TAM_N1, TAM_N2, PONTEIROS_N1 = 0x3000, 0x1000, 0x400, 0x800
MAX_BLOCOS_PED = 200
INTERVALO_VEL = 0.5
CONEXOES = 6


def classe(v):
    if v is None or not math.isfinite(v):
        return None
    if v < 0.3:
        return "parado"
    if 0.7 <= v <= 2.5:
        return "andando"
    if 3.0 <= v <= 7.0:
        return "correndo"
    return None          # entre classes, ou veiculo (> 7 m/s)


def _paralelo(clientes, tarefas):
    """tarefas: lista de (pid, endereco, tamanho) -> lista de bytes/None, mesma ordem."""
    saida = [None] * len(tarefas)

    def parte(j):
        for i in range(j, len(tarefas), len(clientes)):
            pid, endereco, tamanho = tarefas[i]
            try:
                saida[i] = clientes[j].ler(pid, endereco, tamanho)
            except ErroPs5Debug:
                saida[i] = None

    with concurrent.futures.ThreadPoolExecutor(len(clientes)) as ex:
        list(ex.map(parte, range(len(clientes))))
    return saida


def posicoes(clientes, pid, peds):
    lidos = _paralelo(clientes, [(pid, p + 0x70, 12) for p in peds])
    return [struct.unpack("<3f", b) if b else None for b in lidos]


def velocidades(a, b, dt):
    return [math.hypot(q[0] - p[0], q[1] - p[1]) / dt if p and q and dt > 0 else None
            for p, q in zip(a, b)]


def ler_ped(clientes, pid, ped, faixas, inicios):
    """Devolve {nome_do_bloco: bytes} seguindo os ponteiros do proprio personagem."""
    base = _paralelo(clientes, [(pid, ped, TAM_PED)])[0]
    if base is None:
        return {}
    blocos = {"ped": base}
    vistos = {ped}
    n1 = []
    for off, alvo in ponteiros(base, faixas, inicios, TAM_PED):
        if alvo not in vistos and len(n1) < MAX_BLOCOS_PED:
            vistos.add(alvo)
            n1.append((off, alvo))
    lidos1 = _paralelo(clientes, [(pid, alvo, TAM_N1) for _, alvo in n1])
    n2 = []
    for (off1, _), b1 in zip(n1, lidos1):
        if b1 is None:
            continue
        blocos["[ped+%#x]" % off1] = b1
        for off2, alvo in ponteiros(b1, faixas, inicios, PONTEIROS_N1):
            if alvo not in vistos and len(blocos) + len(n2) < MAX_BLOCOS_PED:
                vistos.add(alvo)
                n2.append(("[[ped+%#x]+%#x]" % (off1, off2), alvo))
    for (nome, _), b2 in zip(n2, _paralelo(clientes, [(pid, alvo, TAM_N2) for _, alvo in n2])):
        if b2 is not None:
            blocos[nome] = b2
    return blocos


def coletar(clientes, dormir=time.sleep, relogio=time.monotonic, aviso=print):
    v = varrer(clientes[0], RAIO)
    pid = v["pid"]
    peds = [v["p1"]] + [c[0] for c in v["candidatos"][:MAX_PEDS - 1]]
    faixas = faixas_dados(clientes[0].mapas(pid))
    inicios = [f[0] for f in faixas]
    aviso("personagens: %d (de %d achados ate %d m)" % (len(peds), len(v["candidatos"]) + 1, RAIO))
    t0, a0 = relogio(), posicoes(clientes, pid, peds)
    dormir(INTERVALO_VEL)
    t1, a1 = relogio(), posicoes(clientes, pid, peds)
    leituras = [ler_ped(clientes, pid, p, faixas, inicios) for p in peds]
    t2, b0 = relogio(), posicoes(clientes, pid, peds)
    dormir(INTERVALO_VEL)
    t3, b1 = relogio(), posicoes(clientes, pid, peds)
    antes, depois = velocidades(a0, a1, t1 - t0), velocidades(b0, b1, t3 - t2)
    amostras = []
    for va, vd, blocos in zip(antes, depois, leituras):
        c = classe(va)
        if c is not None and c == classe(vd) and blocos:
            amostras.append((c, round((va + vd) / 2, 2), blocos))
    return amostras, {"personagens": len(peds), "segundos_leitura": round(t2 - t1, 1)}


def analisar(amostras):
    contagem = collections.Counter(c for c, _, _ in amostras)
    valores = collections.defaultdict(lambda: collections.defaultdict(list))
    for c, _, blocos in amostras:
        for nome, dados in blocos.items():
            floats = struct.unpack("<%df" % (len(dados) // 4), dados)
            for k, x in enumerate(floats):
                if math.isfinite(x):
                    caminho = ("ped+%#x" % (k * 4)) if nome == "ped" else "%s+%#x" % (nome, k * 4)
                    valores[caminho][c].append(x)
    candidatos = []
    for caminho, por in valores.items():
        parados, andando = por.get("parado", []), por.get("andando", [])
        if len(parados) < 2 or len(andando) < 2:
            continue
        if sum(abs(x) <= 0.05 for x in parados) < 0.8 * len(parados):
            continue
        if sum(0.5 <= x <= 1.7 for x in andando) < 0.8 * len(andando):
            continue
        correndo = por.get("correndo", [])
        if correndo and not (statistics.median(andando) + 0.3 <= statistics.median(correndo) <= 3.3):
            continue   # ritmo vai ate ~3 (disparada); velocidade crua de quem corre passa disso
        candidatos.append({"caminho": caminho,
                           "mediana": {c: round(statistics.median(v), 3) for c, v in por.items()},
                           "personagens": {c: len(v) for c, v in por.items()}})
    # mais personagens primeiro; depois andando mais perto de 1,0 (ritmo de caminhada)
    candidatos.sort(key=lambda c: (-sum(c["personagens"].values()),
                                   abs(c["mediana"]["andando"] - 1.0), c["caminho"]))
    return {"classes": dict(contagem), "candidatos": candidatos[:50],
            "total_candidatos": len(candidatos)}


def principal(argv=None):
    p = argparse.ArgumentParser(description="Busca so de leitura do ritmo do passo nos pedestres")
    p.add_argument("--ps5", required=True, help="endereco do PS5 (nao e salvo)")
    a = p.parse_args(argv)
    registro = {"data": datetime.datetime.now().isoformat(timespec="seconds"),
                "somente_leitura": True}
    clientes = []
    try:
        clientes = [ClienteLeitura.conectar(a.ps5) for _ in range(CONEXOES)]
        amostras, info = coletar(clientes)
        registro.update(info)
        registro.update(analisar(amostras))
        registro["resultado"] = "ok"
    except (Recusa, ErroPs5Debug, OSError) as erro:
        registro["resultado"], registro["motivo"] = "parou", str(erro)
    finally:
        for c in clientes:
            c.fechar()
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "ritmo_npcs_%s.json"
                        % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(registro, f, indent=1, ensure_ascii=False)
    print("resultado=%s %s" % (registro["resultado"], registro.get("motivo", "")))
    print("personagens=%s leitura=%ss classes=%s candidatos=%s" % (
        registro.get("personagens"), registro.get("segundos_leitura"),
        registro.get("classes"), registro.get("total_candidatos")))
    for c in registro.get("candidatos", [])[:15]:
        print("  %-34s %s %s" % (c["caminho"], c["mediana"], c["personagens"]))
    print("Log:", nome)
    return 0 if registro["resultado"] == "ok" else 2


if __name__ == "__main__":
    sys.exit(principal())
