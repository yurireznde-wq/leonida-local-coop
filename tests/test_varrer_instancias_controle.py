"""Cenarios de cobertura da varredura de instancias, sem PS5."""
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "ferramentas"))
import varrer_instancias_controle as vi

BASE = 0x400000
PED = 0x1100100000
VT = BASE + vi.VTABLE_RVA


class Fake:
    def __init__(self, dados, erro=None):
        self.dados, self.erro = dados, erro

    def ler(self, pid, inicio, tamanho):
        if inicio == self.erro:
            raise OSError("falha simulada")
        return bytes(self.dados.get(a, 0) for a in range(inicio, inicio + tamanho))


class TesteInstancias(unittest.TestCase):
    def test_qword_exato_e_alinhado(self):
        b = bytearray(40)
        struct.pack_into("<Q", b, 8, VT)
        struct.pack_into("<Q", b, 24, PED)
        b[1:9] = struct.pack("<Q", VT)  # desalinhar; nao deve criar outro hit
        self.assertEqual(vi.analisar_bloco(b, 0x1000, VT, PED),
                         [(0x1000 + 24, "P1")])

    def test_controle_positivo_e_falha_preservados(self):
        inicio = BASE + vi.RVA_PED_JOGADOR
        b = bytearray(vi.BLOCO * 2)
        struct.pack_into("<Q", b, 0, PED)
        struct.pack_into("<Q", b, vi.BLOCO + 16, VT)
        dados = {inicio + i: x for i, x in enumerate(b)}
        hits, falhas, blocos, omitidos = vi.varrer([Fake(dados)], 1,
            [{"inicio": inicio, "fim": inicio + len(b)}], BASE, VT, PED,
            tempo_max=10)
        self.assertEqual((falhas, blocos, omitidos), (0, 2, []))
        self.assertIn((inicio, "P1"), hits)
        self.assertIn((inicio + vi.BLOCO + 16, "vtable"), hits)
        _, falhas, _, _ = vi.varrer([Fake(dados, inicio + vi.BLOCO)], 1,
            [{"inicio": inicio, "fim": inicio + len(b)}], BASE, VT, PED,
            tempo_max=10)
        self.assertEqual(falhas, 1)


if __name__ == "__main__":
    unittest.main()
