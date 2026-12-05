from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gancho_contador_script as g  # noqa: E402
from ps5debug_leitura import ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import Recusa  # noqa: E402
from test_teste_mover_clone import SocketFalso  # noqa: E402

SITE = 0x400000 + g.SITE_ANTES_RVA
PAG = (SITE + 0x10000000) & ~0xFFF


class Ps5Simulado:
    """Memoria simulada; o 'jogo' passa pelo ponto enquanto esta solto."""

    def __init__(self, threads_no_meio=0, falha_restaurar=False):
        self.mem = {}
        self._gravar(SITE, g.ASSINATURA_ANTES)
        self.anexado = self.parado = False
        self.threads_no_meio = threads_no_meio
        self.falha_restaurar = falha_restaurar
        self.ops = []
        self.site = self.pagina = self.patch = None

    def _gravar(self, a, d):
        for i, b in enumerate(d):
            self.mem[a + i] = b

    def processos(self):
        return [("eboot.bin", 9)]

    def info(self, pid):
        return {"titulo": "PPSA38500"}

    def mapas(self, pid):
        return [{"nome": "executable", "inicio": 0x400000, "fim": 0x400000 + 0x0E7C8000, "prot": 5},
                {"nome": "arena", "inicio": PAG, "fim": PAG + 0x1000000, "prot": 7}]

    def ler(self, pid, a, n):
        if not self.parado and self.ler_site_passa(a):
            pass
        return bytes(self.mem.get(a + i, 0) for i in range(n))

    def ler_site_passa(self, a):
        # cada leitura com o jogo solto simula 100 passagens pelo ponto
        if self.mem.get(SITE) == 0xE9:
            c = PAG + g.DESLOC_CONTADOR
            v = struct.unpack("<Q", bytes(self.mem.get(c + i, 0) for i in range(8)))[0] + 100
            self._gravar(c, struct.pack("<Q", v))
        return True

    def alocar(self, pid):
        if self.parado:
            raise ErroPs5Debug("alocar com jogo parado")
        self.ops.append("alocar")
        return PAG

    def preparar(self, site, pagina, patch):
        g.ClienteGancho.preparar(self, site, pagina, patch)

    def escrever(self, pid, a, d):
        if a == SITE and not self.parado:
            raise AssertionError("escreveu no codigo com o jogo solto")
        if a == SITE and d == g.ASSINATURA_ANTES and self.falha_restaurar:
            raise g.EscritaIncerta("simulada")
        self.ops.append(("escrever", "site" if a == SITE else "pagina"))
        self._gravar(a, d)

    def anexar(self, pid):
        self.anexado = True

    def parar(self):
        self.parado = True

    def listar_threads(self):
        return (1, 2)

    def registradores(self, tid):
        if tid == 2 and self.threads_no_meio:
            self.threads_no_meio -= 1
            return {"rip": SITE + 7}
        return {"rip": SITE}

    def desanexar(self):
        self.anexado = self.parado = False
        self.ops.append("soltar")


class TesteFluxo(unittest.TestCase):
    def setUp(self):
        class Retorno(SocketFalso):
            def settimeout(self, t):
                pass

        class Escuta:
            def accept(self):
                return Retorno(b""), None

            def close(self):
                pass
        self._orig, g.abrir_escuta = g.abrir_escuta, lambda tempo=15.0: Escuta()
        self._sleep, g.time.sleep = g.time.sleep, lambda s: None
        relogio = iter(range(0, 1000))
        self._mono, g.time.monotonic = g.time.monotonic, lambda: next(relogio)

    def tearDown(self):
        g.abrir_escuta, g.time.sleep, g.time.monotonic = self._orig, self._sleep, self._mono

    def test_ciclo_completo_instala_conta_e_restaura(self):
        ps5 = Ps5Simulado(threads_no_meio=1)
        reg = {}
        g.ciclo(ps5, 3, reg)
        self.assertTrue(reg["instalado"] and reg["restaurado"])
        self.assertEqual(ps5.ler(9, SITE, 15), g.ASSINATURA_ANTES)
        self.assertGreater(reg["contador"][-1], reg["contador"][0])
        self.assertEqual(reg["instalar_tentativas"], 2)   # 1a parada tinha thread no meio
        self.assertFalse(ps5.anexado)
        self.assertEqual(ps5.ops[0], "alocar")
        self.assertEqual(ps5.ops[1], ("escrever", "pagina"))

    def test_restauracao_falha_deixa_aviso_e_solta(self):
        ps5 = Ps5Simulado(falha_restaurar=True)
        reg = {}
        with self.assertRaises(ErroPs5Debug):
            g.ciclo(ps5, 2, reg)
        self.assertTrue(reg["instalado"])
        self.assertNotIn("restaurado", reg)
        self.assertFalse(ps5.anexado)

    def test_emergencia_reconhece_nosso_desvio(self):
        ps5 = Ps5Simulado(falha_restaurar=True)
        try:
            g.ciclo(ps5, 2, {})
        except ErroPs5Debug:
            pass
        ps5.falha_restaurar = False
        reg = {}
        g.restaurar_emergencia(ps5, reg)
        self.assertEqual(reg["estado"], "restaurado")
        self.assertEqual(ps5.ler(9, SITE, 15), g.ASSINATURA_ANTES)
        reg = {}
        g.restaurar_emergencia(ps5, reg)
        self.assertEqual(reg["estado"], "ja_original")

    def test_emergencia_nao_mexe_em_ponto_desconhecido(self):
        ps5 = Ps5Simulado()
        ps5._gravar(SITE, b"\xcc" * 15)
        reg = {}
        with self.assertRaises(Recusa):
            g.restaurar_emergencia(ps5, reg)
        self.assertNotIn(("escrever", "site"), ps5.ops)

    def test_assinatura_diferente_nao_aloca(self):
        ps5 = Ps5Simulado()
        ps5._gravar(SITE, b"\x90" * 15)
        with self.assertRaises(Recusa):
            g.ciclo(ps5, 2, {})
        self.assertEqual(ps5.ops, [])


class TesteBytes(unittest.TestCase):
    def test_trampolim_desmonta_como_esperado(self):
        patch, conteudo = g.montar(SITE, PAG, g.ASSINATURA_ANTES)
        ins = g.desmontar(conteudo[:28], PAG)
        self.assertEqual([i[1] for i in ins], ["lock inc", "movsxd", "mov", "jmp"])
        self.assertIn("qword ptr [rip", ins[0][2])
        self.assertEqual(ins[1][2], "rcx, dword ptr [rax - 0x4f0]")
        self.assertEqual(ins[2][2], "dword ptr [rax + rcx*8 - 0x8f4], r13d")
        self.assertEqual(int(ins[3][2], 16), SITE + 15)
        # o inc aponta para o contador
        disp = struct.unpack_from("<i", conteudo, 4)[0]
        self.assertEqual(PAG + 8 + disp, PAG + g.DESLOC_CONTADOR)
        self.assertEqual(conteudo[g.DESLOC_MARCA:g.DESLOC_MARCA + 8], g.MARCA)
        self.assertEqual(conteudo[g.DESLOC_CONTADOR:], b"\0" * 8)
        self.assertEqual(len(patch), 15)
        p = g.desmontar(patch, SITE)
        self.assertEqual(p[0][1], "jmp")
        self.assertEqual(int(p[0][2], 16), PAG)
        self.assertEqual(g.destino_do_patch(SITE, patch), PAG)

    def test_recusas(self):
        with self.assertRaises(Recusa):
            g.montar(SITE, PAG, b"\x90" * 15)
        with self.assertRaises(Recusa):
            g.montar(SITE, PAG + 8, g.ASSINATURA_ANTES)
        with self.assertRaises(Recusa):
            g.montar(SITE, SITE + (3 << 30) & ~0xFFF, g.ASSINATURA_ANTES)
        self.assertIsNone(g.destino_do_patch(SITE, g.ASSINATURA_ANTES))

    def test_rips_no_meio(self):
        regs = {1: {"rip": SITE}, 2: {"rip": SITE + 7}, 3: {"rip": SITE + 15}, 4: {"rip": SITE - 1}}
        self.assertEqual(g.rips_no_meio(regs, SITE), [2])


class TesteCliente(unittest.TestCase):
    def test_escrita_so_nas_faixas_liberadas(self):
        sock = SocketFalso(b"")
        c = g.ClienteGancho(sock)
        patch, _ = g.montar(SITE, PAG, g.ASSINATURA_ANTES)
        with self.assertRaises(ErroPs5Debug):
            c.escrever(1, PAG, b"\x00")          # nada preparado
        c.preparar(SITE, PAG, patch)
        for endereco, dados in ((SITE, b"\x90" * 15), (SITE + 1, patch[:14]),
                                (PAG + g.PAGINA - 4, b"\0" * 8), (PAG - 1, b"\0"),
                                (0x400000, b"\0")):
            with self.assertRaises(ErroPs5Debug):
                c.escrever(1, endereco, dados)
        self.assertEqual(sock.enviado, b"")

    def test_escrita_aceita_patch_e_originais(self):
        ok = struct.pack("<I", g.SUCESSO)
        sock = SocketFalso(ok * 6)
        c = g.ClienteGancho(sock)
        patch, conteudo = g.montar(SITE, PAG, g.ASSINATURA_ANTES)
        c.preparar(SITE, PAG, patch)
        c.escrever(1, PAG, conteudo)
        c.escrever(1, SITE, patch)
        c.escrever(1, SITE, g.ASSINATURA_ANTES)
        self.assertIn(patch, sock.enviado)

    def test_escrita_sem_confirmacao_e_incerta(self):
        ok = struct.pack("<I", g.SUCESSO)
        sock = SocketFalso(ok + struct.pack("<I", 0xF0000001))
        c = g.ClienteGancho(sock)
        patch, _ = g.montar(SITE, PAG, g.ASSINATURA_ANTES)
        c.preparar(SITE, PAG, patch)
        with self.assertRaises(g.EscritaIncerta):
            c.escrever(1, SITE, patch)

    def test_sem_executar_nao_conecta(self):
        self.assertEqual(g.principal(["--ps5", "0.0.0.0"]), 2)


if __name__ == "__main__":
    unittest.main()
