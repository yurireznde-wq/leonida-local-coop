"""Cliente MINIMO do ps5debug-NG (porta 744) que so consegue LER.

Escrito para o Leonida Local Coop a partir do PROTOCOL.md publico do
ps5debug-NG (referencias/ps5debug-NG-upstream). Nao ha nenhuma funcao de
escrita, chamada remota, alocacao ou depuracao: a lista PERMITIDOS e conferida
antes de cada envio. A busca (CMD_PROC_SCAN) tambem so le. O endereco do PS5 e passado na hora e nunca gravado.
"""
import socket
import struct

MAGIC = 0xFFAABBCC
SUCESSO = 0x80000000          # CMD_SUCCESS como chega pela rede (bit-swap)

CMD_PROC_LIST = 0xBDAA0001
CMD_PROC_READ = 0xBDAA0002
CMD_PROC_MAPS = 0xBDAA0004
CMD_PROC_INFO = 0xBDAA000A
CMD_PROC_SCAN = 0xBDAA0009    # busca feita no PS5: so le a memoria e devolve enderecos
CMD_PROC_FIND_XREFS_TO = 0xBDAA0022   # varredura de codigo no PS5: so le e devolve enderecos de instrucoes
PERMITIDOS = frozenset({CMD_PROC_LIST, CMD_PROC_READ, CMD_PROC_MAPS, CMD_PROC_INFO, CMD_PROC_SCAN,
                        CMD_PROC_FIND_XREFS_TO})
FIM_BUSCA = 0xFFFFFFFFFFFFFFFF
MAX_ACHADOS = 100000

LEITURA_MAXIMA = 0x10000      # nunca pedir mais que 64 KiB de uma vez
VARREDURA_MAXIMA = 0x2000000  # nunca pedir varredura de codigo maior que 32 MiB de uma vez


class ErroPs5Debug(Exception):
    pass


class ClienteLeitura:
    permitidos = PERMITIDOS        # subclasses restritas podem ter a sua propria lista

    def __init__(self, conexao):
        self._c = conexao

    @classmethod
    def conectar(cls, host, porta=744, tempo=8.0):
        s = socket.create_connection((host, porta), timeout=tempo)
        s.settimeout(tempo)
        return cls(s)

    def fechar(self):
        try:
            self._c.close()
        except OSError:
            pass

    # ---- baixo nivel
    def _receber(self, n):
        partes, falta = [], n
        while falta:
            bloco = self._c.recv(falta)
            if not bloco:
                raise ErroPs5Debug("conexao encerrada pelo PS5")
            partes.append(bloco)
            falta -= len(bloco)
        return b"".join(partes)

    def _comando(self, cmd, corpo=b""):
        if cmd not in self.permitidos:
            raise ErroPs5Debug("comando bloqueado: nao esta na lista deste cliente")
        self._c.sendall(struct.pack("<III", MAGIC, cmd, len(corpo)) + corpo)
        status = struct.unpack("<I", self._receber(4))[0]
        if status != SUCESSO:
            raise ErroPs5Debug("PS5 respondeu erro 0x%08X ao comando 0x%08X" % (status, cmd))

    @staticmethod
    def _texto(b):
        return b.split(b"\0", 1)[0].decode("utf-8", "replace")

    # ---- comandos
    def processos(self):
        self._comando(CMD_PROC_LIST)
        n = struct.unpack("<I", self._receber(4))[0]
        if n > 4096:
            raise ErroPs5Debug("lista de processos grande demais")
        dados = self._receber(n * 36)
        return [(self._texto(dados[i * 36:i * 36 + 32]),
                 struct.unpack_from("<i", dados, i * 36 + 32)[0]) for i in range(n)]

    def info(self, pid):
        self._comando(CMD_PROC_INFO, struct.pack("<I", pid))
        d = self._receber(188)
        return {"pid": struct.unpack_from("<I", d, 0)[0], "nome": self._texto(d[4:44]),
                "caminho": self._texto(d[44:108]), "titulo": self._texto(d[108:124]),
                "conteudo": self._texto(d[124:188])}

    def mapas(self, pid):
        self._comando(CMD_PROC_MAPS, struct.pack("<I", pid))
        n = struct.unpack("<I", self._receber(4))[0]
        if n > 65536:
            raise ErroPs5Debug("mapa de memoria grande demais")
        d = self._receber(n * 58)
        saida = []
        for i in range(n):
            nome = self._texto(d[i * 58:i * 58 + 32])
            ini, fim, desl, prot = struct.unpack_from("<QQQH", d, i * 58 + 32)
            saida.append({"nome": nome, "inicio": ini, "fim": fim, "deslocamento": desl, "prot": prot})
        return saida

    def buscar_u64(self, pid, valor):
        """Busca (so leitura) feita no PS5 por um valor exato de 8 bytes; devolve enderecos."""
        self._comando(CMD_PROC_SCAN, struct.pack("<IBBI", pid, 6, 0, 8))
        self._c.sendall(struct.pack("<Q", valor))
        status = struct.unpack("<I", self._receber(4))[0]
        if status != SUCESSO:
            raise ErroPs5Debug("PS5 respondeu erro 0x%08X na busca" % status)
        achados = []
        while True:
            endereco = struct.unpack("<Q", self._receber(8))[0]
            if endereco == FIM_BUSCA:
                return achados
            if len(achados) < MAX_ACHADOS:
                achados.append(endereco)

    def referencias_para(self, pid, inicio, tamanho, alvo):
        """Varredura de codigo feita no PS5 (so leitura): enderecos das instrucoes em
        [inicio, inicio + tamanho) cujo operando relativo a RIP aponta para `alvo`."""
        if not 0 < tamanho <= VARREDURA_MAXIMA:
            raise ErroPs5Debug("tamanho de varredura invalido")
        self._comando(CMD_PROC_FIND_XREFS_TO, struct.pack("<IQIQ", pid, inicio, tamanho, alvo))
        achados = []
        while True:
            endereco = struct.unpack("<Q", self._receber(8))[0]
            if endereco == FIM_BUSCA:
                return achados
            if len(achados) < MAX_ACHADOS:
                achados.append(endereco)

    def ler(self, pid, endereco, tamanho):
        if not 0 < tamanho <= LEITURA_MAXIMA:
            raise ErroPs5Debug("tamanho de leitura invalido")
        self._comando(CMD_PROC_READ, struct.pack("<IQI", pid, endereco, tamanho))
        return self._receber(tamanho)
