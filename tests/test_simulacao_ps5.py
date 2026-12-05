"""SIMULACAO DE PONTA A PONTA da ponte_tarefa_controle + caixa v2, sem PS5.

Um ps5debug FALSO fala o protocolo binario (os clientes reais rodam sem mudanca)
e, atras dele, um JOGO FALSO:
  - memoria do eboot com `call trava` no tratador de GET_ENTITY_COORDS, quadro
    da camera e reserva de tarefas;
  - o menu carregado como o loader faz (PT_LOAD + relocacoes RELATIVE) e um clone
    na tabela g_pdCl;
  - uma "thread de scripts": a cada leitura, se a chamada aponta para uma pagina
    com a marca da caixa v2 e ha pedido, executa o comando (formato conferido
    como o tratador real le);
  - personagens que andam ate o destino (1,4 / 4,0 / 6,5 m/s) ate o tempo da tarefa.
Acusa: qualquer comando de depurador, escrita fora da pagina alocada / dos 4
bytes do desvio, e bytes do jogo diferentes do original no fim.
Menu: ELF sintetico; com LEONIDA_LOADER=<arquivo do loader> usa tambem o menu real
(so lido do disco, nada copiado para o projeto).
"""
from pathlib import Path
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
import gancho_caixa_script as cx  # noqa: E402
import gancho_caixa_v2 as cv2  # noqa: E402
import menu_leonida_tabelas as mt  # noqa: E402
import ponte_tarefa_controle as pt  # noqa: E402
import testar_caixa as tc  # noqa: E402
from ps5debug_leitura import MAGIC, SUCESSO  # noqa: E402
from sonda_leitura_p1 import RVA_QUADRO_CAMERA, TAMANHO_IMAGEM  # noqa: E402
from test_menu_leonida_tabelas import elf_sintetico  # noqa: E402

BASE = 0x400000
MENU = 0x8000000000
ARENA = 0x30000000
POOL = 0x50000000
PID = 77
P1 = bytes.fromhex("de638aef472265ec580d126b03000200")
CLONE = bytes.fromhex("de638aef472265ec11112222e0010200")
ERRO = 0xF0000001
VEL = {cm.ANDAR: 1.4, cm.CORRER: 4.0, cm.DISPARAR: 6.5}
DEBUGGER = range(0xBDBB0000, 0xBDBC0000)


def carregar_como_loader(elf):
    """Imagem do menu na memoria: PT_LOAD em p_vaddr + relocacoes RELATIVE (base MENU)."""
    phoff, = struct.unpack_from("<Q", elf, 0x20)
    phnum, = struct.unpack_from("<H", elf, 0x38)
    img = bytearray(0xC0000)
    for i in range(phnum):
        t, _, off, va, _, fsz, msz, _ = struct.unpack_from("<IIQQQQQQ", elf, phoff + i * 56)
        if t == 1:
            img[va:va + fsz] = elf[off:off + fsz]
    for s in mt._secoes(elf):
        if s["tipo"] == 4:
            for k in range(s["tam"] // 24):
                desl, info, ad = struct.unpack_from("<QQq", elf, s["desl"] + k * 24)
                if info & 0xFFFFFFFF == 8:
                    struct.pack_into("<Q", img, desl, MENU + ad)
    return img


class Jogo:
    def __init__(self, menu_img, menu, clone_pos=(5.0, 0.0, 10.0), pool=(100, 4000),
                 chamada_desviada=False, scripts_ativos=True):
        self.mem = {}                       # pagina 0x1000 -> bytearray
        self.t = 0.0
        self.t_fisica = 0.0
        self.peds = {P1: {"pos": [0.0, 0.0, 10.0], "alvo": None},
                     CLONE: {"pos": list(clone_pos), "alvo": None}}
        self.scripts_ativos = scripts_ativos
        self.ops = []
        self.livre = ARENA
        self.chamada = BASE + cv2.RVA_CHAMADA
        destino = 0x12345000 if chamada_desviada else BASE + cv2.RVA_TRAVA
        self.gravar(self.chamada, b"\xe8" + struct.pack("<i", destino - (self.chamada + 5)))
        self.original = self.ler(self.chamada, 5)
        cam = struct.pack("<16f", 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, -5, 12, 1)
        self.gravar(BASE + RVA_QUADRO_CAMERA, cam)
        self.gravar(BASE + cm.RVA_RESERVA_TAREFAS, struct.pack("<Q", POOL))
        self.gravar(POOL + 0xC, struct.pack("<II", pool[1], pool[0]))
        if menu_img is not None:
            self.gravar(MENU, bytes(menu_img))
            self.gravar(MENU + menu["tabelas"]["clone"], CLONE)
            self.menu_tam = len(menu_img)
        else:
            self.menu_tam = 0

    # --- memoria esparsa
    def gravar(self, a, d):
        for i in range(len(d)):
            p = (a + i) & ~0xFFF
            self.mem.setdefault(p, bytearray(0x1000))[(a + i) & 0xFFF] = d[i]

    def ler(self, a, n):
        return bytes(self.mem.get((a + i) & ~0xFFF, b"\0" * 0x1000)[(a + i) & 0xFFF] for i in range(n))

    def mapas(self):
        m = [("executable", BASE, BASE + TAMANHO_IMAGEM, 5), ("arena", ARENA, ARENA + 0x100000, 7),
             ("heap", POOL, POOL + 0x1000, 3)]
        if self.menu_tam:
            m.append(("anon:menu", MENU, MENU + self.menu_tam, 7))
        return m

    # --- thread de scripts + fisica
    def quadro(self):
        self.fisica()
        if not self.scripts_ativos:
            return
        alvo_chamada = cv2.destino_chamada(self.ler(self.chamada, 5), self.chamada)
        if alvo_chamada is None or self.ler(alvo_chamada + cx.D_MARCA, 8) != cv2.MARCA:
            return
        pag = alvo_chamada
        assert struct.unpack("<Q", self.ler(pag + cv2.D_TRAVA, 8))[0] == BASE + cv2.RVA_TRAVA
        if struct.unpack("<I", self.ler(pag + cx.D_PEDIDO, 4))[0] != cx.PEDIDO:
            return
        self.gravar(pag + cx.D_PEDIDO, struct.pack("<I", cx.EXECUTANDO))
        alvo = struct.unpack("<Q", self.ler(pag + cx.D_ALVO, 8))[0]
        pa, pr, n = struct.unpack("<QQi", self.ler(pag + cx.D_CONTEXTO, 20))
        assert n >= 0
        args = self.ler(pa, 0x100)
        self.gravar(pr, self.nativo(alvo - BASE, args))
        self.gravar(pag + cx.D_PEDIDO, struct.pack("<I", cx.FEITO))

    def nativo(self, rva, a):
        self.ops.append(("nativo", rva))
        if rva == tc.PLAYER_PED_ID:
            return P1
        if rva == tc.GET_ENTITY_COORDS:
            p = self.peds.get(a[:16])
            return struct.pack("<4f", *(p["pos"] if p else (0, 0, 0)), 0)
        if rva == cm.IR_RETO_ATE_PONTO:                       # como o tratador le
            ped = self.peds.get(a[:16])
            x, y, z, _ = struct.unpack_from("<4f", a, 0x10)
            vel, tempo, _, _ = struct.unpack_from("<fiff", a, 0x20)
            if ped is None or tempo < -1 or tempo == 0:
                return b""
            vel = min(max(vel, 0.0), 3.0)
            m = VEL[cm.DISPARAR] if vel >= 3 else VEL[cm.CORRER] if vel >= 2 else VEL[cm.ANDAR]
            ped["alvo"] = ([x, y], m, self.t + (tempo / 1000 if tempo > 0 else 1e9))
            return b""
        raise AssertionError("comando inesperado %x" % rva)

    def fisica(self):
        dt, self.t_fisica = self.t - self.t_fisica, self.t
        for p in self.peds.values():
            if not p["alvo"]:
                continue
            (gx, gy), v, fim = p["alvo"]
            if self.t > fim:
                p["alvo"] = None
                continue
            dx, dy = gx - p["pos"][0], gy - p["pos"][1]
            d = math.hypot(dx, dy)
            passo = min(d, v * dt)
            if d > 1e-6:
                p["pos"][0] += dx / d * passo
                p["pos"][1] += dy / d * passo
            if d - passo < 0.05:
                p["alvo"] = None


class Ps5debugFalso:
    """Socket falso que fala o protocolo do ps5debug-NG para o Jogo."""

    def __init__(self, jogo):
        self.j = jogo
        self.entrada = bytearray()
        self.saida = bytearray()
        self.escrita = None

    def settimeout(self, t):
        pass

    def close(self):
        pass

    def recv(self, n):
        bloco = bytes(self.saida[:n])
        del self.saida[:n]
        if not bloco:
            raise OSError("sem resposta")
        return bloco

    def _ok(self, dados=b""):
        self.saida += struct.pack("<I", SUCESSO) + dados

    def sendall(self, dados):
        self.entrada += dados
        while True:
            if self.escrita:
                end, n = self.escrita
                if len(self.entrada) < n:
                    return
                self.j.gravar(end, bytes(self.entrada[:n]))
                del self.entrada[:n]
                self.escrita = None
                self._ok()
                continue
            if len(self.entrada) < 12:
                return
            mag, cmd, n = struct.unpack_from("<III", self.entrada)
            if len(self.entrada) < 12 + n:
                return
            corpo = bytes(self.entrada[12:12 + n])
            del self.entrada[:12 + n]
            assert mag == MAGIC
            self.comando(cmd, corpo)

    def comando(self, cmd, c):
        j = self.j
        j.ops.append(cmd)
        if cmd in DEBUGGER:
            raise AssertionError("comando de depurador enviado: %x" % cmd)
        if cmd == 0xBDAA0001:
            self._ok(struct.pack("<I", 1) + b"eboot.bin".ljust(32, b"\0") + struct.pack("<i", PID))
        elif cmd == 0xBDAA000A:
            info = bytearray(188)
            struct.pack_into("<I", info, 0, PID)
            info[108:117] = b"PPSA38500"
            self._ok(bytes(info))
        elif cmd == 0xBDAA0004:
            ms = j.mapas()
            corpo = b"".join(nome.encode().ljust(32, b"\0") + struct.pack("<QQQH", a, b, 0, p)
                             for nome, a, b, p in ms)
            self._ok(struct.pack("<I", len(ms)) + corpo)
        elif cmd == 0xBDAA0002:
            _, end, n = struct.unpack("<IQI", c)
            j.quadro()
            self._ok(j.ler(end, n))
        elif cmd == 0xBDAA000B:
            _, n = struct.unpack("<II", c)
            tam = (n + 0xFFF) & ~0xFFF
            end, j.livre = j.livre, j.livre + tam
            j.alocadas = getattr(j, "alocadas", []) + [end]
            j.tamanhos = getattr(j, "tamanhos", {})
            j.tamanhos[end] = tam
            self._ok(struct.pack("<Q", end))
        elif cmd == 0xBDAA0003:
            _, end, n = struct.unpack("<IQI", c)
            pag = any(p <= end and end + n <= p + getattr(j, "tamanhos", {}).get(p, 0x1000)
                      for p in getattr(j, "alocadas", []))
            if not (pag or (end == j.chamada + 1 and n == 4)):
                raise AssertionError("escrita fora do permitido em %x" % end)
            self.escrita = (end, n)
            self._ok()
        else:
            self.saida += struct.pack("<I", ERRO)


class Controle:
    """Roteiro do DualSense 2 no tempo simulado."""

    def __init__(self, jogo, roteiro):
        self.j, self.roteiro, self.nome = jogo, roteiro, "DualSense simulado"

    def ler(self):
        for ate, lx, ly, x in self.roteiro:
            if self.j.t < ate:
                return lx, ly, False, x
        return 0.0, 0.0, True, False

    def fechar(self):
        pass


class Simulacao(unittest.TestCase):
    loader_bytes = None

    def preparar(self, **kw):
        if self.loader_bytes is None:
            dados = elf_sintetico()
            menu = mt.extrair_menu(dados)
            img = bytearray(0x2000)
            for v, s in menu["assinaturas"]:
                img[v:v + len(s)] = s
        else:
            dados = self.loader_bytes
            menu = mt.extrair_menu(dados)
            img = carregar_como_loader(dados[menu["deslocamento_no_loader"]:])
        sem_menu = kw.pop("sem_menu", False)
        self.jogo = Jogo(None if sem_menu else img, menu, **kw)
        pasta = tempfile.mkdtemp()
        self.loader = os.path.join(pasta, "loader.elf")
        with open(self.loader, "wb") as f:
            f.write(dados)
        self.reg = None

        def dormir(s):
            self.jogo.t += max(s, 0.001)

        def gravar(reg):
            self.reg = reg
        self.patches = [mock.patch("socket.create_connection", lambda *a, **k: Ps5debugFalso(self.jogo)),
                        mock.patch("time.sleep", dormir),
                        mock.patch("time.monotonic", lambda: self.jogo.t),
                        mock.patch.object(pt, "_gravar", gravar)]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)

    def rodar(self, *extra, roteiro=None):
        if roteiro is not None:
            mock.patch.object(pt, "ControleDS", lambda: Controle(self.jogo, roteiro)).start()
            self.addCleanup(mock.patch.stopall)
        with mock.patch("builtins.print"):
            rc = pt.principal(["--ps5", "sim", "--loader", self.loader, *extra])
        return rc

    def fim_limpo(self):
        self.assertEqual(self.jogo.ler(self.jogo.chamada, 5), self.jogo.original)
        self.assertFalse(any(isinstance(o, int) and o in DEBUGGER for o in self.jogo.ops))

    # ------------------------------------------------------------ cenarios
    def test_listar_so_le(self):
        self.preparar()
        self.assertEqual(self.rodar("--listar"), 0)
        self.assertEqual(self.reg["alvos_no_menu"], {"clone": 1, "seguranca": 0})
        self.assertEqual(self.reg["ponto_caixa"], "original")
        self.assertNotIn(0xBDAA000B, self.jogo.ops)
        self.assertNotIn(0xBDAA0003, self.jogo.ops)
        self.fim_limpo()

    def test_teste_unico_clone_anda_3m(self):
        self.preparar()
        self.assertEqual(self.rodar("--executar", "--teste-unico"), 0, self.reg)
        self.assertTrue(self.reg["instalado"] and self.reg["restaurado"])
        self.assertAlmostEqual(self.reg["andou_m"], 3.0, delta=0.1)
        self.assertLess(self.reg["falta_ate_destino_m"], 0.1)
        self.fim_limpo()

    def test_ponte_com_controle(self):
        self.preparar()
        roteiro = [(3.0, 0.0, -1.0, False),      # 3 s analogico para cima: corre para a frente da camera
                   (4.0, 0.0, 0.0, False),       # solta
                   (7.0, 0.5, 0.0, False)]       # meio analogico para a direita: anda
        x0, y0, _ = self.jogo.peds[CLONE]["pos"]
        marcas = {}
        orig_quadro = self.jogo.quadro

        def quadro():
            orig_quadro()
            for t in (3.0, 4.0):
                if self.jogo.t >= t and t not in marcas:
                    marcas[t] = list(self.jogo.peds[CLONE]["pos"])
        self.jogo.quadro = quadro
        self.assertEqual(self.rodar("--executar", "--duracao", "10", roteiro=roteiro), 0, self.reg)
        self.assertEqual(self.reg["motivo_fim"], "botao_sair")
        p3, p4, fim = marcas[3.0], marcas[4.0], self.jogo.peds[CLONE]["pos"]
        self.assertGreater(p3[1] - y0, 8.0)                 # correu ~4 m/s para +y
        self.assertLess(abs(p3[0] - x0), 0.5)
        self.assertLess(math.dist(p3[:2], p4[:2]), 1.5)     # soltou: parou
        self.assertGreater(fim[0] - p4[0], 2.0)             # andou para +x
        self.assertLess(abs(fim[1] - p4[1]), 0.5)
        self.assertGreater(self.reg["comandos"], 4)
        self.fim_limpo()

    def test_sem_menu_nao_escreve_nada(self):
        self.preparar(sem_menu=True)
        self.assertEqual(self.rodar("--executar", "--teste-unico"), 2)
        self.assertIn("Leonida Menu nao encontrado", self.reg["motivo"])
        self.assertNotIn(0xBDAA0003, self.jogo.ops)
        self.assertNotIn(0xBDAA000B, self.jogo.ops)

    def test_chamada_ja_desviada_por_outro_nao_mexe(self):
        self.preparar(chamada_desviada=True)
        antes = self.jogo.ler(self.jogo.chamada, 5)
        self.assertEqual(self.rodar("--executar", "--teste-unico"), 2)
        self.assertIn("outro programa", self.reg["motivo"])
        self.assertEqual(self.jogo.ler(self.jogo.chamada, 5), antes)
        self.assertNotIn(0xBDAA0003, self.jogo.ops)

    def test_scripts_parados_cancela_e_restaura(self):
        self.preparar(scripts_ativos=False)
        self.assertEqual(self.rodar("--executar", "--teste-unico"), 2)
        self.assertIn("ninguem atendeu", self.reg["motivo"])
        self.assertTrue(self.reg["restaurado"])
        self.fim_limpo()

    def test_clone_longe_recusa_e_restaura(self):
        self.preparar(clone_pos=(60.0, 0.0, 10.0))
        self.assertEqual(self.rodar("--executar", "--teste-unico"), 2)
        self.assertIn("nenhum clone", self.reg["motivo"])
        self.assertTrue(self.reg["restaurado"])
        self.fim_limpo()

    def test_reserva_cheia_para_e_restaura(self):
        self.preparar(pool=(3900, 4000))
        roteiro = [(30.0, 1.0, 0.0, False)]
        self.assertEqual(self.rodar("--executar", "--duracao", "30", roteiro=roteiro), 2)
        self.assertIn("reserva de tarefas", self.reg["motivo"])
        self.assertEqual(self.reg["comandos"], 0)
        self.fim_limpo()


@unittest.skipUnless(os.environ.get("LEONIDA_LOADER"), "LEONIDA_LOADER nao definido")
class SimulacaoMenuReal(Simulacao):
    """Mesmos cenarios com o menu REAL carregado como o loader faz."""

    @classmethod
    def setUpClass(cls):
        with open(os.environ["LEONIDA_LOADER"], "rb") as f:
            cls.loader_bytes = f.read()


if __name__ == "__main__":
    unittest.main()
