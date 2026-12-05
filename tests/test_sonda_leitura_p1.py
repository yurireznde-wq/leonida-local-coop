"""Testes no PC com um PS5 FALSO (servidor local). Nao toca o console."""
import os
import socket
import struct
import sys
import threading
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ferramentas"))
import ps5debug_leitura as pl  # noqa: E402
import sonda_leitura_p1 as sonda  # noqa: E402

BASE = 0x400000
PED = 0x2_0000_0000
POS_DESL = 0x90


class Ps5Falso:
    """Imita os 4 comandos de leitura do ps5debug-NG. O P1 anda +1 m em Y a cada leitura da camera."""

    def __init__(self, tamanho=sonda.TAMANHO_IMAGEM, assinatura=None):
        self.tamanho, self.passo, self.recebidos = tamanho, 0, []
        self.assinatura = assinatura
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(1)
        self.porta = self.srv.getsockname()[1]
        threading.Thread(target=self._rodar, daemon=True).start()

    def _memoria(self, end, n):
        for rva, original in [v for v in sonda.ASSINATURAS.values()]:
            if end == BASE + rva:
                return self.assinatura or original
        if end == BASE + sonda.RVA_QUADRO_CAMERA:
            self.passo += 1
            y = float(self.passo)
            return struct.pack("<16f", 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0.0, y - 4, 2.0, 1)
        if end == BASE + sonda.RVA_PED_JOGADOR:
            return struct.pack("<Q", PED)
        if end == PED:
            dados = bytearray(n)
            struct.pack_into("<3f", dados, POS_DESL, 0.0, float(self.passo), 0.0)
            struct.pack_into("<3f", dados, 0x10, 0.0, 0.0, 1.0)   # nao se move: nao e candidato
            return bytes(dados)
        return b"\0" * n

    def _rodar(self):
        c, _ = self.srv.accept()
        self.srv.close()
        ok = struct.pack("<I", pl.SUCESSO)
        try:
            while True:
                cab = c.recv(12)
                if len(cab) < 12:
                    return
                _, cmd, n = struct.unpack("<III", cab)
                corpo = c.recv(n) if n else b""
                self.recebidos.append(cmd)
                if cmd == pl.CMD_PROC_LIST:
                    lista = [(b"SceShellUI", 50), (b"eboot.bin", 77)]
                    c.sendall(ok + struct.pack("<I", len(lista)) +
                              b"".join(nm.ljust(32, b"\0") + struct.pack("<i", pid) for nm, pid in lista))
                elif cmd == pl.CMD_PROC_INFO:
                    d = struct.pack("<I", 77) + b"eboot.bin".ljust(40, b"\0") + b"/app0/eboot.bin".ljust(64, b"\0")
                    d += b"PPSA38500".ljust(16, b"\0") + b"UP0000-PPSA38500_00-TESTE".ljust(64, b"\0")
                    c.sendall(ok + d)
                elif cmd == pl.CMD_PROC_MAPS:
                    m = [(b"executable", BASE, BASE + 0x8000000), (b"executable", BASE + 0x8000000, BASE + self.tamanho),
                         (b"(NoName)eboot.bin", 0x6ff90c000, 0x700000000), (b"libc.prx", 0x900000000, 0x900100000)]
                    c.sendall(ok + struct.pack("<I", len(m)) +
                              b"".join(nm.ljust(32, b"\0") + struct.pack("<QQQH", a, b, 0, 5) for nm, a, b in m))
                elif cmd == pl.CMD_PROC_READ:
                    _, end, tam = struct.unpack("<IQI", corpo)
                    c.sendall(ok + self._memoria(end, tam))
                else:
                    c.sendall(struct.pack("<I", 0xF0000001))
        finally:
            c.close()


class Testes(unittest.TestCase):
    def cliente(self, falso):
        return pl.ClienteLeitura.conectar("127.0.0.1", falso.porta)

    def test_fluxo_completo_acha_posicao(self):
        f = Ps5Falso()
        c = self.cliente(f)
        pid, info = sonda.encontrar_jogo(c)
        self.assertEqual((pid, info["titulo"]), (77, "PPSA38500"))
        base, _ = sonda.localizar_eboot(c.mapas(pid))
        self.assertEqual(base, BASE)
        self.assertEqual(set(sonda.conferir_assinaturas(c, pid, base).values()), {"original"})
        amostras = sonda.amostrar(c, pid, base, 6, 0, dormir=lambda s: None, aviso=lambda *x: None)
        cand = sonda.analisar(amostras)
        c.fechar()
        self.assertEqual(cand[0]["deslocamento"], POS_DESL)
        self.assertNotIn(0x10, [x["deslocamento"] for x in cand])
        self.assertTrue(set(f.recebidos) <= pl.PERMITIDOS)

    def test_bloqueia_escrita_sem_enviar(self):
        f = Ps5Falso()
        c = self.cliente(f)
        with self.assertRaises(pl.ErroPs5Debug):
            c._comando(0xBDAA0003, b"\0" * 16)   # CMD_PROC_WRITE
        with self.assertRaises(pl.ErroPs5Debug):
            c._comando(0xBDAA0006)               # CMD_PROC_CALL
        c.processos()
        c.fechar()
        self.assertEqual(f.recebidos, [pl.CMD_PROC_LIST])

    def test_recusa_versao_com_tamanho_diferente(self):
        f = Ps5Falso(tamanho=0x0E900000)
        c = self.cliente(f)
        pid, _ = sonda.encontrar_jogo(c)
        with self.assertRaises(sonda.Recusa):
            sonda.localizar_eboot(c.mapas(pid))
        c.fechar()

    def test_detecta_patch_e_recusa_bytes_desconhecidos(self):
        f = Ps5Falso(assinatura=bytes.fromhex("e988b7b5009090"))
        c = self.cliente(f)
        r = sonda.conferir_assinaturas(c, 77, BASE)
        self.assertEqual(set(r.values()), {"desviado_por_patch"})
        c.fechar()
        f = Ps5Falso(assinatura=b"\x90" * 7)
        c = self.cliente(f)
        with self.assertRaises(sonda.Recusa):
            sonda.conferir_assinaturas(c, 77, BASE)
        c.fechar()

    def test_leitura_grande_demais_bloqueada(self):
        f = Ps5Falso()
        c = self.cliente(f)
        with self.assertRaises(pl.ErroPs5Debug):
            c.ler(77, BASE, 0x20000)
        c.fechar()


if __name__ == "__main__":
    unittest.main()
