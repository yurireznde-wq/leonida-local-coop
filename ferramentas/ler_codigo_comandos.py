"""SO LEITURA: copia para um arquivo FORA do projeto trechos do codigo do jogo
(funcoes dos comandos de script) para estudo no PC.

Nao escreve, nao depura, nao aloca. O arquivo de saida contem codigo do jogo
(protegido): fica no scratchpad, nunca no projeto, nunca distribuido.
Formato: JSON {"base_rva": ..., "trechos": [[rva, hex], ...]}.
O endereco do PS5 e passado na hora e nunca gravado.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ps5debug_leitura import ClienteLeitura, LEITURA_MAXIMA  # noqa: E402
from sonda_leitura_p1 import Recusa, encontrar_jogo, localizar_eboot  # noqa: E402

# (rva inicial, tamanho): bloco dos comandos de tarefa + comandos de referencia
TRECHOS = (
    (0x6D00000, 0x60000),    # bloco TASK (644 comandos sem nome + 3 com nome)
    (0x6C7C1D0, 0x400),      # PLAYER_PED_ID e vizinhos (retorno de valor)
    (0x6B5D2E0, 0x800),      # GET_ENTITY_COORDS (argumentos e Vector3)
    (0x6B5FA60, 0x400),      # SET_ENTITY_HEADING (entidade + float)
)
MAXIMO_TOTAL = 0x80000


def ler_trechos(cliente, pid, base, trechos=TRECHOS):
    if sum(t for _, t in trechos) > MAXIMO_TOTAL:
        raise Recusa("leitura total grande demais")
    saida = []
    for rva, tamanho in trechos:
        dados = bytearray()
        for desl in range(0, tamanho, LEITURA_MAXIMA):
            n = min(LEITURA_MAXIMA, tamanho - desl)
            dados += cliente.ler(pid, base + rva + desl, n)
        saida.append([rva, bytes(dados).hex()])
    return saida


def principal(argv=None):
    p = argparse.ArgumentParser(description="Le codigo dos comandos (so leitura)")
    p.add_argument("--ps5", required=True, help="endereco atual; nao e gravado")
    p.add_argument("--saida", required=True, help="arquivo FORA do projeto")
    p.add_argument("--rva", action="append", type=lambda s: int(s, 16),
                   help="le so estes comandos (0x400 bytes cada), em vez do bloco padrao")
    a = p.parse_args(argv)
    projeto = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if os.path.abspath(a.saida).lower().startswith(projeto.lower()):
        p.error("a saida nao pode ficar dentro do projeto (codigo protegido)")
    c = ClienteLeitura.conectar(a.ps5, tempo=15.0)
    try:
        pid, _ = encontrar_jogo(c)
        base, _ = localizar_eboot(c.mapas(pid))
        trechos = ler_trechos(c, pid, base, tuple((r, 0x400) for r in a.rva) if a.rva else TRECHOS)
    finally:
        c.fechar()
    with open(a.saida, "w", encoding="utf-8") as f:
        json.dump({"trechos": trechos}, f)
    print("Lidos %d trechos, %d bytes -> %s" % (
        len(trechos), sum(len(h) // 2 for _, h in trechos), a.saida))
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
