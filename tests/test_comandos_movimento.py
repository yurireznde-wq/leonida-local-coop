from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
import comandos_movimento as cm  # noqa: E402
from sonda_leitura_p1 import Recusa  # noqa: E402

PED = bytes(range(1, 17))
ALVO = bytes(range(17, 33))


class MemoriaFalsa:
    def __init__(self, blocos):
        self.blocos = blocos

    def ler(self, pid, end, n):
        for ini, dados in self.blocos.items():
            if ini <= end and end + n <= ini + len(dados):
                return dados[end - ini:end - ini + n]
        raise AssertionError("leitura fora: %x" % end)


class TesteFormatos(unittest.TestCase):
    def test_ir_reto_campos_colados(self):
        a = cm.args_ir_reto(PED, (1.0, 2.0, 3.0), cm.CORRER, 2000)
        self.assertEqual(len(a), 0x30)
        self.assertEqual(a[:16], PED)
        self.assertEqual(struct.unpack_from("<4f", a, 0x10), (1.0, 2.0, 3.0, 0.0))
        vel, tempo, direcao, deslize = struct.unpack_from("<fiff", a, 0x20)
        self.assertEqual((vel, tempo, direcao, deslize), (2.0, 2000, cm.SEM_DIRECAO_FINAL, 0.0))

    def test_ir_reto_recusas(self):
        for args in (((1, 2, 3), 4.0, 100), ((1, 2, 3), 1.0, 0), ((1, 2, 3), 1.0, -2),
                     ((float("nan"), 2, 3), 1.0, 100), ((1, 2, 3), 1.0, 1.5)):
            with self.assertRaises(Recusa):
                cm.args_ir_reto(PED, *args)
        with self.assertRaises(Recusa):
            cm.args_ir_reto(bytes(16), (1, 2, 3), 1.0, 100)
        self.assertEqual(len(cm.args_ir_reto(PED, (1, 2, 3), 1.0, -1)), 0x30)

    def test_ir_ate_entidade_como_o_menu(self):
        a, n = cm.args_ir_ate_entidade(PED, ALVO, cm.CORRER)
        self.assertEqual((len(a), n), (0x38, 7))
        self.assertEqual(a[0x10:0x20], ALVO)
        self.assertEqual(struct.unpack_from("<q", a, 0x20)[0], -1)
        self.assertEqual(struct.unpack_from("<fI", a, 0x28), (3.0, 0))
        self.assertEqual(struct.unpack_from("<fI", a, 0x30), (2.0, 0))

    def test_seguir_como_o_menu(self):
        a, n = cm.args_seguir(PED, ALVO, 1.5, -2.0, cm.ANDAR)
        self.assertEqual((len(a), n), (0x70, 14))
        self.assertEqual(struct.unpack_from("<4f", a, 0x20), (1.5, -2.0, 0.0, 0.0))
        self.assertEqual(struct.unpack_from("<f", a, 0x30)[0], 1.0)
        self.assertEqual(struct.unpack_from("<q", a, 0x38)[0], -1)
        self.assertAlmostEqual(struct.unpack_from("<f", a, 0x40)[0], 0.4, places=6)
        self.assertEqual(struct.unpack_from("<Q", a, 0x48)[0], 1)
        self.assertEqual(a[0x50:], bytes(0x20))

    def test_virar(self):
        a, n = cm.args_virar(PED, 450.0)
        self.assertEqual((len(a), n), (0x20, 4))
        self.assertEqual(struct.unpack_from("<fI", a, 0x10), (90.0, 0))
        self.assertEqual(struct.unpack_from("<q", a, 0x18)[0], 1000)

    def test_todos_multiplos_de_8(self):
        self.assertEqual(len(cm.args_ir_reto(PED, (0, 0, 0), 1.0, 1)) % 8, 0)


class TesteReserva(unittest.TestCase):
    def memoria(self, cap, usados, ptr=0x5000):
        base = 0x400000
        return MemoriaFalsa({base + cm.RVA_RESERVA_TAREFAS: struct.pack("<Q", ptr),
                             0x5000: bytes(0xC) + struct.pack("<II", cap, usados)}), base

    def test_com_e_sem_folga(self):
        m, base = self.memoria(1000, 100)
        self.assertEqual(cm.reserva_de_tarefas(m, 1, base), (True, 100, 1000))
        m, base = self.memoria(1000, 600)
        self.assertEqual(cm.reserva_de_tarefas(m, 1, base)[0], False)

    def test_ponteiro_nulo(self):
        m, base = self.memoria(1000, 0, ptr=0)
        self.assertEqual(cm.reserva_de_tarefas(m, 1, base), (False, 0, 0))


if __name__ == "__main__":
    unittest.main()
