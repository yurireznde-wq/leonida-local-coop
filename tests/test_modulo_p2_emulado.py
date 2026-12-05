"""EMULACAO do modulo P2 com os MESMOS BYTES que iriam para o PS5.

O instalador real (ferramentas/instalar_modulo_p2.py) fala com o ps5debug falso
de test_simulacao_ps5; atras dele, a memoria do jogo e de um processador x86-64
emulado (unicorn). A cada quadro (30/s) a "thread de scripts" chama o tratador
de GET_ENTITY_COORDS, cujo `call trava` foi desviado pelo instalador: o
trampolim e o modulo compilado (modulo_p2/build/p2_modulo.elf) rodam de verdade
no emulador; os comandos que o modulo chama (PLAYER_PED_ID, GET_ENTITY_COORDS,
IR_RETO_ATE_PONTO) sao atendidos pelo Jogo falso e o clone anda com fisica.
Confere tambem a ABI: rdi e registradores preservados, pilha alinhada, retorno
pelo ponto certo, nenhum acesso fora da memoria mapeada, nenhum comando de
depurador, 4 bytes originais de volta no fim.
"""
from pathlib import Path
import json
import math
import os
import struct
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import comandos_movimento as cm  # noqa: E402
import gancho_caixa_v2 as cv2  # noqa: E402
import instalar_modulo_p2 as im  # noqa: E402
import menu_leonida_tabelas as mt  # noqa: E402
import testar_caixa as tc  # noqa: E402
import test_simulacao_ps5 as ts  # noqa: E402
from sonda_leitura_p1 import Recusa  # noqa: E402
from test_menu_leonida_tabelas import elf_sintetico  # noqa: E402

try:
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_64, UC_PROT_ALL, UC_HOOK_CODE, UC_HOOK_MEM_INVALID
    from unicorn.x86_const import (UC_X86_REG_RAX, UC_X86_REG_RDX, UC_X86_REG_RDI, UC_X86_REG_RSP,
                                   UC_X86_REG_RIP, UC_X86_REG_RBX, UC_X86_REG_RBP, UC_X86_REG_R12,
                                   UC_X86_REG_R13, UC_X86_REG_R14, UC_X86_REG_R15)
except ImportError:  # pragma: no cover
    Uc = None

ELF = Path(im.ELF_PADRAO)
BASE, P1, CLONE = ts.BASE, ts.P1, ts.CLONE
TSC_HZ = 1.6e9
QUADRO = 1 / 30
CHAMADAS_POR_QUADRO = 2
PILHA = 0x7F000000
CTX = 0x7E000000
FIM = 0x7D000000
CONTROLE1 = BASE + im.RVA_CONTROLES + im.PASSO_CONTROLE
ENTRADA = BASE + tc.GET_ENTITY_COORDS
DEPOIS = BASE + cv2.RVA_CHAMADA + 5
RVA_VEICULO_DO_PED, RVA_POR_NO_VEICULO, RVA_SAIR_DO_VEICULO = 0x6AEEB50, 0x6AF1830, 0x6D425B0
VEICULOS = (RVA_VEICULO_DO_PED, RVA_POR_NO_VEICULO, RVA_SAIR_DO_VEICULO)
CARRO = struct.pack("<QQ", 0xCA4400017, 0)
RVA_TASK_JUMP = 0x6D1A130                    # v7: X do DS2 -> TASK_JUMP no clone
TESTE_RVAS = (0x6D2E960, 0x6D1F820, RVA_TASK_JUMP)   # comandos atendidos pelo jogo falso (registrados)
X = 0x40
RET_TESTE = bytes(range(0x41, 0x51))
TRIANGULO = 0x10
PRESERVADOS = (UC_X86_REG_RBX, UC_X86_REG_RBP, UC_X86_REG_R12, UC_X86_REG_R13,
               UC_X86_REG_R14, UC_X86_REG_R15) if Uc else ()


class JogoEmulado(ts.Jogo):
    def __init__(self, *a, roteiro=(), **kw):
        self.uc = Uc(UC_ARCH_X86, UC_MODE_64)
        self.mapeadas = set()
        super().__init__(*a, **kw)
        self.roteiro = list(roteiro)
        self.t_quadro = 0.0
        self.pilha_rdi = []
        self.ir_reto = []                   # (t, ped, destino, vel, tempo)
        self.marcas = {}
        self.quadros = 0
        self.pausa = None
        self.dist_max = 0.0
        self.carro_p1 = None                # handle do carro em que o P1 esta (None = a pe)
        self.no_carro = {}                  # ped -> carro
        self.entradas, self.saidas = [], []  # (t, ped, carro, banco/modo)
        self.testados = []                  # (t, rva, args[:0x40]) da caixa de teste
        self.eventos = []                   # (t, funcao) executadas uma vez quando o tempo passa
        self.gravar(PILHA - 0x10000, b"\0" * 0x10000)
        self.gravar(CTX, b"\0" * 0x1000)
        self.gravar(FIM, b"\xf4")
        self.gravar(BASE + cv2.RVA_TRAVA, b"\xc3")                   # trava falsa: ret
        # tratador falso: push rbp (o prologo real alinha a pilha) ... call trava ... pop rbp; ret
        self.gravar(ENTRADA, b"\x55" + b"\x90" * (cv2.RVA_CHAMADA - tc.GET_ENTITY_COORDS - 1))
        self.gravar(DEPOIS, b"\x5d\xc3")
        for rva in (tc.PLAYER_PED_ID, cm.IR_RETO_ATE_PONTO) + VEICULOS + TESTE_RVAS:
            self.gravar(BASE + rva, b"\xc3")
        self.gravar(CONTROLE1, b"\0" * 0x40)
        self.uc.hook_add(UC_HOOK_CODE, self._entrada, begin=ENTRADA, end=ENTRADA)
        self.uc.hook_add(UC_HOOK_CODE, self._trava, begin=BASE + cv2.RVA_TRAVA, end=BASE + cv2.RVA_TRAVA)
        self.uc.hook_add(UC_HOOK_CODE, self._servir_coords, begin=DEPOIS, end=DEPOIS)
        for rva in (tc.PLAYER_PED_ID, cm.IR_RETO_ATE_PONTO) + VEICULOS + TESTE_RVAS:
            self.uc.hook_add(UC_HOOK_CODE, self._servir, begin=BASE + rva, end=BASE + rva, user_data=rva)
        self.uc.hook_add(UC_HOOK_CODE, self._rdtsc, begin=ts.ARENA, end=ts.ARENA + 0x100000)
        self.uc.hook_add(UC_HOOK_MEM_INVALID, self._invalido)

    # --- memoria = a do processador emulado
    def gravar(self, a, d):
        for p in range(a & ~0xFFF, a + len(d), 0x1000):
            if p not in self.mapeadas:
                self.uc.mem_map(p, 0x1000, UC_PROT_ALL)
                self.mapeadas.add(p)
        self.uc.mem_write(a, bytes(d))

    def ler(self, a, n):
        out = bytearray()
        for i in range(n):
            p = (a + i) & ~0xFFF
            out += self.uc.mem_read(a + i, 1) if p in self.mapeadas else b"\0"
        return bytes(out)

    def ler_rapido(self, a, n):
        return bytes(self.uc.mem_read(a, n))

    # --- ganchos do emulador
    def _invalido(self, uc, acesso, end, tam, valor, _):
        raise AssertionError("acesso a memoria nao mapeada em 0x%x (rip 0x%x)" % (end, uc.reg_read(UC_X86_REG_RIP)))

    def _entrada(self, uc, end, tam, _):
        rsp = uc.reg_read(UC_X86_REG_RSP)
        assert rsp % 16 == 8, "pilha desalinhada na entrada do tratador"
        self.pilha_rdi.append(uc.reg_read(UC_X86_REG_RDI))

    def _trava(self, uc, end, tam, _):
        rsp = uc.reg_read(UC_X86_REG_RSP)
        assert struct.unpack("<Q", uc.mem_read(rsp, 8))[0] == DEPOIS, "trava chamada de lugar errado"
        assert uc.reg_read(UC_X86_REG_RDI) == self.pilha_rdi[-1], "rdi nao chegou intacto na trava"
        assert rsp % 16 == 8

    def _contexto(self, uc):
        pa, pr, n = struct.unpack("<QQi", uc.mem_read(uc.reg_read(UC_X86_REG_RDI), 20))
        assert 0 <= n <= 16, n
        return uc.mem_read(pa, 0x40) if pa else b"\0" * 0x40, pr

    def _servir_coords(self, uc, end, tam, _):
        assert uc.reg_read(UC_X86_REG_RDI) == self.pilha_rdi.pop(), "rdi trocado depois da trava"
        args, pr = self._contexto(uc)
        uc.mem_write(pr, self.nativo(tc.GET_ENTITY_COORDS, bytes(args)))

    def _servir(self, uc, end, tam, rva):
        assert uc.reg_read(UC_X86_REG_RSP) % 16 == 8, "pilha desalinhada ao chamar comando"
        args, pr = self._contexto(uc)
        if rva == cm.IR_RETO_ATE_PONTO:
            x, y, z, _ = struct.unpack_from("<4f", args, 0x10)
            vel, tempo, direcao, deslize = struct.unpack_from("<fiff", args, 0x20)
            self.ir_reto.append((self.t, bytes(args[:16]), (x, y, z), vel, tempo))
            assert (direcao, deslize) == (40000.0, 0.0)
        ret = self.nativo(rva, bytes(args))
        if ret:
            uc.mem_write(pr, ret)

    # --- veiculos (como os tratadores lidos no codigo do jogo em 04/12/2026)
    def nativo(self, rva, a):
        if rva in TESTE_RVAS:
            self.testados.append((self.t, rva, bytes(a[:0x40])))
            return RET_TESTE
        if rva == RVA_VEICULO_DO_PED:                       # ped@0, ultimo@0x10 -> veiculo (16 bytes)
            assert struct.unpack_from("<Q", a, 0x10)[0] == 0, "pediu o ultimo veiculo, nao o atual"
            if a[:16] == P1:
                return self.carro_p1 or b"\0" * 16
            return self.no_carro.get(a[:16], b"\0" * 16)
        if rva == RVA_POR_NO_VEICULO:                        # ped@0, veiculo@0x10, banco@0x20
            banco, = struct.unpack_from("<i", a, 0x20)
            self.entradas.append((self.t, a[:16], a[16:32], banco))
            assert a[:16] in self.peds and a[16:32] == self.carro_p1, "carro errado"
            self.no_carro[a[:16]] = a[16:32]
            self.peds[a[:16]]["alvo"] = None
            return b""
        if rva == RVA_SAIR_DO_VEICULO:                       # ped@0, veiculo@0x10, modo@0x20
            modo, = struct.unpack_from("<i", a, 0x20)
            self.saidas.append((self.t, a[:16], a[16:32], modo))
            assert self.no_carro.get(a[:16]) == a[16:32], "saida de carro errado"
            del self.no_carro[a[:16]]
            p1 = self.peds[P1]["pos"]
            self.peds[a[:16]]["pos"] = [p1[0] + 2.0, p1[1], p1[2]]
            return b""
        if rva == cm.IR_RETO_ATE_PONTO:
            assert a[:16] not in self.no_carro, "mandou andar quem esta no carro"
        return super().nativo(rva, a)

    def fisica(self):
        super().fisica()
        for ped in self.no_carro:                            # dentro do carro: vai junto com o P1
            p1 = self.peds[P1]["pos"]
            self.peds[ped]["pos"] = [p1[0] + 0.8, p1[1], p1[2]]

    def _rdtsc(self, uc, end, tam, _):
        if bytes(uc.mem_read(end, 2)) == b"\x0f\x31":
            tsc = int(self.t * TSC_HZ) + 0x123456789
            uc.reg_write(UC_X86_REG_RAX, tsc & 0xFFFFFFFF)
            uc.reg_write(UC_X86_REG_RDX, tsc >> 32)
            uc.reg_write(UC_X86_REG_RIP, end + 2)

    # --- quadros do jogo
    def analogico(self):
        for ate, lx, ly, *bt in self.roteiro:
            if self.t < ate:
                return lx, ly, (bt[0] if bt else 0)
        return 0.0, 0.0, 0

    def chamar_tratador(self, ped):
        self.gravar(CTX + 0x100, ped + struct.pack("<Q", 1))
        self.gravar(CTX, struct.pack("<QQi", CTX + 0x100, CTX + 0x200, 3))
        rsp = PILHA - 0x108
        self.uc.mem_write(rsp, struct.pack("<Q", FIM))
        self.uc.reg_write(UC_X86_REG_RSP, rsp)
        self.uc.reg_write(UC_X86_REG_RDI, CTX)
        for k, r in enumerate(PRESERVADOS):
            self.uc.reg_write(r, 0x1111111111 * (k + 1))
        self.uc.emu_start(ENTRADA, FIM, count=200000)
        assert self.uc.reg_read(UC_X86_REG_RIP) == FIM, "emulacao nao voltou"
        assert self.uc.reg_read(UC_X86_REG_RSP) == rsp + 8, "pilha desbalanceada"
        for k, r in enumerate(PRESERVADOS):
            assert self.uc.reg_read(r) == 0x1111111111 * (k + 1), "registrador preservado destruido"
        assert not self.pilha_rdi
        return self.ler_rapido(CTX + 0x200, 12)

    def quadro(self):
        alvo = self.t
        while self.t_quadro + QUADRO <= alvo + 1e-9:
            self.t_quadro += QUADRO
            self.t = self.t_quadro
            self.fisica()
            lx, ly, bt = self.analogico()
            self.uc.mem_write(CONTROLE1 + 0x30, struct.pack("<I", bt))
            self.uc.mem_write(CONTROLE1 + 0x38, struct.pack("<2f", lx, ly))
            if self.pausa and self.pausa[0] <= self.t < self.pausa[1]:
                continue
            if self.scripts_ativos:
                self.quadros += 1
                for _ in range(CHAMADAS_POR_QUADRO):
                    self.chamar_tratador(P1)
            c, p = self.peds.get(CLONE), self.peds[P1]["pos"]
            if c:
                self.dist_max = max(self.dist_max, math.dist(c["pos"][:2], p[:2]))
            while self.eventos and self.t >= self.eventos[0][0]:
                self.eventos.pop(0)[1]()
            for t_m in self.marcas:
                if self.marcas[t_m] is None and self.t >= t_m:
                    self.marcas[t_m] = list(self.peds[CLONE]["pos"])
        self.t = alvo


@unittest.skipUnless(Uc and ELF.exists(), "unicorn ou modulo_p2/build/p2_modulo.elf ausente (rodar construir.sh)")
class EmulacaoModulo(unittest.TestCase):
    loader_bytes = None

    def preparar(self, roteiro=(), marcas=(), **kw):
        if self.loader_bytes is None:
            dados = elf_sintetico()
            menu = mt.extrair_menu(dados)
            img = bytearray(0x2000)
            for v, s in menu["assinaturas"]:
                img[v:v + len(s)] = s
        else:
            dados = self.loader_bytes
            menu = mt.extrair_menu(dados)
            img = ts.carregar_como_loader(dados[menu["deslocamento_no_loader"]:])
        self.jogo = JogoEmulado(img, menu, roteiro=roteiro, **kw)
        self.jogo.marcas = {t: None for t in marcas}
        self.loader = os.path.join(tempfile.mkdtemp(), "loader.elf")
        with open(self.loader, "wb") as f:
            f.write(dados)
        self.reg = None

        def gravar(reg):
            self.reg = reg

        def dormir(s):
            self.jogo.t += max(s, 0.001)
        self.dormir = dormir
        for p in (mock.patch("socket.create_connection", lambda *a, **k: ts.Ps5debugFalso(self.jogo)),
                  mock.patch("time.sleep", dormir),
                  mock.patch.object(im, "_gravar", gravar),
                  mock.patch.object(im, "ARQUIVO_PEDIDO", os.path.join(tempfile.mkdtemp(), "pedido.json")),
                  mock.patch.object(im, "ARQUIVO_RESULTADO", os.path.join(tempfile.mkdtemp(), "resultado.json"))):
            p.start()
            self.addCleanup(p.stop)

    def rodar(self, *extra):
        with mock.patch("builtins.print"):
            return im.principal(["--ps5", "sim", "--loader", self.loader, *extra],
                                dormir=self.dormir, relogio=lambda: self.jogo.t)

    def fim_limpo(self):
        self.assertEqual(self.jogo.ler(self.jogo.chamada, 5), self.jogo.original)
        self.assertFalse(any(isinstance(o, int) and o in ts.DEBUGGER for o in self.jogo.ops))

    # ------------------------------------------------------------ cenarios
    def test_listar_so_le(self):
        self.preparar(roteiro=[(100, 0.25, -0.5)])
        self.jogo.uc.mem_write(CONTROLE1 + 0x38, struct.pack("<2f", 0.25, -0.5))
        self.assertEqual(self.rodar("--listar"), 0, self.reg)
        self.assertEqual(self.reg["ponto_gancho"], "original")
        self.assertEqual(self.reg["controle"]["analogico"], [0.25, -0.5])
        self.assertEqual(self.reg["camera_frente"], [0.0, 1.0, 0.0])
        self.assertNotIn(0xBDAA000B, self.jogo.ops)
        self.assertNotIn(0xBDAA0003, self.jogo.ops)
        self.fim_limpo()

    def test_modulo_anda_com_o_controle(self):
        # instalacao + calibragem ~2 s; liga em ~2,x s
        roteiro = [(3.0, 0.0, 0.0), (6.0, 0.0, -1.0), (7.0, 0.0, 0.0), (10.0, 0.5, 0.0)]
        self.preparar(roteiro=roteiro, marcas=(3.0, 6.0, 7.0, 10.0))
        x0, y0, _ = self.jogo.peds[CLONE]["pos"]
        self.assertEqual(self.rodar("--executar", "--duracao", "9"), 0, self.reg)
        self.assertEqual(self.reg["modulo"], "instalado")
        self.assertEqual(self.reg["motivo_fim"], "tempo")
        cal = self.reg["calibragem"]
        self.assertAlmostEqual(cal["tsc_por_s"] / TSC_HZ, 1.0, delta=0.05)
        self.assertGreater(cal["chamadas_por_s"], 50)
        m = self.jogo.marcas
        self.assertLess(math.dist(m[3.0][:2], (x0, y0)), 0.1)          # parado antes de mexer
        self.assertGreater(m[6.0][1] - m[3.0][1], 8.0)                  # correu ~4 m/s para a frente
        self.assertLess(abs(m[6.0][0] - x0), 0.5)
        self.assertLess(math.dist(m[6.0][:2], m[7.0][:2]), 1.5)         # soltou: parou
        self.assertGreater(m[10.0][0] - m[7.0][0], 2.5)                 # meio analogico: andou para +x
        self.assertLess(abs(m[10.0][1] - m[7.0][1]), 0.5)
        self.assertTrue(all(p == CLONE for _, p, *_ in self.jogo.ir_reto))
        vels = {v for *_, v, t in self.jogo.ir_reto if t == im_tempo_tarefa()}
        self.assertEqual(vels, {1.0, 2.0})
        tel = self.reg["telemetria_final"]
        self.assertEqual((tel["ligado"], tel["erro"], tel["escolhido"]), (0, 0, 0))
        self.assertLess(len(self.jogo.ir_reto), 40)                    # sem enxurrada de tarefas
        self.assertEqual(self.reg["pagina"], {"alcance_rel32": True, "mapa_confirmado": True,
                                              "executavel": True, "gravavel": True})
        self.assertTrue(self.reg["restaurado"])
        self.fim_limpo()

    def test_desligar_no_meio_manda_parar(self):
        self.preparar(roteiro=[(100.0, 0.0, -1.0)])
        self.assertEqual(self.rodar("--executar", "--duracao", "5"), 0, self.reg)
        ultimo = self.jogo.ir_reto[-1]
        self.assertEqual(ultimo[4], 500)                                # tarefa curta de parar
        self.assertLess(math.dist(ultimo[2][:2], self.jogo.peds[CLONE]["pos"][:2]), 0.5)
        n = len(self.jogo.ir_reto)
        self.jogo.t += 3
        self.jogo.quadro()
        self.assertEqual(len(self.jogo.ir_reto), n)                     # depois disso, mais nada
        self.fim_limpo()

    def test_scripts_parados_recusa_e_restaura(self):
        self.preparar(scripts_ativos=False)
        self.assertEqual(self.rodar("--executar", "--duracao", "10"), 2)
        self.assertIn("ninguem chamou", self.reg["motivo"])
        self.assertTrue(self.reg["restaurado"])
        self.assertEqual(self.jogo.ir_reto, [])
        self.fim_limpo()

    def test_clone_longe_fica_esperando_sem_mandar_nada(self):
        self.preparar(roteiro=[(100.0, 1.0, 0.0)], clone_pos=(60.0, 0.0, 10.0))
        self.assertEqual(self.rodar("--executar", "--duracao", "10"), 0, self.reg)
        self.assertEqual(self.reg["motivo_fim"], "tempo")
        self.assertEqual(self.reg["telemetria"]["procurando"], 1)
        self.assertEqual(self.jogo.ir_reto, [])
        self.assertTrue(self.reg["restaurado"])
        self.fim_limpo()

    def test_clone_some_no_meio(self):
        self.preparar(roteiro=[(100.0, 1.0, 0.0)])
        orig = self.jogo.quadro

        def quadro():
            orig()
            if self.jogo.t > 5.0:
                self.jogo.peds.pop(CLONE, None)
        self.jogo.quadro = quadro
        self.assertEqual(self.rodar("--executar", "--duracao", "10"), 0, self.reg)
        self.assertEqual(self.reg["telemetria"]["procurando"], 1)
        self.assertEqual(self.reg["telemetria"]["erro"], 0)
        self.assertLess(max(t for t, *_ in self.jogo.ir_reto), 5.5)      # nada depois de sumir
        self.fim_limpo()

    def test_p1_morre_longe_e_novo_clone_e_assumido(self):
        clone2 = bytes.fromhex("de638aef472265ec33334444e0010200")
        roteiro = [(3.0, 0.0, 0.0), (100.0, 1.0, 0.0)]
        self.preparar(roteiro=roteiro)
        orig = self.jogo.quadro
        tab = ts.MENU + mt.extrair_menu(Path(self.loader).read_bytes())["tabelas"]["clone"]

        def quadro():
            orig()
            j = self.jogo
            if j.t > 6.0 and j.peds[P1]["pos"][0] < 1000:          # P1 morre e renasce a 5 km
                j.peds[P1]["pos"] = [5000.0, 0.0, 10.0]
                j.marcas["morreu"] = list(j.peds[CLONE]["pos"])
            if j.t > 11.0 and clone2 not in j.peds:                 # usuario cria clone novo no menu
                j.peds[clone2] = {"pos": [5003.0, 0.0, 10.0], "alvo": None}
                j.gravar(tab + 16, clone2)
        self.jogo.quadro = quadro
        self.assertEqual(self.rodar("--executar", "--duracao", "16"), 0, self.reg)
        tel = self.reg["telemetria"]
        self.assertEqual((tel["procurando"], tel["erro"], tel["escolhido"]), (0, 0, 1))
        self.assertEqual(tel["trocas"], 2)
        antigos = [t for t, p, *_ in self.jogo.ir_reto if p == CLONE]
        self.assertLess(max(antigos), 7.0)                          # clone antigo: so ate morrer
        self.assertTrue(any(p == clone2 for _, p, *_ in self.jogo.ir_reto))
        self.assertGreater(self.jogo.peds[clone2]["pos"][0] - 5003.0, 2.0)   # novo clone andou
        self.fim_limpo()

    def test_reserva_cheia_nunca_manda_tarefa(self):
        self.preparar(roteiro=[(100.0, 1.0, 0.0)], pool=(3900, 4000))
        self.assertEqual(self.rodar("--executar", "--duracao", "20"), 2)
        self.assertIn("reserva", self.reg["motivo_fim"])
        self.assertEqual(self.jogo.ir_reto, [])
        self.fim_limpo()

    def test_ponto_desviado_por_outro_nao_mexe(self):
        self.preparar(chamada_desviada=True)
        antes = self.jogo.ler(self.jogo.chamada, 5)
        self.assertEqual(self.rodar("--executar"), 2)
        self.assertIn("em uso", self.reg["motivo"])
        self.assertEqual(self.jogo.ler(self.jogo.chamada, 5), antes)
        self.assertNotIn(0xBDAA0003, self.jogo.ops)
        self.assertNotIn(0xBDAA000B, self.jogo.ops)

    def test_modulo_que_ficou_instalado_e_reaproveitado(self):
        self.preparar(roteiro=[(100.0, 0.0, -1.0)])
        self.assertEqual(self.rodar("--executar", "--duracao", "5"), 0, self.reg)
        pagina = self.jogo.alocadas[0]
        # simula uma sessao que caiu sem restaurar: desvio de volta para o trampolim
        novo = struct.pack("<i", pagina + im.D_TRAMPOLIM - (self.jogo.chamada + 5))
        self.jogo.gravar(self.jogo.chamada + 1, novo)
        self.assertEqual(self.rodar("--executar", "--duracao", "5"), 0, self.reg)
        self.assertEqual(self.reg["modulo"], "ja_instalado")
        self.assertEqual(len(self.jogo.alocadas), 1)
        self.assertTrue(self.reg["restaurado"])
        self.fim_limpo()

    def test_restaurar_modulo_que_ficou_ligado(self):
        self.preparar(roteiro=[(100.0, 0.0, -1.0)])
        self.assertEqual(self.rodar("--executar", "--duracao", "5"), 0, self.reg)
        pagina = self.jogo.alocadas[0]
        g = self.jogo.ler(pagina, im.D_TRAMPOLIM).find(im.MARCA_MODULO)
        # sessao caiu: desvio ativo e modulo ligado
        novo = struct.pack("<i", pagina + im.D_TRAMPOLIM - (self.jogo.chamada + 5))
        self.jogo.gravar(self.jogo.chamada + 1, novo)
        self.jogo.gravar(pagina + g + im.C_LIGADO, struct.pack("<I", 1))
        self.assertEqual(self.rodar("--executar", "--restaurar"), 0, self.reg)
        self.assertEqual((self.reg["motivo_fim"], self.reg["versao_antiga"]), ("restaurado", im.VERSAO))
        self.assertEqual(self.jogo.ler(pagina + g + im.C_LIGADO, 4), b"\0" * 4)
        self.assertEqual(len(self.jogo.alocadas), 1)
        self.fim_limpo()
        self.assertEqual(self.rodar("--executar", "--restaurar"), 0, self.reg)
        self.assertEqual(self.reg["motivo_fim"], "ja_estava_original")
        self.assertEqual(self.rodar("--restaurar"), 2)


class EmulacaoModuloV2(EmulacaoModulo):
    """Cenarios novos: disparar com X, limite de distancia so deixa voltar, pausa nao encerra."""

    def test_disparar_com_x(self):
        roteiro = [(3.0, 0.0, 0.0), (6.0, 0.0, -1.0, 0x40), (8.0, 0.0, 0.0)]
        self.preparar(roteiro=roteiro, marcas=(3.0, 6.0))
        # v7: X tambem pula por padrao (trava andar 0,9 s); aqui so se mede o disparo
        self.assertEqual(self.rodar("--executar", "--duracao", "6", "--botao-disparar", "0x40",
                                    "--botao-pular", "0"), 0, self.reg)
        m = self.jogo.marcas
        self.assertGreater(m[6.0][1] - m[3.0][1], 14.0)                 # ~6,5 m/s
        self.assertIn(3.0, {v for *_, v, t in self.jogo.ir_reto if t == 2000})
        self.assertEqual(self.reg["telemetria"]["botoes"], "0x00000000")
        self.fim_limpo()

    def test_x_desligado_nao_dispara(self):
        roteiro = [(3.0, 0.0, 0.0), (6.0, 0.0, -1.0, 0x40)]
        self.preparar(roteiro=roteiro)
        self.assertEqual(self.rodar("--executar", "--duracao", "6"), 0, self.reg)      # padrao: X desligado
        self.assertNotIn(3.0, {v for *_, v, _ in self.jogo.ir_reto})
        self.fim_limpo()

    def test_longe_nao_se_afasta_mas_volta(self):
        roteiro = [(3.0, 0.0, 0.0), (20.0, 0.0, -1.0), (26.0, 0.0, 1.0)]
        self.preparar(roteiro=roteiro, marcas=(20.0, 26.0))
        self.assertEqual(self.rodar("--executar", "--duracao", "24"), 0, self.reg)
        self.assertEqual(self.reg["motivo_fim"], "tempo")
        self.assertLess(self.jogo.dist_max, 41.0)
        self.assertGreater(self.jogo.dist_max, 30.0)
        m = self.jogo.marcas
        self.assertGreater(m[20.0][1] - m[26.0][1], 10.0)               # voltou correndo
        self.assertEqual(self.reg["telemetria"]["erro"], 0)
        self.fim_limpo()

    def test_detecta_clone_que_parou_de_obedecer(self):
        self.preparar(roteiro=[(3.0, 0.0, 0.0), (100.0, 1.0, 0.0)])
        orig = self.jogo.nativo

        def nativo(rva, args):
            if rva == cm.IR_RETO_ATE_PONTO and self.jogo.t > 8.0:
                return b""                                  # clone congelado: ignora a tarefa
            return orig(rva, args)
        self.jogo.nativo = nativo
        self.assertEqual(self.rodar("--executar", "--duracao", "15"), 0, self.reg)
        travas = self.reg["clone_parou_de_obedecer_em_s"]
        self.assertEqual(len(travas), 1, travas)
        self.assertTrue(8 <= travas[0] + 2.5 <= 16, travas)    # ~3-4 s depois de congelar
        self.assertGreaterEqual(self.reg["telemetria"]["travado"], 1)
        self.fim_limpo()

    def test_detecta_trava_com_toques_curtos(self):
        toques = [(3.0, 0.0, 0.0)]
        t = 3.0
        while t < 20:
            toques += [(t + 0.8, 1.0, 0.0), (t + 1.3, 0.0, 0.0)]     # 0,8 s empurrado, 0,5 s solto
            t += 1.3
        self.preparar(roteiro=toques)
        orig = self.jogo.nativo

        def nativo(rva, args):
            if rva == cm.IR_RETO_ATE_PONTO and self.jogo.t > 8.0:
                return b""
            return orig(rva, args)
        self.jogo.nativo = nativo
        self.assertEqual(self.rodar("--executar", "--duracao", "16"), 0, self.reg)
        self.assertGreaterEqual(len(self.reg["clone_parou_de_obedecer_em_s"]), 1, self.reg)
        self.fim_limpo()

    def test_triangulo_entra_no_carro_do_p1_e_sai(self):
        roteiro = [(3.0, 0.0, 0.0), (3.3, 0.0, 0.0, TRIANGULO), (4.0, 0.0, 0.0),
                   (7.0, 1.0, 0.0),                                     # analogico com o clone no carro
                   (7.3, 0.0, 0.0, TRIANGULO), (8.0, 0.0, 0.0), (11.0, 0.0, -1.0)]
        self.preparar(roteiro=roteiro, marcas=(8.0, 11.0))
        self.jogo.carro_p1 = CARRO
        self.assertEqual(self.rodar("--executar", "--duracao", "10"), 0, self.reg)
        j = self.jogo
        self.assertEqual([(p, c, b) for _, p, c, b in j.entradas], [(CLONE, CARRO, -2)])
        self.assertEqual([(p, c, m) for _, p, c, m in j.saidas], [(CLONE, CARRO, 0)])
        self.assertTrue(3.0 <= j.entradas[0][0] <= 3.5 and 7.0 <= j.saidas[0][0] <= 7.5)
        dentro = [x for x in j.ir_reto if j.entradas[0][0] < x[0] < j.saidas[0][0]]
        self.assertEqual(dentro, [])                                    # analogico ignorado no carro
        self.assertGreater(j.marcas[11.0][1] - j.marcas[8.0][1], 4.0)   # a pe de novo, anda
        t = self.reg["telemetria"]
        self.assertEqual((t["entradas_carro"], t["saidas_carro"], t["no_carro"]), (1, 1, 0))
        self.assertEqual(self.reg["clone_parou_de_obedecer_em_s"], [])
        self.fim_limpo()

    def test_triangulo_com_p1_a_pe_nao_faz_nada(self):
        self.preparar(roteiro=[(3.0, 0.0, 0.0), (3.3, 0.0, 0.0, TRIANGULO), (5.0, 0.0, 0.0)])
        self.assertEqual(self.rodar("--executar", "--duracao", "5"), 0, self.reg)
        self.assertEqual((self.jogo.entradas, self.jogo.saidas), ([], []))
        self.fim_limpo()

    def test_triangulo_longe_do_carro_ou_desligado_nao_entra(self):
        self.preparar(roteiro=[(3.0, 0.0, 0.0), (3.3, 0.0, 0.0, TRIANGULO), (5.0, 0.0, 0.0)],
                      clone_pos=(30.0, 0.0, 10.0))
        self.jogo.carro_p1 = CARRO
        self.assertEqual(self.rodar("--executar", "--duracao", "5"), 0, self.reg)
        self.assertEqual(self.jogo.entradas, [])
        self.fim_limpo()

    def test_botao_carro_desligado_nao_entra(self):
        self.preparar(roteiro=[(3.0, 0.0, 0.0), (3.3, 0.0, 0.0, TRIANGULO), (5.0, 0.0, 0.0)])
        self.jogo.carro_p1 = CARRO
        self.assertEqual(self.rodar("--executar", "--duracao", "5", "--botao-carro", "0"), 0, self.reg)
        self.assertEqual(self.jogo.entradas, [])
        self.fim_limpo()

    def pulos(self):
        return [(t, a) for t, rva, a in self.jogo.testados if rva == RVA_TASK_JUMP]

    def test_x_faz_o_clone_pular_correndo_sem_cancelar(self):
        # correndo para a frente; X apertado em 5,0 s (segura 0,3 s) e de novo em 7,0 s
        roteiro = [(3.0, 0.0, 0.0), (5.0, 0.0, -1.0), (5.3, 0.0, -1.0, X), (7.0, 0.0, -1.0),
                   (7.3, 0.0, -1.0, X), (9.0, 0.0, -1.0)]
        self.preparar(roteiro=roteiro)
        self.assertEqual(self.rodar("--executar", "--duracao", "8"), 0, self.reg)
        pulos = self.pulos()
        self.assertEqual(len(pulos), 2, pulos)                          # um por aperto, nao por quadro
        for t, a in pulos:
            self.assertEqual(a[:16], CLONE)
            self.assertEqual(a[0x10:0x28], b"\0" * 0x18)
            self.assertEqual(struct.unpack_from("<i", a, 0x28)[0], 5000)
            depois = [x for x in self.jogo.ir_reto if t < x[0] < t + 0.85]
            self.assertEqual(depois, [], "andar/parar mandado durante o pulo")
        self.assertTrue(5.0 <= pulos[0][0] <= 5.2 and 7.0 <= pulos[1][0] <= 7.2, pulos)
        self.assertTrue(any(x[0] > pulos[0][0] + 0.9 for x in self.jogo.ir_reto))   # volta a andar
        self.assertEqual(self.reg["telemetria"]["pulos"], 2)
        self.fim_limpo()

    def test_x_repetido_no_meio_do_pulo_nao_manda_outro(self):
        # sessao 15 (04/12): X 2-3 vezes por segundo e o clone travou; so 1 pulo por janela de 0,9 s
        roteiro = [(3.0, 0.0, 0.0), (5.0, 0.0, -1.0), (5.1, 0.0, -1.0, X), (5.2, 0.0, -1.0),
                   (5.3, 0.0, -1.0, X), (5.4, 0.0, -1.0), (5.5, 0.0, -1.0, X), (7.0, 0.0, -1.0),
                   (7.1, 0.0, -1.0, X), (9.0, 0.0, -1.0)]
        self.preparar(roteiro=roteiro)
        self.assertEqual(self.rodar("--executar", "--duracao", "8"), 0, self.reg)
        pulos = self.pulos()
        self.assertEqual(len(pulos), 2, pulos)
        self.assertTrue(5.0 <= pulos[0][0] <= 5.1 and 7.0 <= pulos[1][0] <= 7.1, pulos)
        self.fim_limpo()

    def test_x_parado_da_um_passo_e_depois_pula(self):
        # relato 04/12: parado o TASK_JUMP nao pula; o modulo anda 0,3 s e entao pula
        roteiro = [(3.0, 0.0, 0.0), (3.2, 0.0, 0.0, X), (7.0, 0.0, 0.0)]
        self.preparar(roteiro=roteiro)
        self.assertEqual(self.rodar("--executar", "--duracao", "6"), 0, self.reg)
        pulos = self.pulos()
        self.assertEqual(len(pulos), 1, pulos)
        passos = [x for x in self.jogo.ir_reto if 3.0 <= x[0] < pulos[0][0]]
        self.assertEqual(len(passos), 1, passos)
        self.assertEqual(passos[0][3:], (1.0, 2000))                     # anda, nao corre
        self.assertTrue(0.25 <= pulos[0][0] - passos[0][0] <= 0.4, (passos, pulos))
        depois = [x for x in self.jogo.ir_reto if x[0] > pulos[0][0]]
        self.assertTrue(depois and depois[0][0] >= pulos[0][0] + 0.85, depois)   # para so apos o pulo
        self.assertNotEqual(depois[0][4], 2000)                          # e uma ordem de parar
        self.fim_limpo()

    def test_x_com_pular_desligado_nao_pula(self):
        self.preparar(roteiro=[(3.0, 0.0, 0.0), (3.3, 0.0, 0.0, X), (5.0, 0.0, 0.0)])
        self.assertEqual(self.rodar("--executar", "--duracao", "5", "--botao-pular", "0"), 0, self.reg)
        self.assertEqual(self.pulos(), [])
        self.fim_limpo()

    def test_x_no_carro_nao_pula(self):
        self.preparar(roteiro=[(3.0, 0.0, 0.0), (3.3, 0.0, 0.0, TRIANGULO), (4.0, 0.0, 0.0),
                               (4.3, 0.0, 0.0, X), (5.0, 0.0, 0.0)])
        self.jogo.carro_p1 = CARRO
        self.assertEqual(self.rodar("--executar", "--duracao", "5"), 0, self.reg)
        self.assertEqual(len(self.jogo.entradas), 1)
        self.assertEqual(self.pulos(), [])
        self.fim_limpo()

    def pedir_em(self, t, pedido):
        def criar():
            with open(im.ARQUIVO_PEDIDO, "w", encoding="utf-8") as f:
                json.dump(pedido, f)
        self.jogo.eventos.append((t, criar))
        self.jogo.eventos.sort(key=lambda e: e[0])

    def test_caixa_de_teste_executa_comando_no_clone(self):
        self.preparar(roteiro=[(100.0, 0.0, 0.0)])
        self.jogo.carro_p1 = CARRO
        self.pedir_em(5.0, {"rotulo": "t1", "rva": "0x6D2E960",
                            "args": [{"o": 0, "t": "clone"}, {"o": 0x10, "t": "i", "v": 7},
                                     {"o": 0x18, "t": "f", "v": 1.5}, {"o": 0x20, "t": "carro_p1"},
                                     {"o": 0x30, "t": "vec_rel", "v": [1, 2, 0]}]})
        self.pedir_em(7.0, {"rotulo": "t2", "rva": "0x6D1F820", "args": [{"o": 0, "t": "clone"}]})
        self.assertEqual(self.rodar("--executar", "--duracao", "10"), 0, self.reg)
        j = self.jogo
        self.assertEqual([r for _, r, _ in j.testados], [0x6D2E960, 0x6D1F820])
        a = j.testados[0][2]
        self.assertEqual(a[:16], CLONE)
        self.assertEqual((struct.unpack_from("<i", a, 0x10)[0], struct.unpack_from("<f", a, 0x18)[0]), (7, 1.5))
        self.assertEqual(a[0x20:0x30], CARRO)
        x, y, _ = struct.unpack_from("<3f", a, 0x30)
        self.assertAlmostEqual(x, j.peds[CLONE]["pos"][0] + 1, delta=0.5)
        feitos = self.reg["comandos_testados"]
        self.assertEqual([p["resultado"] for p in feitos], ["feito", "feito"])
        self.assertEqual(feitos[0]["detalhe"], RET_TESTE.hex())
        self.assertEqual(self.reg["telemetria"]["pedidos_feitos"], 2)
        self.fim_limpo()

    def test_caixa_de_teste_recusas(self):
        self.preparar(roteiro=[(100.0, 0.0, 0.0)])
        self.pedir_em(4.0, {"rotulo": "fora", "rva": "0x6C7C1D0", "args": [{"o": 0, "t": "clone"}]})
        self.pedir_em(5.0, {"rotulo": "p1", "rva": "0x6D2E960", "args": [{"o": 0, "t": "p1"}]})
        self.pedir_em(6.0, {"rotulo": "carro", "rva": "0x6D2E960",
                            "args": [{"o": 0, "t": "clone"}, {"o": 0x10, "t": "carro_p1"}]})
        self.pedir_em(7.0, {"rotulo": "json ruim"})
        self.assertEqual(self.rodar("--executar", "--duracao", "9"), 0, self.reg)
        self.assertEqual(self.jogo.testados, [])
        res = [p["resultado"] for p in self.reg["comandos_testados"]]
        self.assertEqual(res, ["recusado_no_pc", "recusado_no_pc", "recusado", "recusado_no_pc"])
        self.assertEqual(self.reg["comandos_testados"][2]["detalhe"], "carro/alvo ausente")
        self.fim_limpo()

    def test_pausa_nao_encerra_a_sessao(self):
        self.preparar(roteiro=[(100.0, 0.0, 0.0)])
        self.jogo.pausa = (5.0, 12.0)
        self.assertEqual(self.rodar("--executar", "--duracao", "15"), 0, self.reg)
        self.assertEqual(self.reg["motivo_fim"], "tempo")
        self.fim_limpo()


def im_tempo_tarefa():
    return 2000


@unittest.skipUnless(os.environ.get("LEONIDA_LOADER"), "LEONIDA_LOADER nao definido")
class EmulacaoModuloMenuReal(EmulacaoModulo):
    @classmethod
    def setUpClass(cls):
        with open(os.environ["LEONIDA_LOADER"], "rb") as f:
            cls.loader_bytes = f.read()


@unittest.skipUnless(Uc and ELF.exists(), "modulo nao compilado")
class TesteImagem(unittest.TestCase):
    def setUp(self):
        self.elf = im.ler_elf(ELF.read_bytes())

    def test_trampolim(self):
        from capstone import Cs, CS_ARCH_X86, CS_MODE_64
        pag = 0x30000000
        img, g = im.montar_pagina(self.elf, pag, BASE, [CLONE])
        ins = list(Cs(CS_ARCH_X86, CS_MODE_64).disasm(img[im.D_TRAMPOLIM:im.D_TICK], pag + im.D_TRAMPOLIM))
        self.assertEqual([i.mnemonic for i in ins[:4]], ["push", "call", "pop", "jmp"])
        self.assertEqual(ins[4].mnemonic, "int3")
        tick, trava = struct.unpack_from("<QQ", img, im.D_TICK)
        self.assertEqual(tick, pag + self.elf["simbolos"]["p2_tick"][0])
        self.assertEqual(trava, BASE + cv2.RVA_TRAVA)
        self.assertEqual(img[g:g + 8], im.MARCA_MODULO)
        self.assertEqual(img[im.D_MARCA_T:im.D_MARCA_T + 8], im.MARCA_TRAMPOLIM)

    def test_so_relocacoes_relative_e_cabe_na_area(self):
        self.assertTrue(all(i & 0xFFFFFFFF == 8 for _, i, _ in self.elf["relocs"]))
        self.assertTrue(all(va + msz <= im.D_TRAMPOLIM for va, _, msz in self.elf["cargas"]))

    def test_recusas(self):
        with self.assertRaises(Recusa):
            im.ler_elf(b"\x7fELF" + b"\0" * 60)
        with self.assertRaises(Recusa):
            im.montar_pagina(self.elf, 0x30000001, BASE, [CLONE])
        with self.assertRaises(Recusa):
            im.montar_pagina(self.elf, 0x30000000, BASE, [])
        with self.assertRaises(Recusa):
            im.montar_pagina(self.elf, 0x30000000, BASE, [b"\0" * 16])
        outro = dict(self.elf, simbolos=dict(self.elf["simbolos"], g_p2=(self.elf["simbolos"]["g_p2"][0], 0x90)))
        with self.assertRaises(Recusa):
            im.montar_pagina(outro, 0x30000000, BASE, [CLONE])


if __name__ == "__main__":
    unittest.main()
