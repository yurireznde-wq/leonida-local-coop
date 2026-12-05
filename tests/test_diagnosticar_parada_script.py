from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import diagnosticar_parada_script as diag  # noqa: E402
from ps5debug_leitura import MAGIC, SUCESSO, ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import Recusa  # noqa: E402
from test_teste_mover_clone import SocketFalso  # noqa: E402

OK = struct.pack("<I", SUCESSO)


class TesteParada(unittest.TestCase):
    def test_comandos_limitados_e_registradores(self):
        d = bytearray(176)
        struct.pack_into("<Q", d, 80, 0x9000)
        struct.pack_into("<Q", d, 136, 0x1234)
        struct.pack_into("<Q", d, 160, 0x8000)
        respostas = (OK + OK + OK + struct.pack("<I", 1) + struct.pack("<I", 42)
                     + OK + bytes(d) + OK)
        sock = SocketFalso(respostas)
        c = diag.ClienteParada(sock)
        c.anexar(77)
        c.parar()
        self.assertEqual(c.listar_threads(), (42,))
        self.assertEqual(c.registradores(42), {"rbp": 0x9000, "rip": 0x1234, "rsp": 0x8000})
        c.desanexar()
        pacote = lambda cmd, corpo: struct.pack("<III", MAGIC, cmd, len(corpo)) + corpo
        self.assertEqual(sock.enviado,
                         pacote(diag.ATTACH, struct.pack("<I", 77))
                         + pacote(diag.PROCESS_STOP, struct.pack("<IB", 77, 1))
                         + pacote(diag.THREAD_LIST, b"")
                         + pacote(diag.GETREGS, struct.pack("<I", 42))
                         + pacote(diag.DETACH, b""))

    def test_matar_escrever_e_registrador_nao_listado_sao_bloqueados(self):
        sock = SocketFalso(b"")
        c = diag.ClienteParada(sock)
        for cmd, corpo in ((diag.PROCESS_STOP, struct.pack("<IB", 77, 2)),
                           (diag.PROCESS_STOP, struct.pack("<IB", 77, 0)),
                           (0xBDAA0003, b""), (0xBDBB0003, b""),
                           (0xBDBB0009, b"")):
            with self.assertRaises(ErroPs5Debug):
                c._comando(cmd, corpo)
        with self.assertRaises(ErroPs5Debug):
            c.parar()
        with self.assertRaises(ErroPs5Debug):
            c.registradores(42)
        self.assertEqual(sock.enviado, b"")

    def test_retrato_recusa_thread_trocada_ou_faltando(self):
        regs = {7: {"rip": 0x1000}, 8: {"rip": 0x2000}}
        with self.assertRaises(Recusa):
            diag.conferir_retrato((7, 8), (7, 9), regs, 0x3000)
        with self.assertRaises(Recusa):
            diag.conferir_retrato((7, 8), (7, 8), {7: regs[7]}, 0x3000)

    def test_retrato_nao_afirma_pilha_completa(self):
        r = diag.conferir_retrato((7,), (7,), {7: {"rip": 0x5000}}, 0x3000)
        self.assertEqual(r["threads"], 1)
        self.assertFalse(r["pilhas_analisadas"])
        self.assertEqual(r["rip_no_site"], 0)


if __name__ == "__main__":
    unittest.main()
