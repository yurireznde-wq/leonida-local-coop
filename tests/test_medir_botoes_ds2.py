from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
import medir_botoes_ds2 as mb  # noqa: E402


def quadro(bt=0, gatilho=0, lx=0.0):
    b = bytearray(mb.TAM)
    struct.pack_into("<I", b, 0x30, bt)
    struct.pack_into("<f", b, 0x38, lx)
    struct.pack_into("<I", b, 0x48, gatilho)
    return bytes(b)


class Teste(unittest.TestCase):
    def test_bits_na_ordem_e_repeticao(self):
        am = [(0.0, quadro()), (0.1, quadro(0x40)), (0.2, quadro()), (0.3, quadro(0x20)),
              (0.4, quadro()), (0.5, quadro(0x40)), (0.6, quadro(0x40 | 0x10))]
        evs = mb.eventos(am)
        self.assertEqual(mb.bits_na_ordem(evs), ["0x00000040", "0x00000020", "0x00000010"])
        self.assertEqual(sum(1 for e in evs if e.get("bit") == "0x00000040"), 2)

    def test_ignora_analogico_e_anota_outros_campos(self):
        am = [(0.0, quadro()), (0.1, quadro(lx=0.7)), (0.2, quadro(gatilho=0xFF))]
        evs = mb.eventos(am)
        self.assertEqual(evs, [{"t": 0.2, "campo": "+0x48", "de": "0x00000000", "para": "0x000000ff"}])

    def test_cliente_so_le(self):
        self.assertFalse(hasattr(mb.ClienteLeitura, "escrever"))


if __name__ == "__main__":
    unittest.main()
