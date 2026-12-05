import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ferramentas"))
import ler_salto_vivo as mod  # noqa: E402
from test_ler_pedido_salto import BASE, COMPS, Memoria  # noqa: E402

ARMAZEM, TAM = 0x9500000, 0x100
P1, PERTO, LONGE, SEM_COMP = 0x9600000, 0x9601000, 0x9602000, 0x9603000


class Cenario(Memoria):
    def __init__(self):
        super().__init__()
        for ped, pos, ident in ((P1, (0, 0, 0), 0x460005), (PERTO, (3, 4, 0), 0x460001),
                                (LONGE, (100, 0, 0), 0x460001), (SEM_COMP, (1, 0, 0), 0x460002)):
            self.gravar(ped + 0x70, struct.pack("<3f", *pos))
            self.gravar(ped + 0x9C, struct.pack("<I", ident))
        for i, dono in enumerate((P1, PERTO, LONGE, SEM_COMP, PERTO)):
            self.gravar(ARMAZEM + i * TAM + mod.DESL_PED, struct.pack("<Q", dono))


class TesteCandidatos(unittest.TestCase):
    def test_so_peds_perto_com_componente_e_pedido(self):
        saida = mod.candidatos_clone(Cenario(), 1, BASE, ARMAZEM, TAM, range(5), P1)
        self.assertEqual([(x["dist_m"], x["tem_componente"]) for x in saida], [(1.0, False), (5.0, True)])
        self.assertEqual(saida[1]["pedido"], -1)
        self.assertNotIn(hex(COMPS), str(saida))            # o log nao leva enderecos absolutos


if __name__ == "__main__":
    unittest.main()
