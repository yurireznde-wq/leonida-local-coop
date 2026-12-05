import importlib.util
import os
import struct
import unittest


CAMINHO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "ferramentas", "p2_probe.py")
spec = importlib.util.spec_from_file_location("p2_probe", CAMINHO)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class P2ProbeTests(unittest.TestCase):
    def test_stub_patch_enderecos_e_jne(self):
        shared = 0x12345000
        orig = 0x1060A780
        blob = mod.gerar_cave_stub(shared, orig)
        self.assertGreater(len(blob), 64)
        self.assertIn(struct.pack("<Q", shared), blob)
        self.assertIn(struct.pack("<Q", orig), blob)
        self.assertNotIn(struct.pack("<Q", 0x1122334455667788), blob)
        self.assertNotIn(struct.pack("<Q", 0x8877665544332211), blob)
        jne = blob.find(b"\x75")
        self.assertGreater(jne, 0)
        rel = blob[jne + 1]
        self.assertGreater(rel, 0)

    def test_shared_context_layout(self):
        base = 0x400000
        shared = 0x12345000
        bloco = mod.montar_shared(base, shared, mod.HANDLER_CLONE_PED,
                                  [77, 0, 1, 1, 0])
        self.assertEqual(struct.unpack_from("<I", bloco, 0)[0], 0)
        self.assertEqual(struct.unpack_from("<Q", bloco, 8)[0],
                         base + mod.HANDLER_CLONE_PED)
        self.assertEqual(struct.unpack_from("<I", bloco, 16)[0], 5)
        args = struct.unpack_from("<16Q", bloco, mod.ARGS_OFFSET)
        self.assertEqual(args[:5], (77, 0, 1, 1, 0))
        self.assertEqual(struct.unpack_from("<Q", bloco,
                                            mod.CTX_OFFSET)[0],
                         shared + mod.RET_OFFSET)
        self.assertEqual(struct.unpack_from("<I", bloco,
                                            mod.CTX_OFFSET + 8)[0], 5)
        self.assertEqual(struct.unpack_from("<Q", bloco,
                                            mod.CTX_OFFSET + 16)[0],
                         shared + mod.ARGS_OFFSET)


if __name__ == "__main__":
    unittest.main()
