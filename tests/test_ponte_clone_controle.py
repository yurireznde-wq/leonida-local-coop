"""Testes no PC da ponte DualSense 2 -> clone (PS5 e controle simulados)."""
from pathlib import Path
import math
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ponte_clone_controle as mod  # noqa: E402
from ps5debug_escrita_posicao import ClienteEscritaPonte  # noqa: E402
from ps5debug_leitura import SUCESSO, ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import RVA_QUADRO_CAMERA, Recusa  # noqa: E402
from test_teste_mover_clone import (BASE, CLONE, HEAP, P1, POS_CLONE, PS5Falso,  # noqa: E402
                                    SocketFalso)

FISICA, CORPO = HEAP + 0x700000, HEAP + 0x710000
DZ = -1.027


class PS5Ponte(PS5Falso):
    def __init__(self, dz=DZ, direita=(1.0, 0.0, 0.0), frente=(0.0, 1.0, 0.0)):
        super().__init__("mantem")
        self.dz, self.direita, self.frente = dz, direita, frente
        self.xy = []
        struct.pack_into("<Q", self.heap, CLONE - HEAP + 0x38, FISICA)
        struct.pack_into("<Q", self.heap, FISICA - HEAP + 0x20, CORPO)
        struct.pack_into("<3f", self.heap, CORPO - HEAP + 0xC0,
                         POS_CLONE[0], POS_CLONE[1], POS_CLONE[2] + dz)

    def corpo(self):
        return struct.unpack_from("<3f", self.heap, CORPO - HEAP + 0xC0)

    def ler(self, pid, endereco, tamanho):
        if endereco == BASE + RVA_QUADRO_CAMERA:
            return struct.pack("<16f", *self.direita, 0, *self.frente, 0, 0, 0, 1, 0, 0, 0, 0, 1)
        if endereco == CLONE:     # um "quadro": o jogo copia a fonte para o desenho
            x, y, z = self.corpo()
            struct.pack_into("<3f", self.heap, CLONE - HEAP + 0x70, x, y, z - self.dz)
        return super().ler(pid, endereco, tamanho)

    def escrever_xy(self, pid, endereco, x, y):
        self.xy.append((x, y))
        struct.pack_into("<2f", self.heap, endereco - HEAP, x, y)


class Relogio:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def dormir(self, s):
        self.t += s


def montar(ps5, relogio=None):
    ponte = mod.preparar(ps5, dormir=lambda s: None)
    ponte.relogio = relogio or Relogio()
    return ponte


class TestePonte(unittest.TestCase):
    def test_preparar_acha_fonte(self):
        ponte = montar(PS5Ponte())
        self.assertEqual(ponte.fonte, CORPO + 0xC0)
        self.assertEqual(ponte.clone, CLONE)

    def test_analogico_para_cima_anda_para_frente_da_camera(self):
        ps5, rel = PS5Ponte(), Relogio()
        ponte = montar(ps5, rel)
        for _ in range(10):
            rel.dormir(0.05)
            ponte.passo(0.0, -1.0, 0.05)
        x, y, _ = ps5.corpo()
        self.assertAlmostEqual(y - POS_CLONE[1], 1.0, places=3)
        self.assertAlmostEqual(x, POS_CLONE[0], places=4)
        self.assertEqual(ponte.escritas, 10)

    def test_camera_girada(self):
        ps5, rel = PS5Ponte(direita=(0.0, 1.0, 0.0), frente=(-1.0, 0.0, 0.0)), Relogio()
        ponte = montar(ps5, rel)
        rel.dormir(0.05)
        ponte.passo(1.0, 0.0, 0.05)
        x, y, _ = ps5.corpo()
        self.assertAlmostEqual(y - POS_CLONE[1], 0.1, places=4)
        self.assertAlmostEqual(x, POS_CLONE[0], places=4)

    def test_zona_morta_nao_escreve(self):
        ps5 = PS5Ponte()
        ponte = montar(ps5)
        self.assertEqual(ponte.passo(0.1, 0.05, 0.05), 0.0)
        self.assertEqual(ps5.xy, [])

    def test_passo_limitado(self):
        ps5, rel = PS5Ponte(), Relogio()
        ponte = montar(ps5, rel)
        rel.dormir(1.0)
        self.assertAlmostEqual(ponte.passo(1.0, 0.0, 5.0), mod.VEL_MAX * mod.DT_MAX)

    def test_escrita_cedo_demais_e_pulada(self):
        ps5, rel = PS5Ponte(), Relogio()
        ponte = montar(ps5, rel)
        rel.dormir(0.05)
        ponte.passo(1.0, 0.0, 0.05)
        rel.dormir(0.01)
        self.assertEqual(ponte.passo(1.0, 0.0, 0.05), 0.0)
        self.assertEqual(len(ps5.xy), 1)

    def test_p1_longe_para(self):
        ps5 = PS5Ponte()
        ponte = montar(ps5)
        struct.pack_into("<3f", ps5.heap, P1 - HEAP + 0x70, 300.0, 300.0, 10.0)
        with self.assertRaises(mod.Parada):
            ponte.passo(1.0, 0.0, 0.05)
        self.assertEqual(ps5.xy, [])

    def test_assinatura_mudou_para(self):
        ps5 = PS5Ponte()
        ponte = montar(ps5)
        ps5.heap[CLONE - HEAP:CLONE - HEAP + 8] = b"OUTRACLS"
        with self.assertRaises(mod.Parada):
            ponte.passo(1.0, 0.0, 0.05)
        self.assertEqual(ps5.xy, [])

    def test_fonte_sem_desnivel_recusa(self):
        with self.assertRaises(Recusa):
            montar(PS5Ponte(dz=0.0))

    def test_laco_para_no_botao_e_no_tempo(self):
        ps5, rel = PS5Ponte(), Relogio()
        ponte = montar(ps5, rel)

        class Controle:
            def __init__(self, n):
                self.n = n

            def ler(self):
                self.n -= 1
                return 0.0, -1.0, self.n < 0

        motivo = mod.rodar(ponte, Controle(5), 60, dormir=rel.dormir, relogio=rel,
                           aviso=lambda *_: None)
        self.assertEqual(motivo, "botao_sair")
        self.assertGreaterEqual(ponte.escritas, 3)
        motivo = mod.rodar(ponte, Controle(10 ** 6), 2, dormir=rel.dormir, relogio=rel)
        self.assertEqual(motivo, "tempo_esgotado")


class TesteClientePonte(unittest.TestCase):
    ok = struct.pack("<I", SUCESSO)

    def test_oito_bytes_e_limite_de_ritmo(self):
        s = SocketFalso(self.ok * 6)
        c = ClienteEscritaPonte(s)
        t = [0.0]
        c.relogio = lambda: t[0]
        c.liberar(77, 0x1000C0)
        c.escrever_xy(77, 0x1000C0, 1.0, 2.0)
        self.assertTrue(s.enviado.endswith(struct.pack("<IQI", 77, 0x1000C0, 8)
                                           + struct.pack("<2f", 1.0, 2.0)))
        t[0] = 0.01
        with self.assertRaises(ErroPs5Debug):
            c.escrever_xy(77, 0x1000C0, 1.0, 2.0)
        t[0] = 0.06
        c.escrever_xy(77, 0x1000C0, 1.0, 2.0)
        with self.assertRaises(ErroPs5Debug):
            c.escrever_xy(77, 0x1000C4, 1.0, 2.0)
        t[0] = 0.2
        with self.assertRaises(ErroPs5Debug):
            c.escrever_xy(77, 0x1000C0, math.inf, 2.0)


if __name__ == "__main__":
    unittest.main()
