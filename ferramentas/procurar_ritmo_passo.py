"""Procura, SO LENDO, o "ritmo do passo" do P1 (GTA VI 01.002.001) por fotos.

Motivo (03/12/2026): a ponte faz o clone deslizar sem animacao. Na engine dos
jogos anteriores da mesma produtora o personagem anima conforme um valor de
ritmo (0 parado, ~1 andando, ~2 correndo, ~3 disparando). A 1a versao (serie
no tempo, 1 nivel, 25 blocos) nao achou: sem corrida e busca rasa.

Esta versao:
  1. monta a lista de blocos: P1 (0x3000 bytes) + 2 niveis de ponteiros so em
     regioes de dados (nivel 1: 0x1000 bytes; nivel 2: 0x400), ate 500 blocos;
  2. vigia so a posicao do P1 ~10 vezes por segundo; quando a velocidade fica
     estavel 1 s numa classe (parado / andando / correndo / disparando), tira
     uma FOTO de todos os blocos e confere que a classe nao mudou durante ela;
  3. 2 fotos por classe; termina quando parado, andando e correndo tem 2
     (disparando e opcional) ou no tempo maximo;
  4. procura floats ~0 parado, 0,5-1,7 andando, maior correndo, maior ainda
     disparando, iguais nas 2 fotos de cada classe; prefere valores redondos.
Nada e escrito (cliente so de leitura) e nenhum dado bruto e salvo.
Uso: py ferramentas/procurar_ritmo_passo.py --ps5 ENDERECO [--duracao 120]
"""
import argparse
import collections
import concurrent.futures
import datetime
import json
import math
import os
import pickle
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from procurar_fonte_posicao import faixas_dados, ponteiros  # noqa: E402
from ps5debug_leitura import ClienteLeitura, ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import RVA_PED_JOGADOR, Recusa, encontrar_jogo, localizar_eboot  # noqa: E402

TAM_PED, TAM_N1, TAM_N2, PONTEIROS_N1 = 0x3000, 0x1000, 0x400, 0x800
MAX_BLOCOS = 500
VIGIA_HZ = 10
JANELA_ESTAVEL = 1.0
FOTOS_POR_CLASSE = 2
CONEXOES = 6               # leitura em paralelo (o ps5debug-NG atende cada conexao numa thread)
CLASSES = ("parado", "andando", "correndo", "disparando")
OBRIGATORIAS = ("parado", "andando", "correndo")


def classe(v):
    if v is None or not math.isfinite(v):
        return None
    if v < 0.3:
        return "parado"
    if 0.7 <= v <= 2.5:
        return "andando"
    if 3.0 <= v < 5.5:
        return "correndo"
    if v >= 5.5:
        return "disparando"
    return None


def montar_blocos(cliente):
    pid, _ = encontrar_jogo(cliente)
    base, _ = localizar_eboot(cliente.mapas(pid))
    ped = struct.unpack("<Q", cliente.ler(pid, base + RVA_PED_JOGADOR, 8))[0]
    if not ped:
        raise Recusa("P1 nao encontrado")
    faixas = faixas_dados(cliente.mapas(pid))
    inicios = [f[0] for f in faixas]
    blocos, vistos = [("ped", ped, TAM_PED)], {ped}
    dados = cliente.ler(pid, ped, TAM_PED)
    nivel1 = []
    for off, alvo in ponteiros(dados, faixas, inicios, TAM_PED):
        if alvo in vistos or len(blocos) >= MAX_BLOCOS:
            continue
        vistos.add(alvo)
        try:
            b1 = cliente.ler(pid, alvo, TAM_N1)
        except ErroPs5Debug:
            continue
        nome = "[ped+%#x]" % off
        blocos.append((nome, alvo, TAM_N1))
        nivel1.append((nome, b1))
    for nome1, b1 in nivel1:
        for off, alvo in ponteiros(b1, faixas, inicios, PONTEIROS_N1):
            if alvo in vistos or len(blocos) >= MAX_BLOCOS:
                continue
            vistos.add(alvo)
            blocos.append(("[%s+%#x]" % (nome1, off), alvo, TAM_N2))
    return pid, base, ped, blocos


def _pos(cliente, pid, base, ped):
    if struct.unpack("<Q", cliente.ler(pid, base + RVA_PED_JOGADOR, 8))[0] != ped:
        raise Recusa("o P1 mudou de personagem durante a coleta")
    return struct.unpack("<3f", cliente.ler(pid, ped + 0x70, 12))


def _foto(clientes, pid, blocos):
    """Le todos os blocos repartidos entre as conexoes, em paralelo."""
    lidos = [None] * len(blocos)

    def parte(j):
        for i in range(j, len(blocos), len(clientes)):
            _, endereco, tamanho = blocos[i]
            try:
                lidos[i] = clientes[j].ler(pid, endereco, tamanho)
            except ErroPs5Debug:
                lidos[i] = None

    with concurrent.futures.ThreadPoolExecutor(len(clientes)) as ex:
        list(ex.map(parte, range(len(clientes))))
    return lidos


def fotografar(cliente, pid, base, ped, blocos, duracao, dormir=time.sleep,
               relogio=time.monotonic, aviso=print, clientes=None, meta=None):
    clientes = clientes or [cliente]
    fotos = {c: [] for c in CLASSES}
    trilha = collections.deque()
    descartadas = 0
    inicio = relogio()
    while relogio() - inicio < duracao:
        if all(len(fotos[c]) >= FOTOS_POR_CLASSE for c in OBRIGATORIAS):
            break
        t = relogio()
        trilha.append((t, _pos(cliente, pid, base, ped)))
        while trilha and t - trilha[0][0] > JANELA_ESTAVEL + 0.3:
            trilha.popleft()
        pares = list(zip(trilha, list(trilha)[1:]))
        if trilha[-1][0] - trilha[0][0] >= JANELA_ESTAVEL and pares:
            classes = {classe(math.hypot(b[1][0] - a[1][0], b[1][1] - a[1][1]) / (b[0] - a[0]))
                       for a, b in pares if b[0] > a[0]}
            atual = classes.pop() if len(classes) == 1 else None
            if atual and len(fotos[atual]) < FOTOS_POR_CLASSE:
                t0, p0 = relogio(), _pos(cliente, pid, base, ped)
                lidos = _foto(clientes, pid, blocos)
                t1, p1 = relogio(), _pos(cliente, pid, base, ped)
                v = math.hypot(p1[0] - p0[0], p1[1] - p0[1]) / (t1 - t0) if t1 > t0 else None
                if classe(v) == atual:
                    fotos[atual].append(lidos)
                    if meta is not None:
                        meta.setdefault(atual, []).append({"v": round(v, 2), "t": round(t1 - inicio, 1)})
                    aviso("  foto %s %d (%.1f m/s, %.1f s)" % (atual, len(fotos[atual]), v, t1 - t0))
                else:
                    descartadas += 1
                trilha.clear()
                continue
        espera = 1.0 / VIGIA_HZ - (relogio() - t)
        if espera > 0:
            dormir(espera)
    return fotos, descartadas


def _redondo(x):
    return abs(x - round(x)) <= 0.02


def analisar(fotos, blocos):
    presentes = [c for c in CLASSES if fotos[c]]
    contagem = {c: len(fotos[c]) for c in CLASSES}
    if not all(c in presentes for c in ("parado", "andando")):
        return {"fotos": contagem, "candidatos": [], "total_candidatos": 0}
    candidatos = []
    for b, (nome, _, tamanho) in enumerate(blocos):
        if any(f[b] is None for c in presentes for f in fotos[c]):
            continue
        n = tamanho // 4
        val = {c: [struct.unpack("<%df" % n, f[b]) for f in fotos[c]] for c in presentes}
        for k in range(n):
            v = {c: [arr[k] for arr in val[c]] for c in presentes}
            if not all(math.isfinite(x) for vs in v.values() for x in vs):
                continue
            if not all(abs(x) <= 0.05 for x in v["parado"]):
                continue
            a = v["andando"]
            if not all(0.5 <= x <= 1.7 for x in a) or max(a) - min(a) > 0.3:  # 2 fotos: iguais
                continue
            ok, anterior = True, max(a)
            for c in ("correndo", "disparando"):
                if c in presentes:
                    vc = v[c]
                    if not all(anterior + 0.3 <= x <= 3.3 for x in vc) or max(vc) - min(vc) > 0.4:
                        ok = False
                        break
                    anterior = max(vc)
            if not ok:
                continue
            medias = {c: round(sum(vs) / len(vs), 3) for c, vs in v.items()}
            redondos = sum(_redondo(x) for c, vs in v.items() if c != "parado" for x in vs)
            caminho = (nome + "+%#x" % (k * 4)) if nome != "ped" else "ped+%#x" % (k * 4)
            candidatos.append({"caminho": caminho, "medias": medias, "redondos": redondos})
    candidatos.sort(key=lambda c: (-len(c["medias"]), -c["redondos"], c["caminho"]))
    # com 1 foto por classe ha mais coincidencias: a lista e de candidatos, nao prova
    return {"fotos": contagem, "candidatos": candidatos[:50], "total_candidatos": len(candidatos)}


def rumo_da_foto(foto):
    """Rumo do P1 (radianos) pelo vetor 'frente' da matriz (ped+0x50)."""
    fx, fy = struct.unpack_from("<2f", foto[0], 0x50)
    return math.atan2(-fx, fy)


def _dif_angulo(a, b):
    return abs((a - b + math.pi) % (2 * math.pi) - math.pi)


def analisar_rumo(fotos, blocos, tolerancia=0.05, espalhamento_min=0.5):
    """Campos que valem o rumo do P1 (em radianos ou graus) em TODAS as fotos."""
    todas = [f for c in CLASSES for f in fotos[c]]
    if len(todas) < 4:
        return {"fotos": len(todas), "candidatos": [], "motivo": "poucas fotos"}
    rumos = [rumo_da_foto(f) for f in todas]
    espalhamento = max(_dif_angulo(a, b) for a in rumos for b in rumos)
    if espalhamento < espalhamento_min:
        return {"fotos": len(todas), "candidatos": [], "motivo": "o P1 quase nao virou"}
    candidatos = []
    for b, (nome, _, tamanho) in enumerate(blocos):
        if any(f[b] is None for f in todas):
            continue
        n = tamanho // 4
        arrs = [struct.unpack("<%df" % n, f[b]) for f in todas]
        for k in range(n):
            vals = [arr[k] for arr in arrs]
            if not all(math.isfinite(x) and abs(x) < 1000 for x in vals):
                continue
            for unidade, fator in (("rad", 1.0), ("graus", math.pi / 180)):
                if all(_dif_angulo(x * fator, r) <= tolerancia for x, r in zip(vals, rumos)):
                    caminho = (nome + "+%#x" % (k * 4)) if nome != "ped" else "ped+%#x" % (k * 4)
                    candidatos.append({"caminho": caminho, "unidade": unidade})
    return {"fotos": len(todas), "espalhamento_rad": round(espalhamento, 2),
            "candidatos": candidatos[:60], "total": len(candidatos)}


def analisar_monotono(fotos, blocos, maximo=200):
    """Criterio largo: parado estavel, andando > parado, correndo > andando (escala livre)."""
    ordem = [c for c in ("parado", "andando", "correndo") if fotos[c]]
    if len(ordem) < 3:
        return {"candidatos": [], "motivo": "faltam classes"}
    saida = []
    for b, (nome, _, tamanho) in enumerate(blocos):
        if any(f[b] is None for c in ordem for f in fotos[c]):
            continue
        n = tamanho // 4
        val = {c: [struct.unpack("<%df" % n, f[b]) for f in fotos[c]] for c in CLASSES if fotos[c]}
        for k in range(n):
            v = {c: [arr[k] for arr in arrs] for c, arrs in val.items()}
            if not all(math.isfinite(x) and abs(x) < 1e4 for vs in v.values() for x in vs):
                continue
            p, a, r = v["parado"], v["andando"], v["correndo"]
            faixa = max(r) - min(p)
            if faixa < 0.2 or max(p) - min(p) > 0.1 * faixa:
                continue
            if min(a) <= max(p) + 0.1 * faixa or min(r) <= max(a) + 0.1 * faixa:
                continue
            if max(a) - min(a) > 0.3 * faixa or max(r) - min(r) > 0.3 * faixa:
                continue
            caminho = (nome + "+%#x" % (k * 4)) if nome != "ped" else "ped+%#x" % (k * 4)
            saida.append({"caminho": caminho, "valores": {c: [round(x, 3) for x in vs] for c, vs in v.items()}})
    saida.sort(key=lambda c: (abs(c["valores"]["parado"][0]) > 0.05, c["caminho"]))
    return {"candidatos": saida[:maximo], "total": len(saida)}


def analisar_rumo_largo(fotos, blocos, tolerancia=0.25, maximo=100):
    """Campo = +-rumo + constante (radianos ou graus), em todas as fotos."""
    todas = [f for c in CLASSES for f in fotos[c]]
    if len(todas) < 4:
        return {"candidatos": [], "motivo": "poucas fotos"}
    rumos = [rumo_da_foto(f) for f in todas]
    saida = []
    for b, (nome, _, tamanho) in enumerate(blocos):
        if any(f[b] is None for f in todas):
            continue
        n = tamanho // 4
        arrs = [struct.unpack("<%df" % n, f[b]) for f in todas]
        for k in range(n):
            vals = [arr[k] for arr in arrs]
            if not all(math.isfinite(x) and abs(x) < 1000 for x in vals):
                continue
            for unidade, fator in (("rad", 1.0), ("graus", math.pi / 180)):
                for sinal in (1, -1):
                    difs = [sinal * x * fator - r for x, r in zip(vals, rumos)]
                    c = math.atan2(sum(math.sin(d) for d in difs), sum(math.cos(d) for d in difs))
                    if all(_dif_angulo(d, c) <= tolerancia for d in difs):
                        caminho = (nome + "+%#x" % (k * 4)) if nome != "ped" else "ped+%#x" % (k * 4)
                        saida.append({"caminho": caminho, "unidade": unidade, "sinal": sinal,
                                      "constante_rad": round(c, 2)})
    return {"candidatos": saida[:maximo], "total": len(saida),
            "rumos": [round(r, 2) for r in rumos]}


def principal(argv=None):
    p = argparse.ArgumentParser(description="Busca so de leitura do ritmo do passo do P1")
    p.add_argument("--ps5", required=True, help="endereco do PS5 (nao e salvo)")
    p.add_argument("--duracao", type=float, default=120)
    p.add_argument("--salvar-fotos", help="arquivo TEMPORARIO fora do projeto para reanalisar")
    a = p.parse_args(argv)
    if not 20 <= a.duracao <= 180:
        p.error("duracao 20..180 s")
    registro = {"data": datetime.datetime.now().isoformat(timespec="seconds"),
                "somente_leitura": True, "versao": 2}
    cliente = ClienteLeitura.conectar(a.ps5)
    extras = []
    try:
        pid, base, ped, blocos = montar_blocos(cliente)
        extras = [ClienteLeitura.conectar(a.ps5) for _ in range(CONEXOES - 1)]
        registro["blocos"] = len(blocos)
        registro["conexoes"] = 1 + len(extras)
        print("Blocos: %d. Fique parado, depois ande, corra e dispare (ate %d s)."
              % (len(blocos), a.duracao))
        meta = {}
        fotos, descartadas = fotografar(cliente, pid, base, ped, blocos, a.duracao,
                                        clientes=[cliente] + extras, meta=meta)
        registro["fotos_meta"] = meta
        if a.salvar_fotos:
            with open(a.salvar_fotos, "wb") as f:
                pickle.dump({"fotos": fotos, "blocos": blocos, "meta": meta}, f)
        registro["fotos_descartadas"] = descartadas
        registro.update(analisar(fotos, blocos))
        registro["rumo"] = analisar_rumo(fotos, blocos)
        registro["monotono"] = analisar_monotono(fotos, blocos)
        registro["rumo_largo"] = analisar_rumo_largo(fotos, blocos)
        registro["resultado"] = "ok"
    except (Recusa, ErroPs5Debug, OSError) as erro:
        registro["resultado"], registro["motivo"] = "parou", str(erro)
    finally:
        cliente.fechar()
        for c in extras:
            c.fechar()
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "ritmo_passo_%s.json"
                        % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(registro, f, indent=1, ensure_ascii=False)
    print("resultado=%s %s" % (registro["resultado"], registro.get("motivo", "")))
    print("blocos=%s fotos=%s descartadas=%s candidatos=%s" % (
        registro.get("blocos"), registro.get("fotos"), registro.get("fotos_descartadas"),
        registro.get("total_candidatos")))
    for c in registro.get("candidatos", [])[:15]:
        print("  %-34s %s redondos=%d" % (c["caminho"], c["medias"], c["redondos"]))
    rumo = registro.get("rumo", {})
    print("rumo: fotos=%s espalhamento=%s candidatos=%s %s" % (rumo.get("fotos"),
          rumo.get("espalhamento_rad"), rumo.get("total"), rumo.get("motivo", "")))
    for c in rumo.get("candidatos", [])[:15]:
        print("  %-34s %s" % (c["caminho"], c["unidade"]))
    for chave in ("monotono", "rumo_largo"):
        r = registro.get(chave, {})
        print("%s: candidatos=%s %s" % (chave, r.get("total"), r.get("motivo", "")))
        for c in r.get("candidatos", [])[:12]:
            print("  ", c)
    print("Log:", nome)
    return 0 if registro["resultado"] == "ok" else 2


if __name__ == "__main__":
    sys.exit(principal())
