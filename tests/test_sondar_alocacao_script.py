from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
from sondar_alocacao_script import avaliar, principal  # noqa: E402


class TesteSondaAlocacao(unittest.TestCase):
    def test_sem_executar_nao_conecta(self):
        with patch("sondar_alocacao_script.ClienteAlocacao.conectar") as conectar:
            self.assertEqual(principal(["--ps5", "0.0.0.0"]), 2)
            conectar.assert_not_called()

    def test_alcance_e_protecao_devem_ser_confirmados_separadamente(self):
        site = 0x100000000
        perto = site + 0x100000
        mapas = [{"inicio": perto, "fim": perto + 4096, "prot": 7}]
        self.assertEqual(avaliar(site, perto, mapas),
                         {"alcance_rel32": True, "mapa_confirmado": True,
                          "executavel": True, "gravavel": True})
        longe = site + (1 << 31) + 4096
        resultado = avaliar(site, longe, [])
        self.assertFalse(resultado["alcance_rel32"])
        self.assertFalse(resultado["mapa_confirmado"])
        self.assertFalse(resultado["executavel"])
        self.assertFalse(resultado["gravavel"])


if __name__ == "__main__":
    unittest.main()