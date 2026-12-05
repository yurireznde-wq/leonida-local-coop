from pathlib import Path
import json
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
import ler_tarefas_p1 as lt  # noqa: E402

BASE = 0x400000
PED = 0x2_0000_1230


def armazem(tarefas, tam=0x80, cap=6):
    b = bytearray(tam * cap)
    for i, (vt, desl_ped) in tarefas.items():
        struct.pack_into("<Q", b, i * tam, BASE + vt)
        if desl_ped is not None:
            struct.pack_into("<Q", b, i * tam + desl_ped, PED)
    return bytes(b)


class Teste(unittest.TestCase):
    def test_acha_so_tarefas_do_ped_com_vtabela_do_jogo(self):
        a = bytearray(armazem({0: (0xA202F18, 0x18), 2: (0xA23A0E8, None), 4: (0xA200CF8, 0x40)}))
        struct.pack_into("<Q", a, 5 * 0x80, 0x1234)                # vtabela fora da imagem
        struct.pack_into("<Q", a, 5 * 0x80 + 0x10, PED)
        struct.pack_into("<Q", a, 3 * 0x80 + 0x21, PED)              # desalinhado: ignora
        self.assertEqual(lt.tarefas_do_ped(bytes(a), 0x80, PED, BASE), {0: 0xA202F18, 4: 0xA200CF8})

    def test_eventos_e_resumo_por_botao(self):
        am = [(0.0, 0, {0: 0xA23A0E8}),
              (0.3, 0x20, {0: 0xA23A0E8}),
              (0.6, 0x20, {0: 0xA23A0E8, 3: 0xA202F18}),
              (3.0, 0, {0: 0xA23A0E8}),
              (3.3, 0x80, {0: 0xA23A0E8}),
              (6.0, 0, {0: 0xA23A0E8})]
        apertos, novas = lt.eventos(am)
        self.assertEqual([x["botao"] for x in apertos], ["Circulo", "Quadrado"])
        r = lt.resumir(apertos, novas, {"0xA202F18": ["0x6D19D80"]})
        self.assertEqual(r[0]["classes"], [{"vtabela": "0xA202F18", "comandos": ["0x6D19D80"]}])
        self.assertEqual(r[1]["classes"], [])

    def test_mapa_sem_classes_base_comuns(self):
        dados = {"0x%X" % (0x6D00000 + k): {"vtabelas": ["0xA2AD190", "0x%X" % (0xA200000 + k)]} for k in range(6)}
        caminho = Path(tempfile.mkdtemp()) / "vt.json"
        caminho.write_text(json.dumps(dados))
        m = lt.carregar_mapa(str(caminho))
        self.assertNotIn("0xA2AD190", m)
        self.assertEqual(m["0xA200003"], ["0x6D00003"])

    def test_vagas_ocupadas_pelo_marcador(self):
        marc = struct.pack("<4I", 0x36C022B, 0x275FFFF, 0x1FFFF, 0x0)
        self.assertEqual(lt.ocupadas(marc), {1: 0x275FFFF, 2: 0x1FFFF})

    def test_so_le(self):
        self.assertFalse(hasattr(lt.ClienteLeitura, "escrever"))


if __name__ == "__main__":
    unittest.main()
