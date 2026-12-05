"""Ponte: DualSense 2 no PC -> clone/seguranca do Leonida Menu ANDANDO DE VERDADE.

Em vez de escrever a posicao (a ponte antiga desliza), manda ao personagem o
comando do proprio jogo "ir reto ate o ponto" (IR_RETO_ATE_PONTO, ver
comandos_movimento.py): o jogo anima andar/correr/disparar como faz com os NPCs.
Destino = posicao atual + direcao do analogico (relativa a camera) x avanco.
Renova o comando quando a direcao muda mais de 20 graus, quando muda a
velocidade ou a cada 0,8 s. Analogico solto: manda "ir ate onde ja esta".
Cada comando tem tempo limite de 2 s: se a ponte cair, o personagem para.

ESTADO: so testado no PC (simulacao). O formato de IR_RETO_ATE_PONTO veio da
leitura do codigo e NUNCA foi executado no PS5.

Modos:
  --listar      SO LEITURA: acha o menu e conta os clones/segurancas (sem caixa).
  --teste-unico instala a caixa, manda 1 comando (3 m para a frente da camera,
                andando), mede 4 s e desinstala.
  (padrao)      ponte com o controle; fim por bolinha/Options, Ctrl+C ou --duracao.
ALTERA CODIGO NA MEMORIA nos dois ultimos modos: caixa v2 (gancho_caixa_v2),
instalada com UMA escrita de 4 bytes, sem anexar o depurador nem parar o jogo. O endereco do PS5 e o caminho do loader
sao passados na hora e nunca gravados.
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
import comandos_movimento as cm  # noqa: E402
import gancho_caixa_script as cx  # noqa: E402
import gancho_caixa_v2 as cv2  # noqa: E402
import menu_leonida_tabelas as mt  # noqa: E402
import testar_caixa as tc  # noqa: E402
from ponte_clone_controle import ControlePygame, Parada, eixos_camera  # noqa: E402
from ps5debug_leitura import ClienteLeitura, ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import (RVA_QUADRO_CAMERA, Recusa, encontrar_jogo,  # noqa: E402
                              ler_quadro_camera, localizar_eboot)

HZ = 10
ZONA_MORTA = 0.2
LIMIAR_CORRER = 0.75
AVANCO_M = {cm.ANDAR: 3.0, cm.CORRER: 6.0, cm.DISPARAR: 9.0}
RENOVAR_S = 0.8
ANGULO_RENOVAR = math.radians(20)
TEMPO_TAREFA_MS = 2000
TEMPO_PARAR_MS = 500
DIST_P1_MAX = 40.0
P1_CADA = 10
MAX_SEM_FOLGA = 20
DURACAO_MAX = 300


def direcao_mundo(lx, ly, direita, frente):
    """Analogico (SDL: direita = +x, para cima = -y) -> direcao no chao, unitaria."""
    dx = direita[0] * lx - frente[0] * ly
    dy = direita[1] * lx - frente[1] * ly
    n = math.hypot(dx, dy)
    if n < 1e-6:
        return None
    return dx / n, dy / n


class Decisor:
    """Decide quando mandar um novo comando. Sem rede: testavel no PC."""

    def __init__(self):
        self.ultimo = None          # ((dx, dy), velocidade, instante)

    def decidir(self, lx, ly, disparar, direita, frente, pos, agora):
        intensidade = math.hypot(lx, ly)
        if not math.isfinite(intensidade) or intensidade < ZONA_MORTA:
            if self.ultimo is None:
                return None
            self.ultimo = None
            return ("parar", tuple(pos), cm.ANDAR, TEMPO_PARAR_MS)
        d = direcao_mundo(lx / intensidade, ly / intensidade, direita, frente)
        if d is None:
            return None
        vel = cm.DISPARAR if disparar else (cm.CORRER if intensidade >= LIMIAR_CORRER else cm.ANDAR)
        if self.ultimo is not None:
            (ox, oy), ov, ot = self.ultimo
            angulo = math.acos(max(-1.0, min(1.0, ox * d[0] + oy * d[1])))
            if angulo < ANGULO_RENOVAR and ov == vel and agora - ot < RENOVAR_S:
                return None
        self.ultimo = (d, vel, agora)
        a = AVANCO_M[vel]
        return ("andar", (pos[0] + d[0] * a, pos[1] + d[1] * a, pos[2]), vel, TEMPO_TAREFA_MS)


def posicao(caixa, h):
    x, y, z = struct.unpack_from("<3f", caixa.chamar(tc.GET_ENTITY_COORDS, cx.entidade(h) + cx.i32(1)))
    if not all(math.isfinite(v) and abs(v) < 50000 for v in (x, y, z)) or (x, y, z) == (0.0, 0.0, 0.0):
        raise Parada("posicao invalida (personagem sumiu?)")
    return x, y, z


def escolher_alvo(caixa, alvos, p1, pos_p1, tipo=None, indice=None, reg=None):
    for a in alvos:
        if (tipo and a["tipo"] != tipo) or (indice is not None and a["indice"] != indice):
            continue
        if a["handle"] == p1:
            continue
        try:
            pos = posicao(caixa, a["handle"])
        except Parada:
            continue
        dist = math.dist(pos, pos_p1)
        if reg is not None:
            reg.setdefault("candidatos", []).append(
                {"tipo": a["tipo"], "indice": a["indice"], "dist_p1_m": round(dist, 1)})
        if 0.3 < dist < DIST_P1_MAX:
            return a, pos
    raise Recusa("nenhum clone/seguranca do menu valido a menos de %d m do P1" % DIST_P1_MAX)


class PonteTarefa:
    def __init__(self, cliente, pid, base, caixa, ped, p1, relogio=None):
        self.c, self.pid, self.base, self.caixa = cliente, pid, base, caixa
        self.ped, self.p1 = ped, p1
        self.relogio = relogio or (lambda: time.monotonic())
        self.decisor = Decisor()
        self.passos = self.comandos = self.sem_folga = self.sem_folga_seguidos = 0
        self.pos_p1 = None

    def eixos(self):
        return eixos_camera(ler_quadro_camera(self.c.ler(self.pid, self.base + RVA_QUADRO_CAMERA, 64)))

    def enviar(self, destino, vel, tempo_ms):
        folga, _, _ = cm.reserva_de_tarefas(self.c, self.pid, self.base)
        if not folga:
            self.sem_folga += 1
            self.sem_folga_seguidos += 1
            if self.sem_folga_seguidos >= MAX_SEM_FOLGA:
                raise Parada("reserva de tarefas do jogo sem folga")
            return False
        self.sem_folga_seguidos = 0
        self.caixa.chamar(cm.IR_RETO_ATE_PONTO, cm.args_ir_reto(self.ped, destino, vel, tempo_ms))
        self.comandos += 1
        return True

    def passo(self, lx, ly, disparar):
        pos = posicao(self.caixa, self.ped)
        if self.passos % P1_CADA == 0 or self.pos_p1 is None:
            self.pos_p1 = posicao(self.caixa, self.p1)
        self.passos += 1
        if math.dist(pos[:2], self.pos_p1[:2]) > DIST_P1_MAX:
            raise Parada("personagem a mais de %d m do P1" % DIST_P1_MAX)
        direita, frente = self.eixos()
        decisao = self.decisor.decidir(lx, ly, disparar, direita, frente, pos, self.relogio())
        if decisao is None:
            return None
        acao, destino, vel, tempo = decisao
        if math.dist(destino[:2], self.pos_p1[:2]) > DIST_P1_MAX:
            self.decisor.ultimo = None
            acao, destino, vel, tempo = "parar", pos, cm.ANDAR, TEMPO_PARAR_MS
        self.enviar(destino, vel, tempo)
        return acao

    def parar(self):
        try:
            self.enviar(posicao(self.caixa, self.ped), cm.ANDAR, TEMPO_PARAR_MS)
        except (Parada, Recusa, ErroPs5Debug, OSError):
            pass


class ControleDS(ControlePygame):
    """Analogico esquerdo; X (botao 0) segurado = disparar; bolinha/Options = sair."""

    def ler(self):
        lx, ly, sair = super().ler()
        disparar = self.j.get_numbuttons() > 0 and bool(self.j.get_button(0))
        return lx, ly, sair, disparar


def rodar(ponte, controle, duracao, dormir=None, relogio=None):
    dormir = dormir or time.sleep
    relogio = relogio or time.monotonic
    inicio = relogio()
    periodo = 1.0 / HZ
    while True:
        agora = relogio()
        if agora - inicio >= duracao:
            return "tempo_esgotado"
        lx, ly, sair, disparar = controle.ler()
        if sair:
            return "botao_sair"
        ponte.passo(lx, ly, disparar)
        espera = periodo - (relogio() - agora)
        if espera > 0:
            dormir(espera)


def teste_unico(ponte, reg, dormir=None):
    dormir = dormir or time.sleep
    x, y, z = posicao(ponte.caixa, ponte.ped)
    _, frente = ponte.eixos()
    destino = (x + frente[0] * 3.0, y + frente[1] * 3.0, z)
    reg["antes"] = [round(v, 2) for v in (x, y, z)]
    reg["destino"] = [round(v, 2) for v in destino]
    reg["comando_enviado"] = ponte.enviar(destino, cm.ANDAR, 6000)
    trilha = []
    for _ in range(4):
        dormir(1.0)
        trilha.append([round(v, 2) for v in posicao(ponte.caixa, ponte.ped)])
    reg["depois"] = trilha
    fx, fy, _ = trilha[-1]
    reg["andou_m"] = round(math.hypot(fx - x, fy - y), 2)
    reg["falta_ate_destino_m"] = round(math.hypot(destino[0] - fx, destino[1] - fy), 2)


def principal(argv=None):
    p = argparse.ArgumentParser(description="DualSense 2 no PC -> clone do menu andando (altera codigo)")
    p.add_argument("--ps5", required=True, help="endereco do PS5 (nao e salvo)")
    p.add_argument("--loader", required=True, help="arquivo LeonidaLoader*.elf no PC (so lido)")
    p.add_argument("--listar", action="store_true", help="so leitura: acha o menu e conta alvos")
    p.add_argument("--teste-unico", action="store_true")
    p.add_argument("--tipo", choices=sorted(mt.TABELAS))
    p.add_argument("--indice", type=int, choices=range(mt.N_ENTRADAS))
    p.add_argument("--duracao", type=float, default=120)
    p.add_argument("--executar", action="store_true", help="obrigatorio fora de --listar")
    a = p.parse_args(argv)
    if not 5 <= a.duracao <= DURACAO_MAX:
        p.error("duracao 5..%d s" % DURACAO_MAX)
    if not (a.listar or a.executar):
        print("Sem --listar/--executar: nenhuma conexao.")
        return 2
    with open(a.loader, "rb") as f:
        menu = mt.extrair_menu(f.read())

    reg = {"data": datetime.datetime.now().isoformat(timespec="seconds"),
           "modo": "listar" if a.listar else "teste_unico" if a.teste_unico else "ponte"}
    controle = None
    if reg["modo"] == "ponte":
        controle = ControleDS()
        reg["controle"] = controle.nome
    c = None
    pagina = original = pid = None
    ponte = None
    try:
        # --listar usa o cliente que so le; os outros modos, o que instala a caixa
        c = (ClienteLeitura if a.listar else cv2.ClienteCaixa2).conectar(a.ps5, tempo=15.0)
        pid, _ = encontrar_jogo(c)
        if c.info(pid)["titulo"] != "PPSA38500":
            raise Recusa("titulo inesperado")
        mapas = c.mapas(pid)
        base, _ = localizar_eboot(mapas)
        base_menu = mt.achar_base(c, pid, mapas, menu)
        alvos = mt.ler_alvos(c, pid, base_menu, menu)
        reg["alvos_no_menu"] = {t: sum(1 for x in alvos if x["tipo"] == t) for t in mt.TABELAS}
        folga, usados, cap = cm.reserva_de_tarefas(c, pid, base)
        reg["reserva_tarefas"] = {"usados": usados, "capacidade": cap, "folga": folga}
        chamada = base + cv2.RVA_CHAMADA
        destino = cv2.destino_chamada(c.ler(pid, chamada, 5), chamada)
        reg["ponto_caixa"] = ("original" if destino == base + cv2.RVA_TRAVA
                              else "desconhecido" if destino is None else "desviado")
        if a.listar:
            reg["resultado"] = "ok"
            return 0
        pagina, _, original = cv2.instalar_ou_achar(c, pid, base, reg)
        caixa = cv2.Caixa(c, pid, base, pagina, tc.ALVOS | cm.COMANDOS)
        p1 = caixa.chamar(tc.PLAYER_PED_ID)[:16]
        if not any(p1):
            raise Recusa("PLAYER_PED_ID nulo")
        alvo, _ = escolher_alvo(caixa, alvos, p1, posicao(caixa, p1), a.tipo, a.indice, reg)
        reg["alvo"] = {"tipo": alvo["tipo"], "indice": alvo["indice"]}
        ponte = PonteTarefa(c, pid, base, caixa, alvo["handle"], p1)
        if a.teste_unico:
            teste_unico(ponte, reg)
        else:
            print("Pronto: analogico esquerdo do DualSense 2; X = disparar; bolinha/Options ou Ctrl+C para parar.")
            reg["motivo_fim"] = rodar(ponte, controle, a.duracao)
        reg["resultado"] = "ok"
    except KeyboardInterrupt:
        reg.update(resultado="ok", motivo_fim="ctrl_c")
    except (Parada, Recusa, ErroPs5Debug, OSError, socket.timeout) as exc:
        reg.update(resultado="parou", motivo="%s: %s" % (type(exc).__name__, exc))
    finally:
        if ponte is not None and reg["modo"] == "ponte":
            ponte.parar()
        if pagina is not None and not reg.get("restaurado"):
            try:
                cv2.desinstalar(c, pid, base, original, reg)
            except Exception as exc2:  # noqa: BLE001
                reg["ATENCAO"] = "caixa v2 pode estar instalada (%s): rodar de novo ou fechar o jogo" % exc2
        if c is not None:
            c.fechar()
        if controle is not None:
            controle.fechar()
        if ponte is not None:
            reg.update(passos=ponte.passos, comandos=ponte.comandos, sem_folga=ponte.sem_folga)
        _gravar(reg)
    return 0 if reg.get("resultado") == "ok" else 2


def _gravar(reg):
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "ponte_tarefa_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=1, ensure_ascii=False)
    for k, v in reg.items():
        print("%s: %s" % (k, v))
    print("Log:", nome)


if __name__ == "__main__":
    raise SystemExit(principal())
