"""Instala a caixa de correio (passo 2), faz chamadas de teste e (padrao) desinstala.

ALTERA CODIGO DO JOGO NA MEMORIA e EXECUTA comandos do jogo. So com aviso e
"pronto" do usuario. Teste padrao: PLAYER_PED_ID e GET_ENTITY_COORDS(P1),
dois comandos que so leem. `--manter` deixa a caixa instalada (desfazer depois
com `--restaurar`). O endereco do PS5 e passado na hora e nunca gravado.
"""
import argparse
import datetime
import json
import math
import os
import socket
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gancho_caixa_script as cx  # noqa: E402
from gancho_contador_script import ClienteGancho, DETACH, com_jogo_parado  # noqa: E402
from ps5debug_leitura import ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import Recusa, encontrar_jogo, localizar_eboot  # noqa: E402
from sondar_alocacao_script import avaliar  # noqa: E402
from verificar_desvios_script import ASSINATURA_ANTES, SITE_ANTES_RVA  # noqa: E402

# RVAs dos comandos (lista publica natives.hpp do Vice Mod Menu, 01.002.001)
PLAYER_PED_ID = 0x6C7C1D0
GET_ENTITY_COORDS = 0x6B5D2E0
ALVOS = {PLAYER_PED_ID, GET_ENTITY_COORDS}


def instalar_ou_achar(c, pid, site, reg):
    atual = c.ler(pid, site, cx.TAMANHO_SITE)
    if atual != ASSINATURA_ANTES:
        pagina = cx.destino_do_patch(site, atual)
        if pagina is None or c.ler(pid, pagina + cx.D_MARCA, 8) != cx.MARCA:
            raise Recusa("ponto alterado por outro programa ou outro gancho: nao mexer")
        reg["caixa"] = "ja_instalada"
        return pagina, cx.montar(site, pagina, ASSINATURA_ANTES)[0]
    pagina = c.alocar(pid)
    situacao = avaliar(site, pagina, c.mapas(pid))
    reg["pagina"] = situacao
    if not all(situacao.values()):
        raise Recusa("pagina nao serve; codigo intacto")
    patch, conteudo = cx.montar(site, pagina, ASSINATURA_ANTES)
    c.preparar(site, pagina, patch)
    c.escrever(pid, pagina, conteudo)
    if c.ler(pid, pagina, len(conteudo)) != conteudo:
        raise Recusa("trampolim nao conferiu; codigo intacto")

    def instalar():
        c.escrever(pid, site, patch)
        if c.ler(pid, site, cx.TAMANHO_SITE) != patch:
            c.escrever(pid, site, ASSINATURA_ANTES)
            raise Recusa("patch nao conferiu; originais regravados")
        reg["instalado"] = True

    com_jogo_parado(c, pid, site, instalar, reg, "instalar")
    return pagina, patch


def desinstalar(c, pid, site, pagina, patch, reg):
    c.preparar(site, pagina, patch)

    def restaurar():
        c.escrever(pid, site, ASSINATURA_ANTES)
        if c.ler(pid, site, cx.TAMANHO_SITE) != ASSINATURA_ANTES:
            raise ErroPs5Debug("restauracao nao conferiu")
        reg["restaurado"] = True

    com_jogo_parado(c, pid, site, restaurar, reg, "restaurar")


def teste_basico(caixa, reg):
    ret = caixa.chamar(PLAYER_PED_ID)
    ped = ret[:16]
    reg["player_ped_id"] = "nao_nulo" if any(ped) else "NULO"
    if not any(ped):
        raise Recusa("PLAYER_PED_ID voltou nulo")
    ret = caixa.chamar(GET_ENTITY_COORDS, cx.entidade(ped) + cx.i32(1))
    x, y, z = struct.unpack_from("<3f", ret)
    reg["coords_p1"] = [round(x, 2), round(y, 2), round(z, 2)]
    if not all(math.isfinite(v) and abs(v) < 50000 for v in (x, y, z)) or (x, y, z) == (0, 0, 0):
        raise Recusa("coordenadas sem sentido")
    return ped


def principal(argv=None):
    p = argparse.ArgumentParser(description="Caixa de correio (altera codigo e executa comandos)")
    p.add_argument("--ps5", required=True)
    p.add_argument("--executar", action="store_true")
    p.add_argument("--manter", action="store_true", help="deixa a caixa instalada")
    p.add_argument("--restaurar", action="store_true", help="so desinstala a caixa")
    a = p.parse_args(argv)
    if not (a.executar or a.restaurar):
        print("Sem --executar/--restaurar: nenhuma conexao.")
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
        pagina, patch = instalar_ou_achar(c, pid, site, reg)
        if not a.restaurar:
            caixa = cx.Caixa(c, pid, base, pagina, ALVOS)
            teste_basico(caixa, reg)
            reg["contador"] = struct.unpack("<Q", c.ler(pid, pagina + cx.D_CONTADOR, 8))[0]
        if a.restaurar or not a.manter:
            desinstalar(c, pid, site, pagina, patch, reg)
        reg["resultado"] = "ok"
    except (Recusa, ErroPs5Debug, OSError, socket.timeout) as exc:
        reg.update(resultado="parou", motivo="%s: %s" % (type(exc).__name__, exc))
        if pagina is not None and not reg.get("restaurado") and not a.manter:
            try:
                desinstalar(c, pid, site, pagina, patch, reg)
            except Exception as exc2:  # noqa: BLE001
                reg["ATENCAO"] = "caixa pode estar instalada (%s): rodar --restaurar ou fechar o jogo" % exc2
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
    nome = os.path.join(pasta, "caixa_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=1, ensure_ascii=False)
    for k, v in reg.items():
        print("%s: %s" % (k, v))
    print("Log:", nome)
    return 0 if reg["resultado"] == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(principal())
