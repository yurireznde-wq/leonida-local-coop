"""Probe temporario de criacao de P2 no GTA VI 01.002.001.

Somente este programa pode enviar escritas. Ele exige --confirmar-p2,
verifica titulo e tamanho da imagem, guarda os bytes originais do GOT/cave,
instala o hook por poucos segundos, cria um clone de P1 e remove o clone.
"""

import argparse
import json
import os
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ps5debug_leitura import ClienteLeitura, ErroPs5Debug

TITULO = "PPSA38500"
TAMANHO_IMAGEM = 0x0E7C8000
RVA_CAVE = 0x08F6A800
RVA_GOT_PAD = 0x0A3EA780

CMD_PROC_WRITE = 0xBDAA0003
SUCESSO = 0x80000000
ERRO = 0xF0000001

HANDLER_PLAYER_PED_ID = 0x06C7C1D0
HANDLER_CLONE_PED = 0x06C56230
HANDLER_DELETE_ENTITY = 0x06B6CA10

SHARED_SIZE = 4096
CTX_OFFSET = 192
RET_OFFSET = 152
ARGS_OFFSET = 24


def patch_imediato(blob, placeholder, valor):
    p = blob.find(struct.pack("<Q", placeholder))
    if p < 0:
        raise RuntimeError("placeholder nao encontrado no cave stub")
    blob[p:p + 8] = struct.pack("<Q", valor)


def gerar_cave_stub(shared_addr, orig_pad):
    blob = bytearray([
        0x55,
        0x48, 0x89, 0xe5,
        0x41, 0x54,
        0x41, 0x55,
        0x49, 0x89, 0xfc,
        0x49, 0x89, 0xf5,
        0x48, 0xb8,
        *struct.pack("<Q", 0x1122334455667788),
        0x83, 0x38, 0x01,
        0x75, 0,
        0x48, 0x8b, 0x58, 0x08,
        0x48, 0x8d, 0xb8, 0xc0, 0x00, 0x00, 0x00,
        0xff, 0xd3,
        0xc7, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x83, 0x40, 0x04, 0x01,
        0x4c, 0x89, 0xe7,
        0x4c, 0x89, 0xf6,
        0x48, 0xb8,
        *struct.pack("<Q", 0x8877665544332211),
        0xff, 0xd0,
        0x41, 0x5d,
        0x41, 0x5c,
        0x5d,
        0xc3,
    ])
    patch_imediato(blob, 0x1122334455667788, shared_addr)
    patch_imediato(blob, 0x8877665544332211, orig_pad)

    jne_index = blob.find(b"\x75\x00")
    if jne_index < 0:
        raise RuntimeError("instrucao jne nao encontrada")
    original_index = blob.find(b"\x4c\x89\xe7", jne_index)
    if original_index < 0:
        raise RuntimeError("ramo original nao encontrado")
    rel = original_index - (jne_index + 2)
    if rel < 0 or rel > 127:
        raise RuntimeError("salto original fora do intervalo")
    blob[jne_index + 1] = rel
    return bytes(blob)


class EscritaLeitura(ClienteLeitura):
    def escrever(self, pid, endereco, dados):
        cabeca = struct.pack("<III", 0xFFAABBCC, CMD_PROC_WRITE,
                             struct.pack("<IQI", pid, endereco, len(dados)) and 16)
        corpo = struct.pack("<IQI", pid, endereco, len(dados))
        self._c.sendall(cabeca[:12] + corpo)
        if struct.unpack("<I", self._receber(4))[0] != SUCESSO:
            raise ErroPs5Debug("ps5debug recusou o inicio da escrita")
        for inicio in range(0, len(dados), 0x10000):
            self._c.sendall(dados[inicio:inicio + 0x10000])
        status = struct.unpack("<I", self._receber(4))[0]
        if status != SUCESSO:
            raise ErroPs5Debug("escrita falhou 0x%08X" % status)


def encontrar_jogo(cliente):
    for nome, pid in cliente.processos():
        if nome != "eboot.bin":
            continue
        info = cliente.info(pid)
        if info["titulo"] == TITULO:
            return pid, info
    raise RuntimeError("GTA VI PPSA38500 nao esta aberto")


def localizar_eboot(cliente, pid):
    partes = sorted((m for m in cliente.mapas(pid)
                     if m["nome"] == "executable"),
                    key=lambda m: m["inicio"])
    if not partes:
        raise RuntimeError("mapa executable nao encontrado")
    base, fim = partes[0]["inicio"], partes[0]["fim"]
    for m in partes[1:]:
        if m["inicio"] != fim:
            break
        fim = m["fim"]
    if abs(fim - base - TAMANHO_IMAGEM) > 0x10000:
        raise RuntimeError("tamanho da imagem diferente de 01.002.001")
    return base


def encontrar_bloco_zero(cliente, pid, base, tamanho):
    for m in cliente.mapas(pid):
        if m["inicio"] < base:
            continue
        if m["fim"] - m["inicio"] < tamanho:
            continue
        if m["fim"] > base + TAMANHO_IMAGEM:
            continue
        if ((m["prot"] & 3) != 3) or (m["prot"] & 4):
            continue
        inicio = m["inicio"]
        inicio = (inicio + 0xFFF) & ~0xFFF
        while inicio + tamanho <= m["fim"]:
            bruto = cliente.ler(pid, inicio, tamanho)
            if bruto == b"\x00" * tamanho:
                return inicio
            inicio += tamanho
    raise RuntimeError("bloco RW zero nao encontrado")


def montar_shared(base, shared, target_rva, args_slots):
    bloco = bytearray(SHARED_SIZE)
    target = base + target_rva
    struct.pack_into("<I", bloco, 0, 0)
    struct.pack_into("<I", bloco, 4, 0)
    struct.pack_into("<Q", bloco, 8, target)
    struct.pack_into("<I", bloco, 16, len(args_slots))

    args = args_slots[:16] + [0] * max(0, 16 - len(args_slots))
    struct.pack_into("<16Q", bloco, ARGS_OFFSET, *args)

    struct.pack_into("<Q", bloco, CTX_OFFSET + 0, shared + RET_OFFSET)
    struct.pack_into("<I", bloco, CTX_OFFSET + 8, len(args_slots))
    struct.pack_into("<I", bloco, CTX_OFFSET + 12, 0)
    struct.pack_into("<Q", bloco, CTX_OFFSET + 16, shared + ARGS_OFFSET)
    struct.pack_into("<I", bloco, CTX_OFFSET + 24, 0)
    struct.pack_into("<I", bloco, CTX_OFFSET + 28, 0)
    return bloco


def armar_rpc(cliente, pid, base, shared, target_rva, args_slots, timeout=3.0):
    bloco = montar_shared(base, shared, target_rva, args_slots)
    struct.pack_into("<I", bloco, 0, 1)
    cliente.escrever(pid, shared, bytes(bloco))
    inicio = time.monotonic()
    while time.monotonic() - inicio < timeout:
        if cliente.ler(pid, shared, 4) == struct.pack("<I", 0):
            ret = cliente.ler(pid, shared + RET_OFFSET, 32)
            return struct.unpack("<4Q", ret)
        time.sleep(0.05)
    raise RuntimeError("nativa nao completou no prazo")


def principal(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--ps5", required=True)
    p.add_argument("--confirmar-p2", action="store_true")
    p.add_argument("--duracao", type=int, default=10)
    args = p.parse_args(argv)

    if not args.confirmar_p2:
        p.error("use --confirmar-p2 para permitir escrita temporaria")
    if not 3 <= args.duracao <= 30:
        p.error("duracao deve ficar entre 3 e 30 segundos")

    cliente = EscritaLeitura.conectar(args.ps5)
    base = None
    pid = None
    got_addr = None
    cave_addr = None
    got_original = None
    cave_original = None
    shared = None
    clone = None
    registro = {"alvo": TITULO, "somente_temporario": True,
                "duracao_s": args.duracao}

    try:
        pid, info = encontrar_jogo(cliente)
        base = localizar_eboot(cliente, pid)
        registro["eboot"] = {"base": hex(base), "tamanho": hex(TAMANHO_IMAGEM)}
        got_addr = base + RVA_GOT_PAD
        cave_addr = base + RVA_CAVE

        got_original = cliente.ler(pid, got_addr, 8)
        if len(got_original) != 8:
            raise RuntimeError("GOT do pad nao pode ser lido")

        cave_original = cliente.ler(pid, cave_addr, 512)
        if cave_original != b"\x00" * 512:
            raise RuntimeError("cave esperada nao esta zerada")

        shared = encontrar_bloco_zero(cliente, pid, base, SHARED_SIZE)
        stub = gerar_cave_stub(shared, struct.unpack("<Q", got_original)[0])
        registro["shared"] = hex(shared)
        registro["cave"] = hex(cave_addr)
        registro["got"] = hex(got_addr)

        cliente.escrever(pid, shared, b"\x00" * SHARED_SIZE)
        cliente.escrever(pid, cave_addr, stub)
        cliente.escrever(pid, got_addr, struct.pack("<Q", cave_addr))

        ret = armar_rpc(cliente, pid, base, shared,
                        HANDLER_PLAYER_PED_ID, [])
        ped_lo, ped_hi = ret[0], ret[1]
        if not ped_lo:
            raise RuntimeError("PLAYER_PED_ID retornou entidade invalida")
        registro["p1"] = {"lo": hex(ped_lo), "hi": hex(ped_hi)}

        ret = armar_rpc(cliente, pid, base, shared,
                        HANDLER_CLONE_PED,
                        [ped_lo, ped_hi, 1, 1, 0])
        clone_lo, clone_hi = ret[0], ret[1]
        if not clone_lo:
            raise RuntimeError("CLONE_PED nao criou entidade")
        clone = (clone_lo, clone_hi)
        registro["p2"] = {"lo": hex(clone_lo), "hi": hex(clone_hi)}
        print("P2 temporario criado; observacao %d s." % args.duracao)
        time.sleep(args.duracao)
    except (RuntimeError, ErroPs5Debug, OSError) as erro:
        registro["resultado"] = "parou"
        registro["motivo"] = str(erro)
    else:
        registro["resultado"] = "ok"
    finally:
        if cliente and pid and clone:
            try:
                armar_rpc(cliente, pid, base, shared,
                          HANDLER_DELETE_ENTITY, [clone[0], clone[1]])
            except Exception as erro:
                registro["limpeza_clone"] = "falhou: " + str(erro)
            else:
                registro["limpeza_clone"] = "ok"
        if cliente and pid and got_addr is not None and got_original is not None:
            try:
                cliente.escrever(pid, got_addr, got_original)
            except Exception as erro:
                registro["restauracao_got"] = "falhou: " + str(erro)
            else:
                registro["restauracao_got"] = "ok"
        if cliente and pid and cave_addr is not None and cave_original is not None:
            try:
                cliente.escrever(pid, cave_addr, cave_original)
            except Exception as erro:
                registro["restauracao_cave"] = "falhou: " + str(erro)
            else:
                registro["restauracao_cave"] = "ok"
        cliente.fechar()

    pasta = os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta,
                        "p2_probe_%s.json" % time.strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(registro, f, indent=2, ensure_ascii=False)
    print("Resultado:", registro["resultado"], registro.get("motivo", ""))
    print("Limpeza:", registro.get("limpeza_clone", "não iniciada"))
    print("Log:", nome)
    return 0 if registro["resultado"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(principal())
