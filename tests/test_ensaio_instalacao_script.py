from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "prototipos"))
from ensaio_instalacao_script import (  # noqa: E402
    FalhaSimulada, MemoriaSimulada, RestauracaoFalhou, ThreadParada, ensaiar,
)
from trampolim_script import Recusa, montar_antes_da_chamada  # noqa: E402

SITE = 0x400000 + 0xF954D4
TRAMP = SITE + 0x100000
CONTADOR = 0x100000000
ALVO = 0x400000 + 0xA3E9C70
DISP = ALVO - (SITE + 11)
ORIGINAIS = b"\x41\xff\xd4\x48\x83\x3d" + DISP.to_bytes(4, "little", signed=True) + b"\x00"
def segura(tid, rip, retornos):
    return ThreadParada(tid, rip, retornos, parada_confirmada=True, pilha_completa=True)


THREADS = (segura(7, SITE - 0x100, (SITE - 0x20,)),)


class TesteEnsaio(unittest.TestCase):
    def executar(self, memoria, antes=THREADS, depois=THREADS, esperados=ORIGINAIS):
        return ensaiar(memoria, SITE, esperados, TRAMP, CONTADOR, antes, depois)

    def test_estrategia_antes_da_chamada_restaura(self):
        site_antes = SITE - 15
        originais = bytes.fromhex("48 63 88 10 fb ff ff 44 89 ac c8 0c f7 ff ff")
        memoria = MemoriaSimulada(originais)
        passos = ensaiar(memoria, site_antes, originais, TRAMP, CONTADOR,
                         THREADS, THREADS, montar_codigo=montar_antes_da_chamada)
        self.assertEqual(bytes(memoria.site), originais)
        self.assertEqual(passos[-2:], ("restaurar", "retomar"))

    def test_fluxo_normal_termina_restaurado(self):
        memoria = MemoriaSimulada(ORIGINAIS)
        passos = self.executar(memoria)
        self.assertEqual(passos, ("trampolim", "contador", "patch", "verificar", "restaurar", "retomar"))
        self.assertEqual(bytes(memoria.site), ORIGINAIS)
        self.assertFalse(memoria.parado)

    def test_falha_parcial_antes_ou_depois_do_patch_restaura(self):
        for etapa in ("trampolim", "contador", "patch", "verificar"):
            with self.subTest(etapa=etapa):
                memoria = MemoriaSimulada(ORIGINAIS, etapa)
                with self.assertRaises(FalhaSimulada):
                    self.executar(memoria)
                self.assertEqual(bytes(memoria.site), ORIGINAIS)
                self.assertFalse(memoria.parado)

    def test_perda_de_conexao_simulada_tenta_restaurar(self):
        memoria = MemoriaSimulada(ORIGINAIS, "patch_conexao")
        with self.assertRaises(OSError):
            self.executar(memoria)
        self.assertEqual(bytes(memoria.site), ORIGINAIS)
        self.assertFalse(memoria.parado)

    def test_perda_de_conexao_na_restauracao_mantem_parado(self):
        memoria = MemoriaSimulada(ORIGINAIS, "restaurar_conexao")
        with self.assertRaises(RestauracaoFalhou):
            self.executar(memoria)
        self.assertTrue(memoria.parado)
        self.assertNotIn("retomar", memoria.passos)

    def test_falha_na_restauracao_mantem_parado(self):
        memoria = MemoriaSimulada(ORIGINAIS, "restaurar")
        with self.assertRaises(RestauracaoFalhou):
            self.executar(memoria)
        self.assertNotEqual(bytes(memoria.site), ORIGINAIS)
        self.assertTrue(memoria.parado)
        self.assertNotIn("retomar", memoria.passos)

    def test_recusa_thread_na_janela_ou_retorno_pendente(self):
        for thread in (segura(7, SITE + 1, ()),
                       segura(7, SITE - 0x100, (SITE + 3,))):
            with self.subTest(thread=thread):
                memoria = MemoriaSimulada(ORIGINAIS)
                with self.assertRaises(Recusa):
                    self.executar(memoria, depois=(thread,))
                self.assertEqual(memoria.passos, [])
                self.assertTrue(memoria.parado)

    def test_recusa_pilha_ou_parada_nao_confirmadas(self):
        for thread in (ThreadParada(7, SITE - 0x100, (), False, True),
                       ThreadParada(7, SITE - 0x100, (), True, False)):
            memoria = MemoriaSimulada(ORIGINAIS)
            with self.subTest(thread=thread), self.assertRaises(Recusa):
                self.executar(memoria, depois=(thread,))
            self.assertEqual(memoria.passos, [])

    def test_recusa_inventario_instavel_ou_bytes_diferentes(self):
        for antes, depois, esperados in ((THREADS, (segura(8, SITE - 0x100, ()),), ORIGINAIS),
                                         (THREADS, THREADS, ORIGINAIS[:-1] + b"\x01")):
            memoria = MemoriaSimulada(ORIGINAIS)
            with self.assertRaises(Recusa):
                self.executar(memoria, antes, depois, esperados)
            self.assertEqual(memoria.passos, [])
            self.assertTrue(memoria.parado)


if __name__ == "__main__":
    unittest.main()



