"""Passo 3b: cria UM clone do P1 pela caixa e testa nele os candidatos a andar.

ALTERA CODIGO NA MEMORIA (caixa, instalada e desfeita como em testar_caixa),
CRIA um personagem e EXECUTA comandos sem nome confirmado. Pode fechar/travar
o jogo. Nenhum save/arquivo.

Formatos lidos do codigo (03/12/2026):
  CLONE_PED (RVA 0x6C56230): Entity em 0x00; int 0x10, 0x18, 0x28, 0x38; q 0x30.
     Usamos todos 0. Devolve a nova Entity (16 bytes) no retorno.
  DELETE_ENTITY (RVA 0x6B6CA10): Entity POR VALOR em 0x00 (nao ponteiro); so
     apaga se a entidade for do script que esta rodando; senao nao faz nada.
Candidatos: argumentos como em testar_andar (destino 3 m, velocidade 1.0).
Para no primeiro candidato que mover o clone >= 1 m.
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
from testar_andar import CANDIDATOS, argumentos, posicao  # noqa: E402
from verificar_desvios_script import SITE_ANTES_RVA  # noqa: E402

CLONE_PED = 0x6C56230
DELETE_ENTITY = 0x6B6CA10
ORDEM = (0x6D46EE0, 0x6D4C320, 0x6D48160)


def args_clone(ped):
    return cx.entidade(ped) + b"\0" * 0x30          # 0x10..0x3F zerados


def testar_candidatos(caixa, clone, reg, espera=4):
    resultados = []
    for cand in ORDEM:
        x, y, z = posicao(caixa, clone)
        destino = (x + 3.0, y, z)
        caixa.chamar(cand, argumentos(clone, destino, 1.0, 6000))
        trilha = []
        for _ in range(espera):
            time.sleep(1.0)
            trilha.append(posicao(caixa, clone))
        fx, fy, _ = trilha[-1]
        andou = round(math.hypot(fx - x, fy - y), 2)
        resultados.append({"candidato": hex(cand), "antes": [round(v, 2) for v in (x, y, z)],
                           "andou_m": andou,
                           "falta_m": round(math.hypot(destino[0] - fx, destino[1] - fy), 2)})
        reg["candidatos"] = resultados
        if andou >= 1.0:
            reg["achado"] = hex(cand)
            return cand
    return None


def principal(argv=None):
    p = argparse.ArgumentParser(description="Clone + candidatos a andar (altera codigo)")
    p.add_argument("--ps5", required=True)
    p.add_argument("--executar", action="store_true")
    p.add_argument("--manter-clone", action="store_true", help="nao tenta apagar o clone")
    a = p.parse_args(argv)
    if not a.executar:
        print("Sem --executar: nenhuma conexao.")
        return 2
    reg = {"data": datetime.datetime.now().isoformat(timespec="seconds")}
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
        caixa = cx.Caixa(c, pid, base, pagina,
                         tc.ALVOS | set(CANDIDATOS) | {CLONE_PED, DELETE_ENTITY})
        ped = caixa.chamar(tc.PLAYER_PED_ID)[:16]
        if not any(ped):
            raise Recusa("PLAYER_PED_ID nulo")
        reg["p1"] = [round(v, 2) for v in posicao(caixa, ped)]
        reg["p1_handle"] = ped.hex()
        ret = caixa.chamar(CLONE_PED, args_clone(ped))
        reg["clone_ret"] = ret[:16].hex()
        if not any(ret[:8]):
            raise Recusa("CLONE_PED nao devolveu entidade")
        time.sleep(0.5)
        # CLONE_PED grava so 8 bytes; Entity tem 16. Testa as duas formas e so
        # aceita a que da posicao valida perto do P1.
        clone = None
        for forma, cand in (("ret16", ret[:16]), ("ret8+tipo_p1", ret[:8] + ped[8:16])):
            pos = posicao(caixa, cand)
            reg["pos_" + forma] = [round(v, 2) for v in pos]
            if pos != (0.0, 0.0, 0.0) and math.dist(pos, reg["p1"]) < 15:
                clone, reg["forma_clone"] = cand, forma
                break
        if clone is None:
            raise Recusa("clone sem posicao valida: nenhum comando de andar enviado")
        testar_candidatos(caixa, clone, reg)
        if not a.manter_clone:
            caixa.chamar(DELETE_ENTITY, cx.entidade(clone))
            time.sleep(0.5)
            depois = posicao(caixa, clone)
            reg["clone_apos_apagar"] = ("sumiu (coordenadas zeradas)" if depois == (0.0, 0.0, 0.0)
                                        else "continua: apagar pelo Leonida Menu")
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
    nome = os.path.join(pasta, "clone_andar_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=1, ensure_ascii=False)
    for k, v in reg.items():
        print("%s: %s" % (k, v))
    print("Log:", nome)
    return 0 if reg["resultado"] == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(principal())
