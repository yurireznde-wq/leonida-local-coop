from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
from varrer_ponteiros_controles_pc import (  # noqa: E402
    RVA_CONTROLES, RVA_JOGADORES, analisar_bloco, regioes_dados, varrer
)
from sonda_leitura_p1 import Recusa  # noqa: E402

BASE = 0x400000
PED = 0x123000000


class TesteBuscaPonteiros(unittest.TestCase):
    def test_acha_controle_jogador_p1_e_vizinhos(self):
        dados = bytearray(48)
        struct.pack_into("<Q", dados, 8, BASE + RVA_CONTROLES + 0x5C0 + 0x38)
        struct.pack_into("<Q", dados, 16, BASE + RVA_JOGADORES + 0x338 + 0x254)
        struct.pack_into("<Q", dados, 24, PED)
        hit = analisar_bloco(dados, BASE + 0x1000, BASE, PED)
        self.assertEqual([(a, b, d) for a, b, d, _ in hit], [
            (BASE + 0x1008, "controle1", 0x38),
            (BASE + 0x1010, "jogador1", 0x254),
            (BASE + 0x1018, "P1", 0),
        ])
        self.assertEqual(hit[1][3][0]["alvo"], "controle1")
        self.assertEqual(hit[1][3][1]["alvo"], "P1")

    def test_regioes_limitadas_a_dados_gravaveis_da_imagem(self):
        mapas = [
            {"inicio": BASE, "fim": BASE + 0x1000, "prot": 5},
            {"inicio": BASE + 0x1000, "fim": BASE + 0x3000, "prot": 3},
            {"inicio": 0x900000000, "fim": 0x900001000, "prot": 3},
        ]
        regs, total = regioes_dados(mapas, BASE, 0x4000)
        self.assertEqual(total, 0x2000)
        self.assertEqual(len(regs), 1)
        with self.assertRaises(Recusa):
            regioes_dados(mapas[:1], BASE, 0x4000)

    def test_falha_de_leitura_deixa_resultado_incompleto(self):
        class Cliente:
            def ler(self, pid, a, n):
                raise OSError("falha simulada")
        achados, falhas, blocos, omitidos = varrer([Cliente()], 7,
            [{"inicio": BASE + 0x1000, "fim": BASE + 0x2000}], BASE, PED)
        self.assertEqual((achados, falhas, blocos, omitidos), ([], 1, 1, []))

    def test_tempo_maximo_omite_blocos_sem_fingir_busca_completa(self):
        class Cliente:
            def ler(self, pid, a, n):
                raise AssertionError("nao devia ler")
        achados, falhas, blocos, omitidos = varrer([Cliente()], 7,
            [{"inicio": BASE + 0x1000, "fim": BASE + 0x6000}], BASE, PED,
            relogio=lambda: 1.0, tempo_max=0)
        self.assertEqual((achados, falhas, blocos, len(omitidos)), ([], 0, 3, 3))


if __name__ == "__main__":
    unittest.main()