"""Passo 2: CAIXA DE CORREIO na thread de scripts (altera codigo na memoria).

Mesmo ponto e mesmo metodo de instalacao do passo 1 (gancho_contador_script):
15 bytes em RVA F954C5, gravados com o jogo PARADO e nenhuma thread no meio.
A pagina alocada (4 KB) guarda o trampolim e a caixa:

    lock inc qword [contador]
    cmp dword [pedido], 1 ; jne original          (caminho rapido: nada a fazer)
    push rax ; push rdi                            (rsp fica alinhado: o ponto
    mov eax, 1 ; mov edi, 3                         esta logo antes de `call r12`)
    lock cmpxchg [pedido], edi ; jne volta         (so UMA thread executa)
    lea rdi, [contexto] ; call [alvo]              (o comando pedido, na thread
    mov dword [pedido], 2                           de scripts do proprio jogo)
  volta: pop rdi ; pop rax
  original: as 2 instrucoes copiadas ; jmp F954D4

No ponto, so rax e rdi estao vivos antes do `call r12` (rcx e sobrescrito pela
instrucao copiada; flags e demais registradores volateis nao passam por um call).

Contexto lido do codigo dos comandos (03/12/2026): +0 ponteiro dos argumentos,
+8 ponteiro do retorno, +0x10 int32 nao negativo. Argumentos em espacos de 8
bytes; Entity ocupa 16 bytes (2 espacos), Vector3 16 bytes.

O PC escreve argumentos/contexto/alvo e por ultimo pedido=1; espera pedido=2;
le o retorno; volta pedido=0. O alvo so pode ser um comando da lista conhecida
(natives.hpp do Vice Mod Menu, so os enderecos) dentro da imagem do jogo.
O endereco do PS5 e passado na hora e nunca gravado.
"""
import struct
import time

from gancho_contador_script import (ASSINATURA_ANTES, TAMANHO_SITE, ClienteGancho,  # noqa: F401
                                    Recusa, _rel32, com_jogo_parado, destino_do_patch)
from ps5debug_leitura import ErroPs5Debug
from sondar_alocacao_script import PAGINA

MARCA = b"LCOOPBOX"
D_MARCA = 0x200
D_CONTADOR = 0x208
D_PEDIDO = 0x210
D_SEQ = 0x214
D_ALVO = 0x218
D_CONTEXTO = 0x220
D_ARGS = 0x260
D_RET = 0x360
MAX_ARGS = 0x100
TAM_RET = 0x40

OCIOSO, PEDIDO, FEITO, EXECUTANDO = 0, 1, 2, 3


class _Montador:
    def __init__(self, origem):
        self.origem, self.b = origem, bytearray()

    def bruto(self, dados):
        self.b += dados

    def rip(self, prefixo, alvo, depois=b""):
        """instrucao com disp32 relativo a RIP; `depois` = bytes apos o disp (imediato)."""
        fim = self.origem + len(self.b) + len(prefixo) + 4 + len(depois)
        self.b += prefixo + _rel32(fim, alvo) + depois

    @property
    def aqui(self):
        return self.origem + len(self.b)


def montar(site, pagina, originais):
    if originais != ASSINATURA_ANTES:
        raise Recusa("bytes do ponto diferentes da assinatura")
    if pagina <= 0 or pagina % PAGINA or site <= 0:
        raise Recusa("enderecos invalidos")
    m = _Montador(pagina)
    m.rip(b"\xf0\x48\xff\x05", pagina + D_CONTADOR)              # lock inc qword [cont]
    m.rip(b"\x83\x3d", pagina + D_PEDIDO, b"\x01")               # cmp dword [pedido], 1
    m.bruto(b"\x75\x00")                                         # jne original (ajustado)
    pos_jne1 = len(m.b) - 1
    m.bruto(b"\x50\x57")                                         # push rax; push rdi
    m.bruto(b"\xb8\x01\x00\x00\x00\xbf\x03\x00\x00\x00")         # mov eax,1; mov edi,3
    m.rip(b"\xf0\x0f\xb1\x3d", pagina + D_PEDIDO)                # lock cmpxchg [pedido], edi
    m.bruto(b"\x75\x00")                                         # jne volta (ajustado)
    pos_jne2 = len(m.b) - 1
    m.rip(b"\x48\x8d\x3d", pagina + D_CONTEXTO)                  # lea rdi, [contexto]
    m.rip(b"\xff\x15", pagina + D_ALVO)                          # call [alvo]
    m.rip(b"\xc7\x05", pagina + D_PEDIDO, struct.pack("<I", FEITO))  # mov dword [pedido], 2
    volta = len(m.b)
    m.bruto(b"\x5f\x58")                                         # pop rdi; pop rax
    original = len(m.b)
    m.bruto(originais)
    m.bruto(b"\xe9" + _rel32(m.aqui + 5, site + TAMANHO_SITE))   # jmp F954D4
    m.b[pos_jne1] = original - (pos_jne1 + 1)
    m.b[pos_jne2] = volta - (pos_jne2 + 1)
    if len(m.b) > D_MARCA:
        raise Recusa("trampolim grande demais")
    conteudo = bytes(m.b).ljust(D_MARCA, b"\xcc") + MARCA
    conteudo = conteudo.ljust(D_RET + TAM_RET, b"\0")
    patch = b"\xe9" + _rel32(site + 5, pagina) + b"\x90" * 10
    return patch, conteudo


# ---------------------------------------------------------------- argumentos
def entidade(handle16):
    if len(handle16) != 16:
        raise Recusa("Entity tem 16 bytes")
    return bytes(handle16)


def i32(v):
    return struct.pack("<iI", v, 0)


def f32(v):
    return struct.pack("<fI", v, 0)


def vetor(x, y, z):
    return struct.pack("<4f", x, y, z, 0.0)


class Caixa:
    """Fala com a caixa de uma pagina ja instalada (endereco descoberto no ponto)."""

    def __init__(self, cliente, pid, base, pagina, alvos_validos):
        self.c, self.pid, self.base, self.pagina = cliente, pid, base, pagina
        self.alvos = frozenset(alvos_validos)
        self.c.preparar(None, pagina, None)

    def _u32(self, desl):
        return struct.unpack("<I", self.c.ler(self.pid, self.pagina + desl, 4))[0]

    def chamar(self, rva_alvo, args=b"", espera=3.0, n_args=None):
        if rva_alvo not in self.alvos:
            raise Recusa("comando fora da lista conhecida")
        if len(args) > MAX_ARGS or len(args) % 8:
            raise Recusa("argumentos invalidos")
        if self._u32(D_PEDIDO) != OCIOSO:
            raise Recusa("caixa ocupada")
        n = len(args) // 8 if n_args is None else n_args
        contexto = struct.pack("<QQiI", self.pagina + D_ARGS, self.pagina + D_RET, n, 0)
        self.c.escrever(self.pid, self.pagina + D_ARGS, args.ljust(MAX_ARGS, b"\0"))
        self.c.escrever(self.pid, self.pagina + D_RET, b"\0" * TAM_RET)
        self.c.escrever(self.pid, self.pagina + D_CONTEXTO, contexto)
        self.c.escrever(self.pid, self.pagina + D_ALVO, struct.pack("<Q", self.base + rva_alvo))
        self.c.escrever(self.pid, self.pagina + D_PEDIDO, struct.pack("<I", PEDIDO))
        limite = time.monotonic() + espera
        estado = PEDIDO
        while time.monotonic() < limite:
            estado = self._u32(D_PEDIDO)
            if estado == FEITO:
                ret = self.c.ler(self.pid, self.pagina + D_RET, TAM_RET)
                self.c.escrever(self.pid, self.pagina + D_PEDIDO, struct.pack("<I", OCIOSO))
                return ret
            time.sleep(0.01)
        if estado == PEDIDO:
            self.c.escrever(self.pid, self.pagina + D_PEDIDO, struct.pack("<I", OCIOSO))
            raise ErroPs5Debug("ninguem atendeu o pedido (cancelado)")
        raise ErroPs5Debug("comando nao terminou (estado %d)" % estado)
