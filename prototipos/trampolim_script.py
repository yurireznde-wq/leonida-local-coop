"""Gera SOMENTE no PC um esboco de trampoline de contagem para o dispatcher.

Nao aloca memoria, nao conecta ao PS5 e nao instala patch. Recusa instrucoes
desconhecidas ou salto fora do alcance. A instalacao atomica, protecao de pagina,
estado de todas as threads e rollback ainda nao estao resolvidos.
"""
import struct

from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import X86_OP_IMM, X86_OP_MEM, X86_REG_RIP


class Recusa(Exception):
    pass


def _rel32(origem_seguinte, destino):
    deslocamento = destino - origem_seguinte
    if not -(1 << 31) <= deslocamento < (1 << 31):
        raise Recusa("salto relativo fora de 2 GiB")
    return struct.pack("<i", deslocamento)


def montar(endereco_site, originais, endereco_trampolim, endereco_contador):
    """Retorna (patch de 11 bytes, trampoline, alvo do cmp) ou recusa.

    `originais` sao os 11 bytes lidos do processo: call r12 (3) e
    cmp qword ptr [rip+disp32], 0 (8). Nunca usar enderecos de outro boot.
    """
    if len(originais) != 11 or any(x <= 0 or x >= 1 << 64 for x in
                                 (endereco_site, endereco_trampolim, endereco_contador)):
        raise Recusa("enderecos ou tamanho dos bytes originais invalidos")
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    md.detail = True
    instrucoes = list(md.disasm(originais, endereco_site))
    if len(instrucoes) != 2:
        raise Recusa("o ponto nao contem exatamente duas instrucoes")
    chamada, comparacao = instrucoes
    if (chamada.mnemonic != "call" or chamada.op_str != "r12" or chamada.size != 3 or
            comparacao.mnemonic != "cmp" or comparacao.size != 8 or
            len(comparacao.operands) != 2 or
            comparacao.operands[0].type != X86_OP_MEM or
            comparacao.operands[0].mem.base != X86_REG_RIP or
            comparacao.operands[1].type != X86_OP_IMM or
            comparacao.operands[1].imm != 0):
        raise Recusa("instrucoes inesperadas; nao gerar patch")
    alvo_comparacao = (comparacao.address + comparacao.size +
                       comparacao.operands[0].mem.disp)
    if alvo_comparacao <= 0:
        raise Recusa("alvo da comparacao invalido")

    # Preserva flags e RAX durante a contagem. Depois chama a funcao original
    # em r12, refaz a comparacao sem perder seu resultado e salta ao `je`.
    codigo = bytearray(b"\x9c\x50\x48\xb8")                     # pushfq; push rax; movabs rax
    codigo += struct.pack("<Q", endereco_contador)
    codigo += b"\xf0\x48\xff\x00\x58\x9d"                # lock inc [rax]; pop rax; popfq
    codigo += originais[:3]                                         # call r12
    codigo += b"\x50\x48\xb8" + struct.pack("<Q", alvo_comparacao)
    codigo += b"\x48\x83\x38\x00\x58"                    # cmp qword [rax],0; pop rax
    fim = endereco_site + len(originais)                           # primeira instrucao preservada
    codigo += b"\xe9" + _rel32(endereco_trampolim + len(codigo) + 5, fim)
    faixas = ((endereco_site, endereco_site + len(originais)),
              (endereco_trampolim, endereco_trampolim + len(codigo)),
              (endereco_contador, endereco_contador + 8))
    if any(inicio >= 1 << 64 or fim_faixa > 1 << 64 for inicio, fim_faixa in faixas):
        raise Recusa("endereco fora do espaco de 64 bits")
    if any(a[0] < b[1] and b[0] < a[1]
           for i, a in enumerate(faixas) for b in faixas[i + 1:]):
        raise Recusa("site, trampolim e contador nao podem se sobrepor")
    patch = b"\xe9" + _rel32(endereco_site + 5, endereco_trampolim) + b"\x90" * 6
    return patch, bytes(codigo), alvo_comparacao




def montar_antes_da_chamada(endereco_site, originais, endereco_trampolim, endereco_contador):
    """Esboco no PC: desvia as 2 instrucoes ANTES de call r12, sem instalar.

    O site esperado e RVA F954C5, 15 bytes. O retorno e F954D4, deixando
    call r12 e a comparacao seguinte intactos. Exige bytes ao vivo do boot.
    """
    enderecos = (endereco_site, endereco_trampolim, endereco_contador)
    if len(originais) != 15 or any(x <= 0 or x >= 1 << 64 for x in enderecos):
        raise Recusa("enderecos ou bytes originais invalidos")
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    instrucoes = list(md.disasm(originais, endereco_site))
    esperado = (("movsxd", "rcx, dword ptr [rax - 0x4f0]", 7),
                ("mov", "dword ptr [rax + rcx*8 - 0x8f4], r13d", 8))
    if tuple((i.mnemonic, i.op_str, i.size) for i in instrucoes) != esperado:
        raise Recusa("instrucoes anteriores a chamada nao conferem")
    codigo = bytearray(b"\x9c\x50\x48\xb8")
    codigo += struct.pack("<Q", endereco_contador)
    codigo += b"\xf0\x48\xff\x00\x58\x9d"  # lock inc [rax], restaurar rax e flags
    codigo += originais                          # duas instrucoes comuns, sem RIP relativo
    volta = endereco_site + len(originais)       # call r12 original em F954D4
    codigo += b"\xe9" + _rel32(endereco_trampolim + len(codigo) + 5, volta)
    faixas = ((endereco_site, volta),
              (endereco_trampolim, endereco_trampolim + len(codigo)),
              (endereco_contador, endereco_contador + 8))
    if any(a >= 1 << 64 or b > 1 << 64 for a, b in faixas):
        raise Recusa("faixa fora de 64 bits")
    if any(a[0] < b[1] and b[0] < a[1]
           for i, a in enumerate(faixas) for b in faixas[i + 1:]):
        raise Recusa("site, trampolim e contador nao podem se sobrepor")
    patch = b"\xe9" + _rel32(endereco_site + 5, endereco_trampolim) + b"\x90" * 10
    return patch, bytes(codigo)
