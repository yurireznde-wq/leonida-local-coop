import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ferramentas"))
import ler_pedido_salto as mod  # noqa: E402

BASE = 0x400000
TABELA, ARMAZEM, COMPS = 0x9000000, 0x9100000, 0x9200000


class Memoria:
    def __init__(self):
        self.m = {}
        self.gravar(BASE + mod.RVA_COMP_PASSO_LINHA, struct.pack("<I", 0x50))
        self.gravar(BASE + mod.RVA_COMP_TABELA, struct.pack("<Q", TABELA))
        self.gravar(BASE + mod.RVA_COMP_ARMAZEM, struct.pack("<Q", ARMAZEM))
        self.gravar(ARMAZEM + 0x2C0, struct.pack("<2Q", COMPS, 0x2000))
        self.gravar(TABELA + (1 * 0x50 + 0x2C) * 2, struct.pack("<H", 3))        # entidade 1 -> slot 3
        self.gravar(TABELA + (2 * 0x50 + 0x2C) * 2, struct.pack("<H", 0xFFFF))   # entidade 2 sem componente
        self.gravar(COMPS + 3 * 0x2000 + mod.JANELA[0], bytes(mod.JANELA[1]))
        self.gravar(COMPS + 3 * 0x2000 + mod.PEDIDO, struct.pack("<i", -1))

    def gravar(self, a, dados):
        for i, b in enumerate(dados):
            self.m[a + i] = b

    def ler(self, pid, a, n):
        return bytes(self.m.get(a + i, 0) for i in range(n))


class TesteComponente(unittest.TestCase):
    def test_conta_igual_a_0x11500(self):
        mem = Memoria()
        self.assertEqual(mod.componente(mem, 1, BASE, 0x460001), COMPS + 3 * 0x2000)
        self.assertIsNone(mod.componente(mem, 1, BASE, 0x460002))       # slot 0xFFFF
        self.assertIsNone(mod.componente(mem, 1, BASE, 0x480001))       # outra classe de entidade

    def test_acompanhar_guarda_mudancas_do_pedido(self):
        mem = Memoria()
        comp = COMPS + 3 * 0x2000
        t = [0.0]

        def dormir(s):
            t[0] += 0.5
            if t[0] == 1.0:
                mem.gravar(comp + mod.PEDIDO, struct.pack("<i", 2))
            if t[0] == 1.5:
                mem.gravar(comp + mod.PEDIDO, struct.pack("<i", -1))
        leituras, mudancas = mod.acompanhar(mem, 1, comp, 3, dormir, lambda: t[0], aviso=lambda *_: None)
        self.assertEqual([m["pedido"] for m in mudancas], [-1, 2, -1])
        self.assertEqual(leituras, 6)


if __name__ == "__main__":
    unittest.main()
