"""Procura, SO LENDO, onde fica no codigo do GTA VI o comando "andar em linha reta".

Ideia (03/12/2026): no GTA V cada comando de tarefa registra a tarefa com um
"carimbo" = joaat("SCRIPT_TASK_<NOME>"); o coop do GTA V usa 0x153011FC, que
confere com joaat("SCRIPT_TASK_SHUFFLE_TO_NEXT_VEHICLE_SEAT"). Se o GTA VI manteve
isso, o numero 0x7D8F4411 (SCRIPT_TASK_GO_STRAIGHT_TO_COORD) aparece como
constante dentro da funcao do comando de andar.

O que faz:
  1. le a imagem do jogo (mapas "executable", ~243 MB) em blocos de 64 KiB,
     com 6 conexoes de LEITURA em paralelo;
  2. acha cada ocorrencia dos carimbos (4 bytes) e guarda 8 bytes antes dela
     (o comeco da instrucao);
  3. se receber --lista (a lista publica de comandos 01.002.001, so como fonte
     de enderecos), diz em qual funcao de comando cada ocorrencia cai.
Validacao: 3 comandos com endereco publico (entrar no veiculo, ser colocado no
veiculo, tocar animacao) devem ter o proprio carimbo dentro da propria funcao.
Nada e escrito; nenhum codigo do jogo e salvo (so enderecos e 8 bytes de contexto).
Uso: py ferramentas/procurar_comando_andar.py --ps5 ENDERECO [--lista natives.hpp]
"""
import argparse
import bisect
import concurrent.futures
import datetime
import json
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ps5debug_leitura import ClienteLeitura, ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import Recusa, encontrar_jogo, localizar_eboot  # noqa: E402

LEITURA = 0x10000  # limite do cliente de leitura (64 KiB)
SOBRA = 8          # sobreposicao entre blocos para nao perder ocorrencia na emenda
BLOCO = LEITURA - SOBRA
CONEXOES = 6


def joaat(texto):
    h = 0
    for c in texto.lower().encode():
        h = (h + c) & 0xFFFFFFFF
        h = (h + (h << 10)) & 0xFFFFFFFF
        h ^= h >> 6
    h = (h + (h << 3)) & 0xFFFFFFFF
    h ^= h >> 11
    return (h + (h << 15)) & 0xFFFFFFFF


ALVOS = ["SCRIPT_TASK_GO_STRAIGHT_TO_COORD", "SCRIPT_TASK_GO_TO_COORD_ANY_MEANS",
         "SCRIPT_TASK_FOLLOW_NAV_MESH_TO_COORD", "SCRIPT_TASK_ACHIEVE_HEADING",
         "SCRIPT_TASK_STAND_STILL"]
# enderecos da lista publica 01.002.001 (marcados "likely" pelo autor), so para validar
VALIDACAO = {"SCRIPT_TASK_ENTER_VEHICLE": 0x06AE1070,
             "SCRIPT_TASK_WARP_PED_INTO_VEHICLE": 0x06AE1BA0,
             "SCRIPT_TASK_PLAY_ANIM": 0x06D3E140}
CARIMBOS = {nome: joaat(nome) for nome in ALVOS + list(VALIDACAO)}


def ler_lista(caminho):
    """{endereco_da_funcao: nome ou ''} a partir da lista publica (so enderecos e nomes)."""
    funcoes = {}
    padrao = re.compile(r"inline\s+\S+\s+(\w+)\(.*?InvokeNative<[^>]*>\(0x[0-9A-Fa-f]+ULL,\s*(0x[0-9A-Fa-f]+)ULL")
    with open(caminho, encoding="utf-8", errors="replace") as arquivo:
        for linha in arquivo:
            m = padrao.search(linha)
            if m:
                nome = m.group(1)
                funcoes[int(m.group(2), 16)] = "" if nome.startswith(("_0x", "N_0x", "UNK")) else nome
    return funcoes


def varrer(clientes, pid, inicio, fim, carimbos):
    padroes = {nome: struct.pack("<I", valor) for nome, valor in carimbos.items()}
    enderecos = list(range(inicio, fim, BLOCO))
    achados = {nome: [] for nome in carimbos}
    falhas = [0]

    def parte(j):
        for i in range(j, len(enderecos), len(clientes)):
            a = enderecos[i]
            tamanho = min(LEITURA, fim - a)
            try:
                dados = clientes[j].ler(pid, a, tamanho)
            except ErroPs5Debug:
                falhas[0] += 1
                continue
            for nome, p in padroes.items():
                k = dados.find(p)
                while k != -1:
                    if k < BLOCO:          # a sobra e conferida pelo bloco seguinte
                        achados[nome].append((a + k, dados[max(0, k - 8):k].hex()))
                    k = dados.find(p, k + 1)

    with concurrent.futures.ThreadPoolExecutor(len(clientes)) as ex:
        list(ex.map(parte, range(len(clientes))))
    for nome in achados:
        achados[nome].sort()
    return achados, falhas[0]


def localizar_funcao(funcoes, ordenadas, endereco):
    i = bisect.bisect_right(ordenadas, endereco) - 1
    if i < 0:
        return None
    ini = ordenadas[i]
    prox = ordenadas[i + 1] if i + 1 < len(ordenadas) else None
    return {"funcao": hex(ini), "nome": funcoes[ini] or "(sem nome)",
            "distancia": endereco - ini, "proxima": hex(prox) if prox else None}


def montar_relatorio(achados, funcoes, base=0):
    ordenadas = sorted(funcoes) if funcoes else []
    rel = {}
    for nome, lista in achados.items():
        itens = []
        for endereco, antes in lista[:20]:
            item = {"endereco": hex(endereco), "bytes_antes": antes}
            if ordenadas:
                item["dentro_de"] = localizar_funcao(funcoes, ordenadas, endereco)
            itens.append(item)
        rel[nome] = {"carimbo": "0x%08X" % CARIMBOS[nome], "ocorrencias": len(lista), "itens": itens}
    validacao = {}
    for nome, funcao in VALIDACAO.items():
        dentro = [i for i in rel[nome]["itens"]
                  if i.get("dentro_de") and int(i["dentro_de"]["funcao"], 16) == base + funcao]
        validacao[nome] = bool(dentro)
    return rel, validacao


def principal(argv=None):
    p = argparse.ArgumentParser(description="Busca so de leitura do comando de andar no codigo")
    p.add_argument("--ps5", required=True, help="endereco do PS5 (nao e salvo)")
    p.add_argument("--lista", help="lista publica de comandos 01.002.001 (fica fora do projeto)")
    a = p.parse_args(argv)
    funcoes = ler_lista(a.lista) if a.lista else {}
    registro = {"data": datetime.datetime.now().isoformat(timespec="seconds"),
                "somente_leitura": True, "funcoes_na_lista": len(funcoes)}
    clientes = []
    try:
        clientes = [ClienteLeitura.conectar(a.ps5) for _ in range(CONEXOES)]
        pid, _ = encontrar_jogo(clientes[0])
        base, tamanho = localizar_eboot(clientes[0].mapas(pid))
        registro["imagem"] = {"base": hex(base), "tamanho": hex(tamanho)}
        print("Lendo a imagem do jogo (%d MB) so para procurar os carimbos..." % (tamanho >> 20))
        achados, falhas = varrer(clientes, pid, base, base + tamanho, CARIMBOS)
        registro["blocos_ilegiveis"] = falhas
        funcoes = {base + f: n for f, n in funcoes.items()}     # a lista e relativa a imagem
        registro["carimbos"], registro["validacao"] = montar_relatorio(achados, funcoes, base)
        registro["resultado"] = "ok"
    except (Recusa, ErroPs5Debug, OSError) as erro:
        registro["resultado"], registro["motivo"] = "parou", str(erro)
    finally:
        for c in clientes:
            c.fechar()
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "comando_andar_%s.json"
                        % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(registro, f, indent=1, ensure_ascii=False)
    print("resultado=%s %s ilegiveis=%s" % (registro["resultado"], registro.get("motivo", ""),
                                            registro.get("blocos_ilegiveis")))
    print("validacao:", registro.get("validacao"))
    for nome_c, r in registro.get("carimbos", {}).items():
        print("  %-40s %s: %d ocorrencia(s)" % (nome_c, r["carimbo"], r["ocorrencias"]))
        for item in r["itens"][:5]:
            d = item.get("dentro_de") or {}
            print("     %s antes=%s em %s %s +%s" % (item["endereco"], item["bytes_antes"],
                  d.get("funcao"), d.get("nome"), d.get("distancia")))
    print("Log:", nome)
    return 0 if registro["resultado"] == "ok" else 2


if __name__ == "__main__":
    sys.exit(principal())
