"""Instalador reversivel do cheat P2 paralelo; requer modulo v6 ativo.

Encadeia o tick do v6 em outra pagina e restaura o destino anterior da chamada.
Este estagio so conta X do DS2; nao envia salto. Nao usar no PS5 sem aviso,
prontidao e consentimento especifico para alocar/escrever memoria.
"""
import argparse
import datetime
import json
import os
import struct
import sys
import time

PROJETO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PROJETO, "ferramentas"))
import gancho_caixa_v2 as cv2  # noqa: E402
import instalar_modulo_p2 as im  # noqa: E402
from gancho_contador_script import _rel32  # noqa: E402
from ps5debug_leitura import ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import Recusa, encontrar_jogo, localizar_eboot  # noqa: E402
from sondar_alocacao_script import avaliar  # noqa: E402

ELF_CHEAT = os.path.join(PROJETO, "cheat_paralelo", "build", "p2_cheat.elf")
AREA = im.AREA
D_TRAMPOLIM = im.D_TRAMPOLIM
D_TICK = im.D_TICK
D_TRAVA = im.D_TRAVA
D_MARCA = im.D_MARCA_T
D_ORIGINAL = AREA - 0x10
MARCA = b"LCOOPP2C"
VERSAO = 1
TAM_ESTADO = 88
C_LIGADO = 0x0C
C_BASE = 0x10
C_TICK_ANTIGO = 0x18
C_ESTADO_ANTIGO = 0x20
C_INDICE = 0x28
C_X_EVENTOS = 0x38
C_ALVO_VALIDO = 0x3C
C_CHAMADAS = 0x40


def imagem(elf, pagina, base, tick_antigo, estado_antigo, rel_antigo):
    """Monta pagina PIC e trampoline; sem PS5 (testavel localmente)."""
    if len(rel_antigo) != 4 or not pagina or pagina % 0x1000 or not base or not tick_antigo or not estado_antigo:
        raise Recusa("enderecos/layout invalidos")
    img = bytearray(AREA)
    for va, conteudo, tamanho in elf["cargas"]:
        if va + tamanho > D_TRAMPOLIM:
            raise Recusa("ELF nao cabe na arena")
        img[va:va + len(conteudo)] = conteudo
    for off, info, adendo in elf["relocs"]:
        if info & 0xFFFFFFFF != 8 or off + 8 > D_TRAMPOLIM:
            raise Recusa("relocacao nao suportada")
        struct.pack_into("<Q", img, off, pagina + adendo)
    g, tam = elf["simbolos"]["g_p2"]
    if (tam != TAM_ESTADO or g + tam > D_TRAMPOLIM or
            bytes(img[g:g + 8]) != MARCA or struct.unpack_from("<I", img, g + 8)[0] != VERSAO):
        raise Recusa("ELF do cheat nao confere")
    struct.pack_into("<QQQ", img, g + C_BASE, base, tick_antigo, estado_antigo)
    struct.pack_into("<I", img, g + C_INDICE, 1)
    t = D_TRAMPOLIM
    codigo = (b"\x57" + b"\xff\x15" + struct.pack("<i", D_TICK - (t + 7))
              + b"\x5f" + b"\xff\x25" + struct.pack("<i", D_TRAVA - (t + 14)))
    img[t:t + len(codigo)] = codigo
    img[t + len(codigo):D_TICK] = b"\xcc" * (D_TICK - t - len(codigo))
    struct.pack_into("<QQ", img, D_TICK, pagina + elf["simbolos"]["p2_tick"][0], base + cv2.RVA_TRAVA)
    img[D_MARCA:D_MARCA + 8] = MARCA
    img[D_ORIGINAL:D_ORIGINAL + 4] = rel_antigo
    return bytes(img), g


def estado_v6(c, pid, base, elf_v6):
    estado, pagina = im.estado_ponto(c, pid, base)
    if estado != "modulo_p2" or pagina is None:
        raise Recusa("modulo de movimento v6 nao esta instalado; nada alterado")
    g, tam = elf_v6["simbolos"]["g_p2"]
    if tam != im.TAM_CONTROLE or c.ler(pid, pagina + g, 12) != im.MARCA_MODULO + struct.pack("<I", im.VERSAO):
        raise Recusa("marca/layout do modulo de movimento nao confere")
    ligado, = struct.unpack("<I", c.ler(pid, pagina + g + im.C_LIGADO, 4))
    if ligado != 1:
        raise Recusa("modulo v6 nao esta ligado")
    tick, = struct.unpack("<Q", c.ler(pid, pagina + im.D_TICK, 8))
    if tick != pagina + elf_v6["simbolos"]["p2_tick"][0]:
        raise Recusa("tick anterior nao confere com o ELF v6")
    return pagina, tick, pagina + g


def instalar(c, pid, base, elf, elf_v6):
    """Escreve so na arena nova e nos 4 bytes de destino da chamada."""
    velho, tick_velho, estado_velho = estado_v6(c, pid, base, elf_v6)
    chamada = base + cv2.RVA_CHAMADA
    antes = c.ler(pid, chamada, 5)
    if cv2.destino_chamada(antes, chamada) != velho + im.D_TRAMPOLIM:
        raise Recusa("destino do gancho v6 mudou")
    rel_velho = antes[1:]
    nova_pagina = c.alocar(pid, AREA)
    situacao = avaliar(chamada, nova_pagina, c.mapas(pid), AREA)
    if not all(situacao.values()):
        raise Recusa("nova pagina fora de alcance/protecao; codigo intacto")
    conteudo, g = imagem(elf, nova_pagina, base, tick_velho, estado_velho, rel_velho)
    rel_novo = _rel32(chamada + 5, nova_pagina + D_TRAMPOLIM)
    c.preparar(chamada + 1, nova_pagina, (rel_velho, rel_novo), AREA)
    c.escrever(pid, nova_pagina, conteudo)
    if c.ler(pid, nova_pagina, AREA) != conteudo:
        raise Recusa("imagem nova nao conferiu; gancho anterior intacto")
    try:
        c.escrever(pid, chamada + 1, rel_novo)
        if c.ler(pid, chamada, 5) != b"\xe8" + rel_novo:
            raise Recusa("desvio novo nao conferiu")
        c.escrever(pid, nova_pagina + g + C_LIGADO, struct.pack("<I", 1))
    except BaseException:
        # Uma falha depois do desvio nao pode deixar o gancho apontando
        # para a pagina nova sem dados de restauracao no chamador.
        atual = c.ler(pid, chamada, 5)
        if atual == b"\xe8" + rel_novo:
            c.escrever(pid, chamada + 1, rel_velho)
            if c.ler(pid, chamada, 5) != antes:
                raise ErroPs5Debug("falha ao restaurar o gancho v6 apos erro")
        elif atual != antes:
            raise ErroPs5Debug("gancho mudou durante falha; restauracao incerta")
        raise
    return nova_pagina, g, rel_velho, rel_novo


def restaurar(c, pid, base, pagina, g, rel_velho, rel_novo):
    chamada = base + cv2.RVA_CHAMADA
    atual = c.ler(pid, chamada, 5)
    if atual == b"\xe8" + rel_novo:
        c.escrever(pid, chamada + 1, rel_velho)
        if c.ler(pid, chamada, 5) != b"\xe8" + rel_velho:
            raise ErroPs5Debug("restauracao do v6 nao conferiu")
        c.escrever(pid, pagina + g + C_LIGADO, struct.pack("<I", 0))
        return "v6_restaurado"
    return "gancho_mudou; nao_escrevi_no_codigo"


def principal(argv=None, dormir=time.sleep, relogio=time.monotonic):
    p = argparse.ArgumentParser(description="Cheat P2 paralelo; estagio de observacao")
    p.add_argument("--ps5", help="IP atual, nunca salvo")
    p.add_argument("--elf", default=ELF_CHEAT)
    p.add_argument("--elf-v6", default=im.ELF_PADRAO)
    p.add_argument("--segundos", type=float, default=30)
    p.add_argument("--executar", action="store_true", help="aloca/escreve memoria; requer consentimento especifico")
    a = p.parse_args(argv)
    if not a.executar:
        print("Sem --executar: nenhuma conexao ou escrita.")
        return 0
    if not a.ps5 or not 5 <= a.segundos <= 120:
        p.error("--ps5 e --segundos 5..120 obrigatorios para executar")
    with open(a.elf, "rb") as f:
        elf = im.ler_elf(f.read())
    with open(a.elf_v6, "rb") as f:
        elf_v6 = im.ler_elf(f.read())
    c, dados = None, None
    reg = {"data": datetime.datetime.now().isoformat(timespec="seconds"), "versao_cheat": VERSAO}
    try:
        c = cv2.ClienteCaixa2.conectar(a.ps5, tempo=15)
        pid, _ = encontrar_jogo(c)
        if c.info(pid)["titulo"] != "PPSA38500":
            raise Recusa("titulo inesperado")
        base, _ = localizar_eboot(c.mapas(pid))
        dados = (pid, base, *instalar(c, pid, base, elf, elf_v6))
        _, _, pagina, g, _, _ = dados
        anterior = 0
        fim = relogio() + a.segundos
        while relogio() < fim:
            bruto = c.ler(pid, pagina + g, TAM_ESTADO)
            eventos, valido = struct.unpack_from("<II", bruto, C_X_EVENTOS)
            if eventos != anterior:
                print("X do DS2: %d evento(s), clone valido=%s" % (eventos, bool(valido)))
                anterior = eventos
            dormir(0.2)
        reg.update(resultado="ok", x_eventos=anterior)
    except (Recusa, ErroPs5Debug, OSError, KeyboardInterrupt) as exc:
        reg.update(resultado="parou", motivo=type(exc).__name__ + ": " + str(exc))
    finally:
        if dados is not None and c is not None:
            pid, base, pagina, g, rel_velho, rel_novo = dados
            try:
                reg["restauracao"] = restaurar(c, pid, base, pagina, g, rel_velho, rel_novo)
            except (ErroPs5Debug, OSError) as exc:
                reg["ATENCAO"] = "nao confirmei restauracao: " + str(exc)
        if c is not None:
            c.fechar()
        pasta = os.path.join(PROJETO, "logs")
        os.makedirs(pasta, exist_ok=True)
        nome = os.path.join(pasta, "cheat_paralelo_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
        with open(nome, "w", encoding="utf-8") as f:
            json.dump(reg, f, indent=1, ensure_ascii=False)
        print("resultado=%s restauracao=%s | log=%s" % (reg.get("resultado"), reg.get("restauracao"), nome))
    return 0 if reg.get("resultado") == "ok" and reg.get("restauracao") == "v6_restaurado" else 2


if __name__ == "__main__":
    raise SystemExit(principal())
