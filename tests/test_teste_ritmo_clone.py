"""Testes no PC do teste de campo de ritmo no clone (PS5 simulado)."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import teste_ritmo_clone as mod  # noqa: E402
from ps5debug_escrita_posicao import ClienteEscritaFloat  # noqa: E402
from ps5debug_leitura import SUCESSO  # noqa: E402
from sonda_leitura_p1 import Recusa  # noqa: E402
from test_teste_mover_clone import CLONE, HEAP, POS_CLONE, PS5Falso, SocketFalso  # noqa: E402

BLOCO = HEAP + 0x750000
CAMPO = "[ped+0x1cd8]+0xd0"


class PS5Ritmo(PS5Falso):
    """modo 'anda': com o campo != 0 o clone anda 1,4 m/s em x; 'desfaz': o jogo zera
    o campo no quadro seguinte; 'ignora': o valor fica, mas o clone nao anda."""

    def __init__(self, modo="anda", inicial=0.0):
        super().__init__("mantem")
        self.modo, self.t = modo, 0.0
        struct.pack_into("<Q", self.heap, CLONE - HEAP + 0x1CD8, BLOCO)
        struct.pack_into("<f", self.heap, BLOCO - HEAP + 0xD0, inicial)

    def _campo(self):
        return struct.unpack_from("<f", self.heap, BLOCO - HEAP + 0xD0)[0]

    def ler(self, pid, endereco, tamanho):
        if endereco == CLONE and self.escritas:
            if self.modo == "desfaz":
                struct.pack_into("<f", self.heap, BLOCO - HEAP + 0xD0, 0.0)
            if self.modo == "anda" and self._campo() > 0.1:
                x = struct.unpack_from("<f", self.heap, CLONE - HEAP + 0x70)[0]
                struct.pack_into("<f", self.heap, CLONE - HEAP + 0x70, x + 0.3)
        return super().ler(pid, endereco, tamanho)

    def escrever_float(self, pid, endereco, valor):
        assert self.liberado == (pid, endereco)
        self.escritas.append(valor)
        struct.pack_into("<f", self.heap, endereco - HEAP, valor)

    def dormir(self, s):
        self.t += s

    def relogio(self):
        return self.t


def rodar(ps5, escrever=True, campo=CAMPO):
    return mod.executar(ps5, campo, escrever, dormir=ps5.dormir, relogio=ps5.relogio,
                        aviso=lambda *_: None)


class TesteRitmoClone(unittest.TestCase):
    def test_ensaio_nao_escreve(self):
        ps5 = PS5Ritmo()
        reg = rodar(ps5, escrever=False)
        self.assertEqual(reg["resultado"], "ensaio_sem_escrita")
        self.assertEqual(ps5.escritas, [])

    def test_campo_que_faz_andar_e_restaurado(self):
        ps5 = PS5Ritmo("anda")
        reg = rodar(ps5)
        self.assertEqual(reg["efeito"], "clone_se_deslocou")
        self.assertEqual(reg["restauracao"], "restaurado")
        self.assertEqual(ps5.escritas, [0.71, 0.0])

    def test_jogo_desfaz(self):
        ps5 = PS5Ritmo("desfaz")
        reg = rodar(ps5)
        self.assertEqual(reg["efeito"], "clone_nao_se_deslocou")
        self.assertEqual(reg["restauracao"], "desnecessaria_jogo_mudou_o_valor")
        self.assertEqual(len(ps5.escritas), 1)

    def test_valor_fica_sem_andar(self):
        ps5 = PS5Ritmo("ignora")
        reg = rodar(ps5)
        self.assertEqual(reg["efeito"], "clone_nao_se_deslocou")
        self.assertTrue(reg["valor_ficou"])
        self.assertEqual(reg["restauracao"], "restaurado")

    def test_clone_com_campo_diferente_de_zero_recusa(self):
        ps5 = PS5Ritmo(inicial=0.8)
        with self.assertRaises(Recusa):
            rodar(ps5)
        self.assertEqual(ps5.escritas, [])

    def test_campo_fora_da_lista_recusa(self):
        with self.assertRaises(Recusa):
            rodar(PS5Ritmo(), campo="[ped+0x10]+0x0")

    def test_cliente_float(self):
        ok = struct.pack("<I", SUCESSO)
        s = SocketFalso(ok * 4)
        c = ClienteEscritaFloat(s)
        c.liberar(77, 0x10000D0)
        c.escrever_float(77, 0x10000D0, 0.71)
        self.assertTrue(s.enviado.endswith(struct.pack("<IQI", 77, 0x10000D0, 4)
                                           + struct.pack("<f", 0.71)))


if __name__ == "__main__":
    unittest.main()
