from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
import gancho_registro_script as g  # noqa: E402
from sonda_leitura_p1 import Recusa  # noqa: E402
from capstone import Cs, CS_ARCH_X86, CS_MODE_64  # noqa: E402

BASE = 0x400000
SITE = BASE + g.SITE_ANTES_RVA
PAG = (SITE + 0x10000000) & ~0xFFF


def desmontar(conteudo):
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    saida = []
    for i in md.disasm(conteudo[:g.D_MARCA], PAG):
        if i.mnemonic == "int3":
            break
        saida.append((i.address, i.mnemonic, i.op_str, i.size))
    return saida


def efetivo(ins):
    s = ins[2]
    k = s.index("[rip")
    d = s[k + 5:s.index("]", k)].replace(" ", "")
    return ins[0] + ins[3] + int(d, 16)


class TesteMontagem(unittest.TestCase):
    def setUp(self):
        self.patch, self.conteudo = g.montar(SITE, PAG, BASE, g.ASSINATURA_ANTES)
        self.ins = desmontar(self.conteudo)
        self.end = {i[0]: i for i in self.ins}

    def test_codigo_completo_e_sem_pilha(self):
        mn = [i[1] for i in self.ins]
        self.assertNotIn("push", mn)
        self.assertNotIn("pop", mn)
        self.assertNotIn("call", mn)
        self.assertEqual(mn[-3:], ["movsxd", "mov", "jmp"])
        self.assertEqual(int(self.ins[-1][2], 16), SITE + 15)
        self.assertEqual(sum(i[3] for i in self.ins), self.conteudo.index(b"\xcc" * 4))

    def test_so_registradores_permitidos_sao_escritos(self):
        permitidos = ("r10", "r11", "rcx", "ecx")
        for a, mn, ops, _ in self.ins[:-3]:
            if mn in ("mov", "movabs", "sub", "add", "and", "imul", "lock xadd") and not ops.startswith("qword ptr"):
                destino = ops.split(",")[0].strip()
                self.assertIn(destino, permitidos, (hex(a), mn, ops))

    def test_saltos_e_enderecos(self):
        ins = self.ins
        self.assertEqual(efetivo(ins[0]), PAG + g.D_CONTADOR)
        movabs = [i for i in ins if i[1] == "movabs"]
        self.assertEqual([int(i[2].split(",")[1], 16) for i in movabs],
                         [BASE + 0x6D00000, BASE + g.CLONE_PED, BASE + g.CREATE_PED])
        xadd = next(i for i in ins if i[1] == "lock xadd")
        self.assertEqual(efetivo(xadd), PAG + g.D_INDICE)
        lea = next(i for i in ins if i[1] == "lea")
        self.assertEqual(efetivo(lea), PAG + g.D_ANEL)
        grava = next(i[0] for i in ins if i[1] == "mov" and i[2] == "ecx, 1")
        original = next(i[0] for i in ins if i[1] == "movsxd")
        saltos = [i for i in ins if i[1] in ("jb", "je", "jmp")][:-1]
        self.assertEqual([int(i[2], 16) for i in saltos], [grava, grava, grava, original])

    def test_copia_dos_argumentos(self):
        copias = [i for i in self.ins if i[1] == "mov" and i[2].startswith("r10, qword ptr [rcx")]
        self.assertEqual(len(copias), g.TAM_ARGS // 8)
        destinos = [i for i in self.ins if i[1] == "mov" and i[2].startswith("qword ptr [r11") and i[2].endswith("r10")]
        offs = [int(i[2].split("+")[1].split("]")[0], 16) if "+" in i[2] else 0 for i in destinos]
        self.assertEqual(offs, [8] + [0x10 + 8 * k for k in range(g.TAM_ARGS // 8)])

    def test_recusa(self):
        with self.assertRaises(Recusa):
            g.montar(SITE, PAG, BASE, b"\x90" * 15)


class TesteAnel(unittest.TestCase):
    def test_entradas_validas_filtra_seq_e_repetidas(self):
        dados = bytearray(g.ENTRADAS * g.TAM_ENTRADA)
        for i in range(3):
            struct.pack_into("<QQ", dados, i * g.TAM_ENTRADA, BASE + 0x6D46EE0, i)
        struct.pack_into("<QQ", dados, 3 * g.TAM_ENTRADA, BASE + 0x6D46EE0, 99)   # lixo
        vistos = set()
        novas = g.entradas_validas(4, bytes(dados), BASE, vistos)
        self.assertEqual([n["seq"] for n in novas], [0, 1, 2])
        self.assertEqual(novas[0]["rva"], 0x6D46EE0)
        self.assertEqual(g.entradas_validas(4, bytes(dados), BASE, vistos), [])


if __name__ == "__main__":
    unittest.main()
