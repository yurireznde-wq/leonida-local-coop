from pathlib import Path
import http.client
import json
import os
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
import catalogo_comandos as cc  # noqa: E402
import painel_comandos as pc  # noqa: E402


class Teste(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        for nome, arq in (("ARQUIVO_PEDIDO", "p.json"), ("ARQUIVO_RESULTADO", "r.json"),
                          ("ARQUIVO_ANOTACOES", "a.json"), ("ARQUIVO_ENVIOS", "e.txt")):
            p = mock.patch.object(pc, nome, os.path.join(d, arq))
            p.start()
            self.addCleanup(p.stop)
        self.lista = pc.montar_lista()

    def test_lista_toda_valida_numerada_e_clone_primeiro(self):
        self.assertGreater(len(self.lista), 50)
        self.assertEqual([i["num"] for i in self.lista], list(range(1, len(self.lista) + 1)))
        for it in self.lista:
            self.assertEqual(it["args"][0], {"o": 0, "t": "clone"})
            if int(it["rva"], 16) in cc.PERIGOSOS:
                self.assertIn("bloqueado", it)
                self.assertNotIn(int(it["rva"], 16), cc.PERMITIDOS)
            elif "bloqueado" in it:
                self.assertEqual(it["bloqueado"], cc.RISCO_Q_ZERO)
            else:
                self.assertIn(int(it["rva"], 16), cc.PERMITIDOS)
        rvas = {i["rva"] for i in self.lista}
        self.assertIn("0x6D19D80", rvas)    # agachar (conhecido)
        self.assertEqual(len(rvas), len(self.lista))

    def test_mandar_um_por_vez(self):
        r = pc.mandar(self.lista, 1)
        self.assertTrue(r["ok"])
        pedido = cc.ler_arquivo(pc.ARQUIVO_PEDIDO)
        self.assertEqual(pedido["rva"], self.lista[0]["rva"])
        self.assertIn("#1 ", pedido["rotulo"])
        with open(pc.ARQUIVO_ENVIOS, encoding="utf-8") as f:
            self.assertTrue(f.read().strip().endswith("#1 " + self.lista[0]["rva"]))
        cc.montar(pedido, (1.0, 2.0, 3.0))
        self.assertFalse(pc.mandar(self.lista, 2)["ok"])      # anterior ainda pendente
        self.assertFalse(pc.mandar(self.lista, 9999)["ok"])

    def test_8_travou_o_jogo_fica_bloqueado_com_mesmo_numero(self):
        it = self.lista[7]
        self.assertEqual((it["num"], it["rva"]), (8, "0x6D1ABE0"))
        self.assertIn("bloqueado", it)
        self.assertFalse(pc.mandar(self.lista, 8)["ok"])
        self.assertFalse(os.path.exists(pc.ARQUIVO_PEDIDO))
        for rva in ("0x6D1ABE0", "0x6D1CAF0", "0x6D43E20"):
            with self.assertRaises(cc.PedidoInvalido):
                cc.montar({"rva": rva, "args": [{"o": 0, "t": "clone"}]}, (0, 0, 0))
        self.assertEqual((self.lista[14]["rva"], "bloqueado" in self.lista[14]), ("0x6D1CAF0", True))

    def test_todo_comando_so_com_o_clone_esta_bloqueado(self):
        for it in self.lista:                                  # #8, #15, #91 travaram: todos sem 8:q
            rva = int(it["rva"], 16)
            if rva in cc.TAREFAS and "8:q" not in cc.TAREFAS[rva][1].split():
                self.assertIn(rva, cc.PERIGOSOS, it["rva"])
        for it in self.lista:
            rva = int(it["rva"], 16)
            if len(it["args"]) == 1 and rva not in cc.SO_CLONE_SEM_TRAVAR:
                self.assertIn("bloqueado", it, it["rva"])

    def test_q_zero_fica_bloqueado_menos_os_ja_mandados(self):
        self.assertEqual(cc.q_soltos("0:q 8:q 10:VEC? 20:i 28:q", [{"o": 0, "t": "clone"}, {"o": 16, "t": "vec_rel"},
                                                                  {"o": 32, "t": "i"}]), [0x28])
        self.assertEqual(cc.q_soltos("0:q 8:q 10:PED", [{"o": 0, "t": "clone"}, {"o": 16, "t": "p1"}]), [])
        por_num = {it["num"]: it for it in self.lista}
        self.assertIn("travou", por_num[20]["bloqueado"])
        self.assertIn("bloqueado", por_num[21])               # 30:q e 40:q zerados, nao testado
        for n in (5, 6, 10, 17, 18, 19, 22):                   # ja mandados sem travar
            self.assertNotIn("bloqueado", por_num[n], n)
        for it in self.lista:
            rva = int(it["rva"], 16)
            if rva in cc.TAREFAS and rva not in cc.Q_ZERO_SEM_TRAVAR and cc.q_soltos(cc.TAREFAS[rva][1], it["args"]):
                self.assertIn("bloqueado", it, it["rva"])

    def test_anotar_fica_no_arquivo_e_a_ultima_vale(self):
        self.assertTrue(pc.anotar(self.lista, 3, "nada", "")["ok"])
        self.assertTrue(pc.anotar(self.lista, 3, "fez", "deitou")["ok"])
        self.assertFalse(pc.anotar(self.lista, 3, "apagar", "")["ok"])
        notas = pc.ler_json(pc.ARQUIVO_ANOTACOES, [])
        self.assertEqual(len(notas), 2)
        self.assertEqual(notas[1]["origem"], "relato do usuario (painel)")
        self.assertEqual(pc.ultimas_notas()[self.lista[2]["rva"]], {"estado": "fez", "texto": "deitou"})

    def test_servidor_exige_senha(self):
        srv = pc.http.server.ThreadingHTTPServer(("127.0.0.1", 0), pc.fazer_tratador(self.lista, "abc123"))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        porta = srv.server_address[1]

        def pedir(metodo, caminho, corpo=None):
            c = http.client.HTTPConnection("127.0.0.1", porta, timeout=5)
            c.request(metodo, caminho, body=json.dumps(corpo) if corpo else None)
            r = c.getresponse()
            dados = r.read()
            c.close()
            return r.status, dados

        self.assertEqual(pedir("GET", "/")[0], 404)
        self.assertEqual(pedir("GET", "/errada/estado")[0], 404)
        self.assertEqual(pedir("POST", "/errada/mandar", {"num": 1})[0], 404)
        self.assertFalse(os.path.exists(pc.ARQUIVO_PEDIDO))
        st, html = pedir("GET", "/abc123/")
        self.assertEqual(st, 200)
        self.assertIn(b'"/abc123/"', html)
        st, dados = pedir("POST", "/abc123/mandar", {"num": 2})
        self.assertTrue(json.loads(dados)["ok"])
        st, dados = pedir("GET", "/abc123/estado")
        self.assertTrue(json.loads(dados)["pendente"])


if __name__ == "__main__":
    unittest.main()
