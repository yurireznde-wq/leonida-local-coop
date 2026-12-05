"""Modelo local de instalação reversível; não se conecta ao PS5.

A instalação exige leitura de volta e tenta desfazer cada alteração se qualquer
etapa falhar. O chamador deve tratar falha de restauração como estado incerto.
"""


class FalhaHook(RuntimeError):
    def __init__(self, etapa, restaurado):
        super().__init__(etapa)
        self.etapa = etapa
        self.restaurado = restaurado


class TransacaoHook:
    def __init__(self, memoria, cave, got, codigo):
        self.memoria = memoria
        self.cave = cave
        self.got = got
        self.codigo = bytes(codigo)
        self.original_cave = None
        self.original_got = None
        self.instalado = False
        self.sujo = False

    def _gravar_conferir(self, endereco, dados):
        self.memoria.escrever(endereco, dados)
        if self.memoria.ler(endereco, len(dados)) != dados:
            raise RuntimeError("leitura de volta diferente")

    def instalar(self):
        if self.instalado or self.sujo:
            raise FalhaHook("estado anterior nao encerrado", False)
        self.original_cave = self.memoria.ler(self.cave, len(self.codigo))
        self.original_got = self.memoria.ler(self.got, 8)
        if self.original_cave != bytes(len(self.codigo)):
            raise FalhaHook("cave ocupada", True)
        if len(self.original_got) != 8:
            raise FalhaHook("GOT ilegivel", True)
        self.sujo = True  # uma escrita pode ocorrer antes de reportar falha
        try:
            self._gravar_conferir(self.cave, self.codigo)
            self._gravar_conferir(self.got, self.cave.to_bytes(8, "little"))
        except Exception as erro:
            restaurado = self.restaurar()
            raise FalhaHook(f"instalacao falhou: {erro}", restaurado) from erro
        self.instalado = True

    def restaurar(self):
        if not self.sujo:
            return True
        # Desarmar primeiro o desvio; só depois apagar o código de destino.
        for endereco, dados in ((self.got, self.original_got),
                                (self.cave, self.original_cave)):
            try:
                self._gravar_conferir(endereco, dados)
            except Exception:
                return False
        self.instalado = False
        self.sujo = False
        return True
