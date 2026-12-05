import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sonda"))
from analisar_log import analisar


class AnalisarLogTest(unittest.TestCase):
    def test_duas_entradas_e_encerramento(self):
        texto = """sonda: iniciada
P1: usuario=0x10000001 conectado=1 botoes=0x00000001 L=(128,128) R=(128,128) L2=0 R2=0 t=100ms
P2: usuario=0x10000002 conectado=1 botoes=0x00000000 L=(220,128) R=(128,128) L2=0 R2=0 t=200ms
sonda: encerrada; handles proprios fechados
"""
        r = analisar(texto)
        self.assertTrue(r["usuarios_distintos"])
        self.assertTrue(r["dois_conectados"])
        self.assertTrue(r["atividade_em_ambos"])
        self.assertTrue(r["encerrada"])
        self.assertEqual(r["erros"], [])

    def test_nao_conclui_sucesso_com_usuario_duplicado(self):
        texto = """sonda: iniciada
P1: usuario=0x10000001 conectado=1 botoes=0x00000001 L=(128,128) R=(128,128) L2=0 R2=0 t=100ms
P2: usuario=0x10000001 conectado=1 botoes=0x00000001 L=(128,128) R=(128,128) L2=0 R2=0 t=200ms
"""
        r = analisar(texto)
        self.assertFalse(r["usuarios_distintos"])
        self.assertFalse(r["encerrada"])


if __name__ == "__main__":
    unittest.main()
