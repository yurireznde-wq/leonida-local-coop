"""Cliente do depurador do ps5debug-NG (porta 744) limitado a UM uso: vigiar ACESSOS a dados.

Serve para descobrir QUAL instrucao do jogo le (ou escreve) um endereco, por exemplo o analogico
no objeto do controle. Usa os vigias de hardware do processador (watchpoints, DR0-DR3): quando o
jogo acessa o endereco vigiado, o PS5 avisa por uma conexao de volta (porta 755 do PC) com os
registradores, inclusive RIP; o PC responde "continuar".

Limites, conferidos antes de cada envio:
  - comandos permitidos: os de leitura + anexar, desanexar, armar/desarmar vigia e continuar;
  - NAO ha breakpoint de software (que escreveria 0xCC no codigo), nem escrita de registradores,
    nem passo a passo, nem parar ou matar o processo;
  - cada vigia cobre 4 ou 8 bytes, DENTRO da faixa liberada na criacao; no maximo 4 vigias;
  - o tipo do vigia e sempre leitura+escrita (nao ha vigia de execucao).
Formatos conforme referencias/ps5debug-NG-upstream/PROTOCOL.md (secoes 1.9, 2.3 e 7.3).
"""
import socket
import struct
import time

from ps5debug_leitura import PERMITIDOS, ClienteLeitura, ErroPs5Debug

CMD_DEBUG_ATTACH = 0xBDBB0001
CMD_DEBUG_DETACH = 0xBDBB0002
CMD_DEBUG_SET_WATCHPOINT = 0xBDBB0004
CMD_DEBUG_CONTINUE = 0xBDBB0010
PERMITIDOS_VIGIA = PERMITIDOS | {CMD_DEBUG_ATTACH, CMD_DEBUG_DETACH, CMD_DEBUG_SET_WATCHPOINT,
                                 CMD_DEBUG_CONTINUE}

# FreeBSD amd64 `struct reg`: os 15 primeiros registradores, 8 bytes cada, nesta ordem
NOMES_REGS = ("r15", "r14", "r13", "r12", "r11", "r10", "r9", "r8", "rdi", "rsi", "rbp", "rbx",
              "rdx", "rcx", "rax")
PORTA_EVENTOS = 755
TAMANHO_EVENTO = 0x4A0            # 1184 bytes por evento (PROTOCOL.md 1.9)
MAX_VIGIAS = 4
BREAK_EXECUCAO = 0                # vigia de EXECUCAO: dispara ANTES da instrucao no endereco rodar
BREAK_LEITURA_ESCRITA = 3
COMPRIMENTO_DR7 = {4: 3, 8: 2}    # bytes -> codigo do comprimento no DR7
COMPRIMENTO_EXECUCAO = 0          # vigia de execucao cobre 1 byte
ACAO_CONTINUAR = 0


class PararColeta(Exception):
    """Levantada por quem trata um evento para encerrar a coleta de forma limpa."""


class ClienteVigia(ClienteLeitura):
    permitidos = PERMITIDOS_VIGIA

    def __init__(self, conexao, faixa=None):
        super().__init__(conexao)
        self._faixa = faixa            # (inicio, fim) dos enderecos de DADOS que podem ser vigiados
        self._entradas = frozenset()   # enderecos de CODIGO (entradas de funcao) que podem ter vigia de execucao
        self._armados = {}
        self.anexado = False

    @classmethod
    def conectar(cls, host, porta=744, tempo=8.0, faixa=None):
        s = socket.create_connection((host, porta), timeout=tempo)
        s.settimeout(tempo)
        return cls(s, faixa)

    def definir_faixa(self, inicio, fim):
        if self._faixa is not None:
            raise ErroPs5Debug("a faixa vigiavel ja foi definida")
        self._faixa = (inicio, fim)

    def anexar(self, pid):
        self._comando(CMD_DEBUG_ATTACH, struct.pack("<I", pid))
        self.anexado = True

    def vigiar(self, indice, endereco, tamanho):
        if not 0 <= indice < MAX_VIGIAS:
            raise ErroPs5Debug("indice de vigia invalido")
        if tamanho not in COMPRIMENTO_DR7:
            raise ErroPs5Debug("vigia so de 4 ou 8 bytes")
        if self._faixa is None or not self._faixa[0] <= endereco <= self._faixa[1] - tamanho:
            raise ErroPs5Debug("vigia recusado: endereco fora da faixa liberada")
        if endereco % tamanho:
            raise ErroPs5Debug("vigia recusado: endereco desalinhado")
        self._comando(CMD_DEBUG_SET_WATCHPOINT, struct.pack(
            "<IIIIQ", indice, 1, COMPRIMENTO_DR7[tamanho], BREAK_LEITURA_ESCRITA, endereco))
        self._armados[indice] = (endereco, COMPRIMENTO_DR7[tamanho], BREAK_LEITURA_ESCRITA)

    def definir_entradas(self, enderecos):
        """Lista fechada de entradas de funcao onde pode haver vigia de execucao (definida uma vez)."""
        if self._entradas:
            raise ErroPs5Debug("a lista de entradas ja foi definida")
        self._entradas = frozenset(enderecos)

    def vigiar_execucao(self, indice, endereco):
        """Vigia de hardware de EXECUCAO (nao escreve no codigo): so em entradas da lista fechada."""
        if not 0 <= indice < MAX_VIGIAS:
            raise ErroPs5Debug("indice de vigia invalido")
        if endereco not in self._entradas:
            raise ErroPs5Debug("vigia de execucao recusado: endereco fora da lista liberada")
        self._comando(CMD_DEBUG_SET_WATCHPOINT, struct.pack(
            "<IIIIQ", indice, 1, COMPRIMENTO_EXECUCAO, BREAK_EXECUCAO, endereco))
        self._armados[indice] = (endereco, COMPRIMENTO_EXECUCAO, BREAK_EXECUCAO)

    def desarmar(self, indice):
        if indice not in self._armados:
            raise ErroPs5Debug("esse vigia nao foi armado por este cliente")
        endereco, comprimento, tipo = self._armados.pop(indice)
        self._comando(CMD_DEBUG_SET_WATCHPOINT, struct.pack(
            "<IIIIQ", indice, 0, comprimento, tipo, endereco))

    def continuar(self):
        self._comando(CMD_DEBUG_CONTINUE, struct.pack("<I", ACAO_CONTINUAR))

    def desanexar(self):
        self._comando(CMD_DEBUG_DETACH)
        self.anexado = False


def interpretar_evento(dados):
    """Campos uteis do pacote de 1184 bytes que o PS5 manda quando um vigia dispara."""
    if len(dados) != TAMANHO_EVENTO:
        raise ErroPs5Debug("evento com tamanho inesperado (%d bytes)" % len(dados))
    lwpid, status = struct.unpack_from("<II", dados, 0)
    thread = dados[8:48].split(b"\0", 1)[0].decode("ascii", "replace")
    rip = struct.unpack_from("<Q", dados, 0x30 + 136)[0]      # FreeBSD amd64 struct reg: rip em +136
    rsp = struct.unpack_from("<Q", dados, 0x30 + 160)[0]
    dr6 = struct.unpack_from("<Q", dados, 0x420 + 6 * 8)[0]    # dbreg64: DR6 = quais vigias dispararam
    regs = {nome: struct.unpack_from("<Q", dados, 0x30 + 8 * i)[0] for i, nome in enumerate(NOMES_REGS)}
    regs["rip"], regs["rsp"] = rip, rsp
    return {"lwpid": lwpid, "status": status, "thread": thread, "rip": rip, "rsp": rsp,
            "indices": [i for i in range(MAX_VIGIAS) if dr6 >> i & 1], "regs": regs}


class LeitorEventos:
    """Junta pedacos da conexao de volta ate completar um evento; um timeout nao perde bytes."""

    def __init__(self, conexao):
        self._c, self._buf = conexao, b""

    def proximo(self):
        while len(self._buf) < TAMANHO_EVENTO:
            pedaco = self._c.recv(TAMANHO_EVENTO - len(self._buf))     # pode levantar socket.timeout
            if not pedaco:
                raise ErroPs5Debug("o PS5 fechou a conexao de eventos")
            self._buf += pedaco
        dados, self._buf = self._buf, b""
        return interpretar_evento(dados)


def vigiar_acessos(cliente, escuta, pid, vigias, duracao, max_eventos, aviso=print,
                   relogio=time.monotonic, ao_evento=None):
    """Anexa, arma os vigias, coleta eventos e SEMPRE solta o jogo.

    `vigias` = {indice: (endereco, tamanho)} para dados, ou {indice: (endereco, 0, "execucao")}
    para execucao. `escuta` e o socket do PC ja escutando na porta 755 (com timeout). Cada evento
    e respondido com "continuar". `ao_evento(evento)`, se dado, roda ANTES do "continuar" (com a
    thread ainda parada: da para ler memoria) e pode levantar PararColeta para encerrar a coleta.
    Para quando passa `duracao` s, chega a `max_eventos` ou o tratador pede para parar."""
    if not vigias or len(vigias) > MAX_VIGIAS:
        raise ErroPs5Debug("de 1 a %d vigias" % MAX_VIGIAS)
    eventos, conexao = [], None
    try:
        cliente.anexar(pid)
        conexao, _ = escuta.accept()
        conexao.settimeout(0.5)
        leitor = LeitorEventos(conexao)
        for indice, spec in vigias.items():
            if len(spec) == 3 and spec[2] == "execucao":
                cliente.vigiar_execucao(indice, spec[0])
            else:
                cliente.vigiar(indice, spec[0], spec[1])
        aviso("vigias armados (%d); coletando por ate %.0f s ou %d eventos..." % (
            len(vigias), duracao, max_eventos))
        inicio = relogio()
        while relogio() - inicio < duracao and len(eventos) < max_eventos:
            try:
                evento = leitor.proximo()
            except socket.timeout:
                continue
            eventos.append(evento)
            parar = False
            if ao_evento is not None:
                try:
                    ao_evento(evento)
                except PararColeta:
                    parar = True
            cliente.continuar()                  # sempre solta a thread parada, mesmo ao encerrar
            if parar:
                break
    finally:
        for indice in list(vigias):
            try:
                cliente.desarmar(indice)
            except (ErroPs5Debug, OSError):
                pass
        if cliente.anexado:
            try:
                cliente.desanexar()
            except (ErroPs5Debug, OSError):
                pass
        if conexao is not None:
            conexao.close()
    return eventos
