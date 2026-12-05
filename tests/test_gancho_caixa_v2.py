from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
import gancho_caixa_script as cx  # noqa: E402
import gancho_caixa_v2 as v2  # noqa: E402
from ps5debug_leitura import ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import Recusa  # noqa: E402
from capstone import Cs, CS_ARCH_X86, CS_MODE_64  # noqa: E402

BASE = 0x400000
CHAMADA = BASE + v2.RVA_CHAMADA
PAG = 0x30000000


def desmontar(conteudo):
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    out = []
    for i in md.disasm(conteudo[:cx.D_MARCA], PAG):
        if i.mnemonic == "int3":
            break
        out.append(i)
    return out


def efetivo(i):
    s = i.op_str
    k = s.index("[rip")
    return i.address + i.size + int(s[k + 5:s.index("]", k)].replace(" ", ""), 16)


class TesteTrampolim(unittest.TestCase):
    def setUp(self):
        self.novo, self.conteudo = v2.montar(CHAMADA, PAG, BASE)
        self.ins = desmontar(self.conteudo)

    def test_sequencia(self):
        self.assertEqual([i.mnemonic for i in self.ins],
                         ["push", "lock inc", "cmp", "jne", "mov", "mov", "lock cmpxchg", "jne",
                          "lea", "call", "mov", "pop", "jmp"])
        self.assertEqual(self.ins[0].op_str, "rdi")
        self.assertEqual(self.ins[-2].op_str, "rdi")
        self.assertEqual(sum(i.size for i in self.ins), self.conteudo.index(b"\xcc"))

    def test_enderecos(self):
        i = self.ins
        self.assertEqual(efetivo(i[1]), PAG + cx.D_CONTADOR)
        self.assertEqual(efetivo(i[2]), PAG + cx.D_PEDIDO)
        self.assertTrue(i[2].op_str.endswith(", 1"))
        self.assertEqual((i[4].op_str, i[5].op_str), ("eax, 1", "ecx, 3"))
        self.assertEqual(efetivo(i[6]), PAG + cx.D_PEDIDO)
        self.assertEqual(efetivo(i[8]), PAG + cx.D_CONTEXTO)
        self.assertEqual(efetivo(i[9]), PAG + cx.D_ALVO)
        self.assertEqual(efetivo(i[10]), PAG + cx.D_PEDIDO)
        self.assertTrue(i[10].op_str.endswith(", 2"))
        self.assertEqual(efetivo(i[12]), PAG + v2.D_TRAVA)
        self.assertEqual(struct.unpack_from("<Q", self.conteudo, v2.D_TRAVA)[0], BASE + v2.RVA_TRAVA)

    def test_saltos_vao_para_o_pop(self):
        pop = self.ins[-2].address
        self.assertEqual([int(i.op_str, 16) for i in self.ins if i.mnemonic == "jne"], [pop, pop])

    def test_pilha_alinhada_na_chamada(self):
        # entrada por `call` => rsp = 8 (mod 16); 1 push => alinhado no `call [alvo]`
        pushes = sum(1 for i in self.ins[:9] if i.mnemonic == "push")
        self.assertEqual((8 + 8 * pushes) % 16, 0)
        self.assertEqual(sum(1 for i in self.ins if i.mnemonic == "push"),
                         sum(1 for i in self.ins if i.mnemonic == "pop"))

    def test_novo_destino_aponta_para_a_pagina(self):
        self.assertEqual(v2.destino_chamada(b"\xe8" + self.novo, CHAMADA), PAG)
        self.assertEqual(self.conteudo[cx.D_MARCA:cx.D_MARCA + 8], v2.MARCA)
        self.assertLess(len(desmontar(self.conteudo)) and sum(i.size for i in self.ins), cx.D_MARCA)
        self.assertLessEqual(v2.D_TRAVA + 8, cx.D_ARGS)
        self.assertGreaterEqual(v2.D_TRAVA, cx.D_CONTEXTO + 24)

    def test_recusa_enderecos(self):
        with self.assertRaises(Recusa):
            v2.montar(CHAMADA, PAG + 1, BASE)


class TesteCliente(unittest.TestCase):
    def test_sem_comandos_de_depurador(self):
        self.assertFalse(any(0xBDBB0000 <= c < 0xBDBC0000 for c in v2.ClienteCaixa2.permitidos))

    def test_escrita_so_nas_faixas(self):
        c = v2.ClienteCaixa2(None)
        novo, _ = v2.montar(CHAMADA, PAG, BASE)
        c.preparar(CHAMADA + 1, PAG, (novo, b"\x01\x02\x03\x04"))
        for end, dados in ((CHAMADA + 1, b"\x00" * 4), (CHAMADA, b"\xe8" + novo),
                           (PAG + 0xFFF, b"\x00\x00"), (BASE, b"\x90")):
            with self.assertRaises(ErroPs5Debug):
                c.escrever(1, end, dados)

    def test_destino_chamada(self):
        self.assertIsNone(v2.destino_chamada(b"\x90" * 5, CHAMADA))
        rel = struct.pack("<i", BASE + v2.RVA_TRAVA - (CHAMADA + 5))
        self.assertEqual(v2.destino_chamada(b"\xe8" + rel, CHAMADA), BASE + v2.RVA_TRAVA)


if __name__ == "__main__":
    unittest.main()
