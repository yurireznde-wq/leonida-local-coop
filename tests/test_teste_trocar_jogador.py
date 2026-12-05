"""Testes no PC do teste de troca de jogador (PS5 simulado)."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import teste_trocar_jogador as mod  # noqa: E402
from ps5debug_escrita_posicao import ClienteEscritaInteiro  # noqa: E402
from ps5debug_leitura import MAGIC, SUCESSO, ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import RVA_PED_JOGADOR, Recusa  # noqa: E402
from test_teste_mover_clone import SocketFalso  # noqa: E402

BASE = 0x400000
PED = 0x10000000
IDX = BASE + mod.RVA_INDICE_JOGADOR
J0 = BASE + mod.RVA_JOGADOR_0
J1 = J0 + mod.PASSO_JOGADOR
CTL1 = BASE + mod.RVA_CONTROLE_1


class PS5Troca:
    """Indice de jogador, controle 1, jogadores 0 e 1 e o P1 simulados. Com o indice em 1 e o
    DualSense 2 mexendo (j1 != 0), o P1 anda 0,5 m por leitura."""

    def __init__(self, indice=0, handle=50989057, flags=(1, 1, 1), idx_j1=1, gravavel=True,
                 jogo="mantem", ds2_mexe=True):
        self.indice, self.handle, self.flags, self.idx_j1 = indice, handle, flags, idx_j1
        self.gravavel, self.jogo, self.ds2_mexe = gravavel, jogo, ds2_mexe
        self.x, self.t, self.liberado, self.escritas = 100.0, 0.0, None, []
        self.estado_lido = 0
        self.falha_no_bloco = False

    def mapas(self, pid):
        return [{"nome": "executable", "inicio": BASE, "fim": BASE + 0x0E7C8000, "prot": 3 if self.gravavel else 5}]

    def liberar(self, pid, endereco):
        self.liberado = (pid, endereco)

    def escrever_int(self, pid, endereco, valor):
        assert self.liberado == (pid, endereco) and endereco == IDX
        self.escritas.append(valor)
        self.indice = valor

    def ler(self, pid, endereco, tamanho):
        if endereco == IDX:
            if self.jogo == "desfaz" and self.escritas:
                self.indice = 0                              # o jogo volta o indice sozinho
            return struct.pack("<i", self.indice)
        if endereco == J0 + mod.DESLOC_INTEIROS and tamanho == mod.PASSO_JOGADOR + 16:
            if self.falha_no_bloco:
                raise ErroPs5Debug("ilegivel")
            self.estado_lido += 1
            j1 = (100, -50, 0, 0) if (self.ds2_mexe and self.escritas) else (0, 0, 0, 0)
            if self.indice == 1 and self.ds2_mexe:
                self.x += 0.5
            bloco = bytearray(tamanho)
            struct.pack_into("<4i", bloco, mod.PASSO_JOGADOR, *j1)
            return bytes(bloco)
        if endereco == CTL1 + mod.DESLOC_HANDLE:
            return struct.pack("<i", self.handle)
        if endereco == CTL1 + mod.DESLOC_FLAGS:
            return bytes(self.flags)
        if endereco == J1 + mod.DESLOC_INDICE_CONTROLE:
            return struct.pack("<i", self.idx_j1)
        if endereco == BASE + RVA_PED_JOGADOR:
            return struct.pack("<Q", PED)
        if endereco == PED + mod.DESLOC_POSICAO_PED:
            return struct.pack("<3f", self.x, 200.0, 10.0)
        raise ErroPs5Debug("leitura inesperada em 0x%X (%d bytes)" % (endereco, tamanho))

    def dormir(self, s):
        self.t += s

    def relogio(self):
        return self.t


def rodar(ps5, escrever=True, duracao=6.0, espera=3.0):
    return mod.executar(ps5, 1, BASE, escrever, duracao, espera, dormir=ps5.dormir,
                        relogio=ps5.relogio, aviso=lambda *_: None)


class TesteTroca(unittest.TestCase):
    def test_ensaio_nao_escreve(self):
        ps5 = PS5Troca()
        reg = rodar(ps5, escrever=False)
        self.assertEqual(reg["resultado"], "ensaio_sem_escrita")
        self.assertEqual(ps5.escritas, [])

    def test_troca_observa_e_volta_a_zero(self):
        ps5 = PS5Troca()
        reg = rodar(ps5)
        self.assertEqual(ps5.escritas, [1, 0])
        self.assertEqual(ps5.indice, 0)
        self.assertEqual(reg["restauracao"], "restaurado")
        self.assertTrue(reg["indice_se_manteve"])
        self.assertEqual(reg["jogador1_inteiros_max_abs"], 100)
        self.assertEqual(reg["jogador0_inteiros_max_abs"], 0)
        self.assertGreater(reg["p1_deslocamento_max_m"], 1.0)
        self.assertEqual(reg["resultado"], "concluido")

    def test_jogo_desfaz_a_troca_nao_escreve_de_novo(self):
        ps5 = PS5Troca(jogo="desfaz")
        reg = rodar(ps5)
        self.assertEqual(ps5.escritas, [1])
        self.assertTrue(reg["restauracao"].startswith("desnecessaria"))
        self.assertFalse(reg["indice_se_manteve"])

    def test_erro_no_meio_ainda_volta_a_zero(self):
        ps5 = PS5Troca()
        original = ps5.ler
        chamadas = [0]

        def ler(pid, endereco, tamanho):
            if endereco == J0 + mod.DESLOC_INTEIROS and tamanho == mod.PASSO_JOGADOR + 16:
                chamadas[0] += 1
                if chamadas[0] >= 3:
                    raise ErroPs5Debug("conexao caiu")
            return original(pid, endereco, tamanho)
        ps5.ler = ler
        with self.assertRaises(ErroPs5Debug):
            rodar(ps5)
        self.assertEqual(ps5.escritas, [1, 0])
        self.assertEqual(ps5.indice, 0)

    def test_recusas_sem_escrever(self):
        casos = [dict(indice=1), dict(handle=-1), dict(flags=(0, 0, 0)), dict(idx_j1=0), dict(gravavel=False)]
        for caso in casos:
            ps5 = PS5Troca(**caso)
            with self.assertRaises(Recusa, msg=str(caso)):
                rodar(ps5)
            self.assertEqual(ps5.escritas, [], str(caso))

    def test_mudou_durante_a_contagem_nao_escreve(self):
        ps5 = PS5Troca()
        original = ps5.dormir

        def dormir(s):
            original(s)
            ps5.indice = 2                                    # alguem mexeu no indice na contagem
        ps5.dormir = dormir
        with self.assertRaises(Recusa):
            mod.executar(ps5, 1, BASE, True, 6.0, 3.0, dormir=ps5.dormir, relogio=ps5.relogio,
                         aviso=lambda *_: None)
        self.assertEqual(ps5.escritas, [])

    def test_duracao_e_espera_fora_do_limite(self):
        for kw in (dict(duracao=1.0), dict(duracao=99.0), dict(espera=-1.0), dict(espera=99.0)):
            with self.assertRaises(Recusa):
                rodar(PS5Troca(), **kw)

    def test_restaurar_de_emergencia(self):
        ps5 = PS5Troca(indice=1)
        r = mod.restaurar(ps5, 1, BASE)
        self.assertEqual((r["resultado"], ps5.escritas, ps5.indice), ("restaurado", [0], 0))
        ps5 = PS5Troca(indice=0)
        self.assertEqual(mod.restaurar(ps5, 1, BASE)["resultado"], "nada_a_fazer")
        self.assertEqual(ps5.escritas, [])
        ps5 = PS5Troca(indice=2)                                # valor que nao e o nosso: nao mexe
        self.assertEqual(mod.restaurar(ps5, 1, BASE)["resultado"], "nada_a_fazer")
        self.assertEqual(ps5.escritas, [])


class TesteClienteInteiro(unittest.TestCase):
    ok = struct.pack("<I", SUCESSO)

    def test_bytes_do_comando(self):
        s = SocketFalso(self.ok * 4)
        c = ClienteEscritaInteiro(s)
        c.liberar(77, IDX)
        c.escrever_int(77, IDX, 1)
        self.assertTrue(s.enviado.endswith(struct.pack("<IQI", 77, IDX, 4) + struct.pack("<i", 1)))
        self.assertIn(struct.pack("<III", MAGIC, 0xBDAA0003, 16), s.enviado)

    def test_recusas(self):
        s = SocketFalso(self.ok * 6)
        c = ClienteEscritaInteiro(s)
        c.liberar(77, IDX)
        for valor in (1.5, 2 ** 31, -2 ** 31 - 1, "1"):
            with self.assertRaises(ErroPs5Debug):
                c.escrever_int(77, IDX, valor)
        with self.assertRaises(ErroPs5Debug):
            c.escrever_int(77, IDX + 4, 1)                      # outro endereco: nao liberado
        c.escrever_int(77, IDX, 1)
        c.escrever_int(77, IDX, 0)
        with self.assertRaises(ErroPs5Debug):
            c.escrever_int(77, IDX, 1)                          # terceira escrita: recusada


if __name__ == "__main__":
    unittest.main()
