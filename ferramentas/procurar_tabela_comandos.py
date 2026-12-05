"""Procura, SO LENDO, tabelas de comandos dos scripts do GTA VI (01.002.001).

Ideia (03/12/2026): cada script guarda numa tabela os enderecos das funcoes dos
comandos que usa. Trocar UMA entrada dessa tabela (dado, nao codigo) faz o
nosso codigo rodar na thread do script quando ele chama aquele comando: e o
ponto para prender a "caixa de correio". Esta ferramenta:
  1. pede ao PS5 uma busca (so leitura) pelo endereco da funcao de um comando
     muito usado (PLAYER_PED_ID, 0x06C7C1D0, "confirmed" na lista publica);
  2. para cada achado, le 0x200 bytes em volta e conta quantos valores vizinhos
     tambem sao enderecos de funcoes de comandos (da lista publica): muitos
     vizinhos = tabela de comandos de um script;
  3. diz em que regiao da memoria cada achado esta.
Nada e escrito. Uso: py ferramentas/procurar_tabela_comandos.py --ps5 ENDERECO --lista natives.hpp
"""
import argparse
import concurrent.futures
import datetime
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from procurar_comando_andar import ler_lista  # noqa: E402
from ps5debug_leitura import ClienteLeitura, ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import Recusa, encontrar_jogo, localizar_eboot  # noqa: E402

# enderecos da lista publica sao RELATIVOS ao inicio da imagem (conferido 03/12: base 0x400000
# + 0x06C7C1D0 comeca com 55 48 89 e5 = push rbp; mov rbp, rsp)
PLAYER_PED_ID = 0x06C7C1D0
GET_ENTITY_COORDS = 0x06B5D2E0
JANELA = 0x200


def regiao(mapas, endereco):
    for m in mapas:
        if m["inicio"] <= endereco < m["fim"]:
            return {"nome": m["nome"], "prot": m["prot"], "inicio": hex(m["inicio"]),
                    "tamanho": hex(m["fim"] - m["inicio"])}
    return None


def examinar(cliente, pid, endereco, funcoes):
    inicio = (endereco - JANELA // 2) & ~7
    try:
        dados = cliente.ler(pid, inicio, JANELA)
    except ErroPs5Debug:
        return {"vizinhos_comando": None}
    valores = struct.unpack("<%dQ" % (JANELA // 8), dados)
    vizinhos = sum(1 for v in valores if v in funcoes)
    # sequencia continua de enderecos de comandos em volta do achado
    i = (endereco - inicio) // 8
    a = i
    while a > 0 and valores[a - 1] in funcoes:
        a -= 1
    b = i
    while b + 1 < len(valores) and valores[b + 1] in funcoes:
        b += 1
    return {"vizinhos_comando": vizinhos, "sequencia": b - a + 1, "indice_na_sequencia": i - a}


def executar(cliente, funcoes, aviso=print):
    """funcoes: enderecos RELATIVOS da lista publica; somados aqui a base da imagem."""
    pid, _ = encontrar_jogo(cliente)
    mapas = cliente.mapas(pid)
    base, _ = localizar_eboot(mapas)
    funcoes = {base + f for f in funcoes}
    saida = {"base": hex(base)}
    for nome, rva in (("PLAYER_PED_ID", PLAYER_PED_ID), ("GET_ENTITY_COORDS", GET_ENTITY_COORDS)):
        valor = base + rva
        aviso("buscando %s (0x%08X) na memoria do jogo..." % (nome, valor))
        achados = cliente.buscar_u64(pid, valor)
        itens = []
        for endereco in achados[:200]:
            item = {"endereco": hex(endereco), "regiao": regiao(mapas, endereco)}
            item.update(examinar(cliente, pid, endereco, funcoes))
            itens.append(item)
        itens.sort(key=lambda x: -(x.get("sequencia") or 0))
        saida[nome] = {"achados": len(achados), "itens": itens}
    return saida


def varrer_dados(clientes, pid, inicio, fim, funcoes, bloco=0x10000):
    """Le [inicio, fim) pelo PC (so leitura) e conta qwords que sao funcoes de comandos."""
    enderecos = list(range(inicio, fim, bloco))
    achados, falhas = [], [0]

    def parte(j):
        for i in range(j, len(enderecos), len(clientes)):
            a = enderecos[i]
            try:
                dados = clientes[j].ler(pid, a, min(bloco, fim - a))
            except ErroPs5Debug:
                falhas[0] += 1
                continue
            for k, v in enumerate(struct.unpack("<%dQ" % (len(dados) // 8), dados[:len(dados) // 8 * 8])):
                if v in funcoes:
                    achados.append((a + k * 8, v))

    with concurrent.futures.ThreadPoolExecutor(len(clientes)) as ex:
        list(ex.map(parte, range(len(clientes))))
    return sorted(achados), falhas[0]


def principal(argv=None):
    p = argparse.ArgumentParser(description="Busca so de leitura das tabelas de comandos dos scripts")
    p.add_argument("--ps5", required=True, help="endereco do PS5 (nao e salvo)")
    p.add_argument("--lista", required=True, help="lista publica de comandos (fora do projeto)")
    p.add_argument("--dados-da-imagem", action="store_true",
                   help="le pelo PC a parte de dados da imagem (~60 MB) atras de funcoes de comandos")
    a = p.parse_args(argv)
    if a.dados_da_imagem:
        return principal_dados(a)
    funcoes = set(ler_lista(a.lista))
    registro = {"data": datetime.datetime.now().isoformat(timespec="seconds"),
                "somente_leitura": True, "funcoes_na_lista": len(funcoes)}
    cliente = ClienteLeitura.conectar(a.ps5, tempo=180.0)
    try:
        registro["busca"] = executar(cliente, funcoes)
        registro["resultado"] = "ok"
    except (Recusa, ErroPs5Debug, OSError) as erro:
        registro["resultado"], registro["motivo"] = "parou", str(erro)
    finally:
        cliente.fechar()
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "tabela_comandos_%s.json"
                        % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(registro, f, indent=1, ensure_ascii=False)
    print("resultado=%s %s" % (registro["resultado"], registro.get("motivo", "")))
    for cmd, r in registro.get("busca", {}).items():
        if not isinstance(r, dict):
            continue
        print("%s: %d achado(s)" % (cmd, r["achados"]))
        for it in r["itens"][:12]:
            reg = it["regiao"] or {}
            print("   %s seq=%s idx=%s viz=%s regiao=%s prot=%s" % (
                it["endereco"], it.get("sequencia"), it.get("indice_na_sequencia"),
                it.get("vizinhos_comando"), reg.get("nome"), reg.get("prot")))
    print("Log:", nome)
    return 0 if registro["resultado"] == "ok" else 2


def principal_dados(a):
    funcoes_rva = set(ler_lista(a.lista))
    registro = {"data": datetime.datetime.now().isoformat(timespec="seconds"),
                "somente_leitura": True, "modo": "dados_da_imagem"}
    clientes = []
    try:
        clientes = [ClienteLeitura.conectar(a.ps5) for _ in range(6)]
        pid, _ = encontrar_jogo(clientes[0])
        mapas = clientes[0].mapas(pid)
        base, tamanho = localizar_eboot(mapas)
        funcoes = {base + f for f in funcoes_rva}
        dados = [m for m in mapas if m["nome"] == "executable" and m["prot"] & 3 == 3
                 and not m["prot"] & 4 and base <= m["inicio"] < base + tamanho]
        registro["regioes"] = [(hex(m["inicio"]), hex(m["fim"] - m["inicio"])) for m in dados]
        total = []
        for m in dados:
            print("lendo %s (%d MB)..." % (hex(m["inicio"]), (m["fim"] - m["inicio"]) >> 20))
            achados, falhas = varrer_dados(clientes, pid, m["inicio"], m["fim"], funcoes)
            total += achados
            registro.setdefault("ilegiveis", 0)
            registro["ilegiveis"] += falhas
        registro["achados"] = len(total)
        registro["primeiros"] = [(hex(e), hex(v - base)) for e, v in total[:40]]
        registro["resultado"] = "ok"
    except (Recusa, ErroPs5Debug, OSError) as erro:
        registro["resultado"], registro["motivo"] = "parou", str(erro)
    finally:
        for c in clientes:
            c.fechar()
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "tabela_comandos_dados_%s.json"
                        % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(registro, f, indent=1, ensure_ascii=False)
    print("resultado=%s %s regioes=%s ilegiveis=%s achados=%s" % (
        registro["resultado"], registro.get("motivo", ""), registro.get("regioes"),
        registro.get("ilegiveis"), registro.get("achados")))
    for e, v in registro.get("primeiros", [])[:15]:
        print("   %s -> funcao (relativa) %s" % (e, v))
    print("Log:", nome)
    return 0 if registro["resultado"] == "ok" else 2


if __name__ == "__main__":
    sys.exit(principal())
