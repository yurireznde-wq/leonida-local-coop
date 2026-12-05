"""Testes no PC do vigia de execucao e da ferramenta que acha a chamada de scripts (PS5 simulado)."""
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import achar_chamada_script as ferr  # noqa: E402
import ps5debug_vigia as vig  # noqa: E402
from ps5debug_leitura import SUCESSO, ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import Recusa  # noqa: E402
from test_ps5debug_vigia import ConexaoFalsa, EscutaFalsa, Relogio, evento  # noqa: E402,F401
from test_teste_mover_clone import SocketFalso  # noqa: E402

BASE = 0x400000
RVA_A, RVA_B = 0x06C7C1D0, 0x06B5D2E0
ENTRADA_A, ENTRADA_B = BASE + RVA_A, BASE + RVA_B
RETORNO = BASE + 0x700          # onde o "interpretador" chama os comandos: ...ff d0 (call rax)
PILHA = 0x7000
CTX = 0x9000
OK = struct.pack("<I", SUCESSO)


def ev(rip, rsp=PILHA, rdi=CTX, thread="ScriptThread", lwpid=77):
    e = vig.interpretar_evento(evento(rip, rsp=rsp, rdi=rdi))
    e["thread"], e["lwpid"] = thread, lwpid
    return e


def pacote(rip, rsp=PILHA, rdi=CTX, thread="ScriptThread", lwpid=77):
    d = bytearray(evento(rip, rsp=rsp, rdi=rdi))
    d[8:48] = thread.encode().ljust(40, b"\0")
    struct.pack_into("<I", d, 0, lwpid)
    return bytes(d)


class PS5Scripts:
    """Memoria minima: dois handlers com prologo, o codigo do interpretador, a pilha e o contexto."""

    def __init__(self, prologo_b=True):
        self.codigo = bytearray(b"\x90" * 0x1000)
        self.codigo[0x6F0:0x700] = b"\x90" * 14 + b"\xff\xd0"          # ... call rax (termina em RETORNO)
        self.chamadas, self.armados, self.entradas = [], {}, None
        self.prologo_b = prologo_b
        self.fila_retornos = []            # se preenchida, cada leitura da pilha devolve o proximo retorno

    def ler(self, pid, endereco, tamanho):
        if endereco in (ENTRADA_A, ENTRADA_B):
            ok = endereco == ENTRADA_A or self.prologo_b
            return (ferr.PROLOGO if ok else b"\x90\x90\x90\x90")[:tamanho]
        if PILHA <= endereco < PILHA + 0x1000:                # qualquer rsp dentro da pilha falsa
            self.chamadas.append("ler_pilha")
            retorno = self.fila_retornos.pop(0) if self.fila_retornos else RETORNO
            return struct.pack("<Q", retorno)[:tamanho]
        if endereco == CTX:
            return struct.pack("<QQIII", 0x1, 0x2, 1, 0, 0)[:tamanho]
        if BASE <= endereco and endereco + tamanho <= BASE + 0x1000:
            return bytes(self.codigo[endereco - BASE:endereco - BASE + tamanho])
        raise ErroPs5Debug("ilegivel 0x%X" % endereco)

    # --- cliente de vigia falso
    anexado = False

    def definir_entradas(self, e):
        self.entradas = set(e)
        self.chamadas.append("entradas")

    def anexar(self, pid):
        self.chamadas.append("anexar")
        self.anexado = True

    def vigiar_execucao(self, i, e):
        assert e in self.entradas
        self.chamadas.append("exec%d" % i)
        self.armados[i] = e

    def continuar(self):
        self.chamadas.append("continuar")

    def desarmar(self, i):
        if i not in self.armados:
            raise ErroPs5Debug("nao armado")
        del self.armados[i]
        self.chamadas.append("desarmar%d" % i)

    def desanexar(self):
        self.chamadas.append("desanexar")
        self.anexado = False


def rodar(ps5, pacotes, **kw):
    return ferr.executar(ps5, EscutaFalsa(pacotes), 7, BASE, aviso=lambda *_: None,
                         relogio=Relogio(), **kw)


class TesteVigiaExecucao(unittest.TestCase):
    def test_bytes_do_vigia_de_execucao_e_do_desarme(self):
        s = SocketFalso(OK * 4)
        c = vig.ClienteVigia(s, (0, 10))
        c.definir_entradas({ENTRADA_A})
        c.vigiar_execucao(1, ENTRADA_A)
        c.desarmar(1)
        corpo_armar = struct.pack("<IIIIQ", 1, 1, 0, 0, ENTRADA_A)       # execucao: breaktype 0, 1 byte
        corpo_desarmar = struct.pack("<IIIIQ", 1, 0, 0, 0, ENTRADA_A)    # mesmo tipo, enabled = 0
        self.assertIn(corpo_armar, s.enviado)
        self.assertTrue(s.enviado.endswith(corpo_desarmar))

    def test_recusas(self):
        s = SocketFalso(OK * 4)
        c = vig.ClienteVigia(s, (0, 10))
        with self.assertRaises(ErroPs5Debug):
            c.vigiar_execucao(0, ENTRADA_A)                  # lista vazia: nada liberado
        c.definir_entradas({ENTRADA_A})
        for indice, endereco in ((0, ENTRADA_B), (0, ENTRADA_A + 1), (4, ENTRADA_A), (-1, ENTRADA_A)):
            with self.assertRaises(ErroPs5Debug):
                c.vigiar_execucao(indice, endereco)
        with self.assertRaises(ErroPs5Debug):
            c.definir_entradas({ENTRADA_B})                  # so uma vez
        self.assertEqual(s.enviado, b"")

    def test_desarme_de_dados_continua_com_o_tipo_de_dados(self):
        s = SocketFalso(OK * 4)
        c = vig.ClienteVigia(s, (0x1000, 0x2000))
        c.vigiar(2, 0x1100, 4)
        c.desarmar(2)
        self.assertTrue(s.enviado.endswith(struct.pack("<IIIIQ", 2, 0, 3, 3, 0x1100)))


class TesteCallback(unittest.TestCase):
    def test_tratador_roda_antes_do_continuar_e_pode_encerrar(self):
        ps5 = PS5Scripts()
        ordem = []
        original = ps5.continuar
        ps5.continuar = lambda: (ordem.append("continuar"), original())

        def tratador(e):
            ordem.append("evento")
            if len([o for o in ordem if o == "evento"]) == 2:
                raise vig.PararColeta()
        ps5.armados = {}
        ps5.entradas = {ENTRADA_A}
        eventos = vig.vigiar_acessos(ps5, EscutaFalsa([pacote(ENTRADA_A + i) for i in range(5)]), 7,
                                     {0: (ENTRADA_A, 0, "execucao")}, 5.0, 50, aviso=lambda *_: None,
                                     relogio=Relogio(), ao_evento=tratador)
        self.assertEqual(len(eventos), 2)
        self.assertEqual(ordem, ["evento", "continuar", "evento", "continuar"])   # solta a thread ao parar
        self.assertEqual(ps5.chamadas[-2:], ["desarmar0", "desanexar"])


class TesteAcharChamada(unittest.TestCase):
    def test_acha_o_ponto_de_chamada_do_interpretador(self):
        ps5 = PS5Scripts()
        pacs = [pacote(ENTRADA_A, rsp=PILHA + 0x10 * i) for i in range(3)] + \
               [pacote(ENTRADA_B, rsp=PILHA + 0x100 + 0x10 * i) for i in range(2)]
        reg = rodar(ps5, pacs)
        self.assertEqual(reg["resultado"], "ok")
        self.assertEqual(reg["eventos_dos_handlers"], 5)
        self.assertFalse(reg["repeticao_no_mesmo_ponto"])
        self.assertEqual(sorted(reg["handlers_vigiados"]), ["GET_ENTITY_COORDS", "PLAYER_PED_ID"])
        self.assertEqual({i["comando"] for i in reg["resumo"]}, {"PLAYER_PED_ID", "GET_ENTITY_COORDS"})
        for item in reg["resumo"]:
            self.assertEqual(item["retorno"], hex(RETORNO - BASE))
            self.assertTrue(item["na_imagem"])
            self.assertEqual(item["threads"], ["ScriptThread#77"])
            self.assertEqual(item["n_argumentos"], [1])
        if ferr.capstone:
            self.assertEqual(reg["resumo"][0]["instrucao_da_chamada"], "call")

    def test_pilha_e_contexto_lidos_antes_de_continuar(self):
        ps5 = PS5Scripts()
        rodar(ps5, [pacote(ENTRADA_A)])
        self.assertLess(ps5.chamadas.index("exec0"), ps5.chamadas.index("ler_pilha"))
        self.assertLess(ps5.chamadas.index("ler_pilha"), ps5.chamadas.index("continuar"))   # le com a thread parada
        self.assertEqual(ps5.chamadas[-1], "desanexar")

    def test_repeticao_no_mesmo_ponto_para_sozinha(self):
        ps5 = PS5Scripts()
        reg = rodar(ps5, [pacote(ENTRADA_A, rsp=PILHA)] * 10)
        self.assertTrue(reg["repeticao_no_mesmo_ponto"])
        self.assertEqual(reg["eventos"], ferr.REPETICOES_PARA_PARAR)       # parou na 3a repeticao
        self.assertEqual(ps5.chamadas.count("continuar"), ferr.REPETICOES_PARA_PARAR)
        self.assertEqual(ps5.chamadas[-1], "desanexar")

    def test_mesma_pilha_com_retornos_diferentes_nao_e_repeticao(self):
        ps5 = PS5Scripts()
        ps5.fila_retornos = [RETORNO, RETORNO + 0x40] * 4           # chamadas em sequencia de 2 lugares
        reg = rodar(ps5, [pacote(ENTRADA_A, rsp=PILHA)] * 8)
        self.assertFalse(reg["repeticao_no_mesmo_ponto"])
        self.assertEqual(reg["eventos"], 8)

    def test_handler_sem_prologo_nao_e_armado(self):
        ps5 = PS5Scripts(prologo_b=False)
        rodar(ps5, [pacote(ENTRADA_A)])
        self.assertEqual(ps5.entradas, {ENTRADA_A})
        self.assertNotIn("exec1", ps5.chamadas)

    def test_nenhum_handler_valido_recusa_sem_armar(self):
        ps5 = PS5Scripts()
        with self.assertRaises(Recusa):
            rodar(ps5, [], handlers={"X": 0x1234})
        self.assertEqual(ps5.chamadas, [])

    def test_limites(self):
        for kw in (dict(duracao=1.0), dict(duracao=99.0), dict(max_eventos=1), dict(max_eventos=999)):
            with self.assertRaises(Recusa):
                rodar(PS5Scripts(), [], **kw)

    def test_sem_eventos(self):
        self.assertEqual(rodar(PS5Scripts(), [])["resultado"], "sem_eventos")

    @unittest.skipIf(ferr.capstone is None, "capstone nao instalado")
    def test_listagem_so_no_arquivo_pedido(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "scripts.txt"
            reg = rodar(PS5Scripts(), [pacote(ENTRADA_A, rsp=PILHA + 0x10 * i) for i in range(2)],
                        listagem=str(caminho))
            texto = caminho.read_text(encoding="utf-8")
        self.assertTrue(reg["listagem_gravada"])
        self.assertIn("call", texto)
        self.assertNotIn("rax", str(reg))                  # o log do projeto nao leva codigo, so o mnemonico


if __name__ == "__main__":
    unittest.main()
