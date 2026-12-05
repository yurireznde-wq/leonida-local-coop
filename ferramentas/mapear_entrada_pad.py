"""Mapeia, SO LENDO, por onde a leitura do controle entra no codigo do GTA VI (01.002.001).

Ponto de partida: o GOT de scePadReadState (RVA 0x0A3EA780, o mesmo do ELF v1). Todo codigo
do jogo que le o controle passa por ele. A ferramenta:
  1. le o GOT e diz para onde ele aponta (biblioteca do sistema ou outro lugar);
  2. pede ao PS5 uma varredura de codigo (CMD_PROC_FIND_XREFS_TO, so leitura) atras das
     instrucoes que usam esse GOT: sao os pontos onde o jogo le o controle;
  3. se alguma for um desvio curto (jmp [GOT]), procura quem chama esse desvio;
  4. le e desmonta o codigo em volta de cada achado (capstone, no PC) para a listagem.
Nada e escrito no PS5. A listagem de codigo vai SO para o arquivo dado em --listagem (use o
scratchpad, fora do projeto); o log do projeto guarda apenas enderecos relativos (RVA).
Uso: py ferramentas/mapear_entrada_pad.py --ps5 ENDERECO --listagem CAMINHO.txt
"""
import argparse
import concurrent.futures
import datetime
import json
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ps5debug_leitura as lib  # noqa: E402
from ps5debug_leitura import ClienteLeitura, ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import TAMANHO_IMAGEM, Recusa, encontrar_jogo, localizar_eboot  # noqa: E402
from verificar_estado_p2 import RVA_GOT_PAD  # noqa: E402

try:
    import capstone
except ImportError:  # sem capstone a ferramenta ainda acha os pontos, so nao desmonta
    capstone = None

BLOCO_VARREDURA = 0x1000000      # 16 MiB por pedido de varredura
JANELA_ANTES = 0x80
JANELA_DEPOIS = 0x180
SOBRA_BLOCO = 8                  # emenda entre blocos lidos (uma instrucao de 5 bytes cabe)
MAX_DETALHES = 12                # quantos achados ganham janela desmontada
MAX_ACHADOS_UTEIS = 200          # mais que isso: o alvo nao e o que se pensa
RIP = re.compile(r"\[rip ([+-]) (0x[0-9a-f]+|\d+)\]")


def regioes_executaveis(mapas, base, tamanho):
    return sorted((m for m in mapas if m["prot"] & 4 and base <= m["inicio"] < base + tamanho),
                  key=lambda m: m["inicio"])


def regiao_de(mapas, endereco):
    for m in mapas:
        if m["inicio"] <= endereco < m["fim"]:
            return m
    return None


def referencias(cliente, pid, regioes, alvo, bloco=BLOCO_VARREDURA):
    """Instrucoes das regioes dadas que apontam (relativo a RIP) para `alvo`."""
    achados, falhas = set(), 0
    for m in regioes:
        for a in range(m["inicio"], m["fim"], bloco):
            try:
                achados.update(cliente.referencias_para(pid, a, min(bloco, m["fim"] - a), alvo))
            except ErroPs5Debug:
                falhas += 1
    return sorted(achados), falhas


def descrever(base, endereco):
    if base <= endereco < base + TAMANHO_IMAGEM:
        return "RVA 0x%X" % (endereco - base)
    return "fora da imagem"


def desmontar(cliente, pid, ref, antes=JANELA_ANTES, depois=JANELA_DEPOIS, detalhe=False):
    """Instrucoes em volta de `ref`, comecando numa fronteira de instrucao que passe por ele."""
    if capstone is None:
        return []
    inicio = ref - antes
    dados = cliente.ler(pid, inicio, antes + depois)
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = detalhe
    for desl in range(16):
        ins = list(md.disasm(dados[desl:], inicio + desl))
        if any(i.address == ref for i in ins):
            return ins
    return list(md.disasm(dados[antes:], ref))


def linha(ins, base):
    extra = ""
    m = RIP.search(ins.op_str)
    if m:
        desloc = int(m.group(2), 0) * (1 if m.group(1) == "+" else -1)
        extra = "   ; -> %s" % descrever(base, ins.address + ins.size + desloc)
    elif ins.mnemonic in ("call", "jmp") and ins.op_str.startswith("0x"):
        extra = "   ; -> %s" % descrever(base, int(ins.op_str, 16))
    return "%8X  %-6s %s%s" % (ins.address - base, ins.mnemonic, ins.op_str, extra)


def instrucao_em(cliente, pid, endereco):
    if capstone is None:
        return None
    dados = cliente.ler(pid, endereco, 16)
    return next(capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64).disasm(dados, endereco), None)


def executar(cliente, pid, base, tamanho, aviso=print, listagem=None):
    mapas = cliente.mapas(pid)
    got = base + RVA_GOT_PAD
    valor = struct.unpack("<Q", cliente.ler(pid, got, 8))[0]
    alvo = regiao_de(mapas, valor)
    reg = {"base": hex(base), "got_rva": hex(RVA_GOT_PAD), "got_aponta_para": descrever(base, valor)}
    if alvo:
        reg["got_regiao"] = {"nome": alvo["nome"], "prot": alvo["prot"]}
    aviso("GOT de scePadReadState aponta para: %s (%s)" % (
        reg["got_aponta_para"], alvo["nome"] if alvo else "area desconhecida"))

    regioes = regioes_executaveis(mapas, base, tamanho)
    reg["regioes_de_codigo"] = len(regioes)
    aviso("varrendo %d regiao(oes) de codigo (%d MB) atras de usos do GOT..." % (
        len(regioes), sum(m["fim"] - m["inicio"] for m in regioes) >> 20))
    refs, falhas = referencias(cliente, pid, regioes, got)
    reg["falhas_na_varredura"] = falhas
    reg["referencias_total"] = len(refs)
    aviso("%d instrucao(oes) usam o GOT (%d falha(s) de varredura)" % (len(refs), falhas))
    if len(refs) > MAX_ACHADOS_UTEIS:
        reg["resultado"] = "achados_demais"
        return reg

    itens, stubs = [], []
    for r in refs:
        ins = instrucao_em(cliente, pid, r)
        item = {"rva": hex(r - base), "instrucao": ins.mnemonic if ins else "?"}
        itens.append(item)
        if ins is not None and ins.mnemonic == "jmp":
            stubs.append(r)
    reg["referencias"] = itens
    reg["desvios_curtos"] = [hex(s - base) for s in stubs]

    chamadores = {}
    for s in stubs:
        chamadores[s], _ = referencias(cliente, pid, regioes, s)
    reg["chamadas_dos_desvios"] = {hex(s - base): [hex(q - base) for q in qs[:MAX_ACHADOS_UTEIS]]
                                   for s, qs in chamadores.items()}
    if stubs:
        aviso("desvios curtos achados: %d; chamadas a eles: %s" % (
            len(stubs), {hex(s - base): len(qs) for s, qs in chamadores.items()}))

    if listagem is not None:
        alvos = refs[:MAX_DETALHES]
        for qs in chamadores.values():
            alvos += qs[:MAX_DETALHES]
        with open(listagem, "w", encoding="utf-8") as f:
            f.write("GOT scePadReadState = RVA 0x%X; janelas em volta de cada uso (RVA)\n" % RVA_GOT_PAD)
            for r in alvos:
                f.write("\n=== uso em RVA 0x%X ===\n" % (r - base))
                for ins in desmontar(cliente, pid, r):
                    f.write(linha(ins, base) + "\n")
        reg["listagem_gravada"] = True
    reg["resultado"] = "ok"
    return reg


def chamadas_diretas(clientes, pid, regioes, alvo, aviso=print):
    """`call rel32` (E8) e `jmp rel32` (E9) das regioes cujo destino e `alvo`.

    A varredura de referencias do ps5debug so ve operandos de memoria relativos a RIP, nao
    chamadas diretas; por isso o codigo e lido para o PC (so leitura, varias conexoes) e
    procurado aqui. Cada bloco avanca LEITURA - SOBRA bytes para nao perder instrucao na emenda."""
    def achar(dados, a):
        for opcode, tipo in ((b"\xe8", "call"), (b"\xe9", "jmp")):
            p = dados.find(opcode)
            while p != -1:
                if p + 5 <= len(dados) and a + p + 5 + struct.unpack_from("<i", dados, p + 1)[0] == alvo:
                    yield a + p, tipo
                p = dados.find(opcode, p + 1)
    return varrer_codigo(clientes, pid, regioes, achar, SOBRA_BLOCO, aviso)


def procurar_padrao(clientes, pid, regioes, padrao, aviso=print):
    """Posicoes do codigo que casam com a expressao regular de bytes `padrao` (so leitura)."""
    regex = re.compile(padrao, re.DOTALL)

    def achar(dados, a):
        for m in regex.finditer(dados):
            yield a + m.start(), "padrao"
    return varrer_codigo(clientes, pid, regioes, achar, SOBRA_PADRAO, aviso)


SOBRA_PADRAO = 32                # um padrao de ate 32 bytes nao se perde na emenda


def varrer_codigo(clientes, pid, regioes, achar, sobra, aviso=print):
    """Le as regioes para o PC em blocos (varias conexoes, so leitura) e junta o que `achar` der."""
    passo = lib.LEITURA_MAXIMA - sobra
    blocos = [(a, m["fim"]) for m in regioes for a in range(m["inicio"], m["fim"], passo)]
    achados, falhas, feitos = {}, [0], [0]

    def parte(j):
        for i in range(j, len(blocos), len(clientes)):
            a, fim = blocos[i]
            try:
                dados = clientes[j].ler(pid, a, min(lib.LEITURA_MAXIMA, fim - a))
            except ErroPs5Debug:
                falhas[0] += 1
                continue
            for endereco, tipo in achar(dados, a):
                achados[endereco] = tipo
            feitos[0] += 1
            if feitos[0] % 400 == 0:
                aviso("  lido %d de %d blocos..." % (feitos[0], len(blocos)))

    with concurrent.futures.ThreadPoolExecutor(len(clientes)) as ex:
        list(ex.map(parte, range(len(clientes))))
    return sorted(achados.items()), falhas[0]


def executar_chamadas(clientes, pid, base, tamanho, desvio_rva, aviso=print, listagem=None, funcao=False):
    """Chamadas diretas ao desvio do GOT do controle ou, com `funcao`, a uma funcao do jogo
    (so aceita alvo alinhado em 16 que comece pelo prologo `push rbp; mov rbp, rsp`)."""
    mapas = clientes[0].mapas(pid)
    regioes = regioes_executaveis(mapas, base, tamanho)
    alvo = base + desvio_rva
    if funcao:
        if desvio_rva & 0xF or clientes[0].ler(pid, alvo, len(PROLOGO)) != PROLOGO:
            raise Recusa("RVA 0x%X nao parece inicio de funcao; nada varrido" % desvio_rva)
    else:
        got = base + RVA_GOT_PAD
        b = clientes[0].ler(pid, alvo, 6)
        if b[:2] != b"\xff\x25" or alvo + 6 + struct.unpack("<i", b[2:])[0] != got:
            raise Recusa("RVA 0x%X nao e o desvio curto do GOT do controle; nada varrido" % desvio_rva)
    reg = {"base": hex(base), "desvio_rva": hex(desvio_rva), "regioes_de_codigo": len(regioes)}
    aviso("lendo %d MB de codigo do jogo (so leitura) atras de chamadas ao desvio..." % (
        sum(m["fim"] - m["inicio"] for m in regioes) >> 20))
    achados, falhas = chamadas_diretas(clientes, pid, regioes, alvo, aviso)
    reg["falhas_de_leitura"] = falhas
    reg["chamadas"] = [{"rva": hex(e - base), "tipo": t} for e, t in achados]
    aviso("%d chamada(s) direta(s) ao desvio (%d bloco(s) ilegivel(is))" % (len(achados), falhas))
    if listagem is not None:
        with open(listagem, "w", encoding="utf-8") as f:
            f.write("chamadas diretas a %s (RVA 0x%X)\n" % (
                "funcao" if funcao else "desvio de scePadReadState", desvio_rva))
            for e, t in achados[:MAX_DETALHES]:
                f.write("\n=== %s em RVA 0x%X ===\n" % (t, e - base))
                for ins in desmontar(clientes[0], pid, e, antes=0x100, depois=0x200):
                    f.write(linha(ins, base) + "\n")
        reg["listagem_gravada"] = True
    reg["resultado"] = "ok" if falhas == 0 else "incompleto"
    return reg


MAX_PADRAO = 400                 # mais achados que isso: o padrao e generico demais


def executar_padrao(clientes, pid, base, tamanho, padrao_hex, aviso=print, listagem=None):
    """Procura no codigo do jogo uma sequencia de bytes ("C7 ?? D0 1B 00 00 02"; ?? = qualquer)."""
    partes = padrao_hex.replace(",", " ").split()
    if not 4 <= len(partes) <= SOBRA_PADRAO or any(not re.fullmatch(r"[0-9A-Fa-f]{2}|\?\?", x) for x in partes):
        raise Recusa("padrao invalido: de 4 a %d bytes em hex, '??' = qualquer byte" % SOBRA_PADRAO)
    padrao = b"".join(b"." if x == "??" else re.escape(bytes([int(x, 16)])) for x in partes)
    regioes = regioes_executaveis(clientes[0].mapas(pid), base, tamanho)
    aviso("lendo %d MB de codigo do jogo (so leitura) atras do padrao %s..." % (
        sum(m["fim"] - m["inicio"] for m in regioes) >> 20, " ".join(partes)))
    achados, falhas = procurar_padrao(clientes, pid, regioes, padrao, aviso)
    reg = {"base": hex(base), "padrao": " ".join(partes), "falhas_de_leitura": falhas,
           "achados": len(achados), "itens": []}
    for e, _ in achados[:MAX_PADRAO]:
        f = inicio_da_funcao(clientes[0], pid, e)
        reg["itens"].append({"rva": hex(e - base), "funcao_rva": hex(f - base) if f else None})
    aviso("%d achado(s) (%d bloco(s) ilegivel(is))" % (len(achados), falhas))
    if listagem is not None:
        with open(listagem, "w", encoding="utf-8") as f:
            f.write("padrao %s\n" % " ".join(partes))
            for (e, _), item in list(zip(achados, reg["itens"]))[:MAX_DETALHES * 2]:
                f.write("\n=== RVA 0x%X (funcao %s) ===\n" % (e - base, item["funcao_rva"]))
                for ins in desmontar(clientes[0], pid, e, antes=0x60, depois=0x60):
                    f.write(linha(ins, base) + "\n")
        reg["listagem_gravada"] = True
    reg["resultado"] = "ok" if falhas == 0 else "incompleto"
    return reg


PROLOGO = b"\x55\x48\x89\xe5"       # push rbp; mov rbp, rsp (o jogo usa quadro de pilha)


def inicio_da_funcao(cliente, pid, ref, alcance=0x1000):
    """Endereco da funcao que contem `ref`: o ultimo prologo alinhado em 16 antes dele (ou None)."""
    inicio = (ref - alcance) & ~0xF
    try:
        dados = cliente.ler(pid, inicio, ref - inicio)
    except ErroPs5Debug:
        return None
    for desl in range((len(dados) - len(PROLOGO)) & ~0xF, -1, -16):    # so posicoes alinhadas em 16
        if dados[desl:desl + len(PROLOGO)] == PROLOGO:
            return inicio + desl
    return None


def executar_dados(cliente, pid, base, tamanho, rvas, aviso=print, listagem=None):
    """Quem usa (por operando relativo a RIP) cada endereco de dado dado: so leitura."""
    mapas = cliente.mapas(pid)
    regioes = regioes_executaveis(mapas, base, tamanho)
    reg = {"base": hex(base), "alvos": {}, "falhas_na_varredura": 0}
    achados = {}
    for rva in rvas:
        refs, falhas = referencias(cliente, pid, regioes, base + rva)
        reg["falhas_na_varredura"] += falhas
        itens = []
        for r in refs[:MAX_ACHADOS_UTEIS]:
            ins = instrucao_em(cliente, pid, r)
            f = inicio_da_funcao(cliente, pid, r)
            itens.append({"rva": hex(r - base), "instrucao": ins.mnemonic if ins else "?",
                          "funcao_rva": hex(f - base) if f else None})
        achados[rva] = [(r, i["funcao_rva"]) for r, i in zip(refs, itens)]
        reg["alvos"][hex(rva)] = {"referencias": len(refs), "itens": itens}
        aviso("RVA 0x%X: %d referencia(s), funcoes: %s" % (
            rva, len(refs), sorted({i["funcao_rva"] for i in itens if i["funcao_rva"]})))
    if listagem is not None:
        with open(listagem, "w", encoding="utf-8") as f:
            for rva, lista in achados.items():
                f.write("\n##### usos de RVA 0x%X #####\n" % rva)
                for r, func in lista[:MAX_DETALHES]:
                    f.write("\n=== uso em RVA 0x%X (funcao %s) ===\n" % (r - base, func))
                    for ins in desmontar(cliente, pid, r, antes=0x40, depois=0x60):
                        f.write(linha(ins, base) + "\n")
        reg["listagem_gravada"] = True
    reg["resultado"] = "ok" if reg["falhas_na_varredura"] == 0 else "incompleto"
    return reg


TAMANHO_CODIGO_MAX = 0x4000


def listar_codigo(cliente, pid, base, rva, tamanho, listagem):
    """Le [rva, rva + tamanho) do codigo do jogo (so leitura) e grava a listagem desmontada."""
    if capstone is None:
        raise Recusa("capstone nao esta instalado; nao da para desmontar")
    if not 0 < tamanho <= TAMANHO_CODIGO_MAX:
        raise Recusa("tamanho de codigo invalido (maximo 0x%X)" % TAMANHO_CODIGO_MAX)
    inicio, dados = base + rva, b""
    while len(dados) < tamanho:
        dados += cliente.ler(pid, inicio + len(dados), min(lib.LEITURA_MAXIMA, tamanho - len(dados)))
    instrucoes = list(capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64).disasm(dados, inicio))
    with open(listagem, "w", encoding="utf-8") as f:
        f.write("codigo a partir de RVA 0x%X (%d bytes)\n" % (rva, tamanho))
        for ins in instrucoes:
            f.write(linha(ins, base) + "\n")
    return {"base": hex(base), "codigo_rva": hex(rva), "bytes": tamanho, "instrucoes": len(instrucoes),
            "listagem_gravada": True, "resultado": "ok"}


def principal(argv=None):
    p = argparse.ArgumentParser(description="Mapa so de leitura da entrada do controle no jogo")
    p.add_argument("--ps5", required=True, help="endereco do PS5 (nao e salvo)")
    p.add_argument("--codigo", help="RVA (hex): le e desmonta esse trecho do codigo (requer --listagem)")
    p.add_argument("--tamanho", default="0x800", help="bytes de codigo a ler com --codigo")
    p.add_argument("--dados", help="RVAs (hex, separados por virgula) de dados: acha o codigo que os usa")
    p.add_argument("--listagem", help="arquivo de texto (fora do projeto) para a listagem de codigo")
    p.add_argument("--desvio", help="RVA (hex) do desvio curto: procura chamadas diretas a ele, lendo "
                                    "o codigo do jogo para o PC (leva alguns minutos)")
    p.add_argument("--chamadores", help="RVA (hex) de uma funcao do jogo: procura call/jmp diretos a "
                                        "ela, lendo o codigo do jogo para o PC (so leitura, alguns minutos)")
    p.add_argument("--padrao", help="bytes em hex ('??' = qualquer) a procurar no codigo do jogo (so leitura)")
    a = p.parse_args(argv)
    registro = {"data": datetime.datetime.now().isoformat(timespec="seconds"), "somente_leitura": True}
    clientes = []
    try:
        varre = a.desvio or a.chamadores or a.padrao
        clientes = [ClienteLeitura.conectar(a.ps5, tempo=180.0) for _ in range(6 if varre else 1)]
        cliente = clientes[0]
        pid, _ = encontrar_jogo(cliente)
        base, tamanho = localizar_eboot(cliente.mapas(pid))
        if a.codigo:
            if not a.listagem:
                raise Recusa("--codigo precisa de --listagem (arquivo fora do projeto)")
            registro.update(listar_codigo(cliente, pid, base, int(a.codigo, 16), int(a.tamanho, 16),
                                          a.listagem))
        elif a.dados:
            registro.update(executar_dados(cliente, pid, base, tamanho,
                                           [int(x, 16) for x in a.dados.split(",")],
                                           listagem=a.listagem))
        elif a.desvio:
            registro.update(executar_chamadas(clientes, pid, base, tamanho, int(a.desvio, 16),
                                              listagem=a.listagem))
        elif a.chamadores:
            registro.update(executar_chamadas(clientes, pid, base, tamanho, int(a.chamadores, 16),
                                              listagem=a.listagem, funcao=True))
        elif a.padrao:
            registro.update(executar_padrao(clientes, pid, base, tamanho, a.padrao, listagem=a.listagem))
        else:
            registro.update(executar(cliente, pid, base, tamanho, listagem=a.listagem))
    except (Recusa, ErroPs5Debug, OSError) as erro:
        registro["resultado"], registro["motivo"] = "parou", str(erro)
    finally:
        for c in clientes:
            c.fechar()
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "mapa_entrada_pad_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(registro, f, indent=1, ensure_ascii=False)
    print("resultado=%s %s" % (registro["resultado"], registro.get("motivo", "")))
    for item in registro.get("referencias", [])[:30]:
        print("   uso em RVA %s (%s)" % (item["rva"], item["instrucao"]))
    for item in registro.get("itens", [])[:40] if a.padrao else []:
        print("   achado em RVA %s (funcao %s)" % (item["rva"], item["funcao_rva"]))
    for item in registro.get("chamadas", [])[:40]:
        print("   %s em RVA %s" % (item["tipo"], item["rva"]))
    print("Log:", nome)
    return 0 if registro["resultado"] == "ok" else 2


if __name__ == "__main__":
    sys.exit(principal())
