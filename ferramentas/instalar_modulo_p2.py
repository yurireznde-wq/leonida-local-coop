"""Instala o MODULO P2 dentro do GTA VI (como o Leonida Menu instala o dele).

Sem nenhum comando de depurador e sem pausar o jogo. Passos (com --executar):
  1. acha o jogo, o eboot e o Leonida Menu (so leitura); le os clones/segurancas
     da tabela do menu (ate 8 candidatos);
  2. aloca DUAS paginas (8 KB) no jogo e grava nelas a imagem de modulo_p2/build/p2_modulo.elf
     (PT_LOAD + relocacoes RELATIVE) e um trampolim em +0x1FC0:
         push rdi; call [p2_tick]; pop rdi; jmp [trava]
     confere relendo;
  3. troca SO os 4 bytes do destino de `call trava` no tratador de
     GET_ENTITY_COORDS (RVA 0x6B5D311) para o trampolim; confere;
  4. calibra o relogio (rdtsc) lendo a telemetria do modulo em 2 instantes;
  5. liga (ligado=1) e acompanha a telemetria; o proprio modulo le o DualSense 2,
     escolhe o clone mais proximo valido e manda IR_RETO_ATE_PONTO;
  6. no fim (tempo, Ctrl+C, erro do modulo): ligado=0, espera o "parar",
     regrava os 4 bytes originais e confere. A pagina fica alocada (inofensiva).
--listar: so le (estado do ponto do gancho, alvos do menu, reserva, controle 1, camera).
ESTADO: so emulado/simulado no PC. Nunca rodou no PS5.
"""
import argparse
import datetime
import json
import os
import socket
import struct
import time

import catalogo_comandos as cc
import comandos_movimento as cm
import gancho_caixa_v2 as cv2
import menu_leonida_tabelas as mt
from gancho_contador_script import _rel32
from ps5debug_leitura import ClienteLeitura, ErroPs5Debug
from sonda_leitura_p1 import RVA_QUADRO_CAMERA, Recusa, encontrar_jogo, localizar_eboot
from sondar_alocacao_script import PAGINA, avaliar

PASTA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ELF_PADRAO = os.path.join(PASTA, "modulo_p2", "build", "p2_modulo.elf")

RVA_CONTROLES = 0xE063630
PASSO_CONTROLE = 0x5C0

MARCA_MODULO = b"LCOOPP2M"
MARCA_TRAMPOLIM = b"LCOOPP2T"
VERSAO = 7                           # v7: X do DS2 -> TASK_JUMP no clone (v6 em backups/modulo_p2_v6_20261204)
AREA = 2 * PAGINA                    # imagem do modulo + trampolim no fim
D_TRAMPOLIM = AREA - 0x40            # push rdi; call [D_TICK]; pop rdi; jmp [D_TRAVA] (14 bytes)
D_TICK = AREA - 0x28
D_TRAVA = AREA - 0x20
D_MARCA_T = AREA - 0x18

# campos de g_p2 (espelho de `Controle` em modulo_p2/p2_modulo.c)
TAM_CONTROLE = 0x210
C_PEDIDO, C_PEDIDO_N, C_PEDIDOS_FEITOS, C_PEDIDO_ARGS = 0x160, 0x164, 0x174, 0x178
C_PEDIDO_RET, C_PEDIDO_MOTIVO = 0x1F8, 0x208
C_MASCARA_PULAR, C_PULOS = 0x14C, 0x20C                          # v7
MOTIVOS = {1: "comando fora do codigo", 2: "reserva de tarefas sem folga", 3: "carro/alvo ausente",
           4: "argumentos invalidos"}
C_MASCARA_CARRO, C_NO_CARRO = 0x150, 0x154                       # + entradas 0x158, saidas 0x15C
C_TABELA, C_PASSO, C_NTAB, C_PROCURANDO = 0x128, 0x138, 0x140, 0x144
C_MASCARA, C_BOTOES = 0x118, 0x11C
C_TRAVADO = 0x120
C_LIGADO, C_BASE, C_TSC = 0x0C, 0x10, 0x18
C_INDICE, C_INVERTER, C_HZ, C_ERRO = 0x20, 0x24, 0x28, 0x2C
C_NCAND, C_ESCOLHIDO, C_CAND, C_PED = 0x30, 0x34, 0x38, 0xB8
C_TELEMETRIA = 0xC8
MAX_CANDIDATOS = 8
ERROS = {0: "nenhum", 1: "clone sumiu", 2: "clone passou de 300 m do P1",
         3: "reserva de tarefas sem folga", 4: "P1 invalido",
         5: "nenhum clone do menu a 0,3-40 m do P1"}

TSC_MIN, TSC_MAX = 1e8, 1e10
CALIBRAR_S = 2.0
DURACAO_MAX = 1800
PARADO_S = 3.0
ARQUIVO_PEDIDO = os.path.join(PASTA, "logs", "PEDIDO_COMANDO.json")   # caixa de teste (ver catalogo_comandos.py)
ARQUIVO_RESULTADO = os.path.join(PASTA, "logs", "RESULTADO_COMANDO.json")
ESPERA_PEDIDO_S = 3.0
ARQUIVO_PARAR = os.path.join(PASTA, "logs", "PARAR_MODULO_P2")   # criar este arquivo encerra a sessao com restauracao


# ------------------------------------------------------------------ imagem
def ler_elf(dados):
    """PT_LOADs, relocacoes e simbolos de uma ET_DYN x86-64 ligada em 0."""
    if dados[:4] != b"\x7fELF" or dados[4] != 2 or dados[5] != 1:
        raise Recusa("modulo nao e ELF64 little-endian")
    tipo, maquina = struct.unpack_from("<HH", dados, 0x10)
    if tipo != 3 or maquina != 62:
        raise Recusa("modulo nao e ET_DYN x86-64")
    phoff, shoff = struct.unpack_from("<QQ", dados, 0x20)
    phnum, = struct.unpack_from("<H", dados, 0x38)
    shentsize, shnum = struct.unpack_from("<HH", dados, 0x3A)
    cargas = []
    for i in range(phnum):
        t, _, off, va, _, fsz, msz, _ = struct.unpack_from("<IIQQQQQQ", dados, phoff + i * 56)
        if t == 1:
            cargas.append((va, dados[off:off + fsz], msz))
    secoes = [struct.unpack_from("<IIQQQQIIQQ", dados, shoff + i * shentsize) for i in range(shnum)]
    relocs, simbolos = [], {}
    for _, st, _, _, off, tam, link, _, _, ent in secoes:
        if st == 4:                                           # SHT_RELA
            for k in range(tam // 24):
                relocs.append(struct.unpack_from("<QQq", dados, off + k * 24))
        elif st in (2, 11) and ent:                           # SHT_SYMTAB / SHT_DYNSYM
            stroff = secoes[link][4]
            for k in range(1, tam // ent):
                nome_i, _, _, _, valor, tamanho = struct.unpack_from("<IBBHQQ", dados, off + k * ent)
                fim = dados.index(b"\0", stroff + nome_i)
                simbolos[dados[stroff + nome_i:fim].decode()] = (valor, tamanho)
    for s in ("p2_tick", "g_p2"):
        if s not in simbolos:
            raise Recusa("simbolo %s ausente no modulo" % s)
    return {"cargas": cargas, "relocs": relocs, "simbolos": simbolos}


def montar_pagina(elf, pagina, base, candidatos, indice=1, inverter_y=False, hz=20, botao_disparar=0,
                  tabelas=(), botao_carro=0x10, botao_pular=0x40):
    if pagina <= 0 or pagina % PAGINA or base <= 0:
        raise Recusa("enderecos invalidos")
    if not 1 <= len(candidatos) <= MAX_CANDIDATOS or any(len(h) != 16 or not any(h) for h in candidatos):
        raise Recusa("candidatos invalidos")
    if (not 0 <= indice <= 3 or not 5 <= hz <= 60 or not 0 <= botao_disparar <= 0xFFFFFFFF
            or not 0 <= botao_carro <= 0xFFFFFFFF or not 0 <= botao_pular <= 0xFFFFFFFF):
        raise Recusa("indice 0..3, hz 5..60, botao 32 bits")
    img = bytearray(AREA)
    for va, conteudo, msz in elf["cargas"]:
        if va + msz > D_TRAMPOLIM:
            raise Recusa("modulo nao cabe na area (0x%x)" % (va + msz))
        img[va:va + len(conteudo)] = conteudo
    for desl, info, adendo in elf["relocs"]:
        if info & 0xFFFFFFFF != 8 or desl + 8 > D_TRAMPOLIM:
            raise Recusa("relocacao nao suportada no modulo")
        struct.pack_into("<Q", img, desl, pagina + adendo)
    g, tam = elf["simbolos"]["g_p2"]
    if tam != TAM_CONTROLE or bytes(img[g:g + 8]) != MARCA_MODULO or struct.unpack_from("<I", img, g + 8)[0] != VERSAO:
        raise Recusa("layout do modulo diferente do esperado (recompilar/atualizar o instalador)")
    struct.pack_into("<IQQ", img, g + C_LIGADO, 0, base, 0)
    struct.pack_into("<IiIIIi", img, g + C_INDICE, indice, int(bool(inverter_y)), hz, 0, len(candidatos), -1)
    struct.pack_into("<I", img, g + C_MASCARA, botao_disparar)
    struct.pack_into("<I", img, g + C_MASCARA_CARRO, botao_carro)
    struct.pack_into("<I", img, g + C_MASCARA_PULAR, botao_pular)
    struct.pack_into("<QQIII", img, g + C_TABELA, *_tabelas(tabelas))
    for i, h in enumerate(candidatos):
        img[g + C_CAND + 16 * i:g + C_CAND + 16 * (i + 1)] = h
    t = D_TRAMPOLIM
    codigo = (b"\x57" + b"\xff\x15" + struct.pack("<i", D_TICK - (t + 7))
              + b"\x5f" + b"\xff\x25" + struct.pack("<i", D_TRAVA - (t + 14)))
    img[t:t + len(codigo)] = codigo
    img[t + len(codigo):D_TICK] = b"\xcc" * (D_TICK - t - len(codigo))
    struct.pack_into("<QQ", img, D_TICK, pagina + elf["simbolos"]["p2_tick"][0], base + cv2.RVA_TRAVA)
    img[D_MARCA_T:D_MARCA_T + 8] = MARCA_TRAMPOLIM
    return bytes(img), g


def _tabelas(tabelas):
    """[(endereco, passo)] ate 2 -> (tab0, tab1, passo0, passo1, n)."""
    t = list(tabelas)[:2] + [(0, 0)] * (2 - len(list(tabelas)[:2]))
    return t[0][0], t[1][0], t[0][1], t[1][1], (mt.N_ENTRADAS if any(e for e, _ in t) else 0)


def ler_telemetria(bruto):
    ligado, = struct.unpack_from("<I", bruto, C_LIGADO)
    erro, ncand, escolhido = struct.unpack_from("<IIi", bruto, C_ERRO)
    chamadas, tiques, comandos, sem_folga, ultimo_tsc = struct.unpack_from("<5Q", bruto, C_TELEMETRIA)
    lx, ly, px, py, pz, dx, dy, dz, vel, dist = struct.unpack_from("<10f", bruto, C_TELEMETRIA + 40)
    botoes, = struct.unpack_from("<I", bruto, C_BOTOES)
    travado, travado_agora = struct.unpack_from("<II", bruto, C_TRAVADO)
    procurando, trocas = struct.unpack_from("<II", bruto, C_PROCURANDO)
    no_carro, entradas, saidas = struct.unpack_from("<III", bruto, C_NO_CARRO)
    pedidos_feitos, = struct.unpack_from("<I", bruto, C_PEDIDOS_FEITOS)
    pulos, = struct.unpack_from("<I", bruto, C_PULOS)
    return {"ligado": ligado, "pedidos_feitos": pedidos_feitos, "pulos": pulos, "no_carro": no_carro, "entradas_carro": entradas, "saidas_carro": saidas, "botoes": "0x%08x" % botoes, "travado": travado, "travado_agora": travado_agora,
            "procurando": procurando, "trocas": trocas, "erro": erro, "erro_texto": ERROS.get(erro, "?"), "escolhido": escolhido,
            "chamadas": chamadas, "tiques": tiques, "comandos": comandos, "sem_folga": sem_folga,
            "ultimo_tsc": ultimo_tsc, "analogico": (round(lx, 2), round(ly, 2)),
            "pos": (round(px, 2), round(py, 2), round(pz, 2)), "destino": (round(dx, 2), round(dy, 2)),
            "vel": vel, "dist_p1_m": round(dist, 1)}


# ------------------------------------------------------------------ PS5
class Modulo:
    def __init__(self, c, pid, base, pagina, g):
        self.c, self.pid, self.base, self.pagina, self.g = c, pid, base, pagina, g

    def ler(self):
        return self.c.ler(self.pid, self.pagina + self.g, TAM_CONTROLE)

    def telemetria(self):
        return ler_telemetria(self.ler())

    def gravar(self, campo, dados):
        self.c.escrever(self.pid, self.pagina + self.g + campo, dados)

    def configurar(self, candidatos, tabelas=(), botao_carro=0x10, botao_pular=0x40):
        """Modulo ja instalado (sessao anterior): desliga, troca candidatos e tabelas, zera erro."""
        self.gravar(C_LIGADO, struct.pack("<I", 0))
        self.gravar(C_MASCARA_CARRO, struct.pack("<I", botao_carro))
        self.gravar(C_MASCARA_PULAR, struct.pack("<I", botao_pular))
        self.gravar(C_TABELA, struct.pack("<QQIII", *_tabelas(tabelas)))
        cand = b"".join(candidatos).ljust(16 * MAX_CANDIDATOS, b"\0")
        self.gravar(C_CAND, cand)
        self.gravar(C_ERRO, struct.pack("<IIi", 0, len(candidatos), -1))

    def calibrar(self, dormir, relogio, segundos=CALIBRAR_S):
        # a 1a amostra so vale depois de o gancho ja ter sido chamado (ultimo_tsc != 0)
        for _ in range(int(segundos / 0.5) + 1):
            t0, a = relogio(), self.telemetria()
            if a["chamadas"]:
                break
            dormir(0.5)
        else:
            raise Recusa("ninguem chamou o gancho em %.0f s (scripts parados?)" % segundos)
        dormir(segundos)
        t1, b = relogio(), self.telemetria()
        if b["chamadas"] <= a["chamadas"]:
            raise Recusa("ninguem chamou o gancho em %.0f s (scripts parados?)" % segundos)
        tsc = (b["ultimo_tsc"] - a["ultimo_tsc"]) / (t1 - t0)
        if not TSC_MIN < tsc < TSC_MAX:
            raise Recusa("relogio do PS5 fora do esperado (%.3g/s)" % tsc)
        self.gravar(C_TSC, struct.pack("<Q", int(tsc)))
        return tsc, (b["chamadas"] - a["chamadas"]) / (t1 - t0)

    def pedir(self, rva, n, preencher, args, dormir, espera=ESPERA_PEDIDO_S):
        """Caixa de teste: grava o pedido e espera o modulo executar no proximo tique."""
        self.gravar(C_PEDIDO, struct.pack("<I", 0))
        self.gravar(C_PEDIDO_N, struct.pack("<IQI", n, rva, preencher))
        self.gravar(C_PEDIDO_ARGS, args)
        self.gravar(C_PEDIDO, struct.pack("<I", 1))
        for _ in range(int(espera / 0.1)):
            dormir(0.1)
            bruto = self.ler()
            estado, = struct.unpack_from("<I", bruto, C_PEDIDO)
            if estado == 2:
                return "feito", bruto[C_PEDIDO_RET:C_PEDIDO_RET + 16].hex()
            if estado == 3:
                motivo, = struct.unpack_from("<I", bruto, C_PEDIDO_MOTIVO)
                return "recusado", MOTIVOS.get(motivo, str(motivo))
        self.gravar(C_PEDIDO, struct.pack("<I", 0))
        return "nao_executado", "modulo nao pegou em %.0f s (sem clone? pausa?)" % espera

    def ligar(self):
        self.gravar(C_LIGADO, struct.pack("<I", 1))

    def desligar(self):
        self.gravar(C_LIGADO, struct.pack("<I", 0))


def estado_ponto(c, pid, base):
    chamada = base + cv2.RVA_CHAMADA
    destino = cv2.destino_chamada(c.ler(pid, chamada, 5), chamada)
    if destino == base + cv2.RVA_TRAVA:
        return "original", None
    if destino is None:
        return "desconhecido", None
    pagina = destino - D_TRAMPOLIM
    if pagina % PAGINA == 0 and c.ler(pid, pagina + D_MARCA_T, 8) == MARCA_TRAMPOLIM:
        return "modulo_p2", pagina
    if destino % PAGINA == 0 and c.ler(pid, destino + cv2.cx.D_MARCA, 8) == cv2.MARCA:
        return "caixa_v2", destino
    return "desviado", None


def restaurar_antigo(c, pid, base, reg, dormir):
    """Modulo de qualquer versao que ficou instalado (sessao caiu): ligado=0 e 4 bytes originais."""
    chamada = base + cv2.RVA_CHAMADA
    original = _rel32(chamada + 5, base + cv2.RVA_TRAVA)
    estado, pagina = estado_ponto(c, pid, base)
    reg["ponto_gancho"] = estado
    if estado == "original":
        return "ja_estava_original"
    if estado != "modulo_p2":
        raise Recusa("ponto do gancho em uso (%s): nao mexer" % estado)
    g = c.ler(pid, pagina, D_TRAMPOLIM).find(MARCA_MODULO)
    if g < 0:
        raise Recusa("marca do modulo nao achada na area: nao mexer")
    reg["versao_antiga"] = struct.unpack("<I", c.ler(pid, pagina + g + 8, 4))[0]
    c.preparar(chamada + 1, pagina, (original,), AREA)
    c.escrever(pid, pagina + g + C_LIGADO, struct.pack("<I", 0))
    dormir(0.6)                                   # o modulo manda "parar" no proximo tique
    cv2.desinstalar(c, pid, base, original, reg)
    return "restaurado"


def instalar_ou_achar(c, pid, base, elf, candidatos, opcoes, reg):
    """-> (Modulo, original). Uma escrita da pagina + UMA escrita de 4 bytes."""
    chamada = base + cv2.RVA_CHAMADA
    original = _rel32(chamada + 5, base + cv2.RVA_TRAVA)
    estado, pagina = estado_ponto(c, pid, base)
    reg["ponto_gancho"] = estado
    if estado == "modulo_p2":
        g = elf["simbolos"]["g_p2"][0]
        if c.ler(pid, pagina + g, 12) != MARCA_MODULO + struct.pack("<I", VERSAO):
            raise Recusa("modulo instalado e de outra versao: nao mexer")
        c.preparar(chamada + 1, pagina, (original,), AREA)
        m = Modulo(c, pid, base, pagina, g)
        m.configurar(candidatos, opcoes.get("tabelas", ()), opcoes.get("botao_carro", 0x10),
                     opcoes.get("botao_pular", 0x40))
        reg["modulo"] = "ja_instalado"
        return m, original
    if estado != "original":
        raise Recusa("ponto do gancho em uso (%s): nao mexer" % estado)
    pagina = c.alocar(pid, AREA)
    situacao = avaliar(chamada, pagina, c.mapas(pid), AREA)
    reg["pagina"] = situacao
    if not all(situacao.values()):
        raise Recusa("pagina nao serve; codigo intacto")
    conteudo, g = montar_pagina(elf, pagina, base, candidatos, **opcoes)
    novo = _rel32(chamada + 5, pagina + D_TRAMPOLIM)
    c.preparar(chamada + 1, pagina, (novo, original), AREA)
    c.escrever(pid, pagina, conteudo)
    if c.ler(pid, pagina, AREA) != conteudo:
        raise Recusa("imagem nao conferiu; codigo intacto")
    c.escrever(pid, chamada + 1, novo)
    if c.ler(pid, chamada, 5) != b"\xe8" + novo:
        c.escrever(pid, chamada + 1, original)
        raise Recusa("desvio nao conferiu; original regravado")
    reg["modulo"] = "instalado"
    return Modulo(c, pid, base, pagina, g), original


def acompanhar(m, duracao, dormir, relogio, aviso=None):
    aviso = aviso or (lambda *x: print(*x))
    inicio = ultimo_mov = relogio()
    anterior = m.telemetria()
    m.travas = []
    m.pedidos = []
    if os.path.exists(ARQUIVO_PEDIDO):          # pedido velho de outra sessao: nao executar
        os.remove(ARQUIVO_PEDIDO)
    pausado = False
    while True:
        dormir(0.5)
        t = m.telemetria()
        agora = relogio()
        if t["chamadas"] != anterior["chamadas"]:
            ultimo_mov = agora
            if pausado:
                aviso("jogo voltou a chamar o modulo")
                pausado = False
        if t["comandos"] != anterior["comandos"] or t["analogico"] != anterior["analogico"]:
            aviso("%5.0fs analogico %s  pos %s  dist_P1 %s m  comandos %d" % (
                agora - inicio, t["analogico"], t["pos"], t["dist_p1_m"], t["comandos"]))
        if t["travado_agora"] and not anterior["travado_agora"]:
            aviso("%5.0fs ATENCAO: clone parou de obedecer (tarefas indo, posicao parada)" % (agora - inicio))
            m.travas.append(round(agora - inicio))
        if anterior["travado_agora"] and not t["travado_agora"]:
            aviso("%5.0fs clone voltou a obedecer" % (agora - inicio))
        if t["procurando"] and not anterior["procurando"]:
            aviso("%5.0fs P2 ESPERANDO: crie um clone perto do P1 no Leonida (ou volte ate o clone)" % (agora - inicio))
        if t["entradas_carro"] > anterior["entradas_carro"]:
            aviso("%5.0fs Triangulo: clone colocado no carro do P1 (no_carro=%d)" % (agora - inicio, t["no_carro"]))
        if t["saidas_carro"] > anterior["saidas_carro"]:
            aviso("%5.0fs Triangulo: clone mandado sair do carro" % (agora - inicio))
        if t["pulos"] > anterior["pulos"]:
            aviso("%5.0fs X: clone mandado pular (TASK_JUMP, pulos=%d)" % (agora - inicio, t["pulos"]))
        if t["trocas"] > anterior["trocas"] and not t["procurando"]:
            aviso("%5.0fs P2 assumiu um clone perto do P1" % (agora - inicio))
        if os.path.exists(ARQUIVO_PEDIDO):
            m.pedidos.append(atender_pedido(m, t, dormir, agora - inicio, aviso))
        anterior = t
        if not t["ligado"]:
            return "modulo_desligou: " + t["erro_texto"], t
        if agora - ultimo_mov > PARADO_S and not pausado:
            # mapa/pausa/carregamento: o modulo so fica parado; a sessao continua
            aviso("jogo nao esta chamando o modulo (pausa/mapa?): esperando")
            pausado = True
        if agora - inicio >= duracao:
            return "tempo", t
        if os.path.exists(ARQUIVO_PARAR):
            os.remove(ARQUIVO_PARAR)
            return "pedido_de_parada", t


def atender_pedido(m, t, dormir, quando, aviso):
    try:
        pedido = cc.ler_arquivo(ARQUIVO_PEDIDO)
    except (OSError, ValueError) as exc:
        pedido = {"erro_leitura": str(exc)}
    finally:
        os.remove(ARQUIVO_PEDIDO)
    rotulo = str(pedido.get("rotulo", ""))[:60]
    try:
        rva, n, pre, args = cc.montar(pedido, t["pos"])
    except cc.PedidoInvalido as exc:
        aviso("%5.0fs PEDIDO %s RECUSADO NO PC: %s" % (quando, rotulo, exc))
        saida = {"t": round(quando), "rotulo": rotulo, "resultado": "recusado_no_pc", "detalhe": str(exc)}
        avisar_resultado(saida)
        return saida
    aviso("%5.0fs enviando %s ..." % (quando, rotulo))     # se o jogo cair, a ultima linha diz qual foi
    resultado, detalhe = m.pedir(rva, n, pre, args, dormir)
    aviso("%5.0fs PEDIDO %s 0x%X: %s (%s)" % (quando, rotulo, rva, resultado, detalhe))
    saida = {"t": round(quando), "rotulo": rotulo, "rva": "0x%X" % rva, "n": n, "args": pedido.get("args"),
             "resultado": resultado, "detalhe": detalhe}
    avisar_resultado(saida)
    return saida


def avisar_resultado(saida):
    """ultimo resultado para o painel do celular (ferramentas/painel_comandos.py)."""
    try:
        tmp = ARQUIVO_RESULTADO + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(saida, f, ensure_ascii=False, default=str)
        os.replace(tmp, ARQUIVO_RESULTADO)
    except OSError:
        pass


def principal(argv=None, dormir=None, relogio=None):
    dormir = dormir or (lambda s: time.sleep(s))
    relogio = relogio or (lambda: time.monotonic())
    p = argparse.ArgumentParser(description="Modulo P2 dentro do jogo (sem depurador)")
    p.add_argument("--ps5", required=True, help="endereco atual do PS5; nao e gravado")
    p.add_argument("--loader", required=True, help="LeonidaLoader .elf (so lido, para achar as tabelas)")
    p.add_argument("--elf", default=ELF_PADRAO)
    p.add_argument("--tipo", choices=sorted(mt.TABELAS))
    p.add_argument("--indice-controle", type=int, default=1)
    p.add_argument("--inverter-y", action="store_true")
    p.add_argument("--hz", type=int, default=20)
    p.add_argument("--botao-disparar", type=lambda v: int(v, 0), default=0,
                   help="mascara do botao em +0x30 do controle (0 = desligado, padrao: o analogico todo ja corre rapido e trocar para disparar faz o clone parar e recomecar; 0x40 = X do DS2, medido ao vivo)")
    p.add_argument("--botao-carro", type=lambda v: int(v, 0), default=0x10,
                   help="mascara do botao que poe o clone no carro do P1 / tira dele (padrao 0x10 = Triangulo do DS2, medido ao vivo; 0 = desligado)")
    p.add_argument("--botao-pular", type=lambda v: int(v, 0), default=0x40,
                   help="mascara do botao que faz o clone pular (TASK_JUMP 0x6D1A130; padrao 0x40 = X do DS2; "
                        "no PS5 o clone pulou correndo; 0 = desligado)")
    p.add_argument("--duracao", type=float, default=120)
    p.add_argument("--listar", action="store_true", help="so le")
    p.add_argument("--executar", action="store_true", help="obrigatorio fora de --listar")
    p.add_argument("--restaurar", action="store_true",
                   help="so desliga um modulo que ficou instalado (sessao caiu) e regrava os 4 bytes originais")
    a = p.parse_args(argv)
    if not 5 <= a.duracao <= DURACAO_MAX:
        p.error("duracao 5..%d s" % DURACAO_MAX)
    if a.restaurar and not a.executar:
        print("--restaurar exige --executar (e uma escrita).")
        return 2
    if not (a.listar or a.executar):
        print("Sem --listar/--executar: nenhuma conexao.")
        return 2
    with open(a.loader, "rb") as f:
        menu = mt.extrair_menu(f.read())
    with open(a.elf, "rb") as f:
        elf = ler_elf(f.read())
    reg = {"data": datetime.datetime.now().isoformat(timespec="seconds"),
           "modo": "listar" if a.listar else "modulo"}
    c = m = original = pid = base = None
    try:
        c = (ClienteLeitura if a.listar else cv2.ClienteCaixa2).conectar(a.ps5, tempo=15.0)
        pid, _ = encontrar_jogo(c)
        if c.info(pid)["titulo"] != "PPSA38500":
            raise Recusa("titulo inesperado")
        mapas = c.mapas(pid)
        base, _ = localizar_eboot(mapas)
        base_menu = mt.achar_base(c, pid, mapas, menu)
        alvos = [x for x in mt.ler_alvos(c, pid, base_menu, menu) if not a.tipo or x["tipo"] == a.tipo]
        reg["alvos_no_menu"] = {t: sum(1 for x in alvos if x["tipo"] == t) for t in mt.TABELAS}
        folga, usados, cap = cm.reserva_de_tarefas(c, pid, base)
        reg["reserva_tarefas"] = {"usados": usados, "capacidade": cap, "folga": folga}
        reg["ponto_gancho"] = estado_ponto(c, pid, base)[0]
        if a.restaurar:
            reg["modo"] = "restaurar"
            reg["motivo_fim"] = restaurar_antigo(c, pid, base, reg, dormir)
            reg["resultado"] = "ok"
            return 0
        if a.listar:
            # ~3 s de amostras: segurar o analogico do DS2 PARA CIMA mostra o sinal do eixo y
            print("Lendo os 4 controles por ~8 s: segure o analogico esquerdo do DS2 PARA CIMA.")
            amostras, maior = [], [[0.0, 0.0] for _ in range(4)]
            for _ in range(25):
                todos = c.ler(pid, base + RVA_CONTROLES, 4 * PASSO_CONTROLE)
                linha = []
                for i in range(4):
                    x, y = struct.unpack_from("<2f", todos, i * PASSO_CONTROLE + 0x38)
                    linha.append([round(x, 3), round(y, 3)])
                    if abs(x) + abs(y) > abs(maior[i][0]) + abs(maior[i][1]):
                        maior[i] = [round(x, 3), round(y, 3)]
                amostras.append(linha[a.indice_controle] + ["0x%08x" % struct.unpack_from(
                    "<I", todos, a.indice_controle * PASSO_CONTROLE + 0x30)[0]])
                dormir(0.3)
            reg["controle"] = {"analogico": amostras[-1][:2], "botoes": amostras[-1][2], "amostras": amostras,
                               "maior_desvio_por_controle": maior}
            cam = struct.unpack("<16f", c.ler(pid, base + RVA_QUADRO_CAMERA, 64))
            reg["camera_frente"] = [round(v, 2) for v in cam[4:7]]
            reg["resultado"] = "ok"
            return 0
        if not alvos:
            raise Recusa("nenhum clone/seguranca na tabela do menu")
        candidatos = [x["handle"] for x in alvos][:MAX_CANDIDATOS]
        tabelas = [(base_menu + menu["tabelas"][t], mt.TABELAS[t][1])
                   for t in ("clone", "seguranca") if not a.tipo or a.tipo == t]
        opcoes = {"indice": a.indice_controle, "inverter_y": a.inverter_y, "hz": a.hz,
                  "botao_disparar": a.botao_disparar, "botao_carro": a.botao_carro,
                  "botao_pular": a.botao_pular, "tabelas": tabelas}
        m, original = instalar_ou_achar(c, pid, base, elf, candidatos, opcoes, reg)
        tsc, chamadas_s = m.calibrar(dormir, relogio)
        reg["calibragem"] = {"tsc_por_s": round(tsc), "chamadas_por_s": round(chamadas_s, 1)}
        m.ligar()
        print("Ligado: mexa o analogico esquerdo do DualSense 2. Ctrl+C para parar.")
        reg["motivo_fim"], reg["telemetria"] = acompanhar(m, a.duracao, dormir, relogio)
        reg["clone_parou_de_obedecer_em_s"] = m.travas
        reg["comandos_testados"] = m.pedidos
        reg["resultado"] = "ok" if reg["motivo_fim"] in ("tempo", "pedido_de_parada") else "parou"
    except KeyboardInterrupt:
        reg.update(resultado="ok", motivo_fim="ctrl_c")
    except (Recusa, ErroPs5Debug, OSError, socket.timeout) as exc:
        reg.update(resultado="parou", motivo="%s: %s" % (type(exc).__name__, exc))
    finally:
        if m is not None:
            try:
                m.desligar()
                dormir(0.6)                         # o modulo manda "parar" no proximo tique
                reg["telemetria_final"] = m.telemetria()
            except Exception as exc2:  # noqa: BLE001
                reg["aviso_desligar"] = str(exc2)
        if original is not None and not reg.get("restaurado"):
            try:
                cv2.desinstalar(c, pid, base, original, reg)
            except Exception as exc2:  # noqa: BLE001
                reg["ATENCAO"] = "gancho do modulo pode estar ativo (%s): rodar de novo ou fechar o jogo" % exc2
        if c is not None:
            c.fechar()
        _gravar(reg)
    return 0 if reg.get("resultado") == "ok" else 2


def _gravar(reg):
    pasta = os.path.join(PASTA, "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "modulo_p2_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=1, ensure_ascii=False, default=str)
    for k, v in reg.items():
        print("%s: %s" % (k, v))
    print("Log:", nome)


if __name__ == "__main__":
    raise SystemExit(principal())
