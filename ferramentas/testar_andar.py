"""Passo 3: testa UM candidato a "andar ate o ponto" no PROPRIO P1, pela caixa.

ALTERA CODIGO NA MEMORIA (caixa, instalada e desfeita como em testar_caixa) e
EXECUTA um comando de tarefa SEM NOME CONFIRMADO no P1: o efeito real e
desconhecido ate o usuario olhar a tela. Pode fechar/travar o jogo.

Argumentos (formato lido do codigo; significados por analogia com o GTA V):
  P1 (16 bytes), destino = posicao atual + (dx, dy, 0) [vetor 16 bytes],
  0x20 velocidade (1.0 = andar), 0x28 tempo limite ms, 0x30 inteiro 0,
  0x38 direcao final 40000.0 (= "qualquer" no GTA V), 0x40 deslize 0.5.
Mede a posicao do P1 antes e 1/2/3/4 s depois (GET_ENTITY_COORDS).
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
import testar_caixa as tc  # noqa: E402
from gancho_contador_script import ClienteGancho, DETACH  # noqa: E402
from ps5debug_leitura import ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import Recusa, encontrar_jogo, localizar_eboot  # noqa: E402
from verificar_desvios_script import SITE_ANTES_RVA  # noqa: E402

# SUPERADO (03/12, leitura de codigo): estes 3 NAO chamam a funcao de "dar tarefa"
# (RVA 0x30584D0); nao sao comandos de andar. Ver comandos_movimento.py / ponte_tarefa_controle.py.
CANDIDATOS = {0x6D46EE0, 0x6D4C320, 0x6D48160}
MAX_DESLOCAMENTO = 6.0


def argumentos(ped, destino, velocidade, tempo_ms):
    return (cx.entidade(ped) + cx.vetor(*destino) + cx.f32(velocidade) + cx.i32(tempo_ms)
            + cx.i32(0) + cx.f32(40000.0) + cx.f32(0.5))


def posicao(caixa, ped):
    ret = caixa.chamar(tc.GET_ENTITY_COORDS, cx.entidade(ped) + cx.i32(1))
    return struct.unpack_from("<3f", ret)


def principal(argv=None):
    p = argparse.ArgumentParser(description="Testa candidato a andar no P1 (altera codigo)")
    p.add_argument("--ps5", required=True)
    p.add_argument("--candidato", required=True, type=lambda s: int(s, 16))
    p.add_argument("--dx", type=float, default=3.0)
    p.add_argument("--dy", type=float, default=0.0)
    p.add_argument("--velocidade", type=float, default=1.0)
    p.add_argument("--executar", action="store_true")
    a = p.parse_args(argv)
    if a.candidato not in CANDIDATOS:
        p.error("candidato fora da lista")
    if math.hypot(a.dx, a.dy) > MAX_DESLOCAMENTO or not 0.5 <= a.velocidade <= 3.0:
        p.error("deslocamento ate 6 m e velocidade 0.5-3")
    if not a.executar:
        print("Sem --executar: nenhuma conexao.")
        return 2
    reg = {"data": datetime.datetime.now().isoformat(timespec="seconds"),
           "candidato": hex(a.candidato), "dx": a.dx, "dy": a.dy, "velocidade": a.velocidade}
    c = None
    pagina = patch = None
    try:
        c = ClienteGancho.conectar(a.ps5, tempo=15.0)
        pid, _ = encontrar_jogo(c)
        if c.info(pid)["titulo"] != "PPSA38500":
            raise Recusa("titulo inesperado")
        base, _ = localizar_eboot(c.mapas(pid))
        site = base + SITE_ANTES_RVA
        pagina, patch = tc.instalar_ou_achar(c, pid, site, reg)
        caixa = cx.Caixa(c, pid, base, pagina, tc.ALVOS | {tc.PLAYER_PED_ID, a.candidato})
        ped = caixa.chamar(tc.PLAYER_PED_ID)[:16]
        if not any(ped):
            raise Recusa("PLAYER_PED_ID nulo")
        x, y, z = posicao(caixa, ped)
        reg["antes"] = [round(v, 2) for v in (x, y, z)]
        destino = (x + a.dx, y + a.dy, z)
        reg["destino"] = [round(v, 2) for v in destino]
        caixa.chamar(a.candidato, argumentos(ped, destino, a.velocidade, 6000))
        reg["comando_executado"] = True
        trilha = []
        for _ in range(4):
            time.sleep(1.0)
            trilha.append([round(v, 2) for v in posicao(caixa, ped)])
        reg["depois"] = trilha
        fx, fy, _ = trilha[-1]
        reg["andou_m"] = round(math.hypot(fx - x, fy - y), 2)
        reg["falta_ate_destino_m"] = round(math.hypot(destino[0] - fx, destino[1] - fy), 2)
        tc.desinstalar(c, pid, site, pagina, patch, reg)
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
    nome = os.path.join(pasta, "andar_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=1, ensure_ascii=False)
    for k, v in reg.items():
        print("%s: %s" % (k, v))
    print("Log:", nome)
    return 0 if reg["resultado"] == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(principal())
