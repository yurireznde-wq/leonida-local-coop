"""Busca ponteiros DIRETOS para controles, objetos de jogador e P1 por leitura.

Alternativa ao CMD_PROC_SCAN: este retornou zero ate para o ponteiro global
conhecido do P1. So le regioes gravaveis da imagem do GTA VI. Nao grava bytes
brutos, IP, nem escreve no console. Requer prontidao antes de executar.
Zero achados nao exclui ponteiros indiretos/codificados ou fora da imagem.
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

RVA_CONTROLES = 0xE063630
PASSO_CONTROLE = 0x5C0
RVA_JOGADORES = 0xC373810
PASSO_JOGADOR = 0x338
TAMANHO_PED = 0x1000
BLOCO = 0x2000
LIMITE_DADOS = 128 << 20
LIMITE_ACHADOS = 400
TEMPO_MAX_S = 300


def classificar(valor, base, ped, clone=None):
    if ped <= valor < ped + TAMANHO_PED:
        return "P1", valor - ped
    if clone and clone <= valor < clone + TAMANHO_PED:
        return "clone", valor - clone
    d = valor - base - RVA_CONTROLES
    if 0 <= d < 4 * PASSO_CONTROLE:
        return "controle%d" % (d // PASSO_CONTROLE), d % PASSO_CONTROLE
    d = valor - base - RVA_JOGADORES
    if 0 <= d < 4 * PASSO_JOGADOR:
        return "jogador%d" % (d // PASSO_JOGADOR), d % PASSO_JOGADOR
    return None


def analisar_bloco(dados, inicio, base, ped, clone=None):
    """(origem, alvo, deslocamento, vizinhos_alvo) para qwords alinhados."""
    saida = []
    primeiro = (8 - inicio % 8) % 8
    for i in range(primeiro, len(dados) - 7, 8):
        valor, = struct.unpack_from("<Q", dados, i)
        alvo = classificar(valor, base, ped, clone)
        if alvo is None:
            continue
        vizinhos = []
        for j in range(max(primeiro, i - 0x20), min(len(dados) - 7, i + 0x21), 8):
            if j == i:
                continue
            outro, = struct.unpack_from("<Q", dados, j)
            hit = classificar(outro, base, ped, clone)
            if hit is not None:
                vizinhos.append({"deslocamento": j - i, "alvo": hit[0], "dentro": hex(hit[1])})
        saida.append((inicio + i, alvo[0], alvo[1], vizinhos))
    return saida


def regioes_dados(mapas, base, tamanho):
    saida = [m for m in mapas if base <= m["inicio"] < m["fim"] <= base + tamanho
             and m["prot"] & 1 and m["prot"] & 2]
    total = sum(m["fim"] - m["inicio"] for m in saida)
    if not saida or total > LIMITE_DADOS:
        raise Recusa("dados gravaveis ausentes ou acima de 128 MiB")
    return saida, total


def varrer(clientes, pid, regioes, base, ped, clone=None, relogio=time.monotonic,
           tempo_max=TEMPO_MAX_S):
    blocos = [(a, min(BLOCO, m["fim"] - a))
              for m in regioes for a in range(m["inicio"], m["fim"], BLOCO)]
    global_p1 = base + RVA_PED_JOGADOR
    blocos.sort(key=lambda item: (0 if item[0] <= global_p1 < item[0] + item[1] else 1, item[0]))
    resultados = [None] * len(blocos)
    limite = relogio() + tempo_max

    def parte(j):
        for i in range(j, len(blocos), len(clientes)):
            if relogio() >= limite:
                break
            a, n = blocos[i]
            try:
                resultados[i] = analisar_bloco(clientes[j].ler(pid, a, n), a, base, ped, clone)
            except (ErroPs5Debug, OSError):
                resultados[i] = "falha"

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(clientes)) as ex:
        list(ex.map(parte, range(len(clientes))))
    falhas = sum(r == "falha" for r in resultados)
    omitidos = [(a, n) for (a, n), r in zip(blocos, resultados) if r is None]
    achados = [x for r in resultados if isinstance(r, list) for x in r]
    return achados, falhas, len(blocos), omitidos


def principal(argv=None):
    p = argparse.ArgumentParser(description="Le dados do jogo e procura ponteiros de entrada")
    p.add_argument("--ps5", required=True, help="endereco atual; nao sera salvo")
    p.add_argument("--clone-ped", type=lambda s: int(s, 0), help="opcional, somente se confirmado nesta sessao")
    a = p.parse_args(argv)
    clientes = []
    reg = {"data": datetime.datetime.now().isoformat(timespec="seconds"), "somente_leitura": True}
    try:
        clientes = [ClienteLeitura.conectar(a.ps5, tempo=20) for _ in range(2)]
        pid, _ = encontrar_jogo(clientes[0])
        if clientes[0].info(pid)["titulo"] != "PPSA38500":
            raise Recusa("titulo do processo inesperado")
        mapas = clientes[0].mapas(pid)
        base, tamanho = localizar_eboot(mapas)
        ped, = struct.unpack("<Q", clientes[0].ler(pid, base + RVA_PED_JOGADOR, 8))
        if not ped:
            raise Recusa("ponteiro do P1 nulo")
        regioes, total = regioes_dados(mapas, base, tamanho)
        achados, falhas, blocos, omitidos = varrer(clientes, pid, regioes, base, ped, a.clone_ped)
        ped_depois, = struct.unpack("<Q", clientes[0].ler(pid, base + RVA_PED_JOGADOR, 8))
        positivo = any(a == base + RVA_PED_JOGADOR and classe == "P1" and d == 0
                       for a, classe, d, _ in achados)
        reg.update(bytes_planejados=total, blocos=blocos, blocos_omitidos=len(omitidos),
                   primeiros_blocos_omitidos_rva=[hex(a - base) for a, _ in omitidos[:30]],
                   mapas_de_dados_incluidos=len(regioes),
                   blocos_lidos=blocos - len(omitidos) - falhas, falhas=falhas,
                   ped_estavel=(ped == ped_depois), controle_positivo=positivo,
                   total_achados=len(achados),
                   primeiros=[{"origem_rva": hex(a - base), "alvo": classe,
                              "deslocamento": hex(d), "vizinhos": v}
                             for a, classe, d, v in achados[:LIMITE_ACHADOS]])
        reg["resultado"] = ("ok" if positivo and ped == ped_depois and not falhas and not omitidos
                            else "incompleto")
    except (Recusa, ErroPs5Debug, OSError) as exc:
        reg.update(resultado="parou", motivo="%s: %s" % (type(exc).__name__, exc))
    finally:
        for c in clientes:
            c.fechar()
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "ponteiros_controles_pc_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=1, ensure_ascii=False)
    print("resultado=%s achados=%s falhas=%s omitidos=%s positivo=%s" %
          (reg["resultado"], reg.get("total_achados"), reg.get("falhas"),
           reg.get("blocos_omitidos"), reg.get("controle_positivo")))
    print("Log:", nome)
    return 0 if reg["resultado"] == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(principal())