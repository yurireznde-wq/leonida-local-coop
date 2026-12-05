"""Testes locais do encadeamento; nenhuma conexao com o PS5."""
import struct
import unittest
from unittest.mock import patch

from cheat_paralelo import instalar as cp


class ClienteFalso:
    def __init__(self, chamada, antes, pagina):
        self.memoria = dict(enumerate(antes, chamada))
        self.pagina = pagina
        self.falhar_ligado = False
        self.offset_ligado = None

    def ler(self, pid, endereco, tamanho):
        return bytes(self.memoria.get(endereco + i, 0) for i in range(tamanho))

    def escrever(self, pid, endereco, dados):
        if self.falhar_ligado and endereco == self.offset_ligado:
            raise OSError("falha simulada ao ativar")
        self.memoria.update((endereco + i, b) for i, b in enumerate(dados))

    def alocar(self, pid, tamanho):
        assert tamanho == cp.AREA
        return self.pagina

    def mapas(self, pid):
        return []

    def preparar(self, campo, pagina, valores, tamanho):
        assert pagina == self.pagina
        assert tamanho == cp.AREA


class InstalacaoLocal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(cp.ELF_CHEAT, "rb") as f:
            cls.elf = cp.im.ler_elf(f.read())

    def setUp(self):
        self.base = 0x400000
        self.chamada = self.base + cp.cv2.RVA_CHAMADA
        self.velho = 0x6C000000
        self.novo = 0x6C010000
        self.tick_velho = self.velho + 0x200
        self.estado_velho = self.velho + 0x400
        self.rel_velho = cp._rel32(self.chamada + 5, self.velho + cp.D_TRAMPOLIM)
        self.antes = b"\xe8" + self.rel_velho
        self.c = ClienteFalso(self.chamada, self.antes, self.novo)
        self.g = self.elf["simbolos"]["g_p2"][0]
        self.c.offset_ligado = self.novo + self.g + cp.C_LIGADO

    def _instalar(self):
        with patch.object(cp, "estado_v6", return_value=(self.velho, self.tick_velho, self.estado_velho)), \
             patch.object(cp, "avaliar", return_value={"alcance": True, "protecao": True}):
            return cp.instalar(self.c, 7, self.base, self.elf, {})

    def test_instala_encadeia_e_restaura(self):
        pagina, g, rel_velho, rel_novo = self._instalar()
        self.assertEqual(self.c.ler(7, self.chamada, 5), b"\xe8" + rel_novo)
        self.assertEqual(self.c.ler(7, pagina + g + cp.C_TICK_ANTIGO, 8), struct.pack("<Q", self.tick_velho))
        self.assertEqual(self.c.ler(7, pagina + g + cp.C_LIGADO, 4), struct.pack("<I", 1))
        self.assertEqual(cp.restaurar(self.c, 7, self.base, pagina, g, rel_velho, rel_novo), "v6_restaurado")
        self.assertEqual(self.c.ler(7, self.chamada, 5), self.antes)
        self.assertEqual(self.c.ler(7, pagina + g + cp.C_LIGADO, 4), struct.pack("<I", 0))

    def test_falha_ao_ligar_devolve_desvio_ao_v6(self):
        self.c.falhar_ligado = True
        with self.assertRaisesRegex(OSError, "falha simulada"):
            self._instalar()
        self.assertEqual(self.c.ler(7, self.chamada, 5), self.antes)

    def test_falha_antes_do_desvio_preserva_v6(self):
        self.c.escrever(7, self.chamada, b"\x90" * 5)
        with self.assertRaises(cp.Recusa):
            self._instalar()
        self.assertEqual(self.c.ler(7, self.chamada, 5), b"\x90" * 5)


if __name__ == "__main__":
    unittest.main()
