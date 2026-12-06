import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ferramentas"))
import publicar_github as pg  # noqa: E402


class TestFrases(unittest.TestCase):
    def test_fala_com_varias_palavras_some(self):
        self.assertEqual(pg.omitir_frases_md('relato: "ele moveu quando mexi"\n'), "relato: [frase omitida]\n")
        self.assertEqual(pg.omitir_frases_md('“n ta legal” e "**tudo artificial**"'), "[frase omitida] e [frase omitida]")
        self.assertEqual(pg.omitir_frases_md('"da pra usar?? ja; ele mapeia"'), "[frase omitida]")
        self.assertEqual(pg.omitir_frases_md("disse 'ninguem pulou' e d'agua"), "disse [frase omitida] e d'agua")

    def test_termos_tecnicos_nomes_e_palavra_unica_ficam(self):
        for t in ('"Vice Mod Menu"', '"agachou"', '"[ped+0x38]+0x80"', '"Player 2"', '"GTA 6 no PS5: controles"'):
            self.assertEqual(pg.omitir_frases_md(t), t)

    def test_crases_e_blocos_de_codigo_ficam(self):
        texto = 'use `"n ta legal"` assim\n```\nx = "ele moveu quando mexi"\n```\n'
        self.assertEqual(pg.omitir_frases_md(texto), texto)

    def test_fala_no_codigo(self):
        linha = "\"travou (relato do usuario 04/12 15:59 '85 saiu do jogo')\""
        self.assertEqual(pg.omitir_frases_codigo(linha), "\"travou (relato do usuario 04/12 15:59 '[frase omitida]')\"")


class TestDadosPessoais(unittest.TestCase):
    def setUp(self):
        self.home = Path(r"C:\Users\fulano-")
        self.proj = self.home / "Docs" / "Fulano Silva" / "Projeto X"
        self.trocas, nomes = pg.dados_pessoais(self.proj, self.home)
        self.nome_re = pg.regex_nome(nomes)

    def limpar(self, t, rel="a.txt"):
        return pg.limpar(t, rel, self.trocas, self.nome_re)

    def test_caminhos_em_todas_as_formas(self):
        self.assertEqual(self.limpar(r"Log: C:\Users\fulano-\Docs\Fulano Silva\Projeto X\logs\a.json"),
                         r"Log: [projeto]\logs\a.json")
        self.assertEqual(self.limpar(r'{"p": "C:\\Users\\fulano-\\Docs\\Fulano Silva\\Projeto X\\b"}'),
                         r'{"p": "[projeto]\\b"}')
        self.assertEqual(self.limpar("/c/Users/fulano-/Desktop/x.elf"), "[usuario]/Desktop/x.elf")

    def test_nome_some_mas_conta_do_github_fica(self):
        self.assertEqual(self.limpar("pasta Fulano Silva; FULANO; silva; fulanosilva-wq"),
                         "pasta [nome]; [nome]; [nome]; fulanosilva-wq")


class TestCopia(unittest.TestCase):
    def test_gera_respeita_gitignore_e_confere(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "fulano-"
            proj = home / "Fulano Silva" / "Proj"
            (proj / "referencias" / "r").mkdir(parents=True)
            (proj / "logs").mkdir()
            (proj / ".gitignore").write_text("referencias/\n*.o\nlogs/PARAR\n", encoding="utf-8")
            (proj / ".publicignore").write_text(".publicignore\nNOTAS.md\n.agents/\n", encoding="utf-8")
            (proj / ".agents").mkdir()
            (proj / ".agents" / "m.md").write_text("interno", encoding="utf-8")
            (proj / "NOTAS.md").write_text("interno", encoding="utf-8")
            (proj / "referencias" / "r" / "x.md").write_text("terceiros", encoding="utf-8")
            (proj / "logs" / "PARAR").write_text("", encoding="utf-8")
            (proj / "m.o").write_bytes(b"\x00\x01")
            (proj / "a.elf").write_bytes(b"\x7fELF\x00\x00")
            (proj / "LEIA.md").write_text('Fulano disse "ficou muito bom" em %s\\logs\n' % proj, encoding="utf-8")
            destino = Path(tmp) / "pub"
            arquivos, nomes, trocas = pg.gerar(proj, destino, home)
            self.assertEqual(sorted(arquivos), [".gitignore", "LEIA.md", "a.elf"])
            self.assertEqual((destino / "LEIA.md").read_text(encoding="utf-8"),
                             "[nome] disse [frase omitida] em [projeto]\\logs\n")
            self.assertEqual(pg.conferir(destino, nomes, trocas), [])
            (destino / "sobra.txt").write_text("Silva", encoding="utf-8")
            self.assertEqual(pg.conferir(destino, nomes, trocas), [("sobra.txt", "Silva")])
            pg.gerar(proj, destino, home)  # some da copia o que nao existe no projeto
            self.assertFalse((destino / "sobra.txt").exists())


if __name__ == "__main__":
    unittest.main()
