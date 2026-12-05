"""Busca desvios RELATIVOS diretos para os 11 bytes do ponto de scripts.

Somente leitura. Examina bytes do mapa executavel do jogo, sem depurador.
Achados sao candidatos: bytes dentro de dados/imediatos podem parecer instrucoes.
Zero achados NAO exclui saltos indiretos nem codigo fora da imagem.
"""
import argparse
import concurrent.futures
import datetime
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ps5debug_leitura import ClienteLeitura, ErroPs5Debug, LEITURA_MAXIMA  # noqa: E402
from sonda_leitura_p1 import Recusa, encontrar_jogo, localizar_eboot  # noqa: E402
from mapear_entrada_pad import regioes_executaveis  # noqa: E402

SITE_RVA = 0xF954D4
TAMANHO_SITE = 11
SITE_ANTES_RVA = 0xF954C5
TAMANHO_ANTES = 15
ASSINATURA_ANTES = bytes.fromhex("48 63 88 10 fb ff ff 44 89 ac c8 0c f7 ff ff")
SOBRA = 6
MAXIMO_CODIGO = 256 << 20


def candidatos(dados: bytes, inicio: int, site: int, tamanho: int = TAMANHO_SITE):
    """Acha opcodes relativos que PODEM apontar para a janela, sem presumir alinhamento."""
    achados = []
    for p, op in enumerate(dados):
        n, tipo = 0, ""
        if op in (0xE8, 0xE9):
            n, tipo = 5, "call" if op == 0xE8 else "jmp"
        elif op == 0x0F and p + 1 < len(dados) and 0x80 <= dados[p + 1] <= 0x8F:
            n, tipo = 6, "jcc"
        elif op == 0xEB:
            n, tipo = 2, "jmp_curto"
        elif 0x70 <= op <= 0x7F or 0xE0 <= op <= 0xE3:
            n, tipo = 2, "condicional_curto"
        if not n or p + n > len(dados):
            continue
        deslocamento = (struct.unpack_from("<i", dados, p + n - 4)[0] if n >= 5
                        else struct.unpack_from("<b", dados, p + 1)[0])
        destino = inicio + p + n + deslocamento
        if site <= destino < site + tamanho:
            achados.append((inicio + p, destino, tipo))
    return achados


def varrer(clientes, pid, regioes, site, aviso=print, tamanho_site=TAMANHO_SITE):
    total = sum(m["fim"] - m["inicio"] for m in regioes)
    if not regioes or total > MAXIMO_CODIGO:
        raise Recusa("mapas executaveis ausentes ou acima de 256 MiB")
    passo = LEITURA_MAXIMA - SOBRA
    blocos = [(a, m["fim"]) for m in regioes for a in range(m["inicio"], m["fim"], passo)]
    resultados = [None] * len(blocos)

    def parte(j):
        for i in range(j, len(blocos), len(clientes)):
            a, fim = blocos[i]
            try:
                dados = clientes[j].ler(pid, a, min(LEITURA_MAXIMA, fim - a))
                resultados[i] = candidatos(dados, a, site, tamanho_site)
            except ErroPs5Debug:
                resultados[i] = "falha"

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(clientes)) as ex:
        list(ex.map(parte, range(len(clientes))))
    falhas = sum(r == "falha" for r in resultados)
    unicos = sorted(set(item for r in resultados if r != "falha" for item in r))
    aviso("lidos %d blocos; %d falhas; %d candidatos" % (len(blocos), falhas, len(unicos)))
    return unicos, falhas, total


def principal(argv=None):
    p = argparse.ArgumentParser(description="Desvios diretos para o ponto de scripts; somente leitura")
    p.add_argument("--ps5", required=True, help="endereco atual; nao e salvo")
    p.add_argument("--antes-da-chamada", action="store_true",
                   help="examina as 2 instrucoes antes de call r12 (15 bytes)")
    a = p.parse_args(argv)
    site_rva = SITE_ANTES_RVA if a.antes_da_chamada else SITE_RVA
    tamanho_site = TAMANHO_ANTES if a.antes_da_chamada else TAMANHO_SITE
    clientes = []
    reg = {"data": datetime.datetime.now().isoformat(timespec="seconds"),
           "somente_leitura": True, "site_rva": hex(site_rva),
           "tamanho_site": tamanho_site, "escopo": "imagem do jogo"}
    try:
        clientes = [ClienteLeitura.conectar(a.ps5, tempo=180) for _ in range(6)]
        pid, _ = encontrar_jogo(clientes[0])
        mapas = clientes[0].mapas(pid)
        base, tamanho = localizar_eboot(mapas)
        regioes = regioes_executaveis(mapas, base, tamanho)
        if a.antes_da_chamada:
            reg["assinatura_igual"] = (clientes[0].ler(pid, base + site_rva, tamanho_site)
                                      == ASSINATURA_ANTES)
            if not reg["assinatura_igual"]:
                raise Recusa("assinatura das instrucoes anteriores mudou; varredura cancelada")
        achados, falhas, total = varrer(clientes, pid, regioes, base + site_rva,
                                       tamanho_site=tamanho_site)
        reg.update(bytes_lidos=total, falhas_de_leitura=falhas,
                   candidatos=[{"origem_rva": hex(origem - base),
                                "destino_rva": hex(destino - base), "tipo": tipo}
                               for origem, destino, tipo in achados],
                   resultado="ok" if not falhas else "incompleto")
    except (Recusa, ErroPs5Debug, OSError) as exc:
        reg.update(resultado="parou", motivo=str(exc))
    finally:
        for c in clientes:
            c.fechar()
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "desvios_script_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=1, ensure_ascii=False)
    print("resultado=%s candidatos=%d falhas=%s" % (
        reg["resultado"], len(reg.get("candidatos", [])), reg.get("falhas_de_leitura", "?")))
    print("Log:", nome)
    return 0 if reg["resultado"] == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(principal())


