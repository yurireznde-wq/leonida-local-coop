"""Comandos que a caixa de teste do modulo P2 (v6) pode chamar NO CLONE, e montagem dos argumentos.

Uso: com a sessao do instalador rodando, criar logs/PEDIDO_COMANDO.json, por exemplo
    {"rotulo": "teste 1", "rva": "0x6D1F820", "args": [{"o": 0, "t": "clone"}]}
O instalador valida aqui, grava o pedido na area do modulo e mostra o resultado.

Regras (seguranca): so RVAs desta lista; o 1o argumento (deslocamento 0) e SEMPRE o clone;
o P1 so pode aparecer como alvo (deslocamento >= 0x10); no maximo 0x80 bytes de argumentos.
TAREFAS: tratadores de comandos que criam uma tarefa (achados por leitura do codigo do jogo,
04/12/2026). tipo = tipo da tarefa no jogo; assinatura = deslocamentos lidos pelo tratador
(q = 8 bytes, i = int, f = float, b1 = byte, PED = handle conferido, VEC? = vetor). Nomes
sao desconhecidos ate testar.
"""
import json
import struct

TAREFAS = {
    0x6D03750: (0x1d, "0:q 8:q 10:PED 20:b1 28:i"),
    0x6D03980: (0xa6, "0:q 8:q 10:i 18:i 20:i 28:VEC? 38:PED 58:i"),
    0x6D05B80: (0x1d, "0:q 8:q 10:i 18:PED 28:b1 30:i"),
    0x6D062B0: (0x69, "0:q 8:q 10:i 18:i 20:i 28:i 30:VEC? 40:VEC? 50:i 58:f 60:i"),
    0x6D19BA0: (0xd, "0:q 8:q 10:PED 20:i"),
    0x6D19D80: (0x29, "0:q 8:q 10:i"),
    0x6D1A130: (0x70, "0:q 8:q 10:q 18:q 20:q 28:i"),
    0x6D1A570: (0x13, "0:q 8:q 10:q 18:q 20:q 28:i"),
    0x6D1A9C0: (0x1c, "0:q 8:q 10:i 18:VEC? 20:q 28:i"),
    0x6D1ABE0: (0x7a, "0:q"),
    0x6D1ACF0: (0x8a, "0:q 8:q 10:i"),
    0x6D1AF30: (0xa2, "0:q 8:q 10:q 18:q 20:VEC? 30:i 38:f 40:f 48:i"),
    0x6D1BC50: (0x21, "0:q 8:q 10:i 18:b1 2c:i"),
    0x6D1BF30: (0x15, "0:q 8:q 10:VEC? 20:i 28:i 30:i 38:i"),
    0x6D1C5F0: (0x5, "0:q 8:q 10:PED 20:i"),
    0x6D1C920: (0x3a, "0:q 8:q 10:PED"),
    0x6D1CAF0: (0x5c, "0:q"),
    0x6D1CBF0: (0x61, "0:q 8:q 10:i 18:PED 28:i 30:i"),
    0x6D1D4D0: (0x1b, "0:q 8:q 10:q"),
    0x6D1D8D0: (0xf7, "0:q 8:q 10:PED"),
    0x6D1DE10: (0xc, "0:q 8:q 10:VEC?"),
    0x6D1E050: (0x11, "0:q 8:q 10:i 18:VEC? 28:i 30:i 64:b1 68:i 8a:b1 d0:i"),
    0x6D1E9F0: (0x37, "0:q 8:q 10:VEC? 20:i 28:q"),
    0x6D1EC00: (0x63, "0:q 8:q 10:PED 14:i 15:b1 20:VEC? 30:q 40:q 9c:i"),
    0x6D1F820: (0x4, "0:q 8:q"),
    0x6D1F920: (0xc7, "0:q 8:q 10:q 20:q 28:q 90:q"),
    0x6D20500: (0x28, "0:q 8:q 10:q 18:q 28:q 30:b1 48:i 90:q 9c:i"),
    0x6D21550: (0x37, "0:q 8:q 10:PED 20:VEC? 30:i 38:q"),
    0x6D21760: (0x3b, "0:q 8:q 10:f 18:VEC? 28:i 30:i"),
    0x6D219A0: (0x57, "0:q 8:q 10:PED 20:i 28:f 30:f"),
    0x6D21CF0: (0x71, "0:q 8:q 10:i 18:i 20:q"),
    0x6D22010: (0x91, "0:q 8:q 10:q 18:q 20:i 28:f 9c:i"),
    0x6D221F0: (0xab, "0:q 8:q 10:i 18:i"),
    0x6D22410: (0xb4, "0:q 8:q 10:i"),
    0x6D22530: (0xfe, "0:q 8:q 10:f"),
    0x6D232E0: (0x20, "0:q 8:q 10:PED 20:i 28:f 30:f 38:f"),
    0x6D238F0: (0x6a, "0:q 8:q 10:PED 20:i 28:i 30:i 38:i 40:i 48:i 88:b1"),
    0x6D242B0: (0x6c, "0:q 8:q 10:q 30:b1"),
    0x6D24AE0: (0xae, "0:q 8:q 10:PED 20:i 28:f"),
    0x6D24E20: (0xc4, "0:q 8:q 10:i 18:i"),
    0x6D25470: (0xc9, "0:q 8:q 10:PED"),
    0x6D25AF0: (0x37, "0:q 8:q 10:VEC? 20:VEC? 30:i 38:q"),
    0x6D25C00: (0x39, "0:q 8:q 10:f 18:VEC? 28:f 30:f"),
    0x6D26620: (0xa3, "0:q 8:q"),
    0x6D26760: (0xcb, "0:q 8:q 10:VEC? 20:i"),
    0x6D26980: (0xf8, "0:q 8:q 10:VEC? 20:f 28:f 30:f 38:i"),
    0x6D290D0: (0xc8, "0:q 8:q 10:VEC?"),
    0x6D29210: (0xda, "0:q 8:q 10:PED 20:f"),
    0x6D29CD0: (0x2, "0:q 8:q 10:f 18:i"),
    0x6D2A0D0: (0x2e, "0:q 8:PED 10:q 84:i"),
    0x6D2A6E0: (0x70, "0:q 8:q 10:VEC? 20:PED"),
    0x6D2AA50: (0xa0, "0:q 8:q 10:q 38:PED"),
    0x6D2AD50: (0xa1, "0:q 8:q 10:f"),
    0x6D2AF80: (0xad, "0:q 8:q 10:PED 20:f 28:f"),
    0x6D2B2E0: (0xc5, "0:q 8:q 10:i 20:i 28:q"),
    0x6D2B650: (0xd5, "0:q 8:q 10:q 18:q 20:i 28:f"),
    0x6D2B830: (0xf9, "0:q 8:q 10:i 18:f 20:f 28:i"),
    0x6D2BA20: (0xfc, "0:q 8:q 10:f 18:i"),
    0x6D2CD40: (0x19, "0:q 8:q 10:q 78:q 9c:i"),
    0x6D2D190: (0x74, "0:q 8:q 10:PED 18:q 20:q 28:i 30:VEC? 40:i 44:i 48:i 4c:f 50:b1 54:i 58:b1 59:b1 5a:b1 5b:b1 5c:b1 5d:b1 60:f 64:VEC? 70:VEC? 80:VEC? 88:VEC? 90:f 98:i a0:i a8:f b0:f b8:f c0:f c8:f cc:q d4:b1 d8:VEC? e8:i ec:q f4:b1 f8:VEC?"),
    0x6D2D8B0: (0x8d, "0:q 8:q 10:i 80:q d0:i"),
    0x6D2DBC0: (0x32, "0:q 8:q 10:VEC? 20:i"),
    0x6D2DDA0: (0xb9, "0:q 8:q 10:i 18:q"),
    0x6D2DFE0: (0xfb, "0:q 8:q 10:f 18:i"),
    0x6D2E340: (0xfd, "0:q 8:q 10:q 18:f 20:i 28:i"),
    0x6D2E690: (0xd9, "0:q 8:q 10:VEC? 20:f"),
    0x6D2EA60: (0x48, "0:q 8:q 10:i 18:i 20:q"),
    0x6D2EDA0: (0x4c, "0:q 8:q 10:PED 20:i 28:f 30:f 38:f 40:i"),
    0x6D2F1F0: (0xac, "0:q 8:q 10:VEC? 20:f 28:f"),
    0x6D2FC10: (0x31, "0:PED 4:i b:b1 e:b1 10:PED 20:i 28:q"),
    0x6D30780: (0x37, "0:q 8:q 10:VEC? 20:i 28:q 30:f 38:i 40:q 48:q"),
    0x6D308A0: (0x4e, "0:q 8:q 10:VEC? 20:f 24:i 28:i 2c:f 30:f 34:VEC? 50:VEC?"),
    0x6D30FF0: (0x51, "0:q 8:q 10:VEC? 20:f 28:q 30:q 40:i 48:f"),
    0x6D31290: (0x6b, "0:q 8:q 10:VEC? 28:i"),
    0x6D315F0: (0xf9, "0:q 8:q 10:i 18:f 20:f 28:i"),
    0x6D32080: (0xaa, "0:q 8:q 10:q"),
    0x6D32350: (0x15, "0:q 8:q 10:VEC? 20:f 28:i 30:i 38:b1 40:i 48:f"),
    0x6D32500: (0x37, "0:q 8:q 10:PED 20:i 28:VEC? 38:q 40:f 48:i 50:q 58:q"),
    0x6D32790: (0x4c, "0:q 8:q 10:PED 20:i 28:f 30:f 38:i 40:f 48:i"),
    0x6D32E80: (0xaf, "0:q 8:q 10:i"),
    0x6D339D0: (0xbb, "0:q 8:q 10:VEC? 20:i"),
    0x6D355B0: (0x18, "0:q 8:q 10:PED 20:i"),
    0x6D35780: (0x90, "0:q 8:q 10:q 48:i"),
    0x6D36F40: (0x37, "0:q 8:q 10:VEC? 20:i 28:VEC? 38:q 40:f 48:i 50:q 58:q"),
    0x6D37080: (0x40, "0:q 8:q 10:q 18:q 20:q 28:i"),
    0x6D37DF0: (0x5e, "0:q 8:q 10:f 18:f 20:i"),
    0x6D38300: (0xa7, "0:q 8:q 10:PED 20:f 28:f 30:f"),
    0x6D38480: (0xbd, "0:q 8:q 10:f 18:f 20:b1"),
    0x6D39420: (0x16, "0:q 8:q 10:PED"),
    0x6D39650: (0x41, "0:q 8:q 10:VEC? 20:f 24:i 28:f 2c:f"),
    0x6D39F70: (0xbe, "0:q 8:q 10:i 18:i 20:i 28:i"),
    0x6D3C070: (0x44, "0:q 8:q 10:PED 20:VEC? 30:f 38:i 40:f 58:i 68:i"),
    0x6D3C7E0: (0x8d, "0:q 8:q 10:i 18:f 20:f 80:q"),
    0x6D3C990: (0xaa, "0:q 8:q 10:VEC? 20:f 30:b32 4c:b32 70:b32 90:b32 9c:b32 c0:q c4:i c8:b1 ca:i d0:i d4:q dc:b1 e0:q"),
    0x6D3E140: (0x97, "0:q 8:q 10:q 28:q 38:q"),
    0x6D3EC20: (0x9d, "0:q 8:q 10:VEC? 20:i 28:i 48:i 58:i"),
    0x6D3ED30: (0x9f, "0:q 30:b1"),
    0x6D3EE10: (0xc0, "0:q 8:q 10:VEC? 20:f 28:i 30:i 38:i 40:i 48:i"),
    0x6D41C60: (0x4c, "0:q 8:q 10:PED 20:i 28:i 30:f 38:f 40:i 48:f 50:i"),
    0x6D42330: (0x5f, "0:q 8:q 10:i 18:VEC? 28:f 30:f 38:i"),
    0x6D425B0: (0xb0, "0:q 8:q 10:PED 20:i"),
    0x6D43A30: (0x32, "0:q 8:q 10:VEC? 20:i"),
    0x6D43C00: (0x103, "0:q 8:q"),
    0x6D43E20: (0x9f, "0:q"),
    0x6D43EF0: (0xb6, "0:q 8:q 10:q 20:q 28:i 30:i 38:f 40:i"),
    0x6D45220: (0x5f, "0:q 8:q 10:VEC? 20:f 28:f 30:i"),
    0x6D46440: (0x8e, "0:q 8:q 10:i 18:i 20:i 80:q"),
    0x6D46620: (0xb5, "0:q 8:q c:i 10:i 18:VEC? 28:f 30:i 38:i 40:i 48:i 50:f 58:i 68:i d0:i"),
    0x6D46D60: (0xc0, "0:q 8:q 10:VEC? 20:f 28:i 30:i 38:i 40:i 48:i"),
    0x6D477A0: (0x52, "0:q 8:q 10:VEC? 20:f 28:q 30:q 40:i 48:f 50:f 58:f 60:i 68:f"),
    0x6D48000: (0xbf, "0:q 8:q 10:VEC? 20:f 28:i 30:i 38:i 40:i"),
    0x6D4A950: (0x4c, "0:q 8:q 10:PED 20:PED 30:i 38:i 40:f 48:f 50:i"),
    0x6D4B050: (0xa8, "0:q 8:q 10:i"),
    0x6D4BD10: (0x4f, "0:q 8:q 10:PED 20:VEC? 30:f 38:i 40:i"),
    0x6D4C060: (0x9e, "0:q 8:q 10:q 18:q 20:q 28:q 30:VEC? 40:VEC? 50:i 58:i 78:i 88:i"),
    0x6D4F050: (0x50, "0:q 8:q 10:VEC? 20:VEC? 30:f 38:f 40:i 48:i 50:i"),
    0x6D516A0: (0x58, "0:q 8:q 10:PED 20:VEC? 30:f 38:f 40:i 48:i 50:i"),
    0x6D51DF0: (0x53, "0:q 8:q 10:VEC? 20:f 28:q 30:q 40:i 48:f 50:f 58:f 60:i 68:f 70:f 78:q"),
}

EXTRAS = {
    0x6AF1830: "SET_PED_INTO_VEHICLE (ped, veiculo, banco) - codigo lido, validado no PS5",
    0x6D2E960: "CLEAR_PED_TASKS_IMMEDIATELY? (palpite da lista do Vice; nao e tarefa)",
}

PERIGOSOS = {
    0x6D1ABE0: "travou o jogo (painel #8, so o clone como argumento; relato do usuario 04/12/2026 15:31)",
    0x6D1CAF0: "travou o jogo (painel #15, so o clone como argumento; relato do usuario 04/12/2026 15:45)",
    0x6D1D4D0: "travou o jogo (painel #16, so o clone; sessao 15:50 parou ao entregar 1 pedido; usuario: '[frase omitida]')",
    # precaucao (nao testados): o painel mandaria SO o clone, como no #8/#15/#16, que travaram.
    # (os que ja foram mandados so com o clone sem travar ficam liberados: 0x6D1F820, 0x6D26620, 0x6D43C00, 0x6D2E960)
    0x6D43E20: "bloqueado por precaucao: mesma forma do #8/#15/#16, que travaram o jogo",
    0x6D1F920: "bloqueado por precaucao: mesma forma do #8/#15/#16, que travaram o jogo",
    0x6D2CD40: "bloqueado por precaucao: mesma forma do #8/#15/#16, que travaram o jogo",
    0x6D32080: "bloqueado por precaucao: mesma forma do #8/#15/#16, que travaram o jogo",
    0x6D3E140: "bloqueado por precaucao: mesma forma do #8/#15/#16, que travaram o jogo",
}
PERIGOSOS[0x6D1E9F0] = ("travou o jogo (painel #20; ultimo pedido entregue antes de o jogo fechar as 15:53, "
                        "visto no log; deixa 28:q como zero)")
PERIGOSOS[0x6D39F70] = "travou o jogo (painel #85, 4 ints 5000; relato do usuario 04/12/2026 15:59 '[frase omitida]')"
PERIGOSOS[0x6D3ED30] = ("travou o jogo (painel #91, assinatura '0:q 30:b1' sem 8:q como #8/#15; "
                        "ultimo enviado no log e relato do usuario 04/12/2026 16:07 '[frase omitida]')")
SO_CLONE_SEM_TRAVAR = {0x6D1F820, 0x6D26620, 0x6D43C00, 0x6D2E960}
# mandados com valores 'q' (8 bytes, talvez ponteiro) como zero e o jogo NAO caiu (painel #5, #6, #10)
Q_ZERO_SEM_TRAVAR = {0x6D1A130, 0x6D1A570, 0x6D1AF30}
RISCO_Q_ZERO = ("bloqueado por precaucao: deixa um valor de 8 bytes (talvez ponteiro) como zero, "
                "como o #16 e o #20, que travaram")


def q_soltos(assinatura, args):
    """deslocamentos 'q' (>= 0x10) da assinatura que os argumentos nao preenchem (vao como zero)."""
    tam = {"clone": 16, "p1": 16, "carro_p1": 16, "carro_clone": 16, "vec_rel": 12, "vec": 12,
           "i": 4, "f": 4, "b": 1, "q": 8}
    cheios = set()
    for a in args:
        cheios.update(range(a["o"], a["o"] + tam[a["t"]]))
    saida = []
    for s in assinatura.split():
        o, t = s.split(":")
        o = int(o, 16)
        if t == "q" and o >= 0x10 and o not in cheios:
            saida.append(o)
    return saida

PERMITIDOS = (set(TAREFAS) | set(EXTRAS)) - set(PERIGOSOS)
TAM_ARGS = 0x80
HANDLES = {"clone": 1, "p1": 2, "carro_p1": 3, "carro_clone": 4}


class PedidoInvalido(ValueError):
    pass


def _num(v):
    return int(v, 0) if isinstance(v, str) else int(v)


def montar(pedido, pos_clone):
    """pedido (dict do JSON) -> (rva, n, preencher, args[0x80]). pos_clone = (x, y, z) atual."""
    try:
        rva = _num(pedido["rva"])
        itens = list(pedido["args"])
    except (KeyError, TypeError, ValueError) as exc:
        raise PedidoInvalido("pedido sem rva/args: %s" % exc)
    if rva not in PERMITIDOS:
        raise PedidoInvalido("comando 0x%X fora da lista permitida" % rva)
    args = bytearray(TAM_ARGS)
    preencher, fim, tem_clone = [], 8, False
    for it in itens:
        o, t, v = _num(it["o"]), it["t"], it.get("v")
        tam = {"i": 4, "f": 4, "b": 1, "q": 8, "vec": 12, "vec_rel": 12}.get(t, 16 if t in HANDLES else 0)
        if not tam or o < 0 or o + tam > TAM_ARGS:
            raise PedidoInvalido("argumento invalido: %r" % (it,))
        if t in HANDLES:
            if o % 8:
                raise PedidoInvalido("handle fora do alinhamento: %r" % (it,))
            if o == 0 and t != "clone":
                raise PedidoInvalido("o 1o argumento tem de ser o clone")
            if t == "p1" and o < 0x10:
                raise PedidoInvalido("P1 so como alvo")
            tem_clone |= (o == 0 and t == "clone")
            preencher.append((HANDLES[t] << 4) | (o // 8))
        elif t == "i":
            struct.pack_into("<i", args, o, _num(v))
        elif t == "f":
            struct.pack_into("<f", args, o, float(v))
        elif t == "b":
            args[o] = _num(v) & 0xFF
        elif t == "q":
            struct.pack_into("<Q", args, o, _num(v) & 0xFFFFFFFFFFFFFFFF)
        elif t == "vec":
            struct.pack_into("<3f", args, o, *map(float, v))
        else:
            struct.pack_into("<3f", args, o, *(p + float(d) for p, d in zip(pos_clone, v)))
        fim = max(fim, o + tam)
    if not tem_clone:
        raise PedidoInvalido("falta o clone no deslocamento 0")
    if len(preencher) > 4:
        raise PedidoInvalido("no maximo 4 handles")
    n = _num(pedido.get("n", (fim + 7) // 8))
    if not 1 <= n <= 16:
        raise PedidoInvalido("n 1..16")
    pre = sum(b << (8 * k) for k, b in enumerate(preencher))
    return rva, n, pre, bytes(args)


def args_padrao(assinatura):
    """argumentos de partida para o painel: clone no 0, P1 como alvo, ponto 3 m ao lado, 5 s, 2.0."""
    tam = {"clone": 16, "p1": 16, "vec_rel": 12, "i": 4, "f": 4, "b": 1}
    itens = [{"o": 0, "t": "clone"}]
    for s in assinatura.split():
        o, t = s.split(":")
        o = int(o, 16)
        if o < 0x10:
            continue
        if t == "PED" and o % 8 == 0 and o + 16 <= TAM_ARGS:
            itens.append({"o": o, "t": "p1"})
        elif t == "VEC?" and o + 12 <= TAM_ARGS:
            itens.append({"o": o, "t": "vec_rel", "v": [3, 3, 0]})
        elif t == "i" and o + 4 <= TAM_ARGS:
            itens.append({"o": o, "t": "i", "v": 5000})
        elif t == "f" and o + 4 <= TAM_ARGS:
            itens.append({"o": o, "t": "f", "v": 2.0})
        elif t == "b1" and o < TAM_ARGS:
            itens.append({"o": o, "t": "b", "v": 1})
    saida, fim = [], 0
    for it in sorted(itens, key=lambda x: x["o"]):
        if it["o"] >= fim:
            saida.append(it)
            fim = it["o"] + tam[it["t"]]
    handles = [x for x in saida if x["t"] in HANDLES]
    return [x for x in saida if x["t"] not in HANDLES or x in handles[:4]]


def lista_painel():
    """todos os comandos que recebem o clone como 1o argumento, com argumentos de partida."""
    itens = []
    for rva, (tipo, assin) in sorted(TAREFAS.items()):
        if assin.split()[0] != "0:q" or "8:PED" in assin or " 4:" in " " + assin:
            continue
        it = {"rva": "0x%X" % rva, "tipo": "0x%X" % tipo, "args": args_padrao(assin)}
        if rva in PERIGOSOS:
            it["bloqueado"] = PERIGOSOS[rva]
        elif rva not in Q_ZERO_SEM_TRAVAR and q_soltos(assin, it["args"]):
            it["bloqueado"] = RISCO_Q_ZERO
        itens.append(it)
    itens.append({"rva": "0x6D2E960", "tipo": "-", "args": [{"o": 0, "t": "clone"}]})
    return itens


def ler_arquivo(caminho):
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)
