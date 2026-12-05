"""Acha o Leonida Menu na memoria do jogo e le as tabelas de clones e segurancas (SO LEITURA).

Por que: o menu chama os comandos do jogo direto (call rax), sem passar pelo
ponto que o gancho de registro observa; por isso o registro nunca viu os
segurancas. Os identificadores (16 bytes) estao prontos nas tabelas do menu.

Nada do menu e copiado para o projeto: os enderecos das tabelas e as
assinaturas de conferencia sao tirados, na hora, do arquivo do loader que o
usuario ja tem no PC (o menu vai embutido como ELF com tabela de simbolos).
  g_pdCl : 8 clones x 16 bytes (identificador)
  g_pdG  : 8 segurancas x 0x60 bytes (identificador nos 16 primeiros)
"""
import struct

from ps5debug_leitura import ErroPs5Debug
from sonda_leitura_p1 import Recusa

TABELAS = {"clone": ("g_pdCl", 0x10), "seguranca": ("g_pdG", 0x60)}
N_ENTRADAS = 8
TAM_ASSINATURA = 32
N_ASSINATURAS = 4
JANELA_BUSCA = 0x10000          # le no maximo 64 KiB do inicio de cada mapa candidato
MAX_MAPAS = 600


def _secoes(d):
    shoff, = struct.unpack_from("<Q", d, 0x28)
    shnum, shstrndx = struct.unpack_from("<HH", d, 0x3C)
    if not shoff or shnum == 0 or shoff + shnum * 64 > len(d):
        return None
    sh = [struct.unpack_from("<IIQQQQIIQQ", d, shoff + i * 64) for i in range(shnum)]
    base_nomes = sh[shstrndx][4]

    def nome(o):
        fim = d.index(b"\0", base_nomes + o)
        return d[base_nomes + o:fim].decode("ascii", "replace")
    return [{"nome": nome(s[0]), "tipo": s[1], "end": s[3], "desl": s[4], "tam": s[5], "link": s[6]}
            for s in sh]


def _simbolos(d, secoes):
    tab = next((s for s in secoes if s["tipo"] == 2), None)       # SHT_SYMTAB
    if tab is None:
        return {}
    nomes = secoes[tab["link"]]
    saida = {}
    for k in range(tab["tam"] // 24):
        st_name, info, _, _, valor, tam = struct.unpack_from("<IBBHQQ", d, tab["desl"] + k * 24)
        if st_name:
            ini = nomes["desl"] + st_name
            n = d[ini:d.index(b"\0", ini)].decode("ascii", "replace")
            saida[n] = (valor, tam, info & 0xF)
    return saida


def extrair_menu(dados_loader):
    """Procura o ELF do menu dentro do loader. Devolve simbolos e assinaturas (em memoria)."""
    inicio = 0
    while True:
        k = dados_loader.find(b"\x7fELF\x02\x01\x01", inicio)
        if k < 0:
            raise Recusa("menu embutido nao encontrado no loader (outra versao?)")
        inicio = k + 1
        d = dados_loader[k:]
        try:
            secoes = _secoes(d)
            sims = _simbolos(d, secoes) if secoes else {}
        except (struct.error, ValueError, IndexError):
            continue
        if all(TABELAS[t][0] in sims for t in TABELAS):
            break
    texto = next(s for s in secoes if s["nome"] == ".text")
    funcoes = sorted((v, n) for n, (v, t, tipo) in sims.items()
                     if tipo == 2 and t >= TAM_ASSINATURA and texto["end"] <= v < texto["end"] + texto["tam"])
    if len(funcoes) < N_ASSINATURAS:
        raise Recusa("poucas funcoes no menu para conferir")
    passo = len(funcoes) // N_ASSINATURAS
    escolhidas = [funcoes[i * passo] for i in range(N_ASSINATURAS)]
    assinaturas = []
    for v, n in escolhidas:
        o = texto["desl"] + v - texto["end"]
        assinaturas.append((v, d[o:o + TAM_ASSINATURA]))
    return {"tabelas": {t: sims[nome][0] for t, (nome, _) in TABELAS.items()},
            "assinaturas": assinaturas, "ponteiros": _ponteiros_fixos(d, secoes),
            "texto_tam": texto["tam"], "deslocamento_no_loader": k}


def _ponteiros_fixos(d, secoes, n=N_ASSINATURAS):
    """Relocacoes RELATIVE dentro de .data.rel.ro (so leitura no menu): depois de
    carregado, o valor em base+desl deve ser base+adendo. Confere que os DADOS do
    menu estao mesmo em base + endereco (e nao em outro bloco)."""
    rro = next((s for s in secoes if s["nome"] == ".data.rel.ro"), None)
    rela = next((s for s in secoes if s["tipo"] == 4), None)          # SHT_RELA
    if rro is None or rela is None:
        return []
    saida = []
    for k in range(rela["tam"] // 24):
        desl, info, adendo = struct.unpack_from("<QQq", d, rela["desl"] + k * 24)
        if info & 0xFFFFFFFF == 8 and rro["end"] <= desl < rro["end"] + rro["tam"] - 8:
            saida.append((desl, adendo))
            if len(saida) == n:
                break
    return saida


def achar_base(cliente, pid, mapas, menu):
    """Procura a 1a assinatura no inicio dos mapas e confere as outras. So leitura."""
    v0, s0 = menu["assinaturas"][0]
    candidatos = [m for m in mapas if m["fim"] - m["inicio"] >= 0x1000 and m["nome"] != "executable"]
    candidatos.sort(key=lambda m: (not (m.get("prot", 0) & 4), m["inicio"]))
    for m in candidatos[:MAX_MAPAS]:
        tam = min(JANELA_BUSCA, m["fim"] - m["inicio"])
        try:
            bloco = cliente.ler(pid, m["inicio"], tam)
        except ErroPs5Debug:
            continue
        pos = bloco.find(s0)
        while pos >= 0:
            base = m["inicio"] + pos - v0
            if (_confere(cliente, pid, base, menu["assinaturas"][1:])
                    and _confere_ponteiros(cliente, pid, base, menu.get("ponteiros", ()))):
                return base
            pos = bloco.find(s0, pos + 1)
    raise Recusa("Leonida Menu nao encontrado na memoria do jogo (carregado? mesma versao do loader?)")


def _confere(cliente, pid, base, assinaturas):
    for v, s in assinaturas:
        try:
            if cliente.ler(pid, base + v, len(s)) != s:
                return False
        except ErroPs5Debug:
            return False
    return True


def _confere_ponteiros(cliente, pid, base, ponteiros):
    for desl, adendo in ponteiros:
        try:
            if struct.unpack("<Q", cliente.ler(pid, base + desl, 8))[0] != base + adendo:
                return False
        except ErroPs5Debug:
            return False
    return True


def ler_alvos(cliente, pid, base_menu, menu):
    """Identificadores nao nulos das tabelas, na ordem: clones e depois segurancas."""
    alvos = []
    for tipo, (_, passo) in TABELAS.items():
        bruto = cliente.ler(pid, base_menu + menu["tabelas"][tipo], passo * N_ENTRADAS)
        for i in range(N_ENTRADAS):
            h = bruto[i * passo:i * passo + 16]
            if any(h):
                alvos.append({"tipo": tipo, "indice": i, "handle": h})
    return alvos
