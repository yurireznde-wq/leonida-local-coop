"""Verifica a ponte auxiliar sem jogo nem PS5."""
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "ferramentas"))
import ponte_botoes_p2 as mod


class ModuloFalso:
    def __init__(self, resultado="feito"):
        self.resultado = resultado
        self.chamadas = []

    def pedir(self, rva, n, preencher, args, dormir):
        self.chamadas.append((rva, n, preencher, args))
        return self.resultado, "ok"


class TestePonte(unittest.TestCase):
    def test_circulo_agacha_e_depois_levanta_so_em_borda(self):
        p, m = mod.Ponte(), ModuloFalso()
        self.assertIsNone(p.proximo(0, True, True))
        acao, rva = p.proximo(mod.CIRCULO, True, True)
        e = mod.pedir(m, acao, rva, lambda _: None)
        p.confirmar(acao, e["resultado"])
        self.assertEqual((acao, rva), ("agachar", mod.AGACHAR))
        self.assertIsNone(p.proximo(mod.CIRCULO, True, True))
        self.assertIsNone(p.proximo(0, True, True))
        acao, rva = p.proximo(mod.CIRCULO, True, True)
        e = mod.pedir(m, acao, rva, lambda _: None)
        p.confirmar(acao, e["resultado"])
        self.assertEqual((acao, rva), ("levantar", mod.LEVANTAR))
        self.assertEqual([x[0] for x in m.chamadas], [mod.AGACHAR, mod.LEVANTAR])
        self.assertTrue(all(x[1:3] == (3, 0x10) for x in m.chamadas))
        self.assertTrue(all(struct.unpack_from("<i", x[3], 0x10)[0] == 5000 for x in m.chamadas))

    def test_alvo_ausente_ou_carro_nao_envia_e_nao_acumula_borda(self):
        p = mod.Ponte()
        p.proximo(0, True, True)
        self.assertIsNone(p.proximo(mod.CIRCULO, False, True))
        self.assertIsNone(p.proximo(mod.CIRCULO, True, True))
        p.proximo(0, True, True)
        self.assertIsNone(p.proximo(mod.CIRCULO, True, False))

    def test_x_sem_chamada_e_falha_nao_troca_estado(self):
        p, m = mod.Ponte(), ModuloFalso("recusado")
        p.proximo(0, True, True)
        self.assertEqual(p.proximo(mod.X, True, True), ("salto_pendente", None))
        p.proximo(0, True, True)
        acao, rva = p.proximo(mod.CIRCULO, True, True)
        p.confirmar(acao, mod.pedir(m, acao, rva, lambda _: None)["resultado"])
        self.assertFalse(p.agachado)

    def test_movimento_nao_interrompido_e_novo_clone_reseta_estado(self):
        p = mod.Ponte()
        p.proximo(0, True, True, alvo=(1, 0))
        self.assertIsNone(p.proximo(mod.CIRCULO, True, True, False, alvo=(1, 0)))
        p.proximo(0, True, True, alvo=(1, 0))
        self.assertEqual(p.proximo(mod.CIRCULO, True, True, alvo=(1, 0))[0], "agachar")
        p.confirmar("agachar", "feito")
        p.proximo(0, True, True, alvo=(2, 0))
        self.assertFalse(p.agachado)
        self.assertEqual(p.proximo(mod.CIRCULO, True, True, alvo=(2, 0))[0], "agachar")

    def test_sem_executar_nao_conecta(self):
        self.assertEqual(mod.principal([]), 0)


if __name__ == "__main__":
    unittest.main()
