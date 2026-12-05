"""Teste UNICO de deslocamento do clone no GTA VI (PPSA38500 01.002.001).

Sem --escrever e um ENSAIO que so le. Com --escrever grava apenas 12 bytes
(x, y, z) num unico campo de posicao do clone, escolhido entre os caminhos
achados em 03/12/2026 pela busca so de leitura (procurar_fonte_posicao.py),
iguais no clone e no P1. Padrao: ped+0x70 (posicao usada no desenho).

Fluxo:
  1. acha o jogo e o P1 e varre ate 4 MiB perto dele (localizar_clone.varrer);
  2. exige UM candidato a 0,5-3 m do P1 e na mesma altura (+-0,5 m);
  3. rele o candidato depois de 0,3 s: mesma assinatura e parado (< 5 cm);
  4. resolve o campo (ponteiros so em regioes de dados) e confere que ele tem
     a posicao do clone agora (x/y ate 2 cm);
  5. ensaio: mostra o que escreveria e para;
  6. --escrever: rele, grava x + deslocamento (padrao 1 m, maximo 2 m) no campo
     e rele em 0,1 / 0,5 / 1 / 2 / 5 s o campo E o ped+0x70 (desenho), para
     ver se o jogo manteve, desfez ou copiou o valor para o desenho;
  7. restaura o valor original do campo SO se ele ainda for o nosso. Se o jogo
     ja desfez, nao escreve de novo. Se foi para outro lugar ou a assinatura
     mudou, nao escreve e marca estado incerto.
Uso: py ferramentas/teste_mover_clone.py --ps5 ENDERECO [--escrever]
     [--campo "[ped+0x38]+0x80"] [--deslocamento 1.0]
O endereco do PS5 nao e salvo. O log vai para logs/ sem dados brutos de memoria.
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
from localizar_clone import PED_MIN, varrer  # noqa: E402
from ps5debug_escrita_posicao import ClienteEscritaPosicao, EscritaIncerta  # noqa: E402
from ps5debug_leitura import ClienteLeitura, ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import Recusa  # noqa: E402

OFF_POSICAO = 0x70
RAIO_MIN, RAIO_MAX = 0.5, 3.0
ALTURA_MAX = 0.5
PARADO_MAX = 0.05
PAUSA_PARADO = 0.3
DESLOC_PADRAO, DESLOC_MIN, DESLOC_MAX = 1.0, 0.2, 2.0
MOMENTOS = (0.1, 0.5, 1.0, 2.0, 5.0)
PAUSA_CONFERIR_RESTAURO = 0.3
TOL_CAMPO_XY, TOL_CAMPO_Z = 0.02, 2.0
# Achados em 03/12/2026 15:45 (logs/fonte_posicao_20261203_154546.json), iguais no clone e no P1.
CAMPOS_CONHECIDOS = (
    "ped+0x70",
    "[ped+0x38]+0x80",
    "[ped+0x28]+0x190",
    "[ped+0x28]+0x210",
    "[[ped+0xd8]+0xb0]+0x80",
    "[[ped+0x38]+0x20]+0xc0",
)


def _r(xyz):
    return [round(c, 3) for c in xyz]


def ler_ped(cliente, pid, endereco):
    dados = cliente.ler(pid, endereco, PED_MIN)
    return dados[:8], struct.unpack_from("<3f", dados, OFF_POSICAO)


def ler_xyz(cliente, pid, endereco):
    return struct.unpack("<3f", cliente.ler(pid, endereco, 12))


def escolher_clone(varredura):
    p1 = varredura["posicao_p1"]
    perto = [c for c in varredura["candidatos"]
             if RAIO_MIN <= c[3] <= RAIO_MAX and abs(c[2][2] - p1[2]) <= ALTURA_MAX]
    if len(perto) != 1:
        raise Recusa("esperado 1 candidato a %.1f-%.1f m do P1 e na mesma altura; achei %d"
                     % (RAIO_MIN, RAIO_MAX, len(perto)))
    return perto[0]


def desmontar_campo(campo):
    if campo not in CAMPOS_CONHECIDOS:
        raise Recusa("campo %r nao esta na lista dos caminhos conferidos" % campo)
    deslocs = [int(h, 16) for h in re.findall(r"0x[0-9a-f]+", campo)]
    if len(deslocs) != campo.count("[") + 1:
        raise Recusa("campo %r mal formado" % campo)
    return deslocs


def em_regiao_de_dados(mapas, endereco, tamanho):
    return any(m["inicio"] <= endereco and endereco + tamanho <= m["fim"]
               and m["prot"] & 3 == 3 and not m["prot"] & 4 for m in mapas)


def resolver_campo(cliente, pid, ped, campo):
    deslocs = desmontar_campo(campo)
    mapas = cliente.mapas(pid)
    endereco = ped
    for desl in deslocs[:-1]:
        endereco = struct.unpack("<Q", cliente.ler(pid, endereco + desl, 8))[0]
        if endereco % 8 or not em_regiao_de_dados(mapas, endereco, 16):
            raise Recusa("ponteiro do campo %s fora de regiao de dados" % campo)
    final = endereco + deslocs[-1]
    if final % 4 or not em_regiao_de_dados(mapas, final, 12):
        raise Recusa("campo %s fora de regiao de dados" % campo)
    return final


def classificar(xyz, original, alvo, tolerancia):
    if math.dist(xyz, alvo) <= tolerancia:
        return "nosso"
    if math.dist(xyz, original) <= tolerancia:
        return "original"
    return "outro"


def resumir_efeito(estados):
    if not estados or estados[-1] == "assinatura_mudou":
        return "objeto_mudou_durante_o_teste"
    if all(e == "nosso" for e in estados):
        return "persistiu_5s"
    if all(e == "original" for e in estados):
        return "nao_aplicado_ou_desfeito_em_menos_de_0_1s"
    if "nosso" in estados and estados[-1] == "original":
        return "aplicado_e_desfeito_pelo_jogo"
    return "foi_para_outro_lugar"


def executar(cliente, escrever, deslocamento=DESLOC_PADRAO, campo="ped+0x70",
             dormir=time.sleep, relogio=time.monotonic, aviso=print, reg=None):
    """Preenche `reg` aos poucos: se a conexao cair no meio, o log guarda o que ja houve."""
    if not DESLOC_MIN <= deslocamento <= DESLOC_MAX:
        raise Recusa("deslocamento deve ficar entre %.1f e %.1f m" % (DESLOC_MIN, DESLOC_MAX))
    desmontar_campo(campo)
    reg = {} if reg is None else reg
    reg.update({"escrever": escrever, "deslocamento_m": deslocamento, "campo": campo,
                "escritas": []})
    v = varrer(cliente)
    pid, assinatura = v["pid"], v["assinatura"]
    reg["p1_antes"] = _r(v["posicao_p1"])
    reg["candidatos_20m"] = len(v["candidatos"])
    endereco, _, pos_varredura, dist = escolher_clone(v)
    reg["clone"] = {"endereco": hex(endereco), "distancia_p1_m": round(dist, 2)}

    dormir(PAUSA_PARADO)
    sig, original = ler_ped(cliente, pid, endereco)
    if sig != assinatura:
        raise Recusa("assinatura do candidato mudou entre as leituras")
    if math.dist(original, pos_varredura) > PARADO_MAX:
        raise Recusa("candidato se mexeu %.2f m em %.1f s; precisa estar parado"
                     % (math.dist(original, pos_varredura), PAUSA_PARADO))
    endereco_campo = resolver_campo(cliente, pid, endereco, campo)
    campo_original = ler_xyz(cliente, pid, endereco_campo)
    if (abs(campo_original[0] - original[0]) > TOL_CAMPO_XY
            or abs(campo_original[1] - original[1]) > TOL_CAMPO_XY
            or abs(campo_original[2] - original[2]) > TOL_CAMPO_Z):
        raise Recusa("o campo %s nao tem a posicao do clone agora" % campo)
    alvo = (original[0] + deslocamento, original[1], original[2])
    alvo_campo = (campo_original[0] + deslocamento, campo_original[1], campo_original[2])
    reg["planejado"] = {"original": _r(original), "alvo": _r(alvo),
                        "campo_original": _r(campo_original), "campo_alvo": _r(alvo_campo)}
    aviso("Clone: %s a %.2f m do P1; campo %s %s -> %s (x + %.1f m)"
          % (hex(endereco), dist, campo, _r(campo_original), _r(alvo_campo), deslocamento))
    if not escrever:
        reg["resultado"] = "ensaio_sem_escrita"
        return reg

    tolerancia = min(0.3, deslocamento / 3)
    cliente.liberar(pid, endereco_campo)
    sig, agora = ler_ped(cliente, pid, endereco)
    campo_agora = ler_xyz(cliente, pid, endereco_campo)
    if (sig != assinatura or math.dist(agora, original) > PARADO_MAX
            or math.dist(campo_agora, campo_original) > PARADO_MAX):
        raise Recusa("clone mudou logo antes da escrita; nada foi escrito")

    aviso("OLHE O CLONE AGORA: escrevendo a posicao e observando por 5 s...")
    inicio = relogio()
    try:
        cliente.escrever_posicao(pid, endereco_campo, alvo_campo)
        reg["escritas"].append({"tipo": "deslocar", "confirmada": True})
    except EscritaIncerta as erro:
        reg["escritas"].append({"tipo": "deslocar", "confirmada": False, "erro": str(erro)})

    leituras, estados, desenhos = [], [], []
    for t in MOMENTOS:
        espera = inicio + t - relogio()
        if espera > 0:
            dormir(espera)
        sig, xyz = ler_ped(cliente, pid, endereco)
        if sig != assinatura:
            estados.append("assinatura_mudou")
            leituras.append({"t_s": t, "estado": "assinatura_mudou"})
            break
        xyz_campo = ler_xyz(cliente, pid, endereco_campo)
        estado = classificar(xyz_campo, campo_original, alvo_campo, tolerancia)
        desenho = classificar(xyz, original, alvo, tolerancia)
        estados.append(estado)
        desenhos.append(desenho)
        leituras.append({"t_s": t, "estado": estado, "posicao": _r(xyz_campo),
                         "desenho": desenho, "posicao_desenho": _r(xyz)})
    reg["leituras"] = leituras
    reg["efeito"] = resumir_efeito(estados)
    reg["desenho_acompanhou"] = "nosso" in desenhos

    if estados[-1] == "nosso":
        try:
            cliente.escrever_posicao(pid, endereco_campo, campo_original)
            reg["escritas"].append({"tipo": "restaurar", "confirmada": True})
        except EscritaIncerta as erro:
            reg["escritas"].append({"tipo": "restaurar", "confirmada": False, "erro": str(erro)})
        dormir(PAUSA_CONFERIR_RESTAURO)
        sig, xyz = ler_ped(cliente, pid, endereco)
        xyz_campo = ler_xyz(cliente, pid, endereco_campo)
        ok = (sig == assinatura
              and math.dist(xyz_campo, campo_original) <= tolerancia
              and math.dist(xyz, original) <= tolerancia
              and resolver_campo(cliente, pid, endereco, campo) == endereco_campo)
        reg["restauracao"] = "restaurado" if ok else "incerto"
        reg["posicao_final"] = _r(xyz_campo)
        reg["posicao_final_desenho"] = _r(xyz)
    elif estados[-1] == "original":
        reg["restauracao"] = "desnecessaria_jogo_ja_desfez"
    else:
        reg["restauracao"] = "nao_tentada_estado_incerto"

    sig_p1, p1_depois = ler_ped(cliente, pid, v["p1"])
    reg["p1_depois"] = _r(p1_depois)
    reg["p1_andou_m"] = round(math.dist(p1_depois, v["posicao_p1"]), 2)
    incerto = reg["restauracao"] in ("incerto", "nao_tentada_estado_incerto")
    reg["resultado"] = "incerto" if incerto else "concluido"
    return reg


def principal(argv=None):
    p = argparse.ArgumentParser(description="Teste unico de deslocamento do clone (GTA VI)")
    p.add_argument("--ps5", required=True, help="endereco do PS5 (nao e salvo)")
    p.add_argument("--escrever", action="store_true",
                   help="grava a posicao; sem isto e so ensaio de leitura")
    p.add_argument("--campo", default="ped+0x70", choices=CAMPOS_CONHECIDOS)
    p.add_argument("--deslocamento", type=float, default=DESLOC_PADRAO)
    a = p.parse_args(argv)

    classe = ClienteEscritaPosicao if a.escrever else ClienteLeitura
    registro = {"data": datetime.datetime.now().isoformat(timespec="seconds")}
    cliente = classe.conectar(a.ps5)
    try:
        executar(cliente, a.escrever, a.deslocamento, a.campo, reg=registro)
    except (Recusa, ErroPs5Debug, OSError) as erro:
        registro["resultado"] = "parou"
        registro["motivo"] = str(erro)
        registro["escritas_feitas"] = getattr(cliente, "escritas", 0)
    finally:
        cliente.fechar()

    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "teste_mover_clone_%s.json"
                        % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(registro, f, indent=1, ensure_ascii=False)
    for chave in ("resultado", "motivo", "campo", "efeito", "desenho_acompanhou",
                  "restauracao", "p1_andou_m"):
        if chave in registro:
            print("%s=%s" % (chave, registro[chave]))
    print("Log:", nome)
    return {"ensaio_sem_escrita": 0, "concluido": 0, "incerto": 1}.get(registro["resultado"], 2)


if __name__ == "__main__":
    sys.exit(principal())
