from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
import arvore_tarefas as at  # noqa: E402

ARM, TAM, CAP = 0x1000_0000, 0xBE0, 10


class Teste(unittest.TestCase):
    def test_ligacoes_so_para_inicio_de_tarefa_do_p1(self):
        b = bytearray(0x200)
        struct.pack_into("<Q", b, 0x20, ARM + 3 * TAM)        # tarefa 3 (do P1)
        struct.pack_into("<Q", b, 0x28, ARM + 4 * TAM)        # tarefa 4 (de outro)
        struct.pack_into("<Q", b, 0x30, ARM + 3 * TAM + 8)    # meio de tarefa: ignora
        struct.pack_into("<Q", b, 0x10, ARM + 5 * TAM)        # antes de 0x18 (dono): ignora
        self.assertEqual(at.ligacoes(bytes(b), ARM, TAM, CAP, {3, 5}), [(0x20, 3)])

    def test_resumo_marca_classes_so_do_jogador(self):
        fotos = [{"tarefas": {0: (0xA1, 1, True), 1: (0xA2, 1, True), 2: (0xA2, 9, False)}},
                 {"tarefas": {0: (0xA1, 1, True), 3: (0xA3, 9, False)}}]
        r = at.resumir(fotos)
        self.assertEqual(r[0], {"vtabela": "0xA1", "fotos": 2, "so_do_jogador": True})
        self.assertEqual(r[1], {"vtabela": "0xA2", "fotos": 1, "so_do_jogador": False})

    def test_so_le(self):
        self.assertFalse(hasattr(at.ClienteLeitura, "escrever"))


if __name__ == "__main__":
    unittest.main()
