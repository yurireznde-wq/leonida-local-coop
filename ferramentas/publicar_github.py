"""Gera a copia PUBLICA do projeto para o GitHub, sem dados pessoais.

O projeto local fica como esta: os relatos do usuario sao a evidencia das validacoes.
A copia publica, numa pasta separada (padrao: ~/GitHub/leonida-local-coop), sai com:
- caminhos locais trocados por [projeto] e [usuario];
- o nome da pasta pessoal (a pasta acima do projeto) trocado por [nome];
- frases citadas nos .md (entre aspas, 2+ palavras, nao tecnicas) trocadas por [frase omitida];
- falas do usuario citadas em textos do codigo trocadas por [frase omitida].
O que o .gitignore e o .publicignore do projeto excluem nao vai. No fim, confere que nenhum nome ou
caminho sobrou.

Uso:
  py ferramentas/publicar_github.py                      (so gera a copia e confere)
  py ferramentas/publicar_github.py --enviar --mensagem "..."   (gera, faz commit e envia)
"""
import argparse
import fnmatch
import os
import re
import subprocess
import sys
from pathlib import Path

PROJETO = Path(__file__).resolve().parents[1]
DESTINO_PADRAO = Path.home() / "GitHub" / "leonida-local-coop"
OMITIDA = "[frase omitida]"

# ---------------------------------------------------------------- arquivos que vao


def ler_ignorados(projeto):
    """Regras do .gitignore e do .publicignore (notas internas que ficam so no PC)."""
    padroes = []
    for nome in (".gitignore", ".publicignore"):
        caminho = Path(projeto) / nome
        if caminho.exists():
            linhas = (l.strip() for l in caminho.read_text(encoding="utf-8").splitlines())
            padroes += [l for l in linhas if l and not l.startswith("#")]
    return padroes


def ignorado(rel, padroes, eh_dir=False):
    """Versao simples das regras do .gitignore (as que este projeto usa)."""
    partes = rel.split("/")
    for p in padroes:
        so_dir = p.endswith("/")
        q = p.rstrip("/")
        if "/" in q:  # ancorado na raiz
            if rel == q or rel.startswith(q + "/") or fnmatch.fnmatch(rel, q):
                return True
            continue
        alvos = partes if eh_dir else (partes[:-1] if so_dir else partes)
        if any(fnmatch.fnmatch(x, q) for x in alvos):
            return True
    return False


def listar(projeto, padroes):
    projeto = Path(projeto)
    saida = []
    for raiz, dirs, arqs in os.walk(projeto):
        rel_raiz = Path(raiz).relative_to(projeto).as_posix()
        rel_raiz = "" if rel_raiz == "." else rel_raiz + "/"
        dirs[:] = sorted(d for d in dirs if d != ".git" and not ignorado(rel_raiz + d, padroes, eh_dir=True))
        for a in sorted(arqs):
            rel = rel_raiz + a
            if not ignorado(rel, padroes):
                saida.append(rel)
    return saida

# ---------------------------------------------------------------- limpeza do texto


def variantes_caminho(caminho):
    c = str(caminho).rstrip("\\/")
    vs = {c, c.replace("\\", "/"), c.replace("\\", "\\\\")}
    if len(c) > 2 and c[1] == ":":  # estilo Git Bash: /c/Users/...
        vs.add("/" + c[0].lower() + c[2:].replace("\\", "/"))
    return sorted(vs, key=len, reverse=True)


def trocar_caminhos(texto, trocas):
    for caminho, marca in trocas:
        for v in variantes_caminho(caminho):
            texto = re.sub(re.escape(v), lambda _m, marca=marca: marca, texto, flags=re.I)
    return texto


def regex_nome(nomes):
    nomes = sorted({n for n in nomes if len(n) >= 3}, key=len, reverse=True)
    if not nomes:
        return None
    return re.compile(r"(?<![A-Za-z0-9])(" + "|".join(re.escape(n) for n in nomes) + r")(?![A-Za-z0-9])", re.I)


def frase_tecnica(frase):
    limpa = frase.replace("**", "").strip(" *_")
    if re.search(r"0x|[_\\/\[\]{}=#+→<>|$%:@]|\.(py|md|elf|c|h|json|txt|sh)\b", limpa):
        return True
    palavras = limpa.split()
    if len(palavras) < 2:
        return True
    return all(p[0].isupper() or p[0].isdigit() for p in palavras)  # nome proprio / titulo


ASPAS = re.compile(r'"([^"\n]{2,200})"|“([^”\n]{2,200})”|(?<!\w)\'([^\'\n]{2,200}?)\'(?!\w)')
CRASE = re.compile(r"(`[^`\n]*`)")


def omitir_frases_md(texto):
    saida, em_bloco = [], False
    for linha in texto.splitlines(keepends=True):
        if linha.lstrip().startswith(("```", "~~~")):
            em_bloco = not em_bloco
            saida.append(linha)
            continue
        if em_bloco:
            saida.append(linha)
            continue
        pedacos = CRASE.split(linha)
        for i in range(0, len(pedacos), 2):  # fora das crases
            pedacos[i] = ASPAS.sub(
                lambda m: m.group(0) if frase_tecnica(m.group(1) or m.group(2) or m.group(3)) else OMITIDA,
                pedacos[i])
        saida.append("".join(pedacos))
    return "".join(saida)


FALA_NO_CODIGO = re.compile(r"(usuario[^'\"\n]{0,40}?)'([^'\n]{2,80})'", re.I)


def omitir_frases_codigo(texto):
    return FALA_NO_CODIGO.sub(lambda m: m.group(1) + "'" + OMITIDA + "'", texto)


# Esta ferramenta e o teste dela contem os proprios padroes de frase; troca-los quebraria o codigo.
# Nome e caminhos continuam sendo trocados e conferidos neles tambem.
SEM_TROCA_DE_FRASES = {"ferramentas/publicar_github.py", "tests/test_publicar_github.py"}


def limpar(texto, rel, trocas, nome_re):
    texto = trocar_caminhos(texto, trocas)
    if nome_re:
        texto = nome_re.sub("[nome]", texto)
    if rel in SEM_TROCA_DE_FRASES:
        return texto
    if rel.endswith(".md"):
        texto = omitir_frases_md(texto)
    elif rel.endswith((".py", ".c", ".h", ".cpp")):
        texto = omitir_frases_codigo(texto)
    return texto


def decodificar(dados):
    """(texto, codificacao) ou (None, None) se for binario."""
    if dados.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return dados.decode("utf-16"), "utf-16"
        except UnicodeDecodeError:
            return None, None
    if b"\x00" in dados:
        return None, None
    try:
        return dados.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return None, None

# ---------------------------------------------------------------- copia e conferencia


def dados_pessoais(projeto, home):
    projeto, home = Path(projeto), Path(home)
    trocas = [(projeto, "[projeto]"), (home, "[usuario]")]
    nomes = [projeto.parent.name] + projeto.parent.name.split() + [re.sub(r"[^A-Za-z0-9]", "", home.name)]
    return trocas, nomes


def gerar(projeto, destino, home):
    projeto, destino = Path(projeto), Path(destino)
    trocas, nomes = dados_pessoais(projeto, home)
    nome_re = regex_nome(nomes)
    arquivos = listar(projeto, ler_ignorados(projeto))
    novos = set(arquivos)
    if destino.exists():  # apaga da copia o que saiu do projeto (a pasta .git fica)
        for rel in listar(destino, []):
            if rel not in novos:
                (destino / rel).unlink()
    for rel in arquivos:
        dados = (projeto / rel).read_bytes()
        texto, cod = decodificar(dados)
        if texto is not None:
            limpo = limpar(texto, rel, trocas, nome_re)
            dados = limpo.encode(cod) if cod == "utf-8" else b"\xff\xfe" + limpo.encode("utf-16-le")
        alvo = destino / rel
        alvo.parent.mkdir(parents=True, exist_ok=True)
        if not alvo.exists() or alvo.read_bytes() != dados:
            alvo.write_bytes(dados)
    return arquivos, nomes, trocas


def conferir(destino, nomes, trocas):
    """Lista (arquivo, termo) de tudo que ainda tem nome ou caminho pessoal."""
    termos = sorted({n.lower() for n in nomes if len(n) >= 3}
                    | {v.lower() for c, _ in trocas for v in variantes_caminho(c)}, key=len, reverse=True)
    nome_re = regex_nome(nomes)
    achados = []
    for rel in listar(destino, []):
        dados = (Path(destino) / rel).read_bytes()
        textos = [dados.decode("utf-8", "ignore"), dados.decode("utf-16-le", "ignore")]
        for t in textos:
            baixo = t.lower()
            hit = next((x for x in termos if (" " in x or "\\" in x or "/" in x) and x in baixo), None)
            if hit is None and nome_re:
                m = nome_re.search(t)
                hit = m.group(0) if m else None
            if hit:
                achados.append((rel, hit))
                break
    return achados


def git(destino, *args):
    return subprocess.run(["git", "-C", str(destino), *args], check=True, capture_output=True, text=True).stdout


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--destino", default=str(DESTINO_PADRAO))
    p.add_argument("--enviar", action="store_true", help="faz commit e push na copia publica")
    p.add_argument("--mensagem", default="Atualiza a copia publica")
    a = p.parse_args(argv)
    arquivos, nomes, trocas = gerar(PROJETO, a.destino, Path.home())
    achados = conferir(a.destino, nomes, trocas)
    print("arquivos na copia publica:", len(arquivos), "->", a.destino)
    if achados:
        print("PAROU: ainda ha dados pessoais em", len(achados), "arquivo(s):")
        for rel, termo in achados[:20]:
            print("  ", rel)
        return 1
    print("conferido: nenhum nome ou caminho pessoal na copia")
    if a.enviar:
        git(a.destino, "add", "-A")
        if not git(a.destino, "status", "--porcelain").strip():
            print("nada mudou; nada enviado")
            return 0
        git(a.destino, "commit", "-q", "-m", a.mensagem)
        git(a.destino, "push", "-q", "origin", "HEAD")
        print("enviado:", git(a.destino, "log", "--oneline", "-1").strip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
