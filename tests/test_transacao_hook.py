import importlib.util
from pathlib import Path
import unittest

arquivo = Path(__file__).resolve().parents[1] / "prototipos" / "transacao_hook.py"
spec = importlib.util.spec_from_file_location("transacao_hook", arquivo)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class MemoriaFalsa:
    def __init__(self):
        self.dados = {100: b"\0" * 4, 200: b"ORIGINAL"}
        self.falha = None

    def ler(self, endereco, tamanho):
        return self.dados[endereco][:tamanho]

    def escrever(self, endereco, dados):
        if self.falha == (endereco, dados):
            raise RuntimeError("falha simulada")
        self.dados[endereco] = bytes(dados)


class TesteTransacao(unittest.TestCase):
    def setUp(self):
        self.memoria = MemoriaFalsa()
        self.hook = mod.TransacaoHook(self.memoria, 100, 200, b"CODE")

    def test_instala_e_restaura(self):
        self.hook.instalar()
        self.assertEqual(self.memoria.dados[200], (100).to_bytes(8, "little"))
        self.assertTrue(self.hook.restaurar())
        self.assertEqual(self.memoria.dados[100], b"\0" * 4)
        self.assertEqual(self.memoria.dados[200], b"ORIGINAL")

    def test_falha_no_got_desfaz_cave(self):
        self.memoria.falha = (200, (100).to_bytes(8, "little"))
        with self.assertRaises(mod.FalhaHook) as captura:
            self.hook.instalar()
        self.assertTrue(captura.exception.restaurado)
        self.assertEqual(self.memoria.dados[100], b"\0" * 4)

    def test_falha_na_restauracao_retorna_incerteza(self):
        self.hook.instalar()
        self.memoria.falha = (200, b"ORIGINAL")
        self.assertFalse(self.hook.restaurar())
        self.assertTrue(self.hook.sujo)
        self.assertEqual(self.memoria.dados[100], b"CODE")

    def test_cave_ocupada_nao_escreve(self):
        self.memoria.dados[100] = b"USED"
        with self.assertRaises(mod.FalhaHook):
            self.hook.instalar()
        self.assertEqual(self.memoria.dados[200], b"ORIGINAL")


if __name__ == "__main__":
    unittest.main()
