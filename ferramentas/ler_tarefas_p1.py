"""SO LEITURA: quais tarefas (acoes) o jogo cria no P1 quando o usuario aperta cada botao do DS1.

Objetivo (decisao do usuario em 04/12/2026: "sem gambiarra, tem que ficar original"): achar o
comando que o PROPRIO jogo usa para cada acao, para o clone fazer igual ao P1.

Como: a cada ~0,3 s le
  - os botoes do controle 0 (DS1) em +0x30 (RVA 0xE063630);
  - o ponteiro do ped do P1 (RVA 0xDCDBCB0);
  - a reserva de tarefas do jogo (RVA 0xD827100: +0 armazenamento, +8 tamanho de cada tarefa,
    +0xC capacidade), inteira, em pedacos de 64 KiB;
e anota cada tarefa que contem o ponteiro do P1, pela sua tabela virtual (classe da tarefa).
Quando um botao do DS1 e apertado, mostra as classes de tarefa do P1 que apareceram logo depois.
Com --mapa (tabela classe->comando extraida do codigo), diz qual comando cria aquela classe.
Nao escreve nada no PS5.
"""
import argparse
import datetime
import json
import os
import struct
import time

from ps5debug_leitura import ClienteLeitura, ErroPs5Debug
from sonda_leitura_p1 import RVA_PED_JOGADOR, TAMANHO_IMAGEM, Recusa, encontrar_jogo, localizar_eboot

RVA_CONTROLES = 0xE063630
RVA_RESERVA = 0xD827100
BOTOES = {0x40: "X", 0x20: "Circulo", 0x80: "Quadrado", 0x10: "Triangulo", 0x04: "L1", 0x08: "R1",
          0x01: "L2", 0x02: "R2", 0x200: "L3", 0x400: "R3", 0x1000: "Cima", 0x4000: "Baixo",
          0x8000: "Esquerda", 0x2000: "Direita"}
JANELA_S = 1.5
TAM_MAX_TAREFA = 0x1000
CAP_MAX = 20000


def tarefas_do_ped(armazem, tam, ped, base):
    """armazem (bytes de todas as tarefas) -> {indice: rva_da_vtabela} das que citam `ped`."""
    alvo = struct.pack("<Q", ped)
    saida, ini = {}, 0
    while True:
        k = armazem.find(alvo, ini)
        if k < 0:
            return saida
        ini = k + 1
        if k % 8:
            continue
        i = k // tam
        if i in saida:
            continue
        vt, = struct.unpack_from("<Q", armazem, i * tam)
        if base <= vt < base + TAMANHO_IMAGEM:
            saida[i] = vt - base


def eventos(amostras):
    """[(t, botoes, {indice: vt})] -> (apertos, novas): botoes que ligaram e tarefas novas do P1."""
    apertos, novas = [], []
    ant_bt, ant = None, None
    for t, bt, tarefas in amostras:
        if ant_bt is not None:
            for bit, nome in BOTOES.items():
                if bt & bit and not ant_bt & bit:
                    apertos.append({"t": round(t, 2), "botao": nome})
            for i, vt in tarefas.items():
                if ant.get(i) != vt:
                    novas.append({"t": round(t, 2), "vtabela": "0x%X" % vt})
        ant_bt, ant = bt, tarefas
    return apertos, novas


def resumir(apertos, novas, mapa=None, janela=JANELA_S):
    """Para cada aperto, as classes que apareceram no P1 ate `janela` s depois (e o comando, se conhecido)."""
    mapa = mapa or {}
    saida = []
    for a in apertos:
        vts = sorted({n["vtabela"] for n in novas if a["t"] <= n["t"] <= a["t"] + janela})
        saida.append(dict(a, classes=[{"vtabela": v, "comandos": mapa.get(v, [])} for v in vts]))
    return saida


def carregar_mapa(caminho):
    """vtabelas.json {comando: {vtabelas: [...]}} -> {vtabela: [comandos]}, sem as classes-base comuns."""
    with open(caminho, encoding="utf-8") as f:
        dados = json.load(f)
    mapa = {}
    for cmd, v in dados.items():
        for vt in set(v.get("vtabelas", [])):
            mapa.setdefault(vt, []).append(cmd)
    return {vt: sorted(c) for vt, c in mapa.items() if len(c) <= 4}


OCUPADA = 0x1FFFF          # marcador da vaga: 17 bits baixos todos ligados = ocupada (lido no PS5)
DESL_PED = 0x10            # a tarefa guarda o ped dono em +0x10 (lido no PS5)
PEDACO = 0x2000            # leituras grandes ficam lentas no ps5debug (64 KiB levou 5 s)
MAX_NOVAS = 40


def ocupadas(marcadores):
    """bytes dos marcadores (u32 por vaga) -> {vaga: marcador} das ocupadas.
    O marcador muda a cada reaproveitamento da vaga, entao (vaga, marcador) identifica uma tarefa."""
    n = len(marcadores) // 4
    return {i: m for i, m in enumerate(struct.unpack("<%dI" % n, marcadores)) if m & OCUPADA == OCUPADA}


class Leitor:
    def __init__(self, c, pid, base):
        self.c, self.pid, self.base, self.ant = c, pid, base, None

    def amostrar(self):
        c, pid, base = self.c, self.pid, self.base
        bt, = struct.unpack("<I", c.ler(pid, base + RVA_CONTROLES + 0x30, 4))
        ped, = struct.unpack("<Q", c.ler(pid, base + RVA_PED_JOGADOR, 8))
        ptr, = struct.unpack("<Q", c.ler(pid, base + RVA_RESERVA, 8))
        if not ped or not ptr:
            return bt, {}
        cab = c.ler(pid, ptr, 0x30)
        armazem, tam, cap = struct.unpack_from("<QII", cab)
        marc_ptr, = struct.unpack_from("<Q", cab, 0x20)
        if not armazem or not marc_ptr or not 0x20 <= tam <= TAM_MAX_TAREFA or not 0 < cap <= CAP_MAX:
            raise Recusa("reserva de tarefas com formato inesperado (tam 0x%x, cap %d)" % (tam, cap))
        marc = b"".join(c.ler(pid, marc_ptr + o, min(PEDACO, cap * 4 - o)) for o in range(0, cap * 4, PEDACO))
        atual = ocupadas(marc)
        novas = [] if self.ant is None else [i for i, m in atual.items() if self.ant.get(i) != m]
        self.ant = atual
        saida = {}
        for i in novas[:MAX_NOVAS]:
            vt, _, dono = struct.unpack("<QQQ", c.ler(pid, armazem + i * tam, 0x18))
            if dono == ped and base <= vt < base + TAMANHO_IMAGEM:
                saida[(i, atual[i])] = vt - base
        return bt, saida


def principal(argv=None, dormir=None, relogio=None):
    dormir = dormir or (lambda s: time.sleep(s))
    relogio = relogio or (lambda: time.monotonic())
    p = argparse.ArgumentParser(description="So leitura: tarefas criadas no P1 por cada botao do DS1")
    p.add_argument("--ps5", required=True, help="endereco atual; nao e gravado")
    p.add_argument("--segundos", type=float, default=90)
    p.add_argument("--mapa", help="vtabelas.json (classe -> comando), opcional")
    a = p.parse_args(argv)
    mapa = carregar_mapa(a.mapa) if a.mapa else {}
    reg = {"data": datetime.datetime.now().isoformat(timespec="seconds"), "modo": "so_leitura"}
    c = None
    try:
        c = ClienteLeitura.conectar(a.ps5, tempo=15.0)
        pid, _ = encontrar_jogo(c)
        if c.info(pid)["titulo"] != "PPSA38500":
            raise Recusa("titulo inesperado")
        base, _ = localizar_eboot(c.mapas(pid))
        print("Lendo por %.0f s. No DS1, aperte UM botao por vez, com ~3 s de pausa entre eles." % a.segundos)
        leitor = Leitor(c, pid, base)
        t0, amostras = relogio(), []
        while relogio() - t0 < a.segundos:
            bt, tarefas = leitor.amostrar()
            amostras.append((relogio() - t0, bt, tarefas))
            dormir(0.05)
        apertos, novas = eventos(amostras)
        reg.update(amostras=len(amostras), apertos=apertos, tarefas_novas=novas,
                   por_botao=resumir(apertos, novas, mapa), resultado="ok")
        for r in reg["por_botao"]:
            print("%6.1fs %-10s" % (r["t"], r["botao"]),
                  "; ".join("%s%s" % (x["vtabela"], (" = " + ",".join(x["comandos"])) if x["comandos"] else "")
                            for x in r["classes"]) or "(nenhuma tarefa nova)")
    except (Recusa, ErroPs5Debug, OSError) as exc:
        reg.update(resultado="parou", motivo="%s: %s" % (type(exc).__name__, exc))
    finally:
        if c is not None:
            c.fechar()
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "tarefas_p1_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=1, ensure_ascii=False)
    print("resultado:", reg["resultado"], reg.get("motivo", ""), "| amostras:", reg.get("amostras"))
    print("Log:", nome)
    return 0 if reg["resultado"] == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(principal())
