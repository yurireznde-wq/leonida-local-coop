from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
import procurar_ponteiros_controle as pp  # noqa: E402

BASE = 0x400000


class Teste(unittest.TestCase):
    def test_regiao_com_rva_so_dentro_do_jogo(self):
        mapas = [{"nome": "executable", "inicio": BASE, "fim": BASE + 0x1000000, "prot": 3},
                 {"nome": "heap", "inicio": 0x9000000000, "fim": 0x9000100000, "prot": 3}]
        self.assertEqual(pp.regiao(mapas, BASE + 0x123, BASE)["rva"], "0x123")
        self.assertNotIn("rva", pp.regiao(mapas, 0x9000000010, BASE))
        self.assertEqual(pp.regiao(mapas, 0x5, BASE), {"nome": "?"})

    def test_vizinhos(self):
        b = bytearray(0x60)
        struct.pack_into("<Q", b, 0x20, 0xAAAA)
        struct.pack_into("<Q", b, 0x30, 0xBBBB)
        v = pp.vizinhos(bytes(b), BASE, {0xAAAA: "controle0", 0xBBBB: "ped_P1"})
        self.assertEqual(v, [{"desl": 0, "e": "controle0"}, {"desl": 0x10, "e": "ped_P1"}])

    def test_so_le(self):
        self.assertFalse(hasattr(pp.ClienteLeitura, "escrever"))


if __name__ == "__main__":
    unittest.main()
