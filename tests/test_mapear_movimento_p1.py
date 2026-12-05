import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ferramentas"))
import mapear_movimento_p1 as mm  # noqa: E402


def ped(desejada, ruido, nan=False):
    b = bytearray(0x40)
    struct.pack_into("<f", b, 0x10, desejada)            # segue o analogico
    struct.pack_into("<f", b, 0x20, ruido)               # nao segue
    struct.pack_into("<f", b, 0x30, 7.0)                 # constante
    struct.pack_into("<f", b, 0x34, float("nan") if nan else 1.0)
    return bytes(b)


class TestMapearMovimento(unittest.TestCase):
    def amostras(self):
        saida = []
        for i in range(60):
            forca = (0.0, 0.5, 1.0)[i // 20]
            saida.append((forca, forca * 5, ped({0.0: 0.0, 0.5: 1.0, 1.0: 2.0}[forca], (i * 37 % 11) / 10, i == 3)))
        return saida

    def test_campo_que_segue_o_analogico_vem_primeiro(self):
        r = mm.pontuar(self.amostras())
        self.assertEqual(r[0]["desl"], 0x10)
        self.assertGreater(r[0]["r_analogico"], 0.95)
        self.assertEqual(r[0]["medias"], {"parado": 0.0, "andando": 1.0, "correndo": 2.0})

    def test_ignora_constantes_e_valores_invalidos(self):
        desl = {x["desl"] for x in mm.pontuar(self.amostras())}
        self.assertNotIn(0x30, desl)
        self.assertNotIn(0x34, desl)

    def test_poucas_amostras_nao_pontua(self):
        self.assertEqual(mm.pontuar(self.amostras()[:5]), [])

    def test_sem_ps5_nao_conecta(self):
        with self.assertRaises(SystemExit):
            mm.principal([])


if __name__ == "__main__":
    unittest.main()
