import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ferramentas"))
import mapear_botao_jogador as mod  # noqa: E402


def j(campo_x, ruido):
    b = bytearray(0x20)
    struct.pack_into("<I", b, 0x8, campo_x)       # segue o X
    struct.pack_into("<I", b, 0x10, ruido)        # muda sem relacao
    return bytes(b)


class TestePontuar(unittest.TestCase):
    def test_campo_que_segue_o_x_vem_primeiro(self):
        am = [(x, j(1 if x else 0, i % 3)) for i, x in enumerate([0, 0, 1, 1, 0, 0, 1, 0, 1, 1, 0, 0])]
        r = mod.pontuar(am)
        self.assertEqual(r[0][:3], (0x8, 1.0, 0))
        self.assertLess(dict((d, s) for d, s, _, _ in r)[0x10], 1.0)

    def test_sem_apertos_suficientes_nao_pontua(self):
        self.assertEqual(mod.pontuar([(False, j(0, 0)), (True, j(1, 0))]), [])


if __name__ == "__main__":
    unittest.main()
