from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "prototipos"))
from trampolim_script import Recusa, montar, montar_antes_da_chamada  # noqa: E402

SITE = 0x400000 + 0xF954D4
TRAMP = SITE + 0x100000
CONTADOR = 0x100000000
ALVO = 0x400000 + 0xA3E9C70
DISP = ALVO - (SITE + 11)
ORIGINAIS = b"\x41\xff\xd4\x48\x83\x3d" + DISP.to_bytes(4, "little", signed=True) + b"\x00"


class TesteTrampolim(unittest.TestCase):
    def test_chamada_e_comparacao_preservadas(self):
        patch, codigo, alvo = montar(SITE, ORIGINAIS, TRAMP, CONTADOR)
        self.assertEqual(len(patch), 11)
        self.assertEqual(alvo, ALVO)
        self.assertEqual(patch[0], 0xE9)
        self.assertEqual(codigo[:4], b"\x9c\x50\x48\xb8")
        self.assertIn(ORIGINAIS[:3], codigo)
        self.assertTrue(codigo.endswith(b"\xe9" + (SITE + 11 - (TRAMP + len(codigo))).to_bytes(4, "little", signed=True)))

    def test_recusa_bytes_modificados_ou_salto_distante(self):
        for original in (ORIGINAIS[:3], b"\x90" * 11,
                         b"\x41\xff\xd4" + b"\x90" * 8):
            with self.assertRaises(Recusa):
                montar(SITE, original, TRAMP, CONTADOR)
        with self.assertRaises(Recusa):
            montar(SITE, ORIGINAIS, SITE + (1 << 32), CONTADOR)


    def test_recusa_enderecos_sobrepostos(self):
        for tramp, contador in ((SITE + 2, CONTADOR),
                                (TRAMP, SITE + 4),
                                (TRAMP, TRAMP + 8)):
            with self.subTest(tramp=tramp, contador=contador), self.assertRaises(Recusa):
                montar(SITE, ORIGINAIS, tramp, contador)
        with self.assertRaises(Recusa):
            montar(SITE, ORIGINAIS, TRAMP, 1 << 64)


class TesteAntesDaChamada(unittest.TestCase):
    SITE_ANTES = SITE - 15
    ORIGINAIS_ANTES = bytes.fromhex("48 63 88 10 fb ff ff 44 89 ac c8 0c f7 ff ff")

    def test_preserva_call_e_cmp_no_lugar(self):
        patch, codigo = montar_antes_da_chamada(self.SITE_ANTES, self.ORIGINAIS_ANTES,
                                                TRAMP, CONTADOR)
        self.assertEqual(len(patch), 15)
        self.assertEqual(self.SITE_ANTES + len(patch), SITE)
        self.assertIn(self.ORIGINAIS_ANTES, codigo)
        self.assertTrue(codigo.endswith(b"\xe9" +
            (SITE - (TRAMP + len(codigo))).to_bytes(4, "little", signed=True)))

    def test_recusa_instrucao_mudada_e_sobreposicao(self):
        with self.assertRaises(Recusa):
            montar_antes_da_chamada(self.SITE_ANTES, b"\x90" * 15, TRAMP, CONTADOR)
        with self.assertRaises(Recusa):
            montar_antes_da_chamada(self.SITE_ANTES, self.ORIGINAIS_ANTES,
                                    self.SITE_ANTES + 5, CONTADOR)
        with self.assertRaises(Recusa):
            montar_antes_da_chamada(self.SITE_ANTES, self.ORIGINAIS_ANTES,
                                    TRAMP, TRAMP + 5)

if __name__ == "__main__":
    unittest.main()



