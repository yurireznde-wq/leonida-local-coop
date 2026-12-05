import importlib.util
from pathlib import Path
import struct
import sys
import unittest

p = Path(__file__).resolve().parents[1] / "ferramentas" / "localizar_clone.py"
sys.path.insert(0, str(p.parent))
spec = importlib.util.spec_from_file_location("localizar_clone", p)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class TesteCandidatos(unittest.TestCase):
    def test_encontra_apenas_ped_perto(self):
        data = bytearray(0x400)
        sig = b"PEDCLASS"
        for off, xyz, handle in ((0x100, (2.0, 0.0, 0.0), 0x46),
                                 (0x200, (100.0, 0.0, 0.0), 0x47)):
            data[off:off + 8] = sig
            struct.pack_into("<3f", data, off + 0x70, *xyz)
            struct.pack_into("<I", data, off + 0x9C, handle)
        achados = mod.candidatos(data, 0x1000, sig, 0x9999, (0.0, 0.0, 0.0))
        self.assertEqual(len(achados), 1)
        self.assertEqual(achados[0][0], 0x1100)


if __name__ == "__main__":
    unittest.main()
