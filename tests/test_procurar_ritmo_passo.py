"""Testes no PC da busca so de leitura do ritmo do passo por fotos (P1 simulado)."""
from pathlib import Path
import math
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import procurar_ritmo_passo as mod  # noqa: E402
from sonda_leitura_p1 import Recusa  # noqa: E402
from test_teste_mover_clone import HEAP, P1, PS5Falso  # noqa: E402

N1, N2 = HEAP + 0x720000, HEAP + 0x730000


class PS5Andando(PS5Falso):
    """P1: parado 0-10 s, anda 1,5 m/s 10-25 s, corre 4 m/s 25-40 s, dispara 6,5 m/s 40-55 s.
    [[P1+0x1C8]+0x10]+0x40 = ritmo 0/1/2/3 (nivel 2). Distratores: P1+0x500 velocidade
    em m/s; P1+0x504 sempre 1,0; P1+0x508 = 0 parado e 1,0 em qualquer movimento."""

    def __init__(self, ate=55.0):
        super().__init__("mantem")
        self.t, self.ate = 0.0, ate
        struct.pack_into("<Q", self.heap, P1 - HEAP + 0x1C8, N1)
        struct.pack_into("<Q", self.heap, N1 - HEAP + 0x10, N2)

    def _estado(self):
        t = min(self.t, self.ate)
        if t < 10:
            return 0.0, 0.0, 0.0
        if t < 25:
            return 1.5 * (t - 10), 1.5, 1.0
        if t < 40:
            return 22.5 + 4.0 * (t - 25), 4.0, 2.0
        if t < 55:
            return 82.5 + 6.5 * (t - 40), 6.5, 3.0
        return 180.0, 0.0, 0.0

    def ler(self, pid, endereco, tamanho):
        self.t += 0.005
        x, vel, ritmo = self._estado()
        o = P1 - HEAP
        struct.pack_into("<3f", self.heap, o + 0x70, 100.0 + x, 200.0, 10.0)
        struct.pack_into("<3f", self.heap, o + 0x500, vel, 1.0, 1.0 if vel else 0.0)
        struct.pack_into("<f", self.heap, N2 - HEAP + 0x40, ritmo)
        rumo = ((0.2 * self.t + math.pi) % (2 * math.pi)) - math.pi      # vira devagar
        struct.pack_into("<2f", self.heap, o + 0x50, -math.sin(rumo), math.cos(rumo))
        struct.pack_into("<2f", self.heap, N2 - HEAP + 0x48, rumo, math.degrees(rumo) + 10.0)
        return super().ler(pid, endereco, tamanho)

    def dormir(self, s):
        self.t += s

    def relogio(self):
        return self.t


def rodar(ps5, duracao=70):
    pid, base, ped, blocos = mod.montar_blocos(ps5)
    fotos, _ = mod.fotografar(ps5, pid, base, ped, blocos, duracao, dormir=ps5.dormir,
                              relogio=ps5.relogio, aviso=lambda *_: None,
                              clientes=[ps5, ps5, ps5])
    return mod.analisar(fotos, blocos)


class TesteRitmo(unittest.TestCase):
    def test_acha_ritmo_no_nivel_2_e_descarta_distratores(self):
        reg = rodar(PS5Andando())
        caminhos = [c["caminho"] for c in reg["candidatos"]]
        self.assertEqual(reg["fotos"]["andando"], 2)
        self.assertEqual(reg["fotos"]["correndo"], 2)
        self.assertIn("[[ped+0x1c8]+0x10]+0x40", caminhos)
        for distrator in ("ped+0x500", "ped+0x504", "ped+0x508"):
            self.assertNotIn(distrator, caminhos)
        achado = reg["candidatos"][0]
        self.assertEqual(achado["caminho"], "[[ped+0x1c8]+0x10]+0x40")
        self.assertEqual(achado["medias"]["andando"], 1.0)

    def test_acha_o_rumo(self):
        ps5 = PS5Andando()
        pid, base, ped, blocos = mod.montar_blocos(ps5)
        fotos, _ = mod.fotografar(ps5, pid, base, ped, blocos, 70, dormir=ps5.dormir,
                                  relogio=ps5.relogio, aviso=lambda *_: None, clientes=[ps5])
        rumo = mod.analisar_rumo(fotos, blocos)
        caminhos = {c["caminho"]: c["unidade"] for c in rumo["candidatos"]}
        self.assertEqual(caminhos.get("[[ped+0x1c8]+0x10]+0x48"), "rad")
        self.assertNotIn("[[ped+0x1c8]+0x10]+0x4c", caminhos)     # graus com erro de 10 graus

    def test_criterios_largos(self):
        ps5 = PS5Andando()
        pid, base, ped, blocos = mod.montar_blocos(ps5)
        fotos, _ = mod.fotografar(ps5, pid, base, ped, blocos, 70, dormir=ps5.dormir,
                                  relogio=ps5.relogio, aviso=lambda *_: None, clientes=[ps5])
        mono = [c["caminho"] for c in mod.analisar_monotono(fotos, blocos)["candidatos"]]
        self.assertIn("[[ped+0x1c8]+0x10]+0x40", mono)
        self.assertNotIn("ped+0x504", mono)
        largo = {c["caminho"] for c in mod.analisar_rumo_largo(fotos, blocos)["candidatos"]}
        self.assertIn("[[ped+0x1c8]+0x10]+0x48", largo)
        self.assertIn("[[ped+0x1c8]+0x10]+0x4c", largo)   # graus + 10: constante e aceita

    def test_uma_foto_por_classe_ainda_acha(self):
        pid, base, ped, blocos = mod.montar_blocos(PS5Andando())
        ps5 = PS5Andando()
        fotos = {c: [] for c in mod.CLASSES}
        for momento, c in ((5, "parado"), (15, "andando"), (30, "correndo")):
            ps5.t = momento
            fotos[c].append(mod._foto([ps5, ps5], pid, blocos))
        reg = mod.analisar(fotos, blocos)
        self.assertEqual(reg["candidatos"][0]["caminho"], "[[ped+0x1c8]+0x10]+0x40")

    def test_so_parado_nao_ha_candidato(self):
        reg = rodar(PS5Andando(ate=5.0), duracao=8)
        self.assertEqual(reg["candidatos"], [])
        self.assertEqual(reg["fotos"]["andando"], 0)

    def test_p1_trocado_para(self):
        ps5 = PS5Andando()
        pid, base, ped, blocos = mod.montar_blocos(ps5)
        with self.assertRaises(Recusa):
            mod.fotografar(ps5, pid, base, ped + 0x1000, blocos, 5, dormir=ps5.dormir,
                           relogio=ps5.relogio, aviso=lambda *_: None)


if __name__ == "__main__":
    unittest.main()
