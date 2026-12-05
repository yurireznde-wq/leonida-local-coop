"""Gancho de REGISTRO: anota os comandos de TAREFA que os scripts do jogo chamam.

ALTERA CODIGO NA MEMORIA (mesmo ponto e metodo do passo 1: 15 bytes em RVA
F954C5, gravados com o jogo parado). NAO executa nada nosso: so copia, para um
anel na pagina alocada, o endereco do comando (r12) e os primeiros 0x60 bytes
dos argumentos, quando r12 cai no bloco de tarefas (RVA 0x6D00000..0x6D60000)
ou e CLONE_PED / CREATE_PED.

Registradores: no ponto so rax/rdi estao vivos antes do `call r12`; usamos
rcx (sobrescrito pela instrucao copiada logo depois), r10, r11 e flags, que
nao sobrevivem a um call. Nao usa pilha.

Le os argumentos via [rdi] (o comando chamado logo depois le o mesmo
ponteiro). Ler 0x60 bytes pode passar do fim dos argumentos, mas fica dentro
da pilha do script (risco residual pequeno de leitura invalida).
O endereco do PS5 e passado na hora e nunca gravado.
"""
import argparse
import datetime
import json
import os
import socket
import struct
import sys
import time
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gancho_contador_script import (ASSINATURA_ANTES, TAMANHO_SITE, ClienteGancho, DETACH,  # noqa: E402
                                    Recusa, _rel32, com_jogo_parado, destino_do_patch)
from ps5debug_leitura import ErroPs5Debug, LEITURA_MAXIMA  # noqa: E402
from sonda_leitura_p1 import encontrar_jogo, localizar_eboot  # noqa: E402
from sondar_alocacao_script import CMD_PROC_ALLOC, avaliar  # noqa: E402
from verificar_desvios_script import SITE_ANTES_RVA  # noqa: E402

MARCA = b"LCOOPLOG"
D_MARCA = 0x200
D_CONTADOR = 0x208
D_INDICE = 0x210
D_ANEL = 0x1000
ENTRADAS = 64                           # 8 KB no total (16 KB+ deu tempo esgotado em 03/12 21:40)
TAM_ARGS = 0x60
TAM_ENTRADA = 0x10 + TAM_ARGS            # r12, seq, argumentos
TAMANHO_TOTAL = D_ANEL + ENTRADAS * TAM_ENTRADA

BLOCO_TAREFAS = (0x6D00000, 0x60000)
CLONE_PED = 0x6C56230
CREATE_PED = 0x6C3A540


class ClienteRegistro(ClienteGancho):
    def alocar(self, pid):
        self._comando(CMD_PROC_ALLOC, struct.pack("<II", pid, TAMANHO_TOTAL))
        endereco = struct.unpack("<Q", self._receber(8))[0]
        if not endereco:
            raise ErroPs5Debug("alocacao retornou nulo")
        return endereco


def montar(site, pagina, base, originais):
    if originais != ASSINATURA_ANTES:
        raise Recusa("bytes do ponto diferentes da assinatura")
    if pagina <= 0 or pagina % 0x1000 or site <= 0 or base <= 0:
        raise Recusa("enderecos invalidos")
    c = bytearray()

    def aqui():
        return pagina + len(c)

    def rip(prefixo, alvo, depois=b""):
        c.extend(prefixo + _rel32(aqui() + len(prefixo) + 4 + len(depois), alvo) + depois)

    rip(b"\xf0\x48\xff\x05", pagina + D_CONTADOR)                    # lock inc [cont]
    c += b"\x4d\x89\xe3"                                             # mov r11, r12
    c += b"\x49\xba" + struct.pack("<Q", base + BLOCO_TAREFAS[0])    # movabs r10, bloco
    c += b"\x4d\x29\xd3"                                             # sub r11, r10
    c += b"\x49\x81\xfb" + struct.pack("<I", BLOCO_TAREFAS[1])       # cmp r11, tamanho
    c += b"\x72\x00"; j_grava1 = len(c) - 1                          # jb grava
    c += b"\x49\xba" + struct.pack("<Q", base + CLONE_PED)           # movabs r10, CLONE_PED
    c += b"\x4d\x39\xd4"                                             # cmp r12, r10
    c += b"\x74\x00"; j_grava2 = len(c) - 1                          # je grava
    c += b"\x49\xba" + struct.pack("<Q", base + CREATE_PED)          # movabs r10, CREATE_PED
    c += b"\x4d\x39\xd4"                                             # cmp r12, r10
    c += b"\x74\x00"; j_grava3 = len(c) - 1                          # je grava
    c += b"\xe9\x00\x00\x00\x00"; j_orig = len(c) - 4                # jmp original (rel32)
    grava = len(c)
    c += b"\xb9\x01\x00\x00\x00"                                     # mov ecx, 1
    rip(b"\xf0\x48\x0f\xc1\x0d", pagina + D_INDICE)                  # lock xadd [indice], rcx
    c += b"\x49\x89\xca"                                             # mov r10, rcx (seq)
    c += b"\x81\xe1" + struct.pack("<I", ENTRADAS - 1)               # and ecx, 511
    c += b"\x69\xc9" + struct.pack("<I", TAM_ENTRADA)                # imul ecx, ecx, 0x70
    rip(b"\x4c\x8d\x1d", pagina + D_ANEL)                            # lea r11, [anel]
    c += b"\x49\x01\xcb"                                             # add r11, rcx
    c += b"\x4d\x89\x23"                                             # mov [r11], r12
    c += b"\x4d\x89\x53\x08"                                         # mov [r11+8], r10
    c += b"\x48\x8b\x0f"                                             # mov rcx, [rdi]  (args)
    for k in range(TAM_ARGS // 8):
        c += b"\x4c\x8b\x51" + bytes([8 * k])                        # mov r10, [rcx+8k]
        destino = 0x10 + 8 * k
        if destino < 0x80:
            c += b"\x4d\x89\x53" + bytes([destino])                  # mov [r11+d8], r10
        else:
            c += b"\x4d\x89\x93" + struct.pack("<i", destino)        # mov [r11+d32], r10
    original = len(c)
    c += originais
    c += b"\xe9" + _rel32(aqui() + 5, site + TAMANHO_SITE)
    c[j_orig:j_orig + 4] = struct.pack("<i", original - (j_orig + 4))
    for pos, alvo in ((j_grava1, grava), (j_grava2, grava), (j_grava3, grava)):
        rel = alvo - (pos + 1)
        if not -128 <= rel <= 127:
            raise Recusa("salto curto fora do alcance")
        c[pos] = rel & 0xFF
    if len(c) > D_MARCA:
        raise Recusa("trampolim grande demais")
    conteudo = bytes(c).ljust(D_MARCA, b"\xcc") + MARCA
    conteudo = conteudo.ljust(D_INDICE + 8, b"\0")
    patch = b"\xe9" + _rel32(site + 5, pagina) + b"\x90" * 10
    return patch, conteudo


def ler_anel(c, pid, pagina):
    dados = bytearray()
    total = ENTRADAS * TAM_ENTRADA
    for desl in range(0, total, LEITURA_MAXIMA):
        dados += c.ler(pid, pagina + D_ANEL + desl, min(LEITURA_MAXIMA, total - desl))
    indice = struct.unpack("<Q", c.ler(pid, pagina + D_INDICE, 8))[0]
    return indice, bytes(dados)


def entradas_validas(indice, dados, base, vistos):
    """Entradas cujo seq bate com a posicao no anel e ainda nao vistas."""
    novas = []
    for i in range(max(0, indice - ENTRADAS), indice):
        e = dados[(i % ENTRADAS) * TAM_ENTRADA:][:TAM_ENTRADA]
        r12, seq = struct.unpack_from("<QQ", e)
        if seq != i or i in vistos:
            continue
        vistos.add(i)
        novas.append({"seq": i, "rva": r12 - base, "args": e[0x10:].hex()})
    return novas


def principal(argv=None):
    p = argparse.ArgumentParser(description="Registra comandos de tarefa dos scripts (altera codigo)")
    p.add_argument("--ps5", required=True)
    p.add_argument("--segundos", type=float, default=30.0)
    p.add_argument("--executar", action="store_true")
    p.add_argument("--saida", required=True, help="JSON com argumentos brutos (fora do projeto)")
    a = p.parse_args(argv)
    if not a.executar:
        print("Sem --executar: nenhuma conexao.")
        return 2
    if not 5 <= a.segundos <= 300:
        p.error("--segundos entre 5 e 300")
    projeto = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if os.path.abspath(a.saida).lower().startswith(projeto.lower()):
        p.error("saida fora do projeto")
    reg = {"data": datetime.datetime.now().isoformat(timespec="seconds"), "segundos": a.segundos}
    chamadas = []
    c = None
    instalado = False
    try:
        reg["etapa"] = "conectar"
        c = ClienteRegistro.conectar(a.ps5, tempo=15.0)
        reg["etapa"] = "achar_jogo"
        pid, _ = encontrar_jogo(c)
        if c.info(pid)["titulo"] != "PPSA38500":
            raise Recusa("titulo inesperado")
        base, _ = localizar_eboot(c.mapas(pid))
        site = base + SITE_ANTES_RVA
        if c.ler(pid, site, TAMANHO_SITE) != ASSINATURA_ANTES:
            raise Recusa("ponto nao esta original (outro gancho?): nao mexer")
        reg["etapa"] = "alocar_%d_bytes" % TAMANHO_TOTAL
        pagina = c.alocar(pid)
        reg["etapa"] = "trampolim"
        situacao = avaliar(site, pagina, c.mapas(pid))
        reg["pagina"] = situacao
        if not all(situacao.values()):
            raise Recusa("pagina nao serve; codigo intacto")
        patch, conteudo = montar(site, pagina, base, ASSINATURA_ANTES)
        c.preparar(site, pagina, patch)
        c.escrever(pid, pagina, conteudo)
        if c.ler(pid, pagina, len(conteudo)) != conteudo:
            raise Recusa("trampolim nao conferiu; codigo intacto")

        def instalar():
            nonlocal instalado
            c.escrever(pid, site, patch)
            if c.ler(pid, site, TAMANHO_SITE) != patch:
                c.escrever(pid, site, ASSINATURA_ANTES)
                raise Recusa("patch nao conferiu; originais regravados")
            instalado = reg["instalado"] = True

        reg["etapa"] = "instalar"
        com_jogo_parado(c, pid, site, instalar, reg, "instalar")
        reg["etapa"] = "registrando"
        vistos = set()
        fim = time.monotonic() + a.segundos
        while time.monotonic() < fim:
            time.sleep(0.5)
            indice, dados = ler_anel(c, pid, pagina)
            chamadas += entradas_validas(indice, dados, base, vistos)
        reg["total_registrado"] = indice
        reg["perdidas"] = indice - len(chamadas)

        def restaurar():
            c.escrever(pid, site, ASSINATURA_ANTES)
            if c.ler(pid, site, TAMANHO_SITE) != ASSINATURA_ANTES:
                raise ErroPs5Debug("restauracao nao conferiu")
            reg["restaurado"] = True

        reg["etapa"] = "restaurar"
        com_jogo_parado(c, pid, site, restaurar, reg, "restaurar")
        reg["etapa"] = "fim"
        reg["resultado"] = "ok"
    except (Recusa, ErroPs5Debug, OSError, socket.timeout) as exc:
        reg.update(resultado="parou", motivo="%s: %s" % (type(exc).__name__, exc))
        if instalado and not reg.get("restaurado"):
            reg["ATENCAO"] = "gancho pode estar ativo: fechar o jogo ou restaurar"
    finally:
        if c is not None:
            if c.anexado:
                try:
                    c._comando(DETACH)
                except (ErroPs5Debug, OSError):
                    reg["desanexar_final_falhou"] = True
            c.fechar()
    contagem = Counter(hex(x["rva"]) for x in chamadas)
    reg["por_comando"] = dict(contagem.most_common())
    with open(a.saida, "w", encoding="utf-8") as f:
        json.dump({"reg": reg, "chamadas": chamadas}, f)
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "registro_tarefas_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=1, ensure_ascii=False)
    for k, v in reg.items():
        print("%s: %s" % (k, v))
    print("Log:", nome, "| argumentos brutos:", a.saida)
    return 0 if reg["resultado"] == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(principal())
