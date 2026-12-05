"""Testes no PC da busca so de leitura do comando de andar (codigo simulado)."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
import procurar_comando_andar as mod  # noqa: E402

INICIO = 0x06AE0000


class CodigoFalso:
    def __init__(self, tamanho=0x30000):
        self.mem = bytearray(tamanho)
        self.leituras = 0

    def por(self, endereco, nome, antes=b"\xba"):
        o = endereco - INICIO
        self.mem[o - len(antes):o] = antes
        struct.pack_into("<I", self.mem, o, mod.CARIMBOS[nome])

    def ler(self, pid, endereco, tamanho):
        if not 0 < tamanho <= 0x10000:           # mesmo limite do ClienteLeitura
            raise AssertionError("leitura de %d bytes passa do limite" % tamanho)
        self.leituras += 1
        o = endereco - INICIO
        return bytes(self.mem[o:o + tamanho])


class TesteComandoAndar(unittest.TestCase):
    def test_carimbo_conhecido_do_coop(self):
        self.assertEqual(mod.joaat("SCRIPT_TASK_SHUFFLE_TO_NEXT_VEHICLE_SEAT"), 0x153011FC)
        self.assertEqual(mod.CARIMBOS["SCRIPT_TASK_GO_STRAIGHT_TO_COORD"], 0x7D8F4411)

    def test_acha_na_emenda_dos_blocos_e_valida(self):
        cod = CodigoFalso()
        cod.por(0x06AE1070 + 0x40, "SCRIPT_TASK_ENTER_VEHICLE")
        cod.por(0x06AE1BA0 + 0x3C, "SCRIPT_TASK_WARP_PED_INTO_VEHICLE")
        emenda = INICIO + mod.BLOCO - 2                 # 4 bytes cruzando dois blocos
        cod.por(emenda, "SCRIPT_TASK_GO_STRAIGHT_TO_COORD")
        achados, falhas = mod.varrer([cod, cod], 1, INICIO, INICIO + len(cod.mem), mod.CARIMBOS)
        self.assertEqual(falhas, 0)
        self.assertEqual([a for a, _ in achados["SCRIPT_TASK_GO_STRAIGHT_TO_COORD"]], [emenda])
        funcoes = {0x06AE1070: "TASK_ENTER_VEHICLE", 0x06AE1BA0: "TASK_WARP_PED_INTO_VEHICLE",
                   INICIO + mod.BLOCO - 0x100: ""}
        rel, val = mod.montar_relatorio(achados, funcoes)
        self.assertTrue(val["SCRIPT_TASK_ENTER_VEHICLE"])
        self.assertTrue(val["SCRIPT_TASK_WARP_PED_INTO_VEHICLE"])
        self.assertFalse(val["SCRIPT_TASK_PLAY_ANIM"])
        dentro = rel["SCRIPT_TASK_GO_STRAIGHT_TO_COORD"]["itens"][0]["dentro_de"]
        self.assertEqual(dentro["funcao"], hex(INICIO + mod.BLOCO - 0x100))
        self.assertEqual(dentro["nome"], "(sem nome)")

    def test_le_a_lista_publica(self):
        import tempfile
        import os
        linhas = ('    inline Entity PLAYER_PED_ID() { return ::ViceNatives::InvokeNative<Entity>'
                  '(0x6471F11FF69D8A77ULL, 0x06C7C1D0ULL); } // confirmed\n'
                  '    inline void _0x307EF1D689D879F5() { return ::ViceNatives::InvokeNative<void>'
                  '(0x307EF1D689D879F5ULL, 0x06BC8620ULL); } // guess\n')
        with tempfile.NamedTemporaryFile("w", suffix=".hpp", delete=False, encoding="utf-8") as f:
            f.write(linhas)
        try:
            self.assertEqual(mod.ler_lista(f.name), {0x06C7C1D0: "PLAYER_PED_ID", 0x06BC8620: ""})
        finally:
            os.unlink(f.name)


if __name__ == "__main__":
    unittest.main()
