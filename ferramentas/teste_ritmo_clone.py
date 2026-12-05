"""Teste UNICO de um campo de "ritmo" no clone (GTA VI 01.002.001).

Os candidatos vieram do rastreio do P1 em 03/12/2026 17:05 (valor 0 parado, maior
andando, maior ainda correndo). Sem --escrever e ENSAIO: so le o valor do campo
no clone. Com --escrever grava 1 float (4 bytes) nesse campo do clone, com o
valor que o P1 tinha andando, e por 5 s rele o campo e a POSICAO do clone: se o
clone se deslocar, o campo manda andar. No fim restaura o valor original, so se
o campo ainda tiver o nosso valor.
Uso: py ferramentas/teste_ritmo_clone.py --ps5 ENDERECO --campo "[ped+0x1cd8]+0xd0"
     [--escrever]
"""
import argparse
import datetime
import json
import math
import os
import re
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from localizar_clone import varrer  # noqa: E402
from ps5debug_escrita_posicao import ClienteEscritaFloat, EscritaIncerta  # noqa: E402
from ps5debug_leitura import ClienteLeitura, ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import Recusa  # noqa: E402
from teste_mover_clone import (MOMENTOS, PARADO_MAX, PAUSA_PARADO, em_regiao_de_dados,  # noqa: E402
                               escolher_clone, ler_ped)

# campo -> valor do P1 andando (media das 2 fotos de 17:05)
CANDIDATOS = {
    "[ped+0x1cd8]+0xd0": 0.71,
    "[ped+0x38]+0xd74": 0.645,
    "[ped+0x2cf0]+0x628": 2.87,
    "[ped+0x7f0]+0xa8": 2.93,
    "[[ped+0x28]+0x2b8]+0xb4": 0.5,
}
PARADO_CAMPO_MAX = 0.1       # o clone parado deve ter ~0 no campo
ANDOU_MIN = 0.3              # m em 5 s para dizer que o clone se deslocou


def resolver(cliente, pid, ped, campo):
    if campo not in CANDIDATOS:
        raise Recusa("campo %r fora da lista de candidatos" % campo)
    deslocs = [int(h, 16) for h in re.findall(r"0x[0-9a-f]+", campo)]
    mapas = cliente.mapas(pid)
    endereco = ped
    for d in deslocs[:-1]:
        endereco = struct.unpack("<Q", cliente.ler(pid, endereco + d, 8))[0]
        if endereco % 8 or not em_regiao_de_dados(mapas, endereco, 16):
            raise Recusa("ponteiro do campo %s fora de regiao de dados no clone" % campo)
    final = endereco + deslocs[-1]
    if final % 4 or not em_regiao_de_dados(mapas, final, 4):
        raise Recusa("campo %s fora de regiao de dados no clone" % campo)
    return final


def ler_float(cliente, pid, endereco):
    return struct.unpack("<f", cliente.ler(pid, endereco, 4))[0]


def executar(cliente, campo, escrever, dormir=time.sleep, relogio=time.monotonic,
             aviso=print, reg=None):
    reg = {} if reg is None else reg
    reg.update({"campo": campo, "escrever": escrever, "escritas": []})
    valor = CANDIDATOS.get(campo)
    if valor is None:
        raise Recusa("campo %r fora da lista de candidatos" % campo)
    v = varrer(cliente)
    pid, assinatura = v["pid"], v["assinatura"]
    clone, _, pos_varredura, dist = escolher_clone(v)
    reg["clone"] = {"endereco": hex(clone), "distancia_p1_m": round(dist, 2)}
    dormir(PAUSA_PARADO)
    sig, pos0 = ler_ped(cliente, pid, clone)
    if sig != assinatura or math.dist(pos0, pos_varredura) > PARADO_MAX:
        raise Recusa("clone mudou ou nao esta parado")
    endereco = resolver(cliente, pid, clone, campo)
    original = ler_float(cliente, pid, endereco)
    reg["valor_original"] = round(original, 4)
    reg["valor_teste"] = valor
    if not math.isfinite(original) or abs(original) > PARADO_CAMPO_MAX:
        raise Recusa("no clone parado o campo vale %r, e nao ~0; nada escrito" % original)
    aviso("Clone %s a %.2f m; campo %s = %.3f -> %.3f" % (hex(clone), dist, campo, original, valor))
    if not escrever:
        reg["resultado"] = "ensaio_sem_escrita"
        return reg

    cliente.liberar(pid, endereco)
    aviso("OLHE O CLONE AGORA: escrevendo e observando por 5 s...")
    inicio = relogio()
    try:
        cliente.escrever_float(pid, endereco, valor)
        reg["escritas"].append({"tipo": "escrever", "confirmada": True})
    except EscritaIncerta as erro:
        reg["escritas"].append({"tipo": "escrever", "confirmada": False, "erro": str(erro)})
    leituras = []
    for t in MOMENTOS:
        espera = inicio + t - relogio()
        if espera > 0:
            dormir(espera)
        sig, pos = ler_ped(cliente, pid, clone)
        if sig != assinatura:
            leituras.append({"t_s": t, "estado": "assinatura_mudou"})
            break
        atual = ler_float(cliente, pid, endereco)
        leituras.append({"t_s": t, "valor": round(atual, 4),
                         "nosso": abs(atual - valor) <= 0.01,
                         "andou_m": round(math.dist(pos, pos0), 2)})
    reg["leituras"] = leituras
    andou = max((l.get("andou_m", 0) for l in leituras), default=0)
    reg["clone_andou_m"] = andou
    reg["efeito"] = ("clone_se_deslocou" if andou >= ANDOU_MIN else "clone_nao_se_deslocou")
    reg["valor_ficou"] = all(l.get("nosso") for l in leituras)
    ultimo = leituras[-1] if leituras else {}
    if ultimo.get("nosso"):
        try:
            cliente.escrever_float(pid, endereco, original)
            reg["escritas"].append({"tipo": "restaurar", "confirmada": True})
        except EscritaIncerta as erro:
            reg["escritas"].append({"tipo": "restaurar", "confirmada": False, "erro": str(erro)})
        dormir(PAUSA_PARADO)
        final = ler_float(cliente, pid, endereco)
        reg["restauracao"] = "restaurado" if abs(final - original) <= 0.01 else "incerto"
    elif "valor" in ultimo:
        reg["restauracao"] = "desnecessaria_jogo_mudou_o_valor"
    else:
        reg["restauracao"] = "nao_tentada_estado_incerto"
    reg["resultado"] = "incerto" if reg["restauracao"] in ("incerto", "nao_tentada_estado_incerto") else "concluido"
    return reg


def principal(argv=None):
    p = argparse.ArgumentParser(description="Teste unico de um campo de ritmo no clone")
    p.add_argument("--ps5", required=True, help="endereco do PS5 (nao e salvo)")
    p.add_argument("--campo", required=True, choices=list(CANDIDATOS))
    p.add_argument("--escrever", action="store_true")
    a = p.parse_args(argv)
    classe = ClienteEscritaFloat if a.escrever else ClienteLeitura
    registro = {"data": datetime.datetime.now().isoformat(timespec="seconds")}
    cliente = classe.conectar(a.ps5)
    try:
        executar(cliente, a.campo, a.escrever, reg=registro)
    except (Recusa, ErroPs5Debug, OSError) as erro:
        registro["resultado"], registro["motivo"] = "parou", str(erro)
        registro["escritas_feitas"] = getattr(cliente, "escritas", 0)
    finally:
        cliente.fechar()
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "teste_ritmo_clone_%s.json"
                        % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(registro, f, indent=1, ensure_ascii=False)
    for chave in ("resultado", "motivo", "campo", "valor_original", "efeito", "clone_andou_m",
                  "valor_ficou", "restauracao"):
        if chave in registro:
            print("%s=%s" % (chave, registro[chave]))
    print("Log:", nome)
    return {"ensaio_sem_escrita": 0, "concluido": 0, "incerto": 1}.get(registro["resultado"], 2)


if __name__ == "__main__":
    sys.exit(principal())
