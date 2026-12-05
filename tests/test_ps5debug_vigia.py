"""Testes no PC do cliente de vigias (depurador do ps5debug) e da ferramenta que o usa."""
from pathlib import Path
import socket
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ps5debug_vigia as vig  # noqa: E402
import vigiar_leitura_pad as ferr  # noqa: E402
from ps5debug_leitura import MAGIC, SUCESSO, ClienteLeitura, ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import Recusa  # noqa: E402
from test_teste_mover_clone import SocketFalso  # noqa: E402

BASE = 0x400000
OBJETO = BASE + ferr.RVA_OBJETO_PAD
OK = struct.pack("<I", SUCESSO)


def evento(rip, dr6=0b1, thread="MainThread", rsp=0x7000, rdi=0):
    d = bytearray(vig.TAMANHO_EVENTO)
    struct.pack_into("<II", d, 0, 1234, 0x57F)
    d[8:8 + len(thread)] = thread.encode()
    struct.pack_into("<Q", d, 0x30 + 64, rdi)
    struct.pack_into("<Q", d, 0x30 + 136, rip)
    struct.pack_into("<Q", d, 0x30 + 160, rsp)
    struct.pack_into("<Q", d, 0x420 + 6 * 8, dr6)
    return bytes(d)


class TesteComandos(unittest.TestCase):
    def cliente(self, respostas=OK * 6):
        s = SocketFalso(respostas)
        return s, vig.ClienteVigia(s, (OBJETO, OBJETO + 0x600))

    def test_bytes_dos_comandos(self):
        s, c = self.cliente()
        c.anexar(77)
        c.vigiar(2, OBJETO + 0x38, 4)
        c.continuar()
        c.desarmar(2)
        c.desanexar()
        cab = lambda cmd, n: struct.pack("<III", MAGIC, cmd, n)  # noqa: E731
        esperado = (cab(vig.CMD_DEBUG_ATTACH, 4) + struct.pack("<I", 77)
                    + cab(vig.CMD_DEBUG_SET_WATCHPOINT, 24)
                    + struct.pack("<IIIIQ", 2, 1, 3, 3, OBJETO + 0x38)       # 4 bytes (3), leitura+escrita (3)
                    + cab(vig.CMD_DEBUG_CONTINUE, 4) + struct.pack("<I", 0)
                    + cab(vig.CMD_DEBUG_SET_WATCHPOINT, 24)
                    + struct.pack("<IIIIQ", 2, 0, 3, 3, OBJETO + 0x38)       # desarmar: enabled = 0
                    + cab(vig.CMD_DEBUG_DETACH, 0))
        self.assertEqual(s.enviado, esperado)

    def test_recusas_sem_enviar_nada(self):
        s, c = self.cliente()
        casos = [(0, OBJETO - 4, 4), (0, OBJETO + 0x600, 4), (0, OBJETO + 0x5FE, 4),   # fora da faixa
                 (0, OBJETO + 0x3A, 4),                                                # desalinhado
                 (0, OBJETO + 0x38, 2), (0, OBJETO + 0x38, 16),                        # tamanho
                 (4, OBJETO + 0x38, 4), (-1, OBJETO + 0x38, 4)]                        # indice
        for caso in casos:
            with self.assertRaises(ErroPs5Debug):
                c.vigiar(*caso)
        with self.assertRaises(ErroPs5Debug):
            c.desarmar(1)                                    # nunca armado por este cliente
        self.assertEqual(s.enviado, b"")

    def test_comandos_perigosos_continuam_bloqueados(self):
        s, c = self.cliente()
        proibidos = (0xBDAA0003,    # escrever memoria
                     0xBDAA0006,    # chamada remota
                     0xBDAA000B,    # alocar
                     0xBDBB0003,    # breakpoint de software (escreve 0xCC no codigo)
                     0xBDBB0009,    # escrever registradores
                     0xBDBB000D,    # escrever registradores de depuracao
                     0xBDBB0012,    # passo a passo
                     0xBDBB0500)    # parar/matar processo
        for cmd in proibidos:
            with self.assertRaises(ErroPs5Debug):
                c._comando(cmd)
        self.assertEqual(s.enviado, b"")

    def test_cliente_de_leitura_continua_sem_depuracao(self):
        c = ClienteLeitura(SocketFalso(b""))
        for cmd in (vig.CMD_DEBUG_ATTACH, vig.CMD_DEBUG_SET_WATCHPOINT, vig.CMD_DEBUG_CONTINUE):
            with self.assertRaises(ErroPs5Debug):
                c._comando(cmd)

    def test_faixa_so_pode_ser_definida_uma_vez(self):
        _, c = self.cliente()
        with self.assertRaises(ErroPs5Debug):
            c.definir_faixa(0, 10)


class TesteEventos(unittest.TestCase):
    def test_interpretar_evento(self):
        e = vig.interpretar_evento(evento(BASE + 0x1234, dr6=0b101, thread="GameMain", rdi=0xABC0))
        self.assertEqual((e["rip"], e["rsp"], e["thread"], e["indices"]), (BASE + 0x1234, 0x7000, "GameMain", [0, 2]))
        self.assertEqual((e["regs"]["rdi"], e["regs"]["rip"], e["regs"]["rsp"]), (0xABC0, BASE + 0x1234, 0x7000))

    def test_tamanho_errado_recusa(self):
        with self.assertRaises(ErroPs5Debug):
            vig.interpretar_evento(b"\0" * 100)

    def test_leitor_nao_perde_bytes_num_timeout(self):
        pacote = evento(BASE + 0x10)

        class Conn:
            def __init__(self):
                self.fila = [pacote[:500], socket.timeout, pacote[500:]]

            def recv(self, n):
                item = self.fila.pop(0)
                if item is socket.timeout:
                    raise socket.timeout()
                return item[:n]
        leitor = vig.LeitorEventos(Conn())
        with self.assertRaises(socket.timeout):
            leitor.proximo()
        self.assertEqual(leitor.proximo()["rip"], BASE + 0x10)

    def test_conexao_fechada_levanta_erro(self):
        class Conn:
            def recv(self, n):
                return b""
        with self.assertRaises(ErroPs5Debug):
            vig.LeitorEventos(Conn()).proximo()


class ClienteFalso:
    def __init__(self, falha_em=None, anexo_falha=False):
        self.chamadas, self.anexado, self.falha_em, self.anexo_falha = [], False, falha_em, anexo_falha
        self.armados = set()

    def anexar(self, pid):
        if self.anexo_falha:
            raise ErroPs5Debug("PS5 respondeu erro 0xF0000004 (ja ha depuracao)")
        self.chamadas.append("anexar")
        self.anexado = True

    def vigiar(self, i, e, t):
        self.chamadas.append("vigiar%d" % i)
        self.armados.add(i)

    def continuar(self):
        self.chamadas.append("continuar")
        if self.falha_em == "continuar":
            raise ErroPs5Debug("falhou")

    def desarmar(self, i):
        if i not in self.armados:
            raise ErroPs5Debug("nao armado")
        self.armados.discard(i)
        self.chamadas.append("desarmar%d" % i)

    def desanexar(self):
        self.chamadas.append("desanexar")
        self.anexado = False


class EscutaFalsa:
    def __init__(self, pacotes):
        self.pacotes, self.aceitou, self.fechada = list(pacotes), False, False

    def accept(self):
        self.aceitou = True
        return ConexaoFalsa(self.pacotes, self), ("ps5", 1)


class ConexaoFalsa:
    def __init__(self, pacotes, dono):
        self.buf, self.dono = b"".join(pacotes), dono
        self.fechada = False

    def settimeout(self, t):
        pass

    def recv(self, n):
        if not self.buf:
            raise socket.timeout()
        dados, self.buf = self.buf[:n], self.buf[n:]
        return dados

    def close(self):
        self.fechada = True
        self.dono.fechada = True


class Relogio:
    def __init__(self, passo=0.1):
        self.t, self.passo = 0.0, passo

    def __call__(self):
        self.t += self.passo
        return self.t


class TesteVigiarAcessos(unittest.TestCase):
    def rodar(self, cliente, escuta, max_eventos=50, duracao=5.0):
        return vig.vigiar_acessos(cliente, escuta, 7, {0: (OBJETO + 0x38, 4), 1: (OBJETO + 0x3C, 4)},
                                  duracao, max_eventos, aviso=lambda *_: None, relogio=Relogio())

    def test_continua_depois_de_cada_evento_e_solta_o_jogo(self):
        c, esc = ClienteFalso(), EscutaFalsa([evento(BASE + 0x10), evento(BASE + 0x20, 0b10)])
        eventos = self.rodar(c, esc)
        self.assertEqual([e["rip"] for e in eventos], [BASE + 0x10, BASE + 0x20])
        self.assertEqual(c.chamadas, ["anexar", "vigiar0", "vigiar1", "continuar", "continuar",
                                      "desarmar0", "desarmar1", "desanexar"])
        self.assertFalse(c.anexado)
        self.assertTrue(esc.fechada)

    def test_para_no_maximo_de_eventos(self):
        c, esc = ClienteFalso(), EscutaFalsa([evento(BASE + i) for i in range(20)])
        eventos = self.rodar(c, esc, max_eventos=5)
        self.assertEqual(len(eventos), 5)
        self.assertEqual(c.chamadas[-1], "desanexar")

    def test_para_por_tempo_sem_eventos(self):
        c = ClienteFalso()
        eventos = self.rodar(c, EscutaFalsa([]), duracao=1.0)
        self.assertEqual(eventos, [])
        self.assertEqual(c.chamadas[-3:], ["desarmar0", "desarmar1", "desanexar"])

    def test_erro_no_meio_ainda_solta_o_jogo(self):
        c, esc = ClienteFalso(falha_em="continuar"), EscutaFalsa([evento(BASE + 0x10)])
        with self.assertRaises(ErroPs5Debug):
            self.rodar(c, esc)
        self.assertEqual(c.chamadas[-3:], ["desarmar0", "desarmar1", "desanexar"])
        self.assertTrue(esc.fechada)

    def test_se_ja_ha_depuracao_nao_mexe_na_sessao_alheia(self):
        c = ClienteFalso(anexo_falha=True)
        with self.assertRaises(ErroPs5Debug):
            self.rodar(c, EscutaFalsa([]))
        self.assertNotIn("desanexar", c.chamadas)          # nao desanexa o que nao anexou
        self.assertEqual(c.chamadas, [])

    def test_vigias_demais_ou_nenhum_recusa(self):
        for vigias in ({}, {i: (OBJETO, 4) for i in range(5)}):
            with self.assertRaises(ErroPs5Debug):
                vig.vigiar_acessos(ClienteFalso(), EscutaFalsa([]), 7, vigias, 5.0, 10)


class TesteFerramenta(unittest.TestCase):
    def test_resumo_agrupa_por_rip_e_campo(self):
        evs = [dict(rip=BASE + 0x100, indices=[0], thread="A")] * 3 + \
              [dict(rip=BASE + 0x200, indices=[1, 3], thread="B")]
        r = ferr.resumir(evs, BASE, (0x38, 0x3C, 0x43C, 0x440))
        self.assertEqual(r[0], {"rip_rva": hex(0x100), "vezes": 3, "campos": [hex(0x38)], "threads": ["A"]})
        self.assertEqual(r[1]["campos"], [hex(0x3C), hex(0x440)])

    def test_executar_recusa_parametros_fora_do_limite(self):
        class Cli(ClienteFalso):
            def definir_faixa(self, a, b):
                self.faixa = (a, b)
        for kw in (dict(duracao=1.0), dict(duracao=99.0), dict(max_eventos=1), dict(max_eventos=999),
                   dict(campos=()), dict(campos=(0x38, 0x3C, 0x40, 0x44, 0x48)), dict(campos=(0x3A,)),
                   dict(campos=(ferr.TAMANHO_OBJETO,))):
            with self.assertRaises(Recusa):
                ferr.executar(Cli(), EscutaFalsa([]), 7, BASE, aviso=lambda *_: None, **kw)

    def test_executar_resume_e_define_a_faixa_do_objeto(self):
        class Cli(ClienteFalso):
            def definir_faixa(self, a, b):
                self.faixa = (a, b)

            def ler(self, pid, endereco, tamanho):
                return b"\x90" * tamanho                    # sem prologo: funcao_rva fica None
        c = Cli()
        reg = ferr.executar(c, EscutaFalsa([evento(BASE + 0x10), evento(BASE + 0x10)]), 7, BASE,
                            aviso=lambda *_: None, relogio=Relogio())
        self.assertEqual(c.faixa, (OBJETO, OBJETO + ferr.TAMANHO_OBJETO))
        self.assertEqual(reg["eventos"], 2)
        self.assertEqual(reg["resumo"][0]["vezes"], 2)
        self.assertIsNone(reg["resumo"][0]["funcao_rva"])
        self.assertEqual(reg["resultado"], "ok")


@unittest.skipIf(ferr.capstone is None, "capstone nao instalado")
class TesteAcessoAoDado(unittest.TestCase):
    """Recupera o endereco lido a partir da instrucao e dos registradores do evento."""

    @staticmethod
    def ins(hexa, endereco=0x1000):
        md = ferr.capstone.Cs(ferr.capstone.CS_ARCH_X86, ferr.capstone.CS_MODE_64)
        md.detail = True
        return next(md.disasm(bytes.fromhex(hexa), endereco))

    def test_leitura_base_mais_deslocamento(self):
        self.assertEqual(ferr.endereco_do_acesso(self.ins("8b8754020000"), {"rdi": 0x5000}),
                         (0x5254, "le"))                                  # mov eax, [rdi + 0x254]

    def test_escrita(self):
        self.assertEqual(ferr.endereco_do_acesso(self.ins("898b58020000"), {"rbx": 0x6000}),
                         (0x6258, "escreve"))                             # mov [rbx + 0x258], ecx

    def test_relativo_a_rip(self):
        self.assertEqual(ferr.endereco_do_acesso(self.ins("8b0510000000"), {}),
                         (0x1000 + 6 + 0x10, "le"))                       # mov eax, [rip + 0x10]

    def test_base_mais_indice(self):
        self.assertEqual(ferr.endereco_do_acesso(self.ins("8b848b54020000"), {"rbx": 0x7000, "rcx": 3}),
                         (0x7000 + 3 * 4 + 0x254, "le"))                  # mov eax, [rbx + rcx*4 + 0x254]

    def test_sem_memoria_ou_registrador_desconhecido(self):
        self.assertIsNone(ferr.endereco_do_acesso(self.ins("90"), {}))
        self.assertIsNone(ferr.endereco_do_acesso(self.ins("8b8754020000"), {}))     # rdi nao informado

    def test_instrucao_antes_acha_a_que_termina_no_rip(self):
        codigo = bytearray(b"\x90" * 0x100)
        codigo[0x80:0x86] = bytes.fromhex("8b8754020000")

        class Cli:
            def ler(self, pid, endereco, tamanho):
                return bytes(codigo[endereco - 0x1000:endereco - 0x1000 + tamanho])
        ins = ferr.instrucao_antes(Cli(), 1, 0x1000 + 0x86)
        self.assertEqual((ins.mnemonic, ins.address), ("mov", 0x1080))

    def test_enriquecer_e_resumir_com_acesso(self):
        codigo = bytearray(b"\x90" * 0x100)
        codigo[0x80:0x86] = bytes.fromhex("8b8754020000")          # mov eax, [rdi + 0x254]
        jogador0 = BASE + ferr.RVA_LOGICOS

        class Cli:
            def ler(self, pid, endereco, tamanho):
                return bytes(codigo[endereco - BASE:endereco - BASE + tamanho])
        evs = [vig.interpretar_evento(evento(BASE + 0x86, rdi=jogador0)) for _ in range(3)]
        ferr.enriquecer_acessos(Cli(), 1, evs)
        r = ferr.resumir(evs, BASE, (0x198C,))
        self.assertEqual((r[0]["acesso"], r[0]["tipo"], r[0]["instrucao"], r[0]["vezes"]),
                         ("jogador0+0x254", "le", "mov", 3))

    def test_resumo_mostra_valores_dos_registradores(self):
        ev = vig.interpretar_evento(evento(BASE + 0x86, rdi=BASE + 0x1234))
        ev["regs"]["rbx"] = 0x7F00AA000          # fora da imagem: endereco bruto
        r = ferr.resumir([ev, ev], BASE, (0x38,))
        self.assertEqual(r[0]["regs"]["rdi"], ["RVA 0x1234"])
        self.assertEqual(r[0]["regs"]["rbx"], [hex(0x7F00AA000)])

    def test_rotulo(self):
        self.assertEqual(ferr.rotulo(ferr.RVA_OBJETO_PAD + 0x5C0 + 0x38), "controle1+0x38")
        self.assertEqual(ferr.rotulo(ferr.RVA_LOGICOS + 2 * 0x338 + 0x254), "jogador2+0x254")
        self.assertEqual(ferr.rotulo(0x1234), "0x1234")

    def test_outra_regiao_define_a_faixa_e_limita_os_campos(self):
        class Cli(ClienteFalso):
            def definir_faixa(self, a, b):
                self.faixa = (a, b)

            def ler(self, pid, endereco, tamanho):
                return b"\x90" * tamanho
        c = Cli()
        reg = ferr.executar(c, EscutaFalsa([evento(BASE + 0x10)]), 7, BASE, campos=(0x254, 0x258),
                            aviso=lambda *_: None, relogio=Relogio(),
                            rva_regiao=ferr.RVA_LOGICOS, tamanho_regiao=0xE20)
        self.assertEqual(c.faixa, (BASE + ferr.RVA_LOGICOS, BASE + ferr.RVA_LOGICOS + 0xE20))
        self.assertEqual(reg["objeto_rva"], hex(ferr.RVA_LOGICOS))
        for kw in (dict(campos=(0xE20,)), dict(tamanho_regiao=0x5000), dict(tamanho_regiao=0),
                   dict(rva_regiao=ferr.RVA_LOGICOS + 2)):
            with self.assertRaises(Recusa):
                ferr.executar(Cli(), EscutaFalsa([]), 7, BASE, aviso=lambda *_: None,
                              **{"campos": (0x254,), "rva_regiao": ferr.RVA_LOGICOS,
                                 "tamanho_regiao": 0xE20, **kw})


if __name__ == "__main__":
    unittest.main()
