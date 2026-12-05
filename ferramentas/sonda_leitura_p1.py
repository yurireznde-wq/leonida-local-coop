"""Sonda SO DE LEITURA do P1 no GTA VI (PPSA38500 01.002.001), rodada do PC.

O que faz, sem escrever nada no PS5:
  1. acha o processo eboot.bin com titulo PPSA38500;
  2. acha onde o eboot esta na memoria e confere o tamanho esperado;
  3. le 7 bytes em dois pontos documentados pela freecam do VI-Patch para
     confirmar a versao e ver se algum patch ja mexeu ali;
  4. le o quadro da camera e o personagem do jogador varias vezes enquanto o
     usuario anda, e procura no PC onde fica a posicao do personagem.

Enderecos: fatos publicos para 01.002.001 (VI-Patch freecam.asm e
vice-mod-menu-ps5 offsets.hpp). Nenhum codigo desses projetos foi copiado.
Uso: py ferramentas/sonda_leitura_p1.py --ps5 ENDERECO
O endereco do PS5 nao e salvo em lugar nenhum.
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
from ps5debug_leitura import ClienteLeitura, ErroPs5Debug  # noqa: E402

TITULO = "PPSA38500"
TAMANHO_IMAGEM = 0x0E7C8000          # offsets.hpp ImageSize
RVA_PED_JOGADOR = 0x0DCDBCB0         # offsets.hpp LocalPlayerPed
RVA_QUADRO_CAMERA = 0x0D826970       # freecam.asm: quadro global da camera
TAMANHO_PED = 0x400
ASSINATURAS = {                      # freecam.asm / patches.h: bytes originais
    "atualizacao_controles": (0x0840F873, bytes.fromhex("488b3dce54c505")),
    "quadro_camera": (0x00A79B4C, bytes.fromhex("4c8db580f1ffff")),
}


class Recusa(Exception):
    """Algo nao bate com o alvo esperado: parar sem continuar lendo."""


def encontrar_jogo(cliente):
    for nome, pid in cliente.processos():
        if nome != "eboot.bin":
            continue
        info = cliente.info(pid)
        if info["titulo"] == TITULO:
            return pid, info
    raise Recusa("GTA VI (PPSA38500) nao esta aberto")


def localizar_eboot(mapas):
    # No console (03/12/2026) a imagem do jogo aparece como "executable", em
    # blocos contiguos; "(NoName)eboot.bin" sao outras areas do processo.
    partes = sorted((m for m in mapas if m["nome"] == "executable"), key=lambda m: m["inicio"])
    if not partes:
        raise Recusa("mapa 'executable' do jogo nao encontrado")
    base, fim = partes[0]["inicio"], partes[0]["fim"]
    for m in partes[1:]:
        if m["inicio"] != fim:
            break
        fim = m["fim"]
    tamanho = fim - base
    if abs(tamanho - TAMANHO_IMAGEM) > 0x10000:
        raise Recusa("tamanho do eboot 0x%X diferente do esperado 0x%X (outra versao?)"
                     % (tamanho, TAMANHO_IMAGEM))
    return base, tamanho


def conferir_assinaturas(cliente, pid, base):
    resultado = {}
    for nome, (rva, original) in ASSINATURAS.items():
        try:
            atual = cliente.ler(pid, base + rva, len(original))
        except ErroPs5Debug:
            resultado[nome] = "ilegivel"
            continue
        if atual == original:
            resultado[nome] = "original"
        elif atual[:1] == b"\xe9":
            resultado[nome] = "desviado_por_patch"
        else:
            resultado[nome] = "desconhecido"
    if "desconhecido" in resultado.values():
        raise Recusa("bytes inesperados nos pontos conhecidos: versao diferente? %r" % resultado)
    return resultado


def ler_quadro_camera(bruto):
    v = struct.unpack("<16f", bruto)
    return {"direita": v[0:3], "frente": v[4:7], "cima": v[8:11], "posicao": v[12:15]}


def amostrar(cliente, pid, base, quantidade, intervalo, dormir=time.sleep, aviso=print):
    amostras = []
    for i in range(quantidade):
        camera = ler_quadro_camera(cliente.ler(pid, base + RVA_QUADRO_CAMERA, 64))
        ped = struct.unpack("<Q", cliente.ler(pid, base + RVA_PED_JOGADOR, 8))[0]
        if not ped:
            raise Recusa("ponteiro do personagem vazio (jogo carregando ou fora do modo historia?)")
        dados = cliente.ler(pid, ped, TAMANHO_PED)
        amostras.append({"ped": ped, "camera": camera, "dados": dados.hex()})
        aviso("  amostra %d/%d" % (i + 1, quantidade))
        if i + 1 < quantidade:
            dormir(intervalo)
    return amostras


def _distancia(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def analisar(amostras, raio_camera=15.0, movimento_minimo=1.0):
    """Procura trincas de float que ficam perto da camera e se movem com ela."""
    if len(amostras) < 2:
        return []
    brutos = [bytes.fromhex(a["dados"]) for a in amostras]
    candidatos = []
    for desl in range(0, len(brutos[0]) - 12 + 1, 4):
        trincas = [struct.unpack_from("<3f", b, desl) for b in brutos]
        if not all(all(math.isfinite(c) for c in t) for t in trincas):
            continue
        dists = [_distancia(t, a["camera"]["posicao"]) for t, a in zip(trincas, amostras)]
        if not all(0.3 < d < raio_camera for d in dists):
            continue
        andou = _distancia(trincas[0], trincas[-1])
        cam0, cam1 = amostras[0]["camera"]["posicao"], amostras[-1]["camera"]["posicao"]
        cam_andou = _distancia(cam0, cam1)
        if andou < movimento_minimo:
            continue
        # A camera segue o personagem: o vetor de movimento deve ser parecido com o dela.
        delta_ped = [b - a for a, b in zip(trincas[0], trincas[-1])]
        delta_cam = [b - a for a, b in zip(cam0, cam1)]
        candidatos.append({"deslocamento": desl, "andou_m": round(andou, 2),
                           "camera_andou_m": round(cam_andou, 2),
                           "diferenca_movimento_m": round(_distancia(delta_ped, delta_cam), 2),
                           "distancia_media_camera_m": round(sum(dists) / len(dists), 2),
                           "primeira": [round(c, 2) for c in trincas[0]],
                           "ultima": [round(c, 2) for c in trincas[-1]]})
    candidatos.sort(key=lambda c: (c["diferenca_movimento_m"], c["distancia_media_camera_m"]))
    return candidatos


def principal(argv=None):
    p = argparse.ArgumentParser(description="Sonda so de leitura do P1 (GTA VI 01.002.001)")
    p.add_argument("--ps5", required=True, help="endereco do PS5 mostrado na tela (nao e salvo)")
    p.add_argument("--amostras", type=int, default=20)
    p.add_argument("--intervalo", type=float, default=0.5)
    p.add_argument("--so-conferir", action="store_true",
                   help="so acha o jogo e confere a versao; nao le o personagem")
    a = p.parse_args(argv)
    if not 2 <= a.amostras <= 60 or not 0.1 <= a.intervalo <= 2:
        p.error("amostras 2..60 e intervalo 0.1..2 s")

    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    registro = {"data": datetime.datetime.now().isoformat(timespec="seconds"), "alvo": TITULO,
                "somente_leitura": True}
    cliente = ClienteLeitura.conectar(a.ps5)
    try:
        pid, info = encontrar_jogo(cliente)
        registro["processo"] = {"titulo": info["titulo"], "conteudo": info["conteudo"]}
        base, tamanho = localizar_eboot(cliente.mapas(pid))
        registro["eboot"] = {"base": hex(base), "tamanho": hex(tamanho)}
        registro["assinaturas"] = conferir_assinaturas(cliente, pid, base)
        print("Jogo e versao conferidos:", registro["assinaturas"])
        if a.so_conferir:
            registro["resultado"] = "conferido"
            raise StopIteration
        print("Comece a ANDAR em linha reta com o P1 agora (%d s)..." % round(a.amostras * a.intervalo))
        amostras = amostrar(cliente, pid, base, a.amostras, a.intervalo)
        registro["amostras"] = amostras
        registro["candidatos_posicao"] = analisar(amostras)[:10]
        registro["resultado"] = "ok"
    except StopIteration:
        pass
    except (Recusa, ErroPs5Debug, OSError) as erro:
        registro["resultado"] = "parou"
        registro["motivo"] = str(erro)
    finally:
        cliente.fechar()
    nome = os.path.join(pasta, "leitura_p1_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(registro, f, indent=1, ensure_ascii=False)
    print("Resultado:", registro["resultado"], registro.get("motivo", ""))
    for c in registro.get("candidatos_posicao", [])[:3]:
        print("  posicao candidata em +0x%X: andou %.1f m (camera %.1f m)"
              % (c["deslocamento"], c["andou_m"], c["camera_andou_m"]))
    print("Log:", nome)
    return 0 if registro["resultado"] in ("ok", "conferido") else 1


if __name__ == "__main__":
    sys.exit(principal())
