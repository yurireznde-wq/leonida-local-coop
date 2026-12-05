"""Clientes ps5debug-NG que leem como ps5debug_leitura e escrevem SO posicao.

ClienteEscritaPosicao (teste unico):
  - um unico endereco (pid + endereco) liberado por conexao, escolhido depois
    da identificacao do clone;
  - exatamente 12 bytes (3 floats finitos: x, y, z);
  - no maximo 2 escritas por conexao (deslocar e restaurar).
ClienteEscritaPonte (ponte do controle):
  - um unico endereco liberado por conexao;
  - exatamente 8 bytes (x, y finitos); z fica com o jogo (gravidade/chao);
  - no maximo 1 escrita a cada 40 ms e 7000 por conexao (~5 min a 20 Hz).
Formato do CMD_PROC_WRITE conforme referencias/ps5debug-NG-upstream/PROTOCOL.md:
corpo {u32 pid; u64 endereco; u32 tamanho}, um status, os dados, outro status.
O endereco do PS5 e passado na hora e nunca gravado.
"""
import math
import struct
import time

from ps5debug_leitura import MAGIC, SUCESSO, ClienteLeitura, ErroPs5Debug

CMD_PROC_WRITE = 0xBDAA0003
TAMANHO_POSICAO = 12
MAX_ESCRITAS = 2
INTERVALO_PONTE_S = 0.04
MAX_ESCRITAS_PONTE = 7000


class EscritaIncerta(ErroPs5Debug):
    """O PS5 aceitou o pedido mas nao confirmou a escrita: reler antes de agir."""


class _ClienteEscritaLimitada(ClienteLeitura):
    def __init__(self, conexao):
        super().__init__(conexao)
        self._liberado = None
        self.escritas = 0

    def liberar(self, pid, endereco):
        if self._liberado is not None:
            raise ErroPs5Debug("ja existe um endereco liberado nesta conexao")
        if endereco <= 0 or endereco % 4:
            raise ErroPs5Debug("endereco de posicao invalido")
        self._liberado = (pid, endereco)

    def _conferir(self, pid, endereco, valores, maximo):
        if self._liberado != (pid, endereco):
            raise ErroPs5Debug("escrita recusada: endereco nao liberado")
        if self.escritas >= maximo:
            raise ErroPs5Debug("escrita recusada: limite de %d escritas" % maximo)
        if not all(math.isfinite(c) for c in valores):
            raise ErroPs5Debug("escrita recusada: posicao invalida")

    def _escrever(self, pid, endereco, dados):
        corpo = struct.pack("<IQI", pid, endereco, len(dados))
        self.escritas += 1
        self._c.sendall(struct.pack("<III", MAGIC, CMD_PROC_WRITE, len(corpo)) + corpo)
        status = struct.unpack("<I", self._receber(4))[0]
        if status != SUCESSO:
            raise ErroPs5Debug("PS5 recusou a escrita (0x%08X); nada foi enviado" % status)
        self._c.sendall(dados)
        status = struct.unpack("<I", self._receber(4))[0]
        if status != SUCESSO:
            raise EscritaIncerta("PS5 nao confirmou a escrita (0x%08X)" % status)


class ClienteEscritaPosicao(_ClienteEscritaLimitada):
    def escrever_posicao(self, pid, endereco, xyz):
        if len(xyz) != 3:
            raise ErroPs5Debug("escrita recusada: posicao invalida")
        self._conferir(pid, endereco, xyz, MAX_ESCRITAS)
        self._escrever(pid, endereco, struct.pack("<3f", *xyz))


class ClienteEscritaFloat(_ClienteEscritaLimitada):
    """Teste de campo unico: 4 bytes (1 float finito), um endereco, no maximo 2 escritas."""

    def escrever_float(self, pid, endereco, valor):
        self._conferir(pid, endereco, (valor,), MAX_ESCRITAS)
        self._escrever(pid, endereco, struct.pack("<f", valor))


class ClienteEscritaInteiro(_ClienteEscritaLimitada):
    """Teste de campo unico: 4 bytes (1 int32), um endereco, no maximo 2 escritas (ligar e voltar)."""

    def escrever_int(self, pid, endereco, valor):
        if not isinstance(valor, int) or not -0x80000000 <= valor <= 0x7FFFFFFF:
            raise ErroPs5Debug("escrita recusada: valor fora de int32")
        self._conferir(pid, endereco, (valor,), MAX_ESCRITAS)
        self._escrever(pid, endereco, struct.pack("<i", valor))


class ClienteEscritaPonte(_ClienteEscritaLimitada):
    relogio = staticmethod(time.monotonic)

    def __init__(self, conexao):
        super().__init__(conexao)
        self._ultima = None

    def escrever_xy(self, pid, endereco, x, y):
        self._conferir(pid, endereco, (x, y), MAX_ESCRITAS_PONTE)
        agora = self.relogio()
        if self._ultima is not None and agora - self._ultima < INTERVALO_PONTE_S:
            raise ErroPs5Debug("escrita recusada: mais de 1 a cada %d ms"
                               % round(INTERVALO_PONTE_S * 1000))
        self._ultima = agora
        self._escrever(pid, endereco, struct.pack("<2f", x, y))
