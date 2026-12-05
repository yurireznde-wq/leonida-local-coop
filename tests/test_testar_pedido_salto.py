import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ferramentas"))
import testar_pedido_salto as mod  # noqa: E402
from sonda_leitura_p1 import Recusa  # noqa: E402
from test_ler_pedido_salto import BASE, COMPS, Memoria  # noqa: E402

COMP = COMPS + 3 * 0x2000
ARMAZEM, TAM, CAP, MARC = 0x9500000, 0x100, 4, 0x9700000
PED = 0x9600000


class Jogo(Memoria):
    """Grava como o ps5debug; `consome` imita o no 0x5811B90 (pedido 2 -> tarefa + pedido -1)."""
    def __init__(self, consome):
        super().__init__()
        self.consome, self.escritas, self.permitido = consome, [], None
        self.gravar(MARC, struct.pack("<4I", 0, 0, 0, 0))

    def preparar(self, campo, pagina, valores, tamanho=0):
        self.permitido = (campo, valores)

    def escrever(self, pid, a, dados):
        assert self.permitido and a == self.permitido[0] and dados in self.permitido[1]
        self.escritas.append((a, dados))
        self.gravar(a, dados)

    def ler(self, pid, a, n):
        if self.consome and struct.unpack("<i", bytes(self.m.get(COMP + mod.PEDIDO + i, 0) for i in range(4)))[0] == 2:
            self.gravar(ARMAZEM + TAM, struct.pack("<QQQ", BASE + mod.VT_SALTO, 0, PED))
            self.gravar(MARC + 4, struct.pack("<I", 0x1FFFF))
            self.gravar(COMP + mod.PEDIDO, struct.pack("<i", -1))
        return super().ler(pid, a, n)


class TesteGravacao(unittest.TestCase):
    def rodar(self, jogo):
        t = [0.0]

        def dormir(s):
            t[0] += 0.1
        return mod.testar(jogo, 1, BASE, PED, COMP, (ARMAZEM, TAM, CAP, MARC), dormir, lambda: t[0])

    def test_consumido_e_tarefa_criada_sem_restaurar(self):
        jogo = Jogo(consome=True)
        res = self.rodar(jogo)
        self.assertTrue(res["tarefa_salto_do_alvo"])
        self.assertIsNotNone(res["consumido_em_s"])
        self.assertFalse(res["restaurado"])
        self.assertEqual(jogo.escritas, [(COMP + mod.PEDIDO, mod.DOIS)])

    def test_nao_consumido_volta_para_menos_um(self):
        jogo = Jogo(consome=False)
        res = self.rodar(jogo)
        self.assertFalse(res["tarefa_salto_do_alvo"])
        self.assertTrue(res["restaurado"])
        self.assertEqual(res["pedido_final"], -1)
        self.assertEqual([d for _, d in jogo.escritas], [mod.DOIS, mod.MENOS_UM])

    def test_recusa_se_pedido_ja_ocupado(self):
        jogo = Jogo(consome=False)
        jogo.gravar(COMP + mod.PEDIDO, struct.pack("<i", 8))
        with self.assertRaises(Recusa):
            self.rodar(jogo)
        self.assertEqual(jogo.escritas, [])


if __name__ == "__main__":
    unittest.main()
