"""Procura, SO LENDO, outras copias da posicao do clone e do P1 (GTA VI 01.002.001).

Motivo (03/12/2026): escrever em ped+0x70 fez o clone "piscar"; o jogo recalcula
esse campo a cada quadro a partir de outra fonte. Esta ferramenta segue os
ponteiros dentro da estrutura do personagem (2 niveis, com limite de leituras)
e procura trincas de float com o mesmo x/y (2 cm) e z ate 2 m de diferenca
(por exemplo, centro da capsula de fisica). Faz o mesmo para o P1: um caminho
que aparece nos dois e o candidato forte a fonte da posicao.
Nenhuma escrita: usa ps5debug_leitura (cliente sem comando de escrita).
Uso: py ferramentas/procurar_fonte_posicao.py --ps5 ENDERECO
"""
import argparse
import bisect
import datetime
import json
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from localizar_clone import varrer  # noqa: E402
from ps5debug_leitura import ClienteLeitura, ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import Recusa  # noqa: E402
from teste_mover_clone import escolher_clone  # noqa: E402

TAM_PED = 0x400
TAM_NIVEL1 = 0x300
TAM_NIVEL2 = 0x200
PONTEIROS_NIVEL1 = 0x200     # so os primeiros bytes de cada alvo viram nivel 2
TOL_XY, TOL_Z = 0.02, 2.0
LEITURAS_MAX = 900           # por personagem


class Orcamento:
    def __init__(self, maximo):
        self.maximo, self.usadas, self.esgotado = maximo, 0, False

    def pode(self):
        if self.usadas >= self.maximo:
            self.esgotado = True
            return False
        self.usadas += 1
        return True


def faixas_dados(mapas):
    """Regioes de dados (leitura+escrita, sem execucao), ordenadas."""
    return sorted((m["inicio"], m["fim"]) for m in mapas
                  if m["prot"] & 3 == 3 and not m["prot"] & 4)


def dentro(endereco, faixas, inicios):
    i = bisect.bisect_right(inicios, endereco) - 1
    return i >= 0 and endereco + 16 <= faixas[i][1]


def ponteiros(bloco, faixas, inicios, limite):
    for off in range(0, min(len(bloco), limite) - 7, 8):
        valor = struct.unpack_from("<Q", bloco, off)[0]
        if valor % 8 == 0 and dentro(valor, faixas, inicios):
            yield off, valor


def copias(bloco, pos):
    for off in range(0, len(bloco) - 11, 4):
        x, y, z = struct.unpack_from("<3f", bloco, off)
        if not (math.isfinite(x) and math.isfinite(y) and math.isfinite(z)):
            continue
        if abs(x - pos[0]) <= TOL_XY and abs(y - pos[1]) <= TOL_XY and abs(z - pos[2]) <= TOL_Z:
            yield off, round(z - pos[2], 3)


def mapear(cliente, pid, ped, pos, faixas, orcamento):
    inicios = [f[0] for f in faixas]
    achados = {}

    def ler(endereco, tamanho):
        if not orcamento.pode():
            return None
        try:
            return cliente.ler(pid, endereco, tamanho)
        except ErroPs5Debug:
            return None

    base = ler(ped, TAM_PED)
    if base is None:
        raise Recusa("estrutura do personagem ilegivel")
    for off, dz in copias(base, pos):
        achados["ped+%#x" % off] = dz
    vistos = {ped}
    nivel1 = []
    for o1, p1 in ponteiros(base, faixas, inicios, TAM_PED):
        if p1 in vistos:
            continue
        vistos.add(p1)
        b1 = ler(p1, TAM_NIVEL1)
        if b1 is None:
            continue
        nivel1.append((o1, b1))
        for off, dz in copias(b1, pos):
            achados["[ped+%#x]+%#x" % (o1, off)] = dz
    for o1, b1 in nivel1:
        for o2, p2 in ponteiros(b1, faixas, inicios, PONTEIROS_NIVEL1):
            if p2 in vistos:
                continue
            vistos.add(p2)
            b2 = ler(p2, TAM_NIVEL2)
            if b2 is None:
                continue
            for off, dz in copias(b2, pos):
                achados["[[ped+%#x]+%#x]+%#x" % (o1, o2, off)] = dz
    return achados


def comparar(clone, p1):
    """Caminhos presentes nos dois com o mesmo dz (5 cm) primeiro."""
    ambos = sorted(c for c in clone if c in p1 and abs(clone[c] - p1[c]) <= 0.05)
    return {"nos_dois": [(c, clone[c]) for c in ambos],
            "so_clone": sorted((c, d) for c, d in clone.items() if c not in ambos),
            "so_p1": sorted((c, d) for c, d in p1.items() if c not in ambos)}


def executar(cliente, aviso=print):
    v = varrer(cliente)
    pid = v["pid"]
    endereco, _, pos_clone, dist = escolher_clone(v)
    faixas = faixas_dados(cliente.mapas(pid))
    orc_c, orc_p = Orcamento(LEITURAS_MAX), Orcamento(LEITURAS_MAX)
    achados_clone = mapear(cliente, pid, endereco, pos_clone, faixas, orc_c)
    achados_p1 = mapear(cliente, pid, v["p1"], v["posicao_p1"], faixas, orc_p)
    reg = {"clone": {"endereco": hex(endereco), "distancia_p1_m": round(dist, 2)},
           "leituras": {"clone": orc_c.usadas, "p1": orc_p.usadas},
           "orcamento_esgotado": orc_c.esgotado or orc_p.esgotado}
    reg.update(comparar(achados_clone, achados_p1))
    reg["resultado"] = "ok"
    aviso("caminhos nos dois (clone e P1): %d" % len(reg["nos_dois"]))
    for caminho, dz in reg["nos_dois"][:20]:
        aviso("  %s  dz=%+.3f" % (caminho, dz))
    return reg


def principal(argv=None):
    p = argparse.ArgumentParser(description="Busca so de leitura da fonte da posicao")
    p.add_argument("--ps5", required=True, help="endereco do PS5 (nao e salvo)")
    a = p.parse_args(argv)
    registro = {"data": datetime.datetime.now().isoformat(timespec="seconds"),
                "somente_leitura": True}
    cliente = ClienteLeitura.conectar(a.ps5)
    try:
        registro.update(executar(cliente))
    except (Recusa, ErroPs5Debug, OSError) as erro:
        registro["resultado"] = "parou"
        registro["motivo"] = str(erro)
    finally:
        cliente.fechar()
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "fonte_posicao_%s.json"
                        % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(registro, f, indent=1, ensure_ascii=False)
    print("resultado=%s %s" % (registro["resultado"], registro.get("motivo", "")))
    print("Log:", nome)
    return 0 if registro["resultado"] == "ok" else 2


if __name__ == "__main__":
    sys.exit(principal())
