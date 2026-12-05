"""Testes no PC do vigia so de leitura do objeto do controle 1 (PS5 simulado)."""
from pathlib import Path
import math
import pickle
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
import amostrar_objeto_pad as mod  # noqa: E402
from sonda_leitura_p1 import Recusa  # noqa: E402

BASE = 0x400000
OBJETO = BASE + mod.RVA_OBJETO_PAD


class PS5Pad:
    """Objeto do controle simulado: eixo X/Y que gira (+0x1C0/+0x1C4), tamanho 0..1 (+0x98),
    contador inteiro, byte cru que varre 0..255 (+0x20) e um valor parado."""

    def __init__(self, handle=3, anda=True):
        self.t, self.handle, self.anda = 0.0, handle, anda
        self.leituras = 0

    def ler(self, pid, endereco, tamanho):
        self.leituras += 1
        if endereco == OBJETO + mod.DESLOC_HANDLE:
            return struct.pack("<i", self.handle)
        assert endereco == OBJETO and tamanho == mod.TAMANHO_AMOSTRA
        obj = bytearray(tamanho)
        ang = self.t * 2.0 if self.anda else 0.0
        mx = 1.0 if self.anda else 0.0
        struct.pack_into("<f", obj, 0x1C0, math.cos(ang) * mx)
        struct.pack_into("<f", obj, 0x1C4, math.sin(ang) * mx)
        struct.pack_into("<f", obj, 0x98, abs(math.sin(ang)) * mx)
        struct.pack_into("<i", obj, 0x500, int(self.t * 20))          # contador: nao e analogico
        struct.pack_into("<f", obj, 0x300, 0.5)                        # parado
        obj[0x20] = int((math.cos(ang) * mx * 0.5 + 0.5) * 255)
        return bytes(obj)

    def dormir(self, s):
        self.t += s

    def relogio(self):
        return self.t


def rodar(ps5, duracao=20.0, **kw):
    return mod.executar(ps5, 1, BASE, duracao, dormir=ps5.dormir, relogio=ps5.relogio,
                        aviso=lambda *_: None, **kw)


class TesteAmostragem(unittest.TestCase):
    def test_acha_eixos_tamanho_e_byte_cru(self):
        reg = rodar(PS5Pad())
        self.assertEqual(reg["resultado"], "ok")
        achados = {c["desloc"]: c for c in reg["floats"]}
        self.assertIn(hex(0x1C0), achados)
        self.assertIn(hex(0x1C4), achados)
        self.assertTrue(achados[hex(0x1C0)]["tem_negativo"])
        self.assertIn(hex(0x98), achados)
        self.assertFalse(achados[hex(0x98)]["tem_negativo"])
        for nao in (0x300, 0x500):
            self.assertNotIn(hex(nao), achados)                         # parado e contador ficam de fora
        self.assertIn(hex(0x20), {c["desloc"] for c in reg["bytes_crus"]})

    def test_parado_nao_acha_nada(self):
        reg = rodar(PS5Pad(anda=False))
        self.assertEqual(reg["floats"], [])
        self.assertEqual(reg["bytes_crus"], [])

    def test_handle_invalido_recusa_sem_amostrar(self):
        ps5 = PS5Pad(handle=-1)
        with self.assertRaises(Recusa):
            rodar(ps5)
        self.assertEqual(ps5.leituras, 1)

    def test_handle_grande_e_positivo_e_aceito(self):
        # no console real o handle vale 0x3090800 (03/12/2026): so o negativo e invalido
        self.assertEqual(rodar(PS5Pad(handle=0x3090800))["resultado"], "ok")

    def test_duracao_fora_do_limite_recusa(self):
        for d in (1.0, mod.DURACAO_MAX + 1):
            with self.assertRaises(Recusa):
                rodar(PS5Pad(), duracao=d)

    def test_amostras_brutas_so_no_arquivo_pedido(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "amostras.bin"
            reg = rodar(PS5Pad(), salvar=str(caminho))
            amostras = pickle.loads(caminho.read_bytes())
        self.assertEqual(len(amostras), reg["amostras"])
        self.assertNotIn("amostras_brutas", reg)

    def test_relogio_que_so_sobe_nao_conta(self):
        class ComRelogio(PS5Pad):
            def ler(self, pid, endereco, tamanho):
                dados = bytearray(super().ler(pid, endereco, tamanho))
                if endereco == OBJETO:
                    struct.pack_into("<f", dados, 0x600, self.t / 20.0)   # 0..1 subindo sempre
                return bytes(dados)
        reg = rodar(ComRelogio())
        self.assertNotIn(hex(0x600), {c["desloc"] for c in reg["floats"]})
        self.assertIn(hex(0x1C0), {c["desloc"] for c in reg["floats"]})    # o eixo continua achado

    def test_so_le_o_objeto_pedido(self):
        class Espiao(PS5Pad):
            def ler(self, pid, endereco, tamanho):
                assert OBJETO <= endereco and endereco + tamanho <= OBJETO + mod.TAMANHO_AMOSTRA
                return super().ler(pid, endereco, tamanho)
        self.assertEqual(rodar(Espiao())["resultado"], "ok")


if __name__ == "__main__":
    unittest.main()
