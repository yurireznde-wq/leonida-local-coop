"""Testes no PC da busca so de leitura da fonte da posicao (memoria simulada)."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import procurar_fonte_posicao as mod  # noqa: E402
from test_teste_mover_clone import CLONE, HEAP, P1, POS_CLONE, POS_P1, PS5Falso  # noqa: E402


class PS5ComFonte(PS5Falso):
    """Cada personagem aponta (+0x30) para uma 'navegacao' com a posicao em +0x50,
    e (+0x48) para A, que aponta (+0x10) para B com a posicao da capsula (z+1) em +0x20."""

    def __init__(self, so_clone=False):
        super().__init__()
        self.leituras = 0
        self._fonte(CLONE, POS_CLONE, HEAP + 0x700000)
        if not so_clone:
            self._fonte(P1, POS_P1, HEAP + 0x710000)
        o = CLONE - HEAP
        struct.pack_into("<Q", self.heap, o + 0x58, 0xDEAD0000)          # fora dos mapas

    def _fonte(self, ped, pos, area):
        nav, a, b = area, area + 0x1000, area + 0x2000
        struct.pack_into("<Q", self.heap, ped - HEAP + 0x30, nav)
        struct.pack_into("<3f", self.heap, nav - HEAP + 0x50, *pos)
        struct.pack_into("<Q", self.heap, ped - HEAP + 0x48, a)
        struct.pack_into("<Q", self.heap, a - HEAP + 0x10, b)
        struct.pack_into("<3f", self.heap, b - HEAP + 0x20, pos[0], pos[1], pos[2] + 1.0)

    def ler(self, pid, endereco, tamanho):
        self.leituras += 1
        return super().ler(pid, endereco, tamanho)

    def escrever_posicao(self, *a):
        raise AssertionError("a busca nao pode escrever")


class TesteFontePosicao(unittest.TestCase):
    def test_acha_caminhos_comuns(self):
        reg = mod.executar(PS5ComFonte(), aviso=lambda *_: None)
        nos_dois = dict(reg["nos_dois"])
        self.assertEqual(nos_dois.get("ped+0x70"), 0.0)
        self.assertEqual(nos_dois.get("[ped+0x30]+0x50"), 0.0)
        self.assertEqual(nos_dois.get("[[ped+0x48]+0x10]+0x20"), 1.0)
        self.assertFalse(reg["orcamento_esgotado"])

    def test_caminho_so_do_clone_fica_separado(self):
        reg = mod.executar(PS5ComFonte(so_clone=True), aviso=lambda *_: None)
        self.assertNotIn("[ped+0x30]+0x50", dict(reg["nos_dois"]))
        self.assertIn("[ped+0x30]+0x50", dict(reg["so_clone"]))

    def test_orcamento_limita_leituras(self):
        ps5 = PS5ComFonte()
        orc = mod.Orcamento(2)
        faixas = mod.faixas_dados(ps5.mapas(77))
        mod.mapear(ps5, 77, CLONE, POS_CLONE, faixas, orc)
        self.assertTrue(orc.esgotado)
        self.assertEqual(orc.usadas, 2)

    def test_regiao_de_codigo_nao_e_seguida(self):
        faixas = mod.faixas_dados([{"inicio": 0x400000, "fim": 0x500000, "prot": 5},
                                   {"inicio": 0x10000000, "fim": 0x10800000, "prot": 3}])
        self.assertEqual(faixas, [(0x10000000, 0x10800000)])


if __name__ == "__main__":
    unittest.main()
