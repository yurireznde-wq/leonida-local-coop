"""ESCREVE 4 bytes: poe o pedido de salto (comp+0x1BD0 = 2) num ped e ve se o jogo cria o salto.

Autorizado pelo usuario em 04/12/2026 ("pode gravar"). Base (.agents/messages/claude-005.md):
o no 0x5811B90 cria a tarefa de salto (construtor 0x75C5760, vtabela 0xA2269C8) quando o pedido
do componente 0x2C vale 2, copia os parametros de +0x1BE0 (ficam como o jogo os deixou) e volta
o pedido para -1. Teste:
  1. alvo = P1 (--alvo p1) ou o ped mais perto do P1 com componente (--alvo perto);
  2. confere que o pedido esta em -1 (senao recusa);
  3. grava 2 (so esse dword; o cliente recusa qualquer outro endereco/valor);
  4. por 2 s le o pedido e procura tarefa de salto nova cujo dono e o alvo;
  5. se o pedido continuar em 2, grava -1 de volta (so se ainda estiver em 2).
Log em logs/teste_pedido_salto_*.json.
"""
import argparse
import datetime
import json
import os
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gancho_caixa_v2 import ClienteCaixa2  # noqa: E402
from ler_pedido_salto import PEDIDO, componente  # noqa: E402
from ler_salto_vivo import VT_SALTO, abrir_reserva, candidatos_clone, marcadores  # noqa: E402
from ler_tarefas_p1 import DESL_PED  # noqa: E402
from ps5debug_leitura import ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import RVA_PED_JOGADOR, Recusa, encontrar_jogo, localizar_eboot  # noqa: E402

ESPERA_S = 2.0
DOIS, MENOS_UM = struct.pack("<i", 2), struct.pack("<i", -1)


def ler_pedido(c, pid, comp):
    return struct.unpack("<i", c.ler(pid, comp + PEDIDO, 4))[0]


def testar(c, pid, base, alvo_ped, comp, reserva, dormir=time.sleep, relogio=time.monotonic):
    armazem, tam, cap, marc = reserva
    if ler_pedido(c, pid, comp) != -1:
        raise Recusa("pedido do alvo nao esta em -1; nada gravado")
    c.preparar(comp + PEDIDO, None, (DOIS, MENOS_UM))
    ant = marcadores(c, pid, marc, cap)
    c.escrever(pid, comp + PEDIDO, DOIS)
    t0 = relogio()
    res = {"gravou_2": True, "consumido_em_s": None, "tarefa_salto_do_alvo": False, "restaurado": False}
    while relogio() - t0 < ESPERA_S:
        if res["consumido_em_s"] is None and ler_pedido(c, pid, comp) != 2:
            res["consumido_em_s"] = round(relogio() - t0, 3)
            res["pedido_depois"] = ler_pedido(c, pid, comp)
        atual = marcadores(c, pid, marc, cap)
        for i, m in atual.items():
            if ant.get(i) == m:
                continue
            vt, _, dono = struct.unpack("<QQQ", c.ler(pid, armazem + i * tam, 0x18))
            if vt == base + VT_SALTO:
                res.setdefault("tarefas_salto_novas", []).append(
                    {"t": round(relogio() - t0, 3), "dono_e_alvo": dono == alvo_ped})
                if dono == alvo_ped:
                    res["tarefa_salto_do_alvo"] = True
        ant = atual
        if res["consumido_em_s"] is not None and res["tarefa_salto_do_alvo"]:
            break
        dormir(0.01)
    if ler_pedido(c, pid, comp) == 2:
        c.escrever(pid, comp + PEDIDO, MENOS_UM)
        res["restaurado"] = True
        res["pedido_final"] = ler_pedido(c, pid, comp)
    return res


def principal(argv=None):
    p = argparse.ArgumentParser(description="Grava o pedido de salto (4 bytes) e confere o efeito")
    p.add_argument("--ps5", required=True, help="endereco do PS5 (nao e salvo)")
    p.add_argument("--alvo", choices=("p1", "perto"), required=True)
    p.add_argument("--executar", action="store_true", help="obrigatorio: grava no jogo")
    a = p.parse_args(argv)
    if not a.executar:
        print("Sem --executar: nenhuma conexao.")
        return 2
    reg = {"data": datetime.datetime.now().isoformat(timespec="seconds"), "alvo": a.alvo}
    c = None
    try:
        c = ClienteCaixa2.conectar(a.ps5, tempo=30.0)
        pid, _ = encontrar_jogo(c)
        if c.info(pid)["titulo"] != "PPSA38500":
            raise Recusa("titulo inesperado")
        base, _ = localizar_eboot(c.mapas(pid))
        ped_p1, = struct.unpack("<Q", c.ler(pid, base + RVA_PED_JOGADOR, 8))
        if not ped_p1:
            raise Recusa("ped do P1 nulo")
        reserva = abrir_reserva(c, pid, base)
        if a.alvo == "p1":
            ped = ped_p1
            ident, = struct.unpack("<I", c.ler(pid, ped + 0x9C, 4))
        else:
            armazem, tam, cap, marc = reserva
            vagas = marcadores(c, pid, marc, cap)
            cands = [x for x in candidatos_clone(c, pid, base, armazem, tam, vagas, ped_p1) if x["tem_componente"]]
            if not cands:
                raise Recusa("nenhum ped com componente a 0,3-40 m do P1")
            reg["alvo_info"] = cands[0]
            ped = (ped_p1 + int(cands[0]["ped_desl_p1"], 16)) & 0xFFFFFFFFFFFFFFFF
            ident = int(cands[0]["ident"], 16)
        comp = componente(c, pid, base, ident)
        if comp is None:
            raise Recusa("alvo sem componente 0x2C")
        reg["ident"] = hex(ident)
        reg.update(testar(c, pid, base, ped, comp, reserva))
        reg["resultado"] = "ok"
        print(json.dumps({k: v for k, v in reg.items() if k != "alvo_info"}, ensure_ascii=False))
    except (Recusa, ErroPs5Debug, OSError) as erro:
        reg["resultado"], reg["motivo"] = "parou", "%s: %s" % (type(erro).__name__, erro)
        print("PAROU:", reg["motivo"])
    finally:
        if c:
            c.fechar()
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "teste_pedido_salto_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=1, ensure_ascii=False)
    print("Log:", nome)
    return 0 if reg["resultado"] == "ok" else 2


if __name__ == "__main__":
    sys.exit(principal())
