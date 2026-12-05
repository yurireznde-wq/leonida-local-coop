from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
from verificar_desvios_script import candidatos, varrer, LEITURA_MAXIMA, SOBRA  # noqa: E402

BASE = 0x400000
SITE = BASE + 0xF954D4


def rel32(opcode, origem, destino):
    return bytes(opcode) + (destino - (origem + len(opcode) + 4)).to_bytes(4, "little", signed=True)


class ClienteFalso:
    def __init__(self, inicio, dados, falhar=False):
        self.inicio, self.dados, self.falhar = inicio, dados, falhar

    def ler(self, pid, endereco, tamanho):
        if self.falhar:
            from ps5debug_leitura import ErroPs5Debug
            raise ErroPs5Debug("leitura simulada falhou")
        p = endereco - self.inicio
        return self.dados[p:p + tamanho]


class TesteDesvios(unittest.TestCase):
    def test_call_jcc_e_salto_curto_para_interior(self):
        inicio = SITE - 0x40
        dados = bytearray(b"\x90" * 80)
        dados[0:5] = rel32(b"\xe8", inicio, SITE)
        dados[12:18] = rel32(b"\x0f\x85", inicio + 12, SITE + 3)
        dados[30:32] = bytes((0xEB, (SITE + 5 - (inicio + 32)) & 0xFF))
        achados = candidatos(dados, inicio, SITE)
        self.assertIn((inicio, SITE, "call"), achados)
        self.assertIn((inicio + 12, SITE + 3, "jcc"), achados)
        self.assertIn((inicio + 30, SITE + 5, "jmp_curto"), achados)

    def test_janela_anterior_de_15_bytes(self):
        site_antes = SITE - 15
        inicio = site_antes - 0x30
        dados = bytearray(b"\x90" * 40)
        dados[0:5] = rel32(b"\xe8", inicio, site_antes + 9)
        self.assertIn((inicio, site_antes + 9, "call"),
                      candidatos(dados, inicio, site_antes, 15))
        self.assertEqual(candidatos(dados, inicio, SITE, 11), [])

    def test_destino_fora_e_instrucao_incompleta_nao_contam(self):
        inicio = SITE - 0x100
        dados = rel32(b"\xe9", inicio, SITE + 11) + b"\xe8\x01"
        self.assertEqual(candidatos(dados, inicio, SITE), [])

    def test_emenda_de_blocos_e_falha_recusada(self):
        inicio = SITE - 0x20000
        tamanho = LEITURA_MAXIMA + 20
        dados = bytearray(b"\x90" * tamanho)
        pos = LEITURA_MAXIMA - SOBRA - 2
        dados[pos:pos + 5] = rel32(b"\xe8", inicio + pos, SITE + 3)
        regioes = [{"inicio": inicio, "fim": inicio + tamanho}]
        achados, falhas, total = varrer([ClienteFalso(inicio, dados)], 1, regioes, SITE, aviso=lambda _: None)
        self.assertEqual(achados, [(inicio + pos, SITE + 3, "call")])
        self.assertEqual((falhas, total), (0, tamanho))
        _, falhas, _ = varrer([ClienteFalso(inicio, dados, falhar=True)], 1,
                              regioes, SITE, aviso=lambda _: None)
        self.assertGreater(falhas, 0)


if __name__ == "__main__":
    unittest.main()


