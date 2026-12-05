"""Testes no PC do teste de deslocamento do clone (PS5 simulado, nada real)."""
from pathlib import Path
import math
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
import teste_mover_clone as mod  # noqa: E402
from ps5debug_escrita_posicao import (CMD_PROC_WRITE, ClienteEscritaPosicao,  # noqa: E402
                                      EscritaIncerta)
from ps5debug_leitura import MAGIC, SUCESSO, ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import RVA_PED_JOGADOR, TAMANHO_IMAGEM, Recusa  # noqa: E402

BASE = 0x400000
HEAP = 0x10000000
TAM_HEAP = 0x800000
SIG = b"PEDCLASS"
P1 = HEAP + 0x400000
CLONE = P1 + 0x1000
POS_P1 = (100.0, 200.0, 10.0)
POS_CLONE = (101.5, 200.0, 10.0)


class PS5Falso:
    """Memoria minima do jogo + comportamento do jogo depois da escrita."""

    def __init__(self, jogo="mantem", clones=(POS_CLONE,), mexe_clone=False):
        self.heap = bytearray(TAM_HEAP)
        self.jogo, self.mexe_clone = jogo, mexe_clone
        self.relogio_s, self.leituras_clone = 0.0, 0
        self.liberado, self.escritas = None, []
        self._ped(P1, POS_P1)
        for i, pos in enumerate(clones):
            self._ped(CLONE + i * 0x1000, pos)
        self.original = POS_CLONE

    def _ped(self, endereco, pos):
        o = endereco - HEAP
        self.heap[o:o + 8] = SIG
        struct.pack_into("<3f", self.heap, o + 0x70, *pos)
        struct.pack_into("<I", self.heap, o + 0x9C, 0x46)

    def pos(self, endereco=CLONE):
        return struct.unpack_from("<3f", self.heap, endereco - HEAP + 0x70)

    # cliente
    def processos(self):
        return [("SceShellUI", 3), ("eboot.bin", 77)]

    def info(self, pid):
        return {"titulo": "PPSA38500", "conteudo": "falso"}

    def mapas(self, pid):
        return [{"nome": "executable", "inicio": BASE, "fim": BASE + TAMANHO_IMAGEM, "prot": 5},
                {"nome": "heap", "inicio": HEAP, "fim": HEAP + TAM_HEAP, "prot": 3}]

    def ler(self, pid, endereco, tamanho):
        if endereco == BASE + RVA_PED_JOGADOR:
            return struct.pack("<Q", P1)
        if not (HEAP <= endereco and endereco + tamanho <= HEAP + TAM_HEAP):
            raise ErroPs5Debug("ilegivel")
        if endereco == CLONE and tamanho == mod.PED_MIN:
            self.leituras_clone += 1
            if self.mexe_clone and self.leituras_clone == 1:
                struct.pack_into("<3f", self.heap, CLONE - HEAP + 0x70, 102.0, 200.0, 10.0)
            if self.escritas and self.jogo == "desfaz_depois" and self.relogio_s >= 0.9:
                struct.pack_into("<3f", self.heap, CLONE - HEAP + 0x70, *self.original)
        o = endereco - HEAP
        return bytes(self.heap[o:o + tamanho])

    def liberar(self, pid, endereco):
        self.liberado = (pid, endereco)

    def escrever_posicao(self, pid, endereco, xyz):
        assert self.liberado == (pid, endereco)
        self.escritas.append(tuple(xyz))
        if self.jogo == "ignora":
            return
        if self.jogo == "outro" and len(self.escritas) == 1:
            xyz = (110.0, 210.0, 10.0)
        struct.pack_into("<3f", self.heap, endereco - HEAP, *xyz)

    def dormir(self, s):
        self.relogio_s += s

    def relogio(self):
        return self.relogio_s


def rodar(ps5, escrever=True, deslocamento=1.0, campo="ped+0x70"):
    return mod.executar(ps5, escrever, deslocamento, campo, dormir=ps5.dormir,
                        relogio=ps5.relogio, aviso=lambda *_: None)


NAV = HEAP + 0x700000


class PS5ComFisica(PS5Falso):
    """[clone+0x38]+0x80 e a fonte: a cada leitura do clone (um 'quadro') o jogo
    copia a fonte para +0x70. Em 'fisica_desfaz' a fonte volta sozinha ao original."""

    def __init__(self, modo="propaga", pos_nav=POS_CLONE, ponteiro=NAV):
        super().__init__("mantem")
        self.modo = modo
        struct.pack_into("<Q", self.heap, CLONE - HEAP + 0x38, ponteiro)
        struct.pack_into("<3f", self.heap, NAV - HEAP + 0x80, *pos_nav)

    def ler(self, pid, endereco, tamanho):
        if endereco == CLONE and tamanho == mod.PED_MIN and self.escritas:
            if self.modo == "fisica_desfaz":
                struct.pack_into("<3f", self.heap, NAV - HEAP + 0x80, *POS_CLONE)
            nav = struct.unpack_from("<3f", self.heap, NAV - HEAP + 0x80)
            struct.pack_into("<3f", self.heap, CLONE - HEAP + 0x70, *nav)
        return super().ler(pid, endereco, tamanho)


class TesteMoverClone(unittest.TestCase):
    def test_ensaio_nao_escreve(self):
        ps5 = PS5Falso()
        reg = rodar(ps5, escrever=False)
        self.assertEqual(reg["resultado"], "ensaio_sem_escrita")
        self.assertEqual(ps5.escritas, [])
        self.assertEqual(reg["planejado"]["alvo"], [102.5, 200.0, 10.0])

    def test_persiste_e_restaura(self):
        ps5 = PS5Falso("mantem")
        reg = rodar(ps5)
        self.assertEqual(reg["efeito"], "persistiu_5s")
        self.assertEqual(reg["restauracao"], "restaurado")
        self.assertEqual(len(ps5.escritas), 2)
        self.assertTrue(math.dist(ps5.pos(), POS_CLONE) < 1e-4)
        self.assertEqual(reg["resultado"], "concluido")

    def test_jogo_desfaz_sem_segunda_escrita(self):
        ps5 = PS5Falso("desfaz_depois")
        reg = rodar(ps5)
        self.assertEqual(reg["efeito"], "aplicado_e_desfeito_pelo_jogo")
        self.assertEqual(reg["restauracao"], "desnecessaria_jogo_ja_desfez")
        self.assertEqual(len(ps5.escritas), 1)

    def test_escrita_sem_efeito(self):
        ps5 = PS5Falso("ignora")
        reg = rodar(ps5)
        self.assertEqual(reg["efeito"], "nao_aplicado_ou_desfeito_em_menos_de_0_1s")
        self.assertEqual(len(ps5.escritas), 1)

    def test_outro_lugar_nao_restaura(self):
        ps5 = PS5Falso("outro")
        reg = rodar(ps5)
        self.assertEqual(reg["efeito"], "foi_para_outro_lugar")
        self.assertEqual(reg["restauracao"], "nao_tentada_estado_incerto")
        self.assertEqual(reg["resultado"], "incerto")
        self.assertEqual(len(ps5.escritas), 1)

    def test_dois_candidatos_recusa(self):
        ps5 = PS5Falso(clones=(POS_CLONE, (99.0, 200.0, 10.0)))
        with self.assertRaises(Recusa):
            rodar(ps5)
        self.assertEqual(ps5.escritas, [])

    def test_nenhum_candidato_recusa(self):
        ps5 = PS5Falso(clones=((106.0, 200.0, 10.0),))
        with self.assertRaises(Recusa):
            rodar(ps5)
        self.assertEqual(ps5.escritas, [])

    def test_clone_andando_recusa(self):
        ps5 = PS5Falso(mexe_clone=True)
        with self.assertRaises(Recusa):
            rodar(ps5)
        self.assertEqual(ps5.escritas, [])

    def test_deslocamento_limite(self):
        with self.assertRaises(Recusa):
            rodar(PS5Falso(), deslocamento=5.0)

    def test_fonte_propaga_para_desenho_e_restaura(self):
        ps5 = PS5ComFisica("propaga")
        reg = rodar(ps5, campo="[ped+0x38]+0x80")
        self.assertEqual(reg["efeito"], "persistiu_5s")
        self.assertTrue(reg["desenho_acompanhou"])
        self.assertEqual(reg["restauracao"], "restaurado")
        self.assertEqual([e[0] for e in ps5.escritas], [102.5, 101.5])
        self.assertTrue(math.dist(ps5.pos(), POS_CLONE) < 1e-4)

    def test_fonte_desfeita_pelo_jogo(self):
        ps5 = PS5ComFisica("fisica_desfaz")
        reg = rodar(ps5, campo="[ped+0x38]+0x80")
        self.assertEqual(reg["efeito"], "nao_aplicado_ou_desfeito_em_menos_de_0_1s")
        self.assertFalse(reg["desenho_acompanhou"])
        self.assertEqual(len(ps5.escritas), 1)

    def test_ensaio_com_campo(self):
        ps5 = PS5ComFisica()
        reg = rodar(ps5, escrever=False, campo="[ped+0x38]+0x80")
        self.assertEqual(reg["planejado"]["campo_alvo"], [102.5, 200.0, 10.0])
        self.assertEqual(ps5.escritas, [])

    def test_campo_fora_da_lista_recusa(self):
        ps5 = PS5ComFisica()
        with self.assertRaises(Recusa):
            rodar(ps5, campo="[ped+0x40]+0x10")
        self.assertEqual(ps5.escritas, [])

    def test_campo_sem_a_posicao_do_clone_recusa(self):
        ps5 = PS5ComFisica(pos_nav=(50.0, 50.0, 10.0))
        with self.assertRaises(Recusa):
            rodar(ps5, campo="[ped+0x38]+0x80")
        self.assertEqual(ps5.escritas, [])

    def test_ponteiro_para_codigo_recusa(self):
        ps5 = PS5ComFisica(ponteiro=BASE + 0x1000)
        with self.assertRaises(Recusa):
            rodar(ps5, campo="[ped+0x38]+0x80")
        self.assertEqual(ps5.escritas, [])

    def test_conexao_cai_depois_da_escrita_guarda_log(self):
        ps5 = PS5Falso("mantem")
        ler_original = ps5.ler

        def ler(pid, endereco, tamanho):
            if ps5.escritas and endereco == CLONE:
                raise ErroPs5Debug("conexao encerrada pelo PS5")
            return ler_original(pid, endereco, tamanho)
        ps5.ler = ler
        reg = {}
        with self.assertRaises(ErroPs5Debug):
            mod.executar(ps5, True, 1.0, dormir=ps5.dormir, relogio=ps5.relogio,
                         aviso=lambda *_: None, reg=reg)
        self.assertEqual(reg["planejado"]["original"], [101.5, 200.0, 10.0])
        self.assertEqual(reg["escritas"][0]["tipo"], "deslocar")


class SocketFalso:
    def __init__(self, respostas):
        self.enviado, self.respostas = b"", bytearray(respostas)

    def sendall(self, dados):
        self.enviado += dados

    def recv(self, n):
        bloco = bytes(self.respostas[:n])
        del self.respostas[:n]
        return bloco

    def close(self):
        pass


class TesteClienteEscrita(unittest.TestCase):
    ok = struct.pack("<I", SUCESSO)

    def test_bytes_do_comando(self):
        s = SocketFalso(self.ok * 2)
        c = ClienteEscritaPosicao(s)
        c.liberar(77, 0x1000070)
        c.escrever_posicao(77, 0x1000070, (1.0, 2.0, 3.0))
        esperado = (struct.pack("<III", MAGIC, CMD_PROC_WRITE, 16)
                    + struct.pack("<IQI", 77, 0x1000070, 12) + struct.pack("<3f", 1.0, 2.0, 3.0))
        self.assertEqual(s.enviado, esperado)

    def test_recusas(self):
        c = ClienteEscritaPosicao(SocketFalso(self.ok * 6))
        with self.assertRaises(ErroPs5Debug):
            c.escrever_posicao(77, 0x1000070, (1.0, 2.0, 3.0))   # nada liberado
        c.liberar(77, 0x1000070)
        with self.assertRaises(ErroPs5Debug):
            c.escrever_posicao(77, 0x1000074, (1.0, 2.0, 3.0))   # outro endereco
        with self.assertRaises(ErroPs5Debug):
            c.escrever_posicao(77, 0x1000070, (float("nan"), 2.0, 3.0))
        with self.assertRaises(ErroPs5Debug):
            c.liberar(77, 0x2000070)                              # so um endereco
        c.escrever_posicao(77, 0x1000070, (1.0, 2.0, 3.0))
        c.escrever_posicao(77, 0x1000070, (1.0, 2.0, 3.0))
        with self.assertRaises(ErroPs5Debug):
            c.escrever_posicao(77, 0x1000070, (1.0, 2.0, 3.0))   # limite de 2

    def test_segundo_status_erro_e_incerto(self):
        c = ClienteEscritaPosicao(SocketFalso(self.ok + struct.pack("<I", 0xF0000001)))
        c.liberar(77, 0x1000070)
        with self.assertRaises(EscritaIncerta):
            c.escrever_posicao(77, 0x1000070, (1.0, 2.0, 3.0))

    def test_leitura_continua_bloqueando_escrita(self):
        from ps5debug_leitura import ClienteLeitura
        self.assertFalse(hasattr(ClienteLeitura, "escrever_posicao"))


if __name__ == "__main__":
    unittest.main()
