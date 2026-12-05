from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gancho_caixa_script as cx  # noqa: E402
import testar_caixa as tc  # noqa: E402
from ps5debug_leitura import ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import Recusa  # noqa: E402
from test_gancho_contador_script import Ps5Simulado, SITE, PAG  # noqa: E402

BASE = 0x400000


def alvo_rip(ins):
    """endereco efetivo de um operando [rip + d] na string do capstone."""
    s = ins[2]
    i = s.index("[rip")
    trecho = s[i + 5:s.index("]", i)].replace(" ", "")
    return ins[0] + ins[3] + int(trecho, 16) * (1 if trecho[0] != "-" else 1)


class TesteMontagem(unittest.TestCase):
    def setUp(self):
        self.patch, self.conteudo = cx.montar(SITE, PAG, cx.ASSINATURA_ANTES)
        from capstone import Cs, CS_ARCH_X86, CS_MODE_64
        md = Cs(CS_ARCH_X86, CS_MODE_64)
        self.ins = [(i.address, i.mnemonic, i.op_str, i.size)
                    for i in md.disasm(self.conteudo[:cx.D_MARCA], PAG)]

    def mn(self):
        return [i[1] for i in self.ins]

    def test_sequencia_de_instrucoes(self):
        esperado = ["lock inc", "cmp", "jne", "push", "push", "mov", "mov", "lock cmpxchg",
                    "jne", "lea", "call", "mov", "pop", "pop", "movsxd", "mov", "jmp"]
        self.assertEqual(self.mn()[:len(esperado)], esperado)

    def test_enderecos_relativos(self):
        i = {k: v for k, v in enumerate(self.ins)}
        self.assertEqual(alvo_rip(i[0]), PAG + cx.D_CONTADOR)
        self.assertEqual(alvo_rip(i[1]), PAG + cx.D_PEDIDO)
        self.assertTrue(i[1][2].endswith(", 1"))
        self.assertEqual(alvo_rip(i[7]), PAG + cx.D_PEDIDO)
        self.assertIn("edi", i[7][2])
        self.assertEqual(alvo_rip(i[9]), PAG + cx.D_CONTEXTO)
        self.assertEqual(alvo_rip(i[10]), PAG + cx.D_ALVO)
        self.assertEqual(alvo_rip(i[11]), PAG + cx.D_PEDIDO)
        self.assertTrue(i[11][2].endswith(", 2"))
        # saltos: 1o jne -> movsxd (original); 2o jne -> pop rdi (volta)
        self.assertEqual(int(i[2][2], 16), i[14][0])
        self.assertEqual(int(i[8][2], 16), i[12][0])
        self.assertEqual(i[12][2], "rdi")
        self.assertEqual(i[13][2], "rax")
        self.assertEqual(int(i[16][2], 16), SITE + 15)
        self.assertEqual(self.conteudo[cx.D_MARCA:cx.D_MARCA + 8], cx.MARCA)

    def test_pilha_equilibrada(self):
        pushes = self.mn().count("push")
        pops = self.mn().count("pop")
        self.assertEqual((pushes, pops), (2, 2))

    def test_patch(self):
        self.assertEqual(cx.destino_do_patch(SITE, self.patch), PAG)

    def test_recusa_bytes_errados(self):
        with self.assertRaises(Recusa):
            cx.montar(SITE, PAG, b"\x90" * 15)


class Ps5ComCaixa(Ps5Simulado):
    """Simula a thread de scripts atendendo a caixa a cada leitura."""

    def __init__(self, nativas, **kw):
        super().__init__(**kw)
        self.nativas = nativas

    def ler(self, pid, a, n):
        pag = PAG
        pedido = struct.unpack("<I", bytes(self.mem.get(pag + cx.D_PEDIDO + i, 0) for i in range(4)))[0]
        if self.mem.get(SITE) == 0xE9 and pedido == cx.PEDIDO and not self.parado:
            alvo = struct.unpack("<Q", bytes(self.mem.get(pag + cx.D_ALVO + i, 0) for i in range(8)))[0]
            args = bytes(self.mem.get(pag + cx.D_ARGS + i, 0) for i in range(0x40))
            ret = self.nativas[alvo - BASE](args)
            self._gravar(pag + cx.D_RET, ret)
            self._gravar(pag + cx.D_PEDIDO, struct.pack("<I", cx.FEITO))
        return super().ler(pid, a, n)

    def escrever(self, pid, a, d):
        if a != SITE and not (PAG <= a < PAG + 0x1000):
            raise AssertionError("escrita fora")
        return super().escrever(pid, a, d)


class TesteFluxoCaixa(unittest.TestCase):
    def setUp(self):
        import gancho_contador_script as g

        class Retorno:
            def settimeout(self, t):
                pass

            def close(self):
                pass

        class Escuta:
            def accept(self):
                return Retorno(), None

            def close(self):
                pass
        self.g = g
        self._esc, g.abrir_escuta = g.abrir_escuta, lambda tempo=15.0: Escuta()
        self._sl, g.time.sleep = g.time.sleep, lambda s: None

    def tearDown(self):
        self.g.abrir_escuta, self.g.time.sleep = self._esc, self._sl

    def nativas(self):
        ped = b"\x11" * 8 + b"\x22" * 8
        return {
            tc.PLAYER_PED_ID: lambda a: ped,
            tc.GET_ENTITY_COORDS: lambda a: (struct.pack("<4f", 10.5, -20.25, 31.0, 0)
                                             if a[:16] == ped and a[16:20] == b"\1\0\0\0" else b"\0" * 16),
        }

    def test_instala_chama_e_desinstala(self):
        ps5 = Ps5ComCaixa(self.nativas())
        reg = {}
        pagina, patch = tc.instalar_ou_achar(ps5, 9, SITE, reg)
        self.assertTrue(reg["instalado"])
        caixa = cx.Caixa(ps5, 9, BASE, pagina, tc.ALVOS)
        tc.teste_basico(caixa, reg)
        self.assertEqual(reg["coords_p1"], [10.5, -20.25, 31.0])
        tc.desinstalar(ps5, 9, SITE, pagina, patch, reg)
        self.assertEqual(ps5.ler(9, SITE, 15), cx.ASSINATURA_ANTES)
        self.assertFalse(ps5.anexado)

    def test_reconhece_caixa_ja_instalada(self):
        ps5 = Ps5ComCaixa(self.nativas())
        reg = {}
        pagina, patch = tc.instalar_ou_achar(ps5, 9, SITE, reg)
        reg2 = {}
        self.assertEqual(tc.instalar_ou_achar(ps5, 9, SITE, reg2), (pagina, patch))
        self.assertEqual(reg2["caixa"], "ja_instalada")

    def test_nao_mexe_no_gancho_contador_ou_desconhecido(self):
        ps5 = Ps5ComCaixa(self.nativas())
        ps5._gravar(SITE, b"\xcc" * 15)
        with self.assertRaises(Recusa):
            tc.instalar_ou_achar(ps5, 9, SITE, {})

    def test_alvo_fora_da_lista_recusado(self):
        ps5 = Ps5ComCaixa(self.nativas())
        pagina, _ = tc.instalar_ou_achar(ps5, 9, SITE, {})
        caixa = cx.Caixa(ps5, 9, BASE, pagina, tc.ALVOS)
        with self.assertRaises(Recusa):
            caixa.chamar(0x1234)

    def test_pedido_sem_resposta_e_cancelado(self):
        ps5 = Ps5ComCaixa(self.nativas())
        pagina, _ = tc.instalar_ou_achar(ps5, 9, SITE, {})
        ps5._gravar(SITE, cx.ASSINATURA_ANTES)          # ninguem atende
        caixa = cx.Caixa(ps5, 9, BASE, pagina, tc.ALVOS)
        relogio = iter(range(100))
        orig = cx.time.monotonic
        cx.time.monotonic = lambda: next(relogio)
        try:
            with self.assertRaises(ErroPs5Debug):
                caixa.chamar(tc.PLAYER_PED_ID)
        finally:
            cx.time.monotonic = orig
        self.assertEqual(ps5.ler(9, pagina + cx.D_PEDIDO, 4), b"\0\0\0\0")


if __name__ == "__main__":
    unittest.main()
