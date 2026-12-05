"""Acha personagens que NAO sao o P1 (ex.: segurancas do Leonida Menu) pelo
registro de comandos e testa neles os candidatos a "andar ate o ponto".

ALTERA CODIGO NA MEMORIA duas vezes (registro e depois caixa), cada uma
instalada e desfeita com o jogo parado, como nos passos anteriores. EXECUTA
comandos de tarefa sem nome confirmado nos personagens encontrados. Pode
fechar/travar o jogo. Nenhum save/arquivo.

Fase 1: gancho de registro por N s; junta janelas de 16 bytes com o formato
        de personagem visto em 03/12 (ultimos 2 bytes = 02 00, 1a metade != 0).
Fase 2: caixa; PLAYER_PED_ID; cada achado (e a variante com a 1a metade do P1
        atual) so e aceito se GET_ENTITY_COORDS der posicao a menos de 30 m do
        P1 e nao for o P1. No maximo 2 personagens.
Fase 3: para cada personagem aceito e cada candidato: destino = posicao + 3 m
        em x; mede 4 s; para no primeiro que chegar a menos de 1,5 m do destino.
O endereco do PS5 e passado na hora e nunca gravado.
"""
import argparse
import datetime
import json
import math
import os
import socket
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gancho_caixa_script as cx  # noqa: E402
import gancho_registro_script as gr  # noqa: E402
import testar_caixa as tc  # noqa: E402
from gancho_contador_script import DETACH, com_jogo_parado  # noqa: E402
from ps5debug_leitura import ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import Recusa, encontrar_jogo, localizar_eboot  # noqa: E402
from sondar_alocacao_script import avaliar  # noqa: E402
from testar_andar import CANDIDATOS, argumentos, posicao  # noqa: E402
from verificar_desvios_script import ASSINATURA_ANTES, SITE_ANTES_RVA  # noqa: E402

ORDEM = (0x6D46EE0, 0x6D4C320, 0x6D48160)
MAX_PERSONAGENS = 2


def handles_em(args_hex):
    a = bytes.fromhex(args_hex)
    for k in range(0, len(a) - 15, 8):
        q = a[k:k + 16]
        if q[14:16] == b"\x02\x00" and any(q[:8]) and any(q[8:14]):
            yield q


def fase_registro(c, pid, base, site, segundos, reg):
    pagina = c.alocar(pid)
    situacao = avaliar(site, pagina, c.mapas(pid))
    if not all(situacao.values()):
        raise Recusa("pagina do registro nao serve; codigo intacto")
    patch, conteudo = gr.montar(site, pagina, base, ASSINATURA_ANTES)
    c.preparar(site, pagina, patch)
    c.escrever(pid, pagina, conteudo)
    if c.ler(pid, pagina, len(conteudo)) != conteudo:
        raise Recusa("trampolim do registro nao conferiu; codigo intacto")

    def instalar():
        c.escrever(pid, site, patch)
        if c.ler(pid, site, cx.TAMANHO_SITE) != patch:
            c.escrever(pid, site, ASSINATURA_ANTES)
            raise Recusa("patch nao conferiu; originais regravados")
        reg["registro_instalado"] = True

    def restaurar():
        c.escrever(pid, site, ASSINATURA_ANTES)
        if c.ler(pid, site, cx.TAMANHO_SITE) != ASSINATURA_ANTES:
            raise ErroPs5Debug("restauracao do registro nao conferiu")
        reg["registro_restaurado"] = True

    com_jogo_parado(c, pid, site, instalar, reg, "reg_instalar")
    achados = {}
    try:
        vistos = set()
        fim = time.monotonic() + segundos
        while time.monotonic() < fim:
            time.sleep(0.5)
            indice, dados = gr.ler_anel(c, pid, pagina)
            for e in gr.entradas_validas(indice, dados, base, vistos):
                for h in handles_em(e["args"]):
                    achados[h] = achados.get(h, 0) + 1
    finally:
        com_jogo_parado(c, pid, site, restaurar, reg, "reg_restaurar")
    reg["handles_vistos"] = len(achados)
    return sorted(achados, key=lambda h: -achados[h])


def escolher_personagens(caixa, p1, achados, reg):
    p1_pos = posicao(caixa, p1)
    reg["p1"] = [round(v, 2) for v in p1_pos]
    aceitos, testados = [], []
    for h in achados:
        for forma in (h, p1[:8] + h[8:]):
            if forma == p1 or forma in testados:
                continue
            testados.append(forma)
            pos = posicao(caixa, forma)
            dist = math.dist(pos, p1_pos)
            reg.setdefault("diagnostico", []).append(
                {"h": forma.hex(), "pos": [round(v, 1) for v in pos], "dist": round(dist, 1)})
            if pos != (0.0, 0.0, 0.0) and 0.3 < dist < 30:
                aceitos.append((forma, pos))
                break
        if len(aceitos) >= MAX_PERSONAGENS:
            break
    reg["personagens"] = [{"indice": f[12:14].hex(), "pos": [round(v, 2) for v in p],
                           "dist_p1_m": round(math.dist(p, p1_pos), 1)} for f, p in aceitos]
    reg["formas_testadas"] = len(testados)
    return [f for f, _ in aceitos]


def testar(caixa, personagem, reg):
    for cand in ORDEM:
        x, y, z = posicao(caixa, personagem)
        destino = (x + 3.0, y, z)
        caixa.chamar(cand, argumentos(personagem, destino, 1.0, 6000))
        trilha = []
        for _ in range(4):
            time.sleep(1.0)
            trilha.append(posicao(caixa, personagem))
        fx, fy, _ = trilha[-1]
        r = {"personagem": personagem[12:14].hex(), "candidato": hex(cand),
             "andou_m": round(math.hypot(fx - x, fy - y), 2),
             "falta_m": round(math.hypot(destino[0] - fx, destino[1] - fy), 2)}
        reg.setdefault("testes", []).append(r)
        if r["falta_m"] < 1.5:
            reg["ACHADO"] = hex(cand)
            return cand
    return None


def principal(argv=None):
    p = argparse.ArgumentParser(description="Segurancas: registro + caixa + candidatos (altera codigo)")
    p.add_argument("--ps5", required=True)
    p.add_argument("--segundos", type=float, default=60.0)
    p.add_argument("--executar", action="store_true")
    a = p.parse_args(argv)
    if not a.executar:
        print("Sem --executar: nenhuma conexao.")
        return 2
    reg = {"data": datetime.datetime.now().isoformat(timespec="seconds")}
    c = None
    pagina = patch = None
    try:
        c = gr.ClienteRegistro.conectar(a.ps5, tempo=15.0)
        pid, _ = encontrar_jogo(c)
        if c.info(pid)["titulo"] != "PPSA38500":
            raise Recusa("titulo inesperado")
        base, _ = localizar_eboot(c.mapas(pid))
        site = base + SITE_ANTES_RVA
        if c.ler(pid, site, cx.TAMANHO_SITE) != ASSINATURA_ANTES:
            raise Recusa("ponto nao esta original: nao mexer")
        reg["etapa"] = "registro"
        achados = fase_registro(c, pid, base, site, a.segundos, reg)
        reg["etapa"] = "caixa"
        c.alocar = lambda pid_: gr.ClienteGancho.alocar(c, pid_)   # caixa usa 4 KB
        pagina, patch = tc.instalar_ou_achar(c, pid, site, reg)
        caixa = cx.Caixa(c, pid, base, pagina, tc.ALVOS | set(CANDIDATOS))
        p1 = caixa.chamar(tc.PLAYER_PED_ID)[:16]
        reg["p1_handle"] = p1.hex()
        reg["achados"] = [h.hex() for h in achados[:30]]
        reg["etapa"] = "escolher"
        personagens = escolher_personagens(caixa, p1, achados, reg)
        reg["etapa"] = "andar"
        for pers in personagens:
            if testar(caixa, pers, reg):
                break
        reg["etapa"] = "desinstalar"
        tc.desinstalar(c, pid, site, pagina, patch, reg)
        reg["etapa"] = "fim"
        reg["resultado"] = "ok"
    except (Recusa, ErroPs5Debug, OSError, socket.timeout) as exc:
        reg.update(resultado="parou", motivo="%s: %s" % (type(exc).__name__, exc))
        if pagina is not None and not reg.get("restaurado"):
            try:
                tc.desinstalar(c, pid, site, pagina, patch, reg)
            except Exception as exc2:  # noqa: BLE001
                reg["ATENCAO"] = "caixa pode estar instalada (%s): testar_caixa --restaurar" % exc2
    finally:
        if c is not None:
            if c.anexado:
                try:
                    c._comando(DETACH)
                except (ErroPs5Debug, OSError):
                    reg["desanexar_final_falhou"] = True
            c.fechar()
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "segurancas_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=1, ensure_ascii=False)
    for k, v in reg.items():
        print("%s: %s" % (k, v))
    print("Log:", nome)
    return 0 if reg["resultado"] == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(principal())
