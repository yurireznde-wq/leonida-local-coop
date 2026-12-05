from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
import catalogo_comandos as cc  # noqa: E402

POS = (100.0, 200.0, 10.0)


class Teste(unittest.TestCase):
    def test_monta_handles_e_valores(self):
        rva, n, pre, a = cc.montar({"rva": "0x6D425B0", "args": [
            {"o": 0, "t": "clone"}, {"o": 0x10, "t": "carro_p1"}, {"o": 0x20, "t": "i", "v": -1},
            {"o": 0x28, "t": "vec_rel", "v": [1, 0, 0]}]}, POS)
        self.assertEqual(rva, 0x6D425B0)
        self.assertEqual(n, 7)                                    # argumentos ate 0x34 -> 7 palavras
        self.assertEqual(pre, (1 << 4 | 0) | ((3 << 4 | 2) << 8))
        self.assertEqual(struct.unpack_from("<i", a, 0x20)[0], -1)
        self.assertEqual(struct.unpack_from("<3f", a, 0x28), (101.0, 200.0, 10.0))
        self.assertEqual(len(a), cc.TAM_ARGS)

    def test_recusas(self):
        ruins = [
            {"rva": "0x6C7C1D0", "args": [{"o": 0, "t": "clone"}]},          # fora da lista
            {"rva": "0x6D425B0", "args": [{"o": 0, "t": "p1"}]},             # P1 como alvo principal
            {"rva": "0x6D425B0", "args": [{"o": 0x10, "t": "clone"}]},       # falta o clone em 0
            {"rva": "0x6D425B0", "args": [{"o": 0, "t": "clone"}, {"o": 0x8, "t": "p1"}]},
            {"rva": "0x6D425B0", "args": [{"o": 0, "t": "clone"}, {"o": 0x7C, "t": "q", "v": 1}]},
            {"rva": "0x6D425B0", "args": [{"o": 0, "t": "clone"}, {"o": 0x14, "t": "carro_p1"}]},
            {"rva": "0x6D425B0", "args": [{"o": 0, "t": "clone"}, {"o": 0x10, "t": "xx"}]},
            {"rva": "0x6D425B0", "args": [{"o": 0, "t": "clone"}], "n": 17},
            {"args": []},
        ]
        for p in ruins:
            with self.assertRaises(cc.PedidoInvalido, msg=p):
                cc.montar(p, POS)

    def test_lista(self):
        self.assertIn(0x6D39650, cc.TAREFAS)                    # IR_RETO_ATE_PONTO (validado)
        self.assertNotIn(0x6C7C1D0, cc.PERMITIDOS)              # PLAYER_PED_ID: nao e comando no clone
        self.assertTrue(all(0x1000 <= r < 0x8F6C000 for r in cc.PERMITIDOS))


if __name__ == "__main__":
    unittest.main()
