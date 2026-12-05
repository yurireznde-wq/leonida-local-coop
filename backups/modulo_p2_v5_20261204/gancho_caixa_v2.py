"""Caixa de correio v2: instalada como o Leonida Menu instala o gancho dele.

NUNCA anexa o depurador nem para o jogo (hipotese forte para os efeitos
colaterais da v1: texturas, carro, start/mapa). Todo tratador de comando do
jogo comeca com `call <trava>` (RVA 0x1050). Trocamos so os 4 bytes do destino
dessa chamada no tratador de GET_ENTITY_COORDS para o nosso trampolim:

    push rdi                          (argumento da trava; rsp fica alinhado)
    lock inc qword [contador]
    cmp dword [pedido], 1 ; jne fim
    mov eax, 1 ; mov ecx, 3 ; lock cmpxchg [pedido], ecx ; jne fim
    lea rdi, [contexto] ; call [alvo] (comando pedido, na thread de scripts,
    mov dword [pedido], 2              antes da trava, igual ao Leonida)
  fim: pop rdi
    jmp [trava]                       (destino absoluto: sem limite de alcance)

Numa fronteira de `call` os registradores volateis e as flags podem ser
destruidos (ABI), so rdi (argumento) precisa voltar igual. Reentrada: o comando
chamado tambem passa por aqui, mas o pedido ja esta em 3 e segue direto.
Desinstalar = regravar os 4 bytes originais. A pagina nao e liberada.
Layout da pagina igual ao da v1 (gancho_caixa_script.Caixa funciona igual).
ESTADO: so simulado no PC; nunca instalado no PS5.
"""
import struct

import gancho_caixa_script as cx
from gancho_contador_script import EscritaIncerta, _rel32
from ps5debug_leitura import MAGIC, SUCESSO, ErroPs5Debug
from sonda_leitura_p1 import Recusa
from sondar_alocacao_script import PAGINA, ClienteAlocacao, avaliar

CMD_PROC_WRITE = 0xBDAA0003
RVA_TRAVA = 0x1050
RVA_CHAMADA = 0x6B5D311          # `call trava` no tratador de GET_ENTITY_COORDS (0x6B5D2E0)
MARCA = b"LCOOPBX2"
D_TRAVA = 0x240                  # endereco absoluto da trava (para o jmp final)


def destino_chamada(bytes5, endereco):
    if len(bytes5) != 5 or bytes5[0] != 0xE8:
        return None
    return endereco + 5 + struct.unpack("<i", bytes5[1:])[0]


def montar(chamada, pagina, base):
    if pagina <= 0 or pagina % PAGINA or chamada <= 0:
        raise Recusa("enderecos invalidos")
    m = cx._Montador(pagina)
    m.bruto(b"\x57")                                              # push rdi
    m.rip(b"\xf0\x48\xff\x05", pagina + cx.D_CONTADOR)            # lock inc qword [cont]
    m.rip(b"\x83\x3d", pagina + cx.D_PEDIDO, b"\x01")             # cmp dword [pedido], 1
    m.bruto(b"\x75\x00")                                          # jne fim
    j1 = len(m.b) - 1
    m.bruto(b"\xb8\x01\x00\x00\x00\xb9\x03\x00\x00\x00")          # mov eax,1; mov ecx,3
    m.rip(b"\xf0\x0f\xb1\x0d", pagina + cx.D_PEDIDO)              # lock cmpxchg [pedido], ecx
    m.bruto(b"\x75\x00")                                          # jne fim
    j2 = len(m.b) - 1
    m.rip(b"\x48\x8d\x3d", pagina + cx.D_CONTEXTO)                # lea rdi, [contexto]
    m.rip(b"\xff\x15", pagina + cx.D_ALVO)                        # call [alvo]
    m.rip(b"\xc7\x05", pagina + cx.D_PEDIDO, struct.pack("<I", cx.FEITO))
    fim = len(m.b)
    m.bruto(b"\x5f")                                              # pop rdi
    m.rip(b"\xff\x25", pagina + D_TRAVA)                          # jmp [trava]
    m.b[j1] = fim - (j1 + 1)
    m.b[j2] = fim - (j2 + 1)
    conteudo = bytearray(bytes(m.b).ljust(cx.D_MARCA, b"\xcc") + MARCA)
    conteudo = conteudo.ljust(cx.D_RET + cx.TAM_RET, b"\0")
    struct.pack_into("<Q", conteudo, D_TRAVA, base + RVA_TRAVA)
    novo = _rel32(chamada + 5, pagina)
    return novo, bytes(conteudo)


class ClienteCaixa2(ClienteAlocacao):
    """Sem nenhum comando de depurador. Escreve so na pagina alocada e nos 4
    bytes do destino da chamada (apenas o valor novo ou o original)."""

    permitidos = ClienteAlocacao.permitidos | {CMD_PROC_WRITE}

    def __init__(self, conexao):
        super().__init__(conexao)
        self.campo = self.pagina = None
        self.valores = ()
        self.tamanho = PAGINA

    def preparar(self, campo, pagina, valores, tamanho=PAGINA):
        self.campo, self.pagina, self.valores = campo, pagina, tuple(valores or ())
        self.tamanho = tamanho

    def escrever(self, pid, endereco, dados):
        na_pagina = (self.pagina is not None and self.pagina <= endereco
                     and endereco + len(dados) <= self.pagina + self.tamanho)
        no_campo = self.campo is not None and endereco == self.campo and dados in self.valores
        if not dados or not (na_pagina or no_campo):
            raise ErroPs5Debug("escrita recusada: fora das faixas liberadas")
        corpo = struct.pack("<IQI", pid, endereco, len(dados))
        self._c.sendall(struct.pack("<III", MAGIC, CMD_PROC_WRITE, len(corpo)) + corpo)
        if struct.unpack("<I", self._receber(4))[0] != SUCESSO:
            raise ErroPs5Debug("PS5 recusou a escrita; nada enviado")
        self._c.sendall(dados)
        status = struct.unpack("<I", self._receber(4))[0]
        if status != SUCESSO:
            raise EscritaIncerta("escrita nao confirmada (0x%08X)" % status)


def instalar_ou_achar(c, pid, base, reg):
    chamada = base + RVA_CHAMADA
    atual = c.ler(pid, chamada, 5)
    destino = destino_chamada(atual, chamada)
    original = _rel32(chamada + 5, base + RVA_TRAVA)
    if destino is None:
        raise Recusa("instrucao inesperada no tratador (outra versao?): nao mexer")
    if destino != base + RVA_TRAVA:
        if destino % PAGINA == 0 and c.ler(pid, destino + cx.D_MARCA, 8) == MARCA:
            reg["caixa"] = "ja_instalada"
            c.preparar(chamada + 1, destino, (original,))
            return destino, atual[1:], original
        raise Recusa("chamada ja desviada por outro programa: nao mexer")
    pagina = c.alocar(pid)
    situacao = avaliar(chamada, pagina, c.mapas(pid))
    reg["pagina"] = situacao
    if not all(situacao.values()):
        raise Recusa("pagina nao serve; codigo intacto")
    novo, conteudo = montar(chamada, pagina, base)
    c.preparar(chamada + 1, pagina, (novo, original))
    c.escrever(pid, pagina, conteudo)
    if c.ler(pid, pagina, len(conteudo)) != conteudo:
        raise Recusa("trampolim nao conferiu; codigo intacto")
    c.escrever(pid, chamada + 1, novo)                      # UMA escrita de 4 bytes
    if c.ler(pid, chamada, 5) != b"\xe8" + novo:
        c.escrever(pid, chamada + 1, original)
        raise Recusa("desvio nao conferiu; original regravado")
    reg["instalado"] = True
    return pagina, novo, original


def desinstalar(c, pid, base, original, reg):
    chamada = base + RVA_CHAMADA
    c.escrever(pid, chamada + 1, original)
    if c.ler(pid, chamada, 5) != b"\xe8" + original:
        raise ErroPs5Debug("restauracao nao conferiu")
    reg["restaurado"] = True


class Caixa(cx.Caixa):
    """Mesma conversa da v1; so nao reconfigura o cliente (as faixas ja vem prontas)."""

    def __init__(self, cliente, pid, base, pagina, alvos_validos):
        self.c, self.pid, self.base, self.pagina = cliente, pid, base, pagina
        self.alvos = frozenset(alvos_validos)
