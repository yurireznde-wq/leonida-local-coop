"""Sonda de alocacao COMUM para o trampolim; nunca escreve codigo nem executa ELF.

Aloca 4096 bytes no processo confirmado PPSA38500, consulta o mapa e libera.
A alocacao pode interromper o jogo. Nao rodar sem prontidao e consentimento
especifico; timeout apos pedido de alocacao deixa o resultado incerto.
"""
import argparse
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ps5debug_leitura import ClienteLeitura, ErroPs5Debug
from sonda_leitura_p1 import encontrar_jogo, localizar_eboot
from verificar_desvios_script import SITE_ANTES_RVA, ASSINATURA_ANTES

CMD_PROC_ALLOC = 0xBDAA000B
CMD_PROC_FREE = 0xBDAA000C
PAGINA = 4096


class ClienteAlocacao(ClienteLeitura):
    permitidos = ClienteLeitura.permitidos | {CMD_PROC_ALLOC, CMD_PROC_FREE}

    def alocar(self, pid, tamanho=PAGINA):
        if tamanho <= 0 or tamanho % PAGINA or tamanho > 4 * PAGINA:
            raise ErroPs5Debug("tamanho de alocacao invalido")
        self._comando(CMD_PROC_ALLOC, struct.pack("<II", pid, tamanho))
        try:
            endereco = struct.unpack("<Q", self._receber(8))[0]
        except (OSError, ErroPs5Debug) as exc:
            raise ErroPs5Debug("resultado da alocacao incerto; pode permanecer ate o jogo encerrar") from exc
        if not endereco:
            raise ErroPs5Debug("alocacao retornou endereco nulo")
        return endereco

    def liberar(self, pid, endereco):
        self._comando(CMD_PROC_FREE, struct.pack("<IQI", pid, endereco, PAGINA))


def avaliar(site, endereco, mapas, tamanho=PAGINA):
    regiao = next((m for m in mapas if m["inicio"] <= endereco and
                   endereco + tamanho <= m["fim"]), None)
    return {
        "alcance_rel32": -(1 << 31) <= endereco - (site + 5) < (1 << 31),
        "mapa_confirmado": regiao is not None,
        "executavel": bool(regiao and regiao["prot"] & 4),
        "gravavel": bool(regiao and regiao["prot"] & 2),
    }


def principal(argv=None):
    p = argparse.ArgumentParser(description="Sonda de alocacao; altera mapa de memoria")
    p.add_argument("--ps5", required=True, help="endereco atual; nao sera gravado")
    p.add_argument("--executar", action="store_true", help="exige consentimento especifico antes")
    a = p.parse_args(argv)
    if not a.executar:
        print("Sem --executar: nenhuma conexao ou alocacao.")
        return 2
    c = ClienteAlocacao.conectar(a.ps5, tempo=15)
    endereco = None
    try:
        pid, _ = encontrar_jogo(c)
        info = c.info(pid)
        if info["titulo"] != "PPSA38500":
            raise ErroPs5Debug("titulo do processo inesperado")
        base, _ = localizar_eboot(c.mapas(pid))
        site = base + SITE_ANTES_RVA
        if c.ler(pid, site, len(ASSINATURA_ANTES)) != ASSINATURA_ANTES:
            raise ErroPs5Debug("assinatura do codigo mudou")
        endereco = c.alocar(pid)
        print("Alocacao:", avaliar(site, endereco, c.mapas(pid)))
        c.liberar(pid, endereco)
        endereco = None
        print("Liberacao confirmada")
        return 0
    except Exception as exc:
        print("Falha:", type(exc).__name__, str(exc))
        if endereco is not None:
            try:
                c.liberar(pid, endereco)
                print("Liberacao de emergencia confirmada")
                endereco = None
            except Exception:
                print("ATENCAO: alocacao pode permanecer ate o jogo encerrar")
        return 2
    finally:
        c.fechar()


if __name__ == "__main__":
    sys.exit(principal())