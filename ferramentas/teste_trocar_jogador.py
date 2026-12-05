"""Teste UNICO: trocar por poucos segundos QUEM comanda o P1 (GTA VI 01.002.001).

Hipotese (REGISTRO_PS5.md, 03/12/2026 19:05): o inteiro global em RVA 0xAAE8FC0 e o indice do
jogador logico que comanda o personagem (0 = controle 1, o DualSense 1). Trocar para 1 faria o
DualSense 2 comandar o P1. Sem --escrever e ENSAIO: so confere e le. Com --escrever, depois das
conferencias e de uma contagem regressiva, grava 1 (4 bytes), observa por --duracao s e VOLTA a 0
(so se o valor ainda for o nosso). Escreve no maximo 2 vezes. Nao salve o jogo durante o teste.

Antes de escrever confere: valor atual = 0; regiao gravavel; controle 1 conectado e aberto;
objeto de jogador 1 apontando para o controle 1. Durante o teste mede, so lendo: se o jogo desfez
a troca, os inteiros do analogico dos jogadores 0 e 1 e quanto o P1 se deslocou.
Uso: py ferramentas/teste_trocar_jogador.py --ps5 ENDERECO [--escrever] [--duracao 12] [--espera 10]
"""
import argparse
import datetime
import json
import math
import os
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ps5debug_escrita_posicao import ClienteEscritaInteiro, EscritaIncerta  # noqa: E402
from ps5debug_leitura import ClienteLeitura, ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import RVA_PED_JOGADOR, Recusa, encontrar_jogo, localizar_eboot  # noqa: E402

RVA_INDICE_JOGADOR = 0xAAE8FC0
RVA_CONTROLE_1 = 0xE063BF0          # objeto do controle 1 (o DualSense 2)
RVA_JOGADOR_0 = 0xC373810           # objetos de jogador, de 0x338 em 0x338
PASSO_JOGADOR = 0x338
DESLOC_INTEIROS = 0x254
DESLOC_INDICE_CONTROLE = 0x250
DESLOC_HANDLE = 0x5B0
DESLOC_FLAGS = 0x45C
DESLOC_POSICAO_PED = 0x70
VALOR_TESTE = 1
PERIODO_S = 0.25
DURACAO_MIN, DURACAO_MAX = 5.0, 20.0
ESPERA_MAX = 30.0


def regiao_gravavel(mapas, endereco):
    return any(m["inicio"] <= endereco < m["fim"] and m["prot"] & 2 for m in mapas)


def ler_int(cliente, pid, endereco):
    return struct.unpack("<i", cliente.ler(pid, endereco, 4))[0]


def ler_estado(cliente, pid, base):
    """Indice atual, inteiros dos jogadores 0 e 1 e posicao do P1 (so leitura)."""
    indice = ler_int(cliente, pid, base + RVA_INDICE_JOGADOR)
    dados = cliente.ler(pid, base + RVA_JOGADOR_0 + DESLOC_INTEIROS, PASSO_JOGADOR + 16)
    j0 = struct.unpack_from("<4i", dados, 0)
    j1 = struct.unpack_from("<4i", dados, PASSO_JOGADOR)
    ped = struct.unpack("<Q", cliente.ler(pid, base + RVA_PED_JOGADOR, 8))[0]
    pos = struct.unpack("<3f", cliente.ler(pid, ped + DESLOC_POSICAO_PED, 12)) if ped else None
    return {"indice": indice, "j0": j0, "j1": j1, "pos": pos}


def conferir(cliente, pid, base, mapas, reg):
    endereco = base + RVA_INDICE_JOGADOR
    if not regiao_gravavel(mapas, endereco):
        raise Recusa("a variavel nao esta em regiao gravavel; nada escrito")
    atual = ler_int(cliente, pid, endereco)
    reg["valor_original"] = atual
    if atual != 0:
        raise Recusa("o indice vale %d, e nao 0; nada escrito" % atual)
    ctl = base + RVA_CONTROLE_1
    handle = ler_int(cliente, pid, ctl + DESLOC_HANDLE)
    flags = tuple(cliente.ler(pid, ctl + DESLOC_FLAGS, 3))
    if handle < 0 or flags != (1, 1, 1):
        raise Recusa("o controle 1 (DualSense 2) nao esta aberto e conectado no jogo; nada escrito")
    j1 = base + RVA_JOGADOR_0 + PASSO_JOGADOR + DESLOC_INDICE_CONTROLE
    if ler_int(cliente, pid, j1) != 1:
        raise Recusa("o objeto de jogador 1 nao aponta para o controle 1; nada escrito")
    return endereco


def executar(cliente, pid, base, escrever, duracao=12.0, espera=10.0, dormir=time.sleep,
             relogio=time.monotonic, aviso=print, reg=None):
    reg = {} if reg is None else reg
    reg.update({"escrever": escrever, "escritas": []})
    if not DURACAO_MIN <= duracao <= DURACAO_MAX:
        raise Recusa("duracao deve ficar entre %g e %g s" % (DURACAO_MIN, DURACAO_MAX))
    if not 0 <= espera <= ESPERA_MAX:
        raise Recusa("espera deve ficar entre 0 e %g s" % ESPERA_MAX)
    mapas = cliente.mapas(pid)
    endereco = conferir(cliente, pid, base, mapas, reg)
    aviso("conferencias ok: indice = 0, controle 1 conectado, jogador 1 aponta para o controle 1")
    if not escrever:
        reg["resultado"] = "ensaio_sem_escrita"
        return reg

    aviso("ESCREVENDO em %.0f s: pegue o DualSense 2 e mexa o analogico esquerdo dele." % espera)
    dormir(espera)
    if ler_int(cliente, pid, endereco) != 0:                 # nada mudou durante a contagem?
        raise Recusa("o indice mudou durante a contagem; nada escrito")
    cliente.liberar(pid, endereco)
    inicio_estado = ler_estado(cliente, pid, base)
    escreveu = False
    amostras = []
    try:
        try:
            cliente.escrever_int(pid, endereco, VALOR_TESTE)
            reg["escritas"].append({"tipo": "trocar", "confirmada": True})
        except EscritaIncerta as erro:
            reg["escritas"].append({"tipo": "trocar", "confirmada": False, "erro": str(erro)})
        escreveu = True
        aviso("indice = 1 agora; observando por %.0f s..." % duracao)
        inicio = relogio()
        while relogio() - inicio < duracao:
            amostras.append(ler_estado(cliente, pid, base))
            dormir(PERIODO_S)
    finally:
        if escreveu:
            atual = ler_int(cliente, pid, endereco)
            if atual == VALOR_TESTE:
                try:
                    cliente.escrever_int(pid, endereco, 0)
                    reg["escritas"].append({"tipo": "voltar", "confirmada": True})
                except (EscritaIncerta, ErroPs5Debug) as erro:
                    reg["escritas"].append({"tipo": "voltar", "confirmada": False, "erro": str(erro)})
                reg["restauracao"] = "restaurado" if ler_int(cliente, pid, endereco) == 0 else "INCERTA"
            else:
                reg["restauracao"] = "desnecessaria_o_jogo_mudou_o_valor_para_%d" % atual
    reg["amostras"] = len(amostras)
    reg["indice_se_manteve"] = all(a["indice"] == VALOR_TESTE for a in amostras)
    reg["jogador0_inteiros_max_abs"] = max((abs(v) for a in amostras for v in a["j0"]), default=0)
    reg["jogador1_inteiros_max_abs"] = max((abs(v) for a in amostras for v in a["j1"]), default=0)
    posicoes = [a["pos"] for a in amostras if a["pos"]]
    p0 = inicio_estado["pos"]
    reg["p1_deslocamento_max_m"] = round(max((math.dist(p, p0) for p in posicoes), default=0.0), 2) if p0 else None
    reg["resultado"] = "incerto" if reg.get("restauracao") == "INCERTA" else "concluido"
    return reg


def restaurar(cliente, pid, base):
    """Emergencia: se o indice ainda vale 1 (o nosso), volta a 0 (uma escrita, conferida)."""
    endereco = base + RVA_INDICE_JOGADOR
    atual = ler_int(cliente, pid, endereco)
    if atual != VALOR_TESTE:
        return {"resultado": "nada_a_fazer", "valor_atual": atual}
    cliente.liberar(pid, endereco)
    try:
        cliente.escrever_int(pid, endereco, 0)
    except EscritaIncerta:
        pass
    final = ler_int(cliente, pid, endereco)
    return {"resultado": "restaurado" if final == 0 else "INCERTA", "valor_atual": final}


def principal(argv=None):
    p = argparse.ArgumentParser(description="Teste unico: trocar quem comanda o P1 por poucos segundos")
    p.add_argument("--ps5", required=True, help="endereco do PS5 (nao e salvo)")
    p.add_argument("--voltar-a-zero", action="store_true", help="emergencia: volta o indice a 0 se ainda for 1")
    p.add_argument("--escrever", action="store_true")
    p.add_argument("--duracao", type=float, default=12.0)
    p.add_argument("--espera", type=float, default=10.0, help="contagem regressiva antes de escrever")
    a = p.parse_args(argv)
    registro = {"data": datetime.datetime.now().isoformat(timespec="seconds")}
    classe = ClienteEscritaInteiro if (a.escrever or a.voltar_a_zero) else ClienteLeitura
    cliente = classe.conectar(a.ps5)
    try:
        pid, _ = encontrar_jogo(cliente)
        base, _ = localizar_eboot(cliente.mapas(pid))
        if a.voltar_a_zero:
            registro.update(restaurar(cliente, pid, base))
            registro["restauracao"] = registro["resultado"]
            registro["resultado"] = "concluido" if registro["restauracao"] != "INCERTA" else "incerto"
        else:
            executar(cliente, pid, base, a.escrever, a.duracao, a.espera, reg=registro)
    except (Recusa, ErroPs5Debug, OSError) as erro:
        registro["resultado"], registro["motivo"] = "parou", str(erro)
        registro["escritas_feitas"] = getattr(cliente, "escritas", 0)
    finally:
        cliente.fechar()
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "teste_trocar_jogador_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(registro, f, indent=1, ensure_ascii=False)
    for chave in ("resultado", "motivo", "valor_original", "escritas", "restauracao", "indice_se_manteve",
                  "jogador0_inteiros_max_abs", "jogador1_inteiros_max_abs", "p1_deslocamento_max_m", "amostras"):
        if chave in registro:
            print("%s=%s" % (chave, registro[chave]))
    print("Log:", nome)
    return {"ensaio_sem_escrita": 0, "concluido": 0, "incerto": 1}.get(registro.get("resultado"), 2)


if __name__ == "__main__":
    sys.exit(principal())
