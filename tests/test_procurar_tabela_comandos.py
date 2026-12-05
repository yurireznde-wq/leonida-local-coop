"""Testes no PC da busca so de leitura de tabelas de comandos (socket e memoria falsos)."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import procurar_tabela_comandos as mod  # noqa: E402
from ps5debug_leitura import (CMD_PROC_SCAN, FIM_BUSCA, MAGIC, SUCESSO,  # noqa: E402
                              ClienteLeitura)
from test_teste_mover_clone import SocketFalso  # noqa: E402


class TesteBusca(unittest.TestCase):
    def test_protocolo_da_busca(self):
        ok = struct.pack("<I", SUCESSO)
        s = SocketFalso(ok + ok + struct.pack("<3Q", 0x1000, 0x2000, FIM_BUSCA))
        c = ClienteLeitura(s)
        self.assertEqual(c.buscar_u64(77, 0x06C7C1D0), [0x1000, 0x2000])
        esperado = (struct.pack("<III", MAGIC, CMD_PROC_SCAN, 10) + struct.pack("<IBBI", 77, 6, 0, 8)
                    + struct.pack("<Q", 0x06C7C1D0))
        self.assertEqual(s.enviado, esperado)

    def test_conta_sequencia_de_enderecos_de_comandos(self):
        funcoes = {0x06000000 + i * 0x10 for i in range(50)}
        tabela = [0x06000000 + i * 0x10 for i in range(10)]
        tabela[4] = mod.PLAYER_PED_ID
        funcoes.add(mod.PLAYER_PED_ID)
        mem = bytearray(0x400)
        struct.pack_into("<10Q", mem, 0x100, *tabela)

        class Falso:
            def ler(self, pid, endereco, tamanho):
                o = endereco - 0x10000
                return bytes(mem[o:o + tamanho])

        achado = 0x10000 + 0x100 + 4 * 8
        r = mod.examinar(Falso(), 1, achado, funcoes)
        self.assertEqual(r["sequencia"], 10)
        self.assertEqual(r["indice_na_sequencia"], 4)


if __name__ == "__main__":
    unittest.main()
