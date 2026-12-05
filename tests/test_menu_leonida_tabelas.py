"""Testa o leitor de tabelas com um ELF SINTETICO (nenhum byte do menu real)."""
from pathlib import Path
import os
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
import menu_leonida_tabelas as mt  # noqa: E402
from ps5debug_leitura import ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import Recusa  # noqa: E402

TEXTO = os.urandom(0x400)
CL, GU = 0x1000, 0x1100


def elf_sintetico():
    nomes_sec = b"\0.text\0.symtab\0.strtab\0.shstrtab\0"
    simbolos = [("f%d" % i, i * 0x80, 0x40, 2) for i in range(5)] + [("g_pdCl", CL, 0x80, 1),
                                                                    ("g_pdG", GU, 0x300, 1)]
    strtab = b"\0"
    symtab = bytes(24)
    for nome, valor, tam, tipo in simbolos:
        symtab += struct.pack("<IBBHQQ", len(strtab), tipo, 0, 1, valor, tam)
        strtab += nome.encode() + b"\0"
    off_texto = 0x100
    off_sym = off_texto + len(TEXTO)
    off_str = off_sym + len(symtab)
    off_shs = off_str + len(strtab)
    shoff = (off_shs + len(nomes_sec) + 7) & ~7
    secs = [(0, 0, 0, 0, 0, 0, 0), (1, 1, 0, off_texto, len(TEXTO), 0, 0),
            (7, 2, 0, off_sym, len(symtab), 3, 24), (15, 3, 0, off_str, len(strtab), 0, 0),
            (23, 3, 0, off_shs, len(nomes_sec), 0, 0)]
    cab = bytearray(0x40)
    cab[:7] = b"\x7fELF\x02\x01\x01"
    struct.pack_into("<Q", cab, 0x28, shoff)
    struct.pack_into("<HH", cab, 0x3C, len(secs), 4)
    corpo = bytearray(cab.ljust(off_texto, b"\0")) + TEXTO + symtab + strtab + nomes_sec
    corpo = corpo.ljust(shoff, b"\0")
    for nome, tipo, end, desl, tam, link, ent in secs:
        corpo += struct.pack("<IIQQQQIIQQ", nome, tipo, 0, end, desl, tam, link, 0, 1, ent)
    return bytes(corpo)


class Cliente:
    def __init__(self, blocos, ilegiveis=()):
        self.blocos, self.ilegiveis = blocos, set(ilegiveis)

    def ler(self, pid, end, n):
        if end in self.ilegiveis:
            raise ErroPs5Debug("ilegivel")
        for ini, dados in self.blocos.items():
            if ini <= end and end + n <= ini + len(dados):
                return dados[end - ini:end - ini + n]
        raise ErroPs5Debug("fora")


class TesteExtrair(unittest.TestCase):
    def test_acha_o_elf_certo_e_os_simbolos(self):
        falso = b"\x7fELF\x02\x01\x01" + bytes(0x80)        # ELF sem tabela de simbolos
        menu = mt.extrair_menu(b"LOADER" + falso + elf_sintetico())
        self.assertEqual(menu["tabelas"], {"clone": CL, "seguranca": GU})
        self.assertEqual(len(menu["assinaturas"]), mt.N_ASSINATURAS)
        for v, s in menu["assinaturas"]:
            self.assertEqual(s, TEXTO[v:v + mt.TAM_ASSINATURA])

    def test_sem_menu(self):
        with self.assertRaises(Recusa):
            mt.extrair_menu(b"nada aqui" * 100)


class TesteMemoria(unittest.TestCase):
    def setUp(self):
        self.menu = mt.extrair_menu(elf_sintetico())
        self.base = 0x20000000
        dados = bytearray(0x2000)
        dados[:len(TEXTO)] = TEXTO
        self.h0 = bytes(range(1, 17))
        self.h3 = bytes(range(40, 56))
        dados[CL:CL + 16] = self.h0
        dados[GU + 3 * 0x60:GU + 3 * 0x60 + 16] = self.h3
        self.mem = {self.base: bytes(dados), 0x10000: os.urandom(0x3000)}
        self.mapas = [{"nome": "executable", "inicio": 0x400000, "fim": 0x500000, "prot": 5},
                      {"nome": "lixo", "inicio": 0x10000, "fim": 0x13000, "prot": 3},
                      {"nome": "anon", "inicio": self.base, "fim": self.base + 0x2000, "prot": 5}]

    def test_acha_base_e_le_alvos(self):
        c = Cliente(self.mem)
        base = mt.achar_base(c, 1, self.mapas, self.menu)
        self.assertEqual(base, self.base)
        alvos = mt.ler_alvos(c, 1, base, self.menu)
        self.assertEqual([(a["tipo"], a["indice"], a["handle"]) for a in alvos],
                         [("clone", 0, self.h0), ("seguranca", 3, self.h3)])

    def test_assinatura_parcial_nao_basta(self):
        dados = bytearray(self.mem[self.base])
        v, _ = self.menu["assinaturas"][-1]
        dados[v] ^= 0xFF
        c = Cliente({self.base: bytes(dados)})
        with self.assertRaises(Recusa):
            mt.achar_base(c, 1, self.mapas, self.menu)

    def test_mapa_ilegivel_e_pulado(self):
        c = Cliente(self.mem, ilegiveis={0x10000})
        self.assertEqual(mt.achar_base(c, 1, self.mapas, self.menu), self.base)


if __name__ == "__main__":
    unittest.main()
