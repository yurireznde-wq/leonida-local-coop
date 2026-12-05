"""Testes no PC da busca do ritmo do passo nos pedestres (rua simulada)."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import procurar_ritmo_npcs as mod  # noqa: E402
from test_teste_mover_clone import HEAP, P1, SIG, PS5Falso  # noqa: E402

# (velocidade m/s, ritmo) de cada pedestre; P1 parado vem antes
RUA = [(0.0, 0.0), (0.0, 0.0), (1.4, 1.0), (1.2, 1.0), (4.0, 2.0), (12.0, 0.0), (1.6, 1.0)]


class PS5Rua(PS5Falso):
    """[[ped+0x1C8]+0x10]+0x40 = ritmo. Distratores: ped+0x500 velocidade, ped+0x504
    constante 1, ped+0x508 = 1 em qualquer movimento (inclusive carro)."""

    def __init__(self, rua=RUA):
        super().__init__("mantem")
        self.t = 0.0
        self.peds = [(P1, 0.0, 0.0)] + [(P1 + 0x2000 * (k + 1), v, r) for k, (v, r) in enumerate(rua)]
        for k, (ped, _, _) in enumerate(self.peds):
            n1, n2 = HEAP + 0x740000 + k * 0x2000, HEAP + 0x741000 + k * 0x2000
            o = ped - HEAP
            self.heap[o:o + 8] = SIG
            struct.pack_into("<I", self.heap, o + 0x9C, 0x50 + k)
            struct.pack_into("<Q", self.heap, o + 0x1C8, n1)
            struct.pack_into("<Q", self.heap, n1 - HEAP + 0x10, n2)
            self._n2 = getattr(self, "_n2", []) + [n2]

    def ler(self, pid, endereco, tamanho):
        self.t += 0.001
        for k, (ped, v, r) in enumerate(self.peds):
            o = ped - HEAP
            struct.pack_into("<3f", self.heap, o + 0x70, 100.0 + 3 * k + v * self.t, 205.0, 10.0)
            struct.pack_into("<3f", self.heap, o + 0x500, v, 1.0, 1.0 if v else 0.0)
            struct.pack_into("<f", self.heap, self._n2[k] - HEAP + 0x40, r)
        return super().ler(pid, endereco, tamanho)

    def dormir(self, s):
        self.t += s

    def relogio(self):
        return self.t


def rodar(ps5):
    amostras, info = mod.coletar([ps5, ps5, ps5], dormir=ps5.dormir, relogio=ps5.relogio,
                                 aviso=lambda *_: None)
    return mod.analisar(amostras), info


class TesteRitmoNpcs(unittest.TestCase):
    def test_acha_ritmo_e_ignora_carro_e_distratores(self):
        reg, info = rodar(PS5Rua())
        self.assertEqual(reg["classes"]["andando"], 3)
        self.assertEqual(reg["classes"]["correndo"], 1)
        self.assertGreaterEqual(reg["classes"]["parado"], 3)
        caminhos = [c["caminho"] for c in reg["candidatos"]]
        self.assertEqual(caminhos[0], "[[ped+0x1c8]+0x10]+0x40")
        for distrator in ("ped+0x500", "ped+0x504", "ped+0x508"):
            self.assertNotIn(distrator, caminhos)
        self.assertEqual(reg["candidatos"][0]["mediana"]["andando"], 1.0)

    def test_um_so_andando_nao_basta(self):
        reg, _ = rodar(PS5Rua([(0.0, 0.0), (1.4, 1.0)]))
        self.assertEqual(reg["candidatos"], [])

    def test_classes(self):
        self.assertEqual(mod.classe(0.1), "parado")
        self.assertEqual(mod.classe(1.5), "andando")
        self.assertEqual(mod.classe(4.0), "correndo")
        self.assertIsNone(mod.classe(12.0))      # veiculo
        self.assertIsNone(mod.classe(2.8))       # entre classes


if __name__ == "__main__":
    unittest.main()
