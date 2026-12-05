"""Ponte: DualSense 2 ligado ao PC -> clone do GTA VI DESLIZANDO (sem animacao).

Base testada em 03/12/2026: escrever a fonte da posicao do clone
[[ped+0x38]+0x20]+0xc0 faz o jogo levar o clone para la (o usuario viu ele
mudar de lugar e voltar). Esta ponte le o analogico esquerdo no PC e, ~20 vezes
por segundo, escreve SO x,y dessa fonte (8 bytes); z fica com o jogo.

Seguranca:
  - mesmas conferencias do teste unico (1 clone parado a 0,5-3 m do P1; campo
    confere com a posicao do clone e fica ~1 m abaixo do desenho);
  - a cada passo: assinatura do clone, fonte e desenho juntos (x,y ate 0,5 m),
    ponteiros da fonte relidos a cada 10 passos, clone a no maximo 40 m do P1;
  - passo maximo VEL_MAX * 0,1 s; zona morta 0,15; sem escrita com analogico solto;
  - qualquer falha PARA a ponte (sem mais escritas); o clone fica onde esta,
    que e uma posicao valida no jogo;
  - fim: botao bolinha/Options, Ctrl+C ou --duracao (maximo 300 s).
Uso: py ferramentas/ponte_clone_controle.py --ps5 ENDERECO [--duracao 120] [--velocidade 2.0]
O endereco do PS5 nao e salvo. Log em logs/ sem dados brutos.
"""
import argparse
import datetime
import json
import math
import os
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from localizar_clone import varrer  # noqa: E402
from ps5debug_escrita_posicao import INTERVALO_PONTE_S, ClienteEscritaPonte  # noqa: E402
from ps5debug_leitura import ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import (RVA_PED_JOGADOR, RVA_QUADRO_CAMERA, Recusa,  # noqa: E402
                              ler_quadro_camera, localizar_eboot)
from teste_mover_clone import (PARADO_MAX, PAUSA_PARADO, escolher_clone, ler_ped,  # noqa: E402
                               ler_xyz, resolver_campo)

CAMPO_FONTE = "[[ped+0x38]+0x20]+0xc0"
FONTE_DZ_MIN, FONTE_DZ_MAX = -1.5, -0.5     # medido: -1,027 m
HZ = 20
VEL_MAX = 2.0
ZONA_MORTA = 0.15
DT_MAX = 0.1
DIST_P1_MAX = 40.0
FONTE_DESENHO_XY_MAX = 0.5
RERESOLVER_CADA = 10
DURACAO_MAX = 300


class Parada(Exception):
    """Condicao de seguranca falhou: parar de escrever."""


def eixos_camera(quadro):
    """Direita e frente da camera projetadas no chao (x,y), unitarias."""
    eixos = []
    for nome in ("direita", "frente"):
        x, y = quadro[nome][0], quadro[nome][1]
        n = math.hypot(x, y)
        if not math.isfinite(n) or n < 0.1:
            raise Parada("camera sem direcao horizontal (%s)" % nome)
        eixos.append((x / n, y / n))
    return eixos


def preparar(cliente, dormir=time.sleep):
    v = varrer(cliente)
    pid, assinatura = v["pid"], v["assinatura"]
    clone, _, pos_varredura, dist = escolher_clone(v)
    dormir(PAUSA_PARADO)
    sig, desenho = ler_ped(cliente, pid, clone)
    if sig != assinatura or math.dist(desenho, pos_varredura) > PARADO_MAX:
        raise Recusa("clone mudou ou nao esta parado")
    fonte = resolver_campo(cliente, pid, clone, CAMPO_FONTE)
    xyz = ler_xyz(cliente, pid, fonte)
    dz = xyz[2] - desenho[2]
    if (abs(xyz[0] - desenho[0]) > 0.02 or abs(xyz[1] - desenho[1]) > 0.02
            or not FONTE_DZ_MIN <= dz <= FONTE_DZ_MAX):
        raise Recusa("fonte %s nao confere com o clone (dz %.2f)" % (CAMPO_FONTE, dz))
    base, _ = localizar_eboot(cliente.mapas(pid))
    return Ponte(cliente, pid, base, clone, fonte, assinatura, dist)


class Ponte:
    def __init__(self, cliente, pid, base, clone, fonte, assinatura, dist_inicial,
                 velocidade=VEL_MAX, relogio=time.monotonic):
        self.c, self.pid, self.base = cliente, pid, base
        self.clone, self.fonte, self.assinatura = clone, fonte, assinatura
        self.dist_inicial = dist_inicial
        self.velocidade = min(velocidade, VEL_MAX)
        self.passos = self.escritas = 0
        self.andado_m = 0.0
        self.relogio, self._ultima = relogio, None

    def conferir(self):
        if self.passos % RERESOLVER_CADA == 0:
            if resolver_campo(self.c, self.pid, self.clone, CAMPO_FONTE) != self.fonte:
                raise Parada("ponteiros da fonte mudaram")
        sig, desenho = ler_ped(self.c, self.pid, self.clone)
        if sig != self.assinatura:
            raise Parada("assinatura do clone mudou")
        fonte = ler_xyz(self.c, self.pid, self.fonte)
        if (abs(fonte[0] - desenho[0]) > FONTE_DESENHO_XY_MAX
                or abs(fonte[1] - desenho[1]) > FONTE_DESENHO_XY_MAX):
            raise Parada("fonte e desenho do clone se separaram")
        p1 = struct.unpack("<Q", self.c.ler(self.pid, self.base + RVA_PED_JOGADOR, 8))[0]
        if not p1:
            raise Parada("P1 sumiu")
        _, pos_p1 = ler_ped(self.c, self.pid, p1)
        return fonte, pos_p1

    def passo(self, lx, ly, dt):
        """Um passo: devolve metros andados (0 com o analogico solto)."""
        intensidade = math.hypot(lx, ly)
        if not math.isfinite(intensidade) or intensidade < ZONA_MORTA:
            return 0.0
        escala = min(1.0, (intensidade - ZONA_MORTA) / (1.0 - ZONA_MORTA))
        ux, uy = lx / intensidade, ly / intensidade
        fonte, pos_p1 = self.conferir()
        self.passos += 1
        direita, frente = eixos_camera(
            ler_quadro_camera(self.c.ler(self.pid, self.base + RVA_QUADRO_CAMERA, 64)))
        # analogico: direita = +x; para cima = -y (padrao SDL)
        dx = direita[0] * ux - frente[0] * uy
        dy = direita[1] * ux - frente[1] * uy
        metros = self.velocidade * escala * min(max(dt, 0.0), DT_MAX)
        novo_x, novo_y = fonte[0] + dx * metros, fonte[1] + dy * metros
        if math.hypot(novo_x - pos_p1[0], novo_y - pos_p1[1]) > DIST_P1_MAX:
            raise Parada("clone chegaria a mais de %d m do P1" % DIST_P1_MAX)
        agora = self.relogio()
        if metros <= 0 or (self._ultima is not None and agora - self._ultima < INTERVALO_PONTE_S):
            return 0.0  # volta atrasada ou passo nulo: pula esta escrita
        self._ultima = agora
        self.c.escrever_xy(self.pid, self.fonte, novo_x, novo_y)
        self.escritas += 1
        self.andado_m += metros
        return metros


class ControlePygame:
    """Le o primeiro controle do PC pelo SDL (pygame-ce)."""

    def __init__(self):
        os.environ.setdefault("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", "1")
        import pygame  # so na hora: os testes nao precisam dele
        self.pg = pygame
        pygame.init()
        pygame.joystick.init()
        if pygame.joystick.get_count() == 0:
            raise Recusa("nenhum controle ligado ao PC")
        self.j = pygame.joystick.Joystick(0)  # pygame-ce >= 2.4 ja inicia sozinho
        self.nome = self.j.get_name()

    def ler(self):
        self.pg.event.pump()
        lx, ly = self.j.get_axis(0), self.j.get_axis(1)
        botoes = self.j.get_numbuttons()
        sair = any(self.j.get_button(b) for b in (1, 6) if b < botoes)
        return lx, ly, sair

    def fechar(self):
        self.pg.quit()


def rodar(ponte, controle, duracao, dormir=time.sleep, relogio=time.monotonic, aviso=print):
    inicio = anterior = relogio()
    periodo = 1.0 / HZ
    while True:
        agora = relogio()
        if agora - inicio >= duracao:
            return "tempo_esgotado"
        lx, ly, sair = controle.ler()
        if sair:
            return "botao_sair"
        ponte.passo(lx, ly, agora - anterior)
        anterior = agora
        espera = periodo - (relogio() - agora)
        if espera > 0:
            dormir(espera)


def principal(argv=None):
    p = argparse.ArgumentParser(description="DualSense 2 no PC -> clone deslizando (GTA VI)")
    p.add_argument("--ps5", required=True, help="endereco do PS5 (nao e salvo)")
    p.add_argument("--duracao", type=float, default=120)
    p.add_argument("--velocidade", type=float, default=VEL_MAX)
    a = p.parse_args(argv)
    if not 5 <= a.duracao <= DURACAO_MAX or not 0.2 <= a.velocidade <= VEL_MAX:
        p.error("duracao 5..%d s e velocidade 0,2..%.1f m/s" % (DURACAO_MAX, VEL_MAX))

    registro = {"data": datetime.datetime.now().isoformat(timespec="seconds"),
                "campo": CAMPO_FONTE, "duracao_max_s": a.duracao}
    controle = ControlePygame()
    registro["controle"] = controle.nome
    print("Controle no PC:", controle.nome)
    cliente = ClienteEscritaPonte.conectar(a.ps5)
    ponte = None
    try:
        ponte = preparar(cliente)
        cliente.liberar(ponte.pid, ponte.fonte)
        ponte.velocidade = a.velocidade
        registro["clone"] = {"endereco": hex(ponte.clone),
                             "distancia_p1_m": round(ponte.dist_inicial, 2)}
        print("Pronto: mexa o analogico esquerdo do DualSense 2. Bolinha/Options ou Ctrl+C para parar.")
        registro["motivo_fim"] = rodar(ponte, controle, a.duracao)
        registro["resultado"] = "ok"
    except KeyboardInterrupt:
        registro["resultado"], registro["motivo_fim"] = "ok", "ctrl_c"
    except (Parada, Recusa, ErroPs5Debug, OSError) as erro:
        registro["resultado"], registro["motivo_fim"] = "parou", str(erro)
    finally:
        cliente.fechar()
        controle.fechar()
    if ponte is not None:
        registro.update({"passos": ponte.passos, "escritas": ponte.escritas,
                         "andado_m": round(ponte.andado_m, 2)})
    registro["escritas_cliente"] = cliente.escritas
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "ponte_clone_%s.json"
                        % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(registro, f, indent=1, ensure_ascii=False)
    for chave in ("resultado", "motivo_fim", "escritas", "andado_m"):
        if chave in registro:
            print("%s=%s" % (chave, registro[chave]))
    print("Log:", nome)
    return 0 if registro["resultado"] == "ok" else 2


if __name__ == "__main__":
    sys.exit(principal())
