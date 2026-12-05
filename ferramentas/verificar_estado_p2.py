"""Confere GOT e cave do P2 somente por leitura; nao altera o PS5."""
import argparse
import struct

from ps5debug_leitura import ClienteLeitura, ErroPs5Debug
from sonda_leitura_p1 import Recusa, encontrar_jogo, localizar_eboot

RVA_CAVE = 0x08F6A800
RVA_GOT_PAD = 0x0A3EA780
TAMANHO_CAVE = 512


def classificar(got_bytes, cave_bytes, base):
    if len(got_bytes) != 8 or len(cave_bytes) != TAMANHO_CAVE:
        raise ValueError("leitura incompleta")
    got = struct.unpack("<Q", got_bytes)[0]
    cave = base + RVA_CAVE
    return {
        "got_aponta_para_cave": got == cave,
        "cave_zerada": cave_bytes == bytes(TAMANHO_CAVE),
    }


def principal(argv=None):
    p = argparse.ArgumentParser(description="Verifica estado do P2 somente por leitura")
    p.add_argument("--ps5", required=True, help="endereco atual; nao sera salvo")
    a = p.parse_args(argv)
    cliente = ClienteLeitura.conectar(a.ps5)
    try:
        pid, _ = encontrar_jogo(cliente)
        base, _ = localizar_eboot(cliente.mapas(pid))
        got = cliente.ler(pid, base + RVA_GOT_PAD, 8)
        cave = cliente.ler(pid, base + RVA_CAVE, TAMANHO_CAVE)
        estado = classificar(got, cave, base)
        for nome, valor in estado.items():
            print(f"{nome}={valor}")
        if estado["got_aponta_para_cave"] or not estado["cave_zerada"]:
            print("resultado=pendencia; nao instalar outro gancho")
            return 2
        print("resultado=sem_residuo_nesses_dois_pontos")
        return 0
    except (Recusa, ErroPs5Debug, ValueError) as e:
        print(f"resultado=inconclusivo: {e}")
        return 3
    finally:
        cliente.fechar()


if __name__ == "__main__":
    raise SystemExit(principal())
