"""Testes no PC do mapa so de leitura da entrada do controle (socket e memoria falsos)."""
from pathlib import Path
import re
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mapear_entrada_pad as mod  # noqa: E402
import ps5debug_leitura as lib  # noqa: E402
from ps5debug_leitura import (CMD_PROC_FIND_XREFS_TO, FIM_BUSCA, MAGIC, PERMITIDOS, SUCESSO,  # noqa: E402
                              ClienteLeitura, ErroPs5Debug)
from sonda_leitura_p1 import Recusa  # noqa: E402
from test_teste_mover_clone import SocketFalso  # noqa: E402

BASE = 0x400000
LIB = 0x7000000000
GOT = BASE + mod.RVA_GOT_PAD
CODIGO = BASE + 0x1000          # codigo falso do jogo (regiao r-x)
CHAMADA = CODIGO + 0x200        # call [rip+GOT]
DESVIO = CODIGO + 0x400         # jmp [rip+GOT]  (desvio curto)
CHAMA_DESVIO = CODIGO + 0x600   # call DESVIO (rel32)


class PS5Mapa:
    """Memoria minima: um trecho de codigo, o GOT e as respostas da varredura de referencias."""

    def __init__(self, got_para=LIB + 0x1230, tamanho_imagem=0x0E7C8000):
        self.tamanho = tamanho_imagem
        self.got_para = got_para
        self.codigo = bytearray(0x1000)            # cobre CODIGO .. CODIGO + 0x1000 (nops)
        for i in range(len(self.codigo)):
            self.codigo[i] = 0x90
        self._pr(CHAMADA, b"\xff\x15", GOT)
        self._pr(DESVIO, b"\xff\x25", GOT)
        rel = DESVIO - (CHAMA_DESVIO + 5)
        self.codigo[CHAMA_DESVIO - CODIGO:CHAMA_DESVIO - CODIGO + 5] = b"\xe8" + struct.pack("<i", rel)
        self.varreduras = []

    def _pr(self, onde, opcode, alvo):
        desloc = alvo - (onde + len(opcode) + 4)
        o = onde - CODIGO
        self.codigo[o:o + len(opcode) + 4] = opcode + struct.pack("<i", desloc)

    def mapas(self, pid):
        return [{"nome": "executable", "inicio": BASE, "fim": BASE + 0x2000, "prot": 5},
                {"nome": "executable", "inicio": BASE + 0x2000, "fim": BASE + self.tamanho, "prot": 3},
                {"nome": "libScePad.sprx", "inicio": LIB, "fim": LIB + 0x10000, "prot": 5}]

    def ler(self, pid, endereco, tamanho):
        if endereco == GOT:
            return struct.pack("<Q", self.got_para)
        if CODIGO <= endereco and endereco + tamanho <= CODIGO + len(self.codigo):
            o = endereco - CODIGO
            return bytes(self.codigo[o:o + tamanho])
        raise ErroPs5Debug("ilegivel")

    def referencias_para(self, pid, inicio, tamanho, alvo):
        self.varreduras.append((inicio, tamanho, alvo))
        if alvo == GOT and inicio <= CHAMADA < inicio + tamanho:
            return [DESVIO, CHAMADA] if inicio <= DESVIO < inicio + tamanho else [CHAMADA]
        if alvo == DESVIO and inicio <= CHAMA_DESVIO < inicio + tamanho:
            return [CHAMA_DESVIO]
        return []


class TesteProtocolo(unittest.TestCase):
    ok = struct.pack("<I", SUCESSO)

    def test_bytes_da_varredura(self):
        s = SocketFalso(self.ok + struct.pack("<3Q", 0x1000, 0x2000, FIM_BUSCA))
        c = ClienteLeitura(s)
        self.assertEqual(c.referencias_para(77, 0x400000, 0x1000000, 0xABC), [0x1000, 0x2000])
        esperado = (struct.pack("<III", MAGIC, CMD_PROC_FIND_XREFS_TO, 24)
                    + struct.pack("<IQIQ", 77, 0x400000, 0x1000000, 0xABC))
        self.assertEqual(s.enviado, esperado)

    def test_tamanho_de_varredura_limitado(self):
        c = ClienteLeitura(SocketFalso(b""))
        for tam in (0, lib.VARREDURA_MAXIMA + 1):
            with self.assertRaises(ErroPs5Debug):
                c.referencias_para(1, 0x400000, tam, 0x10)

    def test_continua_so_leitura(self):
        self.assertIn(CMD_PROC_FIND_XREFS_TO, PERMITIDOS)
        for escrita in (0xBDAA0003, 0xBDAA0006, 0xBDAA000B, 0xBDBB0003, 0xBDBB0004):
            self.assertNotIn(escrita, PERMITIDOS)
        c = ClienteLeitura(SocketFalso(b""))
        with self.assertRaises(ErroPs5Debug):
            c._comando(0xBDAA0003)


class TesteMapa(unittest.TestCase):
    def rodar(self, ps5, listagem=None):
        return mod.executar(ps5, 1, BASE, 0x0E7C8000, aviso=lambda *_: None, listagem=listagem)

    def test_acha_usos_e_desvio_curto(self):
        ps5 = PS5Mapa()
        reg = self.rodar(ps5)
        self.assertEqual(reg["resultado"], "ok")
        self.assertEqual(reg["got_regiao"]["nome"], "libScePad.sprx")
        self.assertEqual(reg["got_aponta_para"], "fora da imagem")
        self.assertEqual(reg["referencias_total"], 2)
        self.assertEqual(reg["desvios_curtos"], [hex(DESVIO - BASE)] if mod.capstone else [])
        if mod.capstone:
            tipos = {i["rva"]: i["instrucao"] for i in reg["referencias"]}
            self.assertEqual(tipos[hex(CHAMADA - BASE)], "call")
            self.assertEqual(tipos[hex(DESVIO - BASE)], "jmp")
            self.assertEqual(reg["chamadas_dos_desvios"], {hex(DESVIO - BASE): [hex(CHAMA_DESVIO - BASE)]})

    def test_so_varre_codigo_da_imagem_em_blocos(self):
        ps5 = PS5Mapa()
        self.rodar(ps5)
        for inicio, tamanho, alvo in ps5.varreduras:
            self.assertTrue(BASE <= inicio and inicio + tamanho <= BASE + 0x2000)  # so a regiao r-x
            self.assertLessEqual(tamanho, lib.VARREDURA_MAXIMA)

    @unittest.skipIf(mod.capstone is None, "capstone nao instalado")
    def test_listagem_so_no_arquivo_pedido(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "listagem.txt"
            reg = self.rodar(PS5Mapa(), listagem=str(caminho))
            texto = caminho.read_text(encoding="utf-8")
        self.assertTrue(reg["listagem_gravada"])
        self.assertIn("call", texto)
        self.assertIn("RVA 0x%X" % mod.RVA_GOT_PAD, texto)          # operando resolvido para o GOT
        self.assertNotIn("listagem", " ".join(str(v) for v in reg["referencias"]))  # log sem codigo

    def test_achados_demais_para_sem_detalhar(self):
        ps5 = PS5Mapa()
        ps5.referencias_para = lambda pid, ini, tam, alvo: [CODIGO + 2 * i for i in range(300)]
        reg = self.rodar(ps5)
        self.assertEqual(reg["resultado"], "achados_demais")
        self.assertNotIn("referencias", reg)

    def test_falha_de_varredura_e_contada(self):
        ps5 = PS5Mapa()

        def falha(pid, ini, tam, alvo):
            raise ErroPs5Debug("erro")
        ps5.referencias_para = falha
        reg = self.rodar(ps5)
        self.assertEqual(reg["referencias_total"], 0)
        self.assertGreaterEqual(reg["falhas_na_varredura"], 1)


STUB = BASE + 0x5000                 # jmp [GOT]  (o desvio curto)
STUB_RVA = STUB - BASE


class PS5Codigo:
    """Codigo falso de 192 KiB: um desvio curto e quatro chamadas, mais um desvio de outro lugar."""

    TAM = 0x30000

    def __init__(self):
        self.mem = bytearray(b"\x90" * self.TAM)
        self.leituras = 0
        desloc = GOT - (STUB + 6)
        self.mem[0x5000:0x5006] = b"\xff\x25" + struct.pack("<i", desloc)
        self.chamada(0x1000, 0xE8, STUB)                  # call normal
        self.chamada(0x8000, 0xE9, STUB)                  # jmp (chamada final)
        self.chamada(0xFFFC, 0xE8, STUB)                  # atravessa a emenda entre dois blocos
        self.chamada(0x2000, 0xE8, BASE + 0x7000)         # chama outro lugar: nao conta

    def chamada(self, desl, opcode, alvo):
        rel = alvo - (BASE + desl + 5)
        self.mem[desl:desl + 5] = bytes([opcode]) + struct.pack("<i", rel)

    def mapas(self, pid):
        return [{"nome": "executable", "inicio": BASE, "fim": BASE + self.TAM, "prot": 5}]

    def ler(self, pid, endereco, tamanho):
        assert 0 < tamanho <= lib.LEITURA_MAXIMA
        self.leituras += 1
        o = endereco - BASE
        if o < 0 or o + tamanho > self.TAM:
            raise ErroPs5Debug("ilegivel")
        return bytes(self.mem[o:o + tamanho])


class TesteChamadasDiretas(unittest.TestCase):
    def rodar(self, ps5, rva=STUB_RVA, listagem=None):
        return mod.executar_chamadas([ps5] * 3, 1, BASE, 0x0E7C8000, rva,
                                     aviso=lambda *_: None, listagem=listagem)

    def test_acha_call_jmp_e_a_da_emenda(self):
        reg = self.rodar(PS5Codigo())
        achados = [(c["rva"], c["tipo"]) for c in reg["chamadas"]]
        self.assertEqual(achados, [(hex(0x1000), "call"), (hex(0x8000), "jmp"), (hex(0xFFFC), "call")])
        self.assertEqual(reg["resultado"], "ok")

    def test_recusa_se_nao_e_o_desvio_do_controle(self):
        ps5 = PS5Codigo()
        with self.assertRaises(Recusa):
            self.rodar(ps5, rva=0x1000)             # ali ha um call, nao um jmp [GOT]
        self.assertEqual(ps5.leituras, 1)           # leu so o desvio e parou

    def test_bloco_ilegivel_marca_incompleto(self):
        class Furado(PS5Codigo):
            def ler(self, pid, endereco, tamanho):
                if endereco - BASE >= 0x20000:
                    raise ErroPs5Debug("ilegivel")
                return super().ler(pid, endereco, tamanho)
        reg = self.rodar(Furado())
        self.assertGreaterEqual(reg["falhas_de_leitura"], 1)
        self.assertEqual(reg["resultado"], "incompleto")

    @unittest.skipIf(mod.capstone is None, "capstone nao instalado")
    def test_listagem_mostra_a_chamada(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "chamadas.txt"
            reg = self.rodar(PS5Codigo(), listagem=str(caminho))
            texto = caminho.read_text(encoding="utf-8")
        self.assertTrue(reg["listagem_gravada"])
        self.assertTrue(re.search(r"call\s+0x%x\s+; -> RVA 0x%X" % (STUB, STUB_RVA), texto),
                        "a chamada ao desvio nao aparece na listagem")


class TesteChamadoresDeFuncao(unittest.TestCase):
    def test_acha_chamada_a_funcao_com_prologo(self):
        ps5 = PS5Codigo()
        ps5.mem[0x7000:0x7004] = b"\x55\x48\x89\xe5"
        reg = mod.executar_chamadas([ps5] * 2, 1, BASE, 0x0E7C8000, 0x7000, aviso=lambda *_: None,
                                    funcao=True)
        self.assertEqual([c["rva"] for c in reg["chamadas"]], [hex(0x2000)])

    def test_recusa_alvo_sem_prologo_ou_desalinhado(self):
        for rva in (0x5000, 0x7001):
            with self.assertRaises(Recusa):
                mod.executar_chamadas([PS5Codigo()], 1, BASE, 0x0E7C8000, rva, aviso=lambda *_: None,
                                      funcao=True)


class TestePadrao(unittest.TestCase):
    def rodar(self, ps5, padrao):
        return mod.executar_padrao([ps5] * 3, 1, BASE, 0x0E7C8000, padrao, aviso=lambda *_: None)

    def test_acha_padrao_com_curinga_e_na_emenda(self):
        ps5 = PS5Codigo()
        gravar = b"\xc7\x83\xd0\x1b\x00\x00\x02\x00\x00\x00"           # mov dword [rbx+0x1bd0], 2
        ps5.mem[0x3000:0x300A] = gravar
        ps5.mem[0xFFFA:0x10004] = b"\xc7\x86" + gravar[2:]               # [rsi+...], cruza a emenda
        ps5.mem[0x4000:0x400A] = gravar[:6] + b"\x03\x00\x00\x00"        # grava 3: nao conta
        reg = self.rodar(ps5, "C7 ?? D0 1B 00 00 02 00 00 00")
        self.assertEqual([i["rva"] for i in reg["itens"]], [hex(0x3000), hex(0xFFFA)])
        self.assertEqual(reg["resultado"], "ok")

    def test_recusa_padrao_invalido(self):
        for padrao in ("C7 D0", "C7 ZZ D0 1B", " ".join(["00"] * (mod.SOBRA_PADRAO + 1))):
            with self.assertRaises(Recusa):
                self.rodar(PS5Codigo(), padrao)


DADO = BASE + 0xE063668                # campo X do analogico (RVA 0xE063668)
FUNCAO = CODIGO + 0x3000               # funcao falsa com prologo alinhado em 16
USO = FUNCAO + 0x30                    # mov eax, [rip + DADO] dentro dela


class PS5Dados(PS5Codigo):
    def __init__(self):
        super().__init__()
        o = FUNCAO - BASE
        self.mem[o:o + 4] = b"\x55\x48\x89\xe5"
        d = DADO - (USO + 6)
        p = USO - BASE
        self.mem[p:p + 6] = b"\x8b\x05" + struct.pack("<i", d)           # mov eax, [rip + d]

    def referencias_para(self, pid, inicio, tamanho, alvo):
        return [USO] if alvo == DADO and inicio <= USO < inicio + tamanho else []


class TesteDados(unittest.TestCase):
    def rodar(self, ps5, rvas, listagem=None):
        return mod.executar_dados(ps5, 1, BASE, 0x0E7C8000, rvas, aviso=lambda *_: None, listagem=listagem)

    @unittest.skipIf(mod.capstone is None, "capstone nao instalado")
    def test_acha_o_uso_e_a_funcao_que_o_contem(self):
        reg = self.rodar(PS5Dados(), [0xE063668, 0xE06366C])
        achado = reg["alvos"][hex(0xE063668)]
        self.assertEqual(achado["referencias"], 1)
        self.assertEqual(achado["itens"][0], {"rva": hex(USO - BASE), "instrucao": "mov",
                                              "funcao_rva": hex(FUNCAO - BASE)})
        self.assertEqual(reg["alvos"][hex(0xE06366C)]["referencias"], 0)
        self.assertEqual(reg["resultado"], "ok")

    def test_funcao_nao_achada_vira_none(self):
        ps5 = PS5Dados()
        ps5.mem[FUNCAO - BASE:FUNCAO - BASE + 4] = b"\x90\x90\x90\x90"      # sem prologo
        self.assertIsNone(mod.inicio_da_funcao(ps5, 1, USO, alcance=0x40))

    @unittest.skipIf(mod.capstone is None, "capstone nao instalado")
    def test_listagem_so_no_arquivo_pedido(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "dados.txt"
            reg = self.rodar(PS5Dados(), [0xE063668], listagem=str(caminho))
            texto = caminho.read_text(encoding="utf-8")
        self.assertTrue(reg["listagem_gravada"])
        self.assertTrue(re.search(r"mov\s+eax, dword ptr \[rip", texto))
        self.assertNotIn("dword", str(reg))                      # o log do projeto nao leva codigo

    def test_varredura_falha_marca_incompleto(self):
        ps5 = PS5Dados()

        def falha(pid, ini, tam, alvo):
            raise ErroPs5Debug("erro")
        ps5.referencias_para = falha
        self.assertEqual(self.rodar(ps5, [0xE063668])["resultado"], "incompleto")


class TesteListarCodigo(unittest.TestCase):
    @unittest.skipIf(mod.capstone is None, "capstone nao instalado")
    def test_desmonta_o_trecho_pedido_em_blocos(self):
        ps5 = PS5Codigo()
        ps5.mem[0x100:0x104] = b"\x55\x48\x89\xe5"        # push rbp; mov rbp, rsp
        ps5.mem[0x104] = 0xC3                              # ret
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "codigo.txt"
            reg = mod.listar_codigo(ps5, 1, BASE, 0x100, 0x200, str(caminho))
            texto = caminho.read_text(encoding="utf-8")
        self.assertEqual(reg["resultado"], "ok")
        self.assertTrue(re.search(r"100\s+push\s+rbp", texto))
        self.assertTrue(re.search(r"104\s+ret", texto))
        self.assertNotIn("listagem", " ".join(str(v) for v in (reg["codigo_rva"], reg["bytes"])))

    def test_recusa_tamanho_invalido(self):
        for tam in (0, mod.TAMANHO_CODIGO_MAX + 1):
            with self.assertRaises(Recusa):
                mod.listar_codigo(PS5Codigo(), 1, BASE, 0x100, tam, "x.txt")


if __name__ == "__main__":
    unittest.main()
