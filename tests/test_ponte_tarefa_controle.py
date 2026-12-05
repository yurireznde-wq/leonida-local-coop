from pathlib import Path
import math
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
import comandos_movimento as cm  # noqa: E402
import ponte_tarefa_controle as pt  # noqa: E402
import testar_caixa as tc  # noqa: E402
from ponte_clone_controle import Parada  # noqa: E402
from sonda_leitura_p1 import RVA_QUADRO_CAMERA, Recusa  # noqa: E402

DIREITA, FRENTE = (1.0, 0.0), (0.0, 1.0)
CLONE = bytes(range(1, 17))
P1 = bytes(range(20, 36))
BASE = 0x400000


class TesteDecisor(unittest.TestCase):
    def setUp(self):
        self.d = pt.Decisor()
        self.pos = (10.0, 20.0, 5.0)

    def decidir(self, lx, ly, t, disparar=False):
        return self.d.decidir(lx, ly, disparar, DIREITA, FRENTE, self.pos, t)

    def test_parado_nao_manda_nada(self):
        self.assertIsNone(self.decidir(0.1, 0.0, 0.0))

    def test_para_cima_e_frente_da_camera_correndo(self):
        acao, destino, vel, tempo = self.decidir(0.0, -1.0, 0.0)
        self.assertEqual((acao, vel, tempo), ("andar", cm.CORRER, pt.TEMPO_TAREFA_MS))
        self.assertAlmostEqual(destino[0], 10.0)
        self.assertAlmostEqual(destino[1], 20.0 + pt.AVANCO_M[cm.CORRER])
        self.assertEqual(destino[2], 5.0)

    def test_meio_analogico_anda_e_x_dispara(self):
        self.assertEqual(self.decidir(0.5, 0.0, 0.0)[2], cm.ANDAR)
        self.assertEqual(self.decidir(0.5, 0.0, 0.1, disparar=True)[2], cm.DISPARAR)

    def test_renova_so_quando_precisa(self):
        self.assertIsNotNone(self.decidir(1.0, 0.0, 0.0))
        self.assertIsNone(self.decidir(1.0, 0.0, 0.5))
        c, s = math.cos(math.radians(10)), math.sin(math.radians(10))
        self.assertIsNone(self.decidir(c, s, 0.6))                    # 10 graus: mantem
        c, s = math.cos(math.radians(30)), math.sin(math.radians(30))
        self.assertIsNotNone(self.decidir(c, s, 0.7))                 # 30 graus: renova
        self.assertIsNotNone(self.decidir(c, s, 0.7 + pt.RENOVAR_S))  # tempo: renova

    def test_soltar_manda_parar_uma_vez(self):
        self.decidir(1.0, 0.0, 0.0)
        acao, destino, vel, tempo = self.decidir(0.0, 0.0, 0.1)
        self.assertEqual((acao, destino, tempo), ("parar", self.pos, pt.TEMPO_PARAR_MS))
        self.assertIsNone(self.decidir(0.0, 0.0, 0.2))

    def test_nan_conta_como_solto(self):
        self.assertIsNone(self.decidir(float("nan"), 0.0, 0.0))


class Caixa:
    def __init__(self, posicoes):
        self.posicoes = posicoes
        self.chamadas = []

    def chamar(self, rva, args=b"", espera=3.0, n_args=None):
        self.chamadas.append((rva, args))
        if rva == tc.GET_ENTITY_COORDS:
            return struct.pack("<3f", *self.posicoes[args[:16]]).ljust(0x40, b"\0")
        return bytes(0x40)


class Cliente:
    def __init__(self, usados=0):
        cam = struct.pack("<16f", *DIREITA, 0, 0, *FRENTE, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0)
        self.mem = {BASE + RVA_QUADRO_CAMERA: cam,
                    BASE + cm.RVA_RESERVA_TAREFAS: struct.pack("<Q", 0x9000),
                    0x900C: struct.pack("<II", 1000, usados)}

    def ler(self, pid, end, n):
        return self.mem[end][:n]


class TestePonte(unittest.TestCase):
    def ponte(self, pos_clone=(1.0, 0.0, 0.0), usados=0):
        self.caixa = Caixa({CLONE: pos_clone, P1: (0.0, 0.0, 1.0)})   # (0,0,0) = invalido
        self.t = [0.0]
        return pt.PonteTarefa(Cliente(usados), 1, BASE, self.caixa, CLONE, P1, relogio=lambda: self.t[0])

    def comandos(self):
        return [a for r, a in self.caixa.chamadas if r == cm.IR_RETO_ATE_PONTO]

    def test_passo_manda_ir_reto_para_o_clone(self):
        p = self.ponte()
        self.assertEqual(p.passo(1.0, 0.0, False), "andar")
        args = self.comandos()[0]
        self.assertEqual(args[:16], CLONE)
        x, y, _ = struct.unpack_from("<3f", args, 0x10)
        self.assertAlmostEqual(x, 1.0 + pt.AVANCO_M[cm.CORRER])
        self.assertEqual(struct.unpack_from("<fi", args, 0x20), (cm.CORRER, pt.TEMPO_TAREFA_MS))

    def test_longe_do_p1_para(self):
        p = self.ponte(pos_clone=(45.0, 0.0, 0.0))
        with self.assertRaises(Parada):
            p.passo(1.0, 0.0, False)
        self.assertEqual(self.comandos(), [])

    def test_destino_longe_do_p1_vira_parar(self):
        p = self.ponte(pos_clone=(38.0, 0.0, 0.0))
        self.assertEqual(p.passo(1.0, 0.0, False), "parar")
        x, _, _ = struct.unpack_from("<3f", self.comandos()[0], 0x10)
        self.assertEqual(x, 38.0)

    def test_reserva_sem_folga_pula_e_depois_para(self):
        p = self.ponte(usados=900)
        p.passo(1.0, 0.0, False)
        self.assertEqual((self.comandos(), p.sem_folga), ([], 1))
        with self.assertRaises(Parada):
            for k in range(pt.MAX_SEM_FOLGA):
                self.t[0] += 1.0
                p.passo(1.0 if k % 2 else -1.0, 0.0, False)

    def test_escolher_alvo_pula_p1_nulo_e_longe(self):
        caixa = Caixa({CLONE: (100.0, 0.0, 0.0), P1: (0.0, 0.0, 0.0), b"\x05" * 16: (2.0, 0.0, 0.0)})
        alvos = [{"tipo": "clone", "indice": 0, "handle": P1},
                 {"tipo": "clone", "indice": 1, "handle": CLONE},
                 {"tipo": "seguranca", "indice": 2, "handle": b"\x05" * 16}]
        reg = {}
        alvo, pos = pt.escolher_alvo(caixa, alvos, P1, (0.0, 0.0, 0.0), reg=reg)
        self.assertEqual((alvo["tipo"], alvo["indice"], pos), ("seguranca", 2, (2.0, 0.0, 0.0)))
        with self.assertRaises(Recusa):
            pt.escolher_alvo(caixa, alvos, P1, (0.0, 0.0, 0.0), tipo="clone")

    def test_sem_executar_nao_conecta(self):
        self.assertEqual(pt.principal(["--ps5", "x", "--loader", __file__]), 2)


if __name__ == "__main__":
    unittest.main()
