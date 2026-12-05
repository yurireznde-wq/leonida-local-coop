"""Diagnostico CURTO de parada do jogo; nao escreve memoria nem instala gancho.

Anexa o depurador, pede SIGSTOP ao processo, lista threads/registradores e
SEMPRE tenta desanexar. Pode interromper o jogo; exige prontidao do usuario.
O retorno de sucesso nao prova pilhas completas nem seguranca para patch.
"""
import argparse
import datetime
import json
import os
import socket
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ps5debug_leitura import ClienteLeitura, ErroPs5Debug, PERMITIDOS  # noqa: E402
from sonda_leitura_p1 import Recusa, encontrar_jogo, localizar_eboot  # noqa: E402
from vigiar_leitura_pad import abrir_escuta  # noqa: E402

ATTACH = 0xBDBB0001
DETACH = 0xBDBB0002
THREAD_LIST = 0xBDBB0005
GETREGS = 0xBDBB0008
PROCESS_STOP = 0xBDBB0500
MAX_THREADS = 512
SITE_RVA = 0xF954D4
SITE_BYTES = 11


class ClienteParada(ClienteLeitura):
    permitidos = PERMITIDOS | {ATTACH, DETACH, THREAD_LIST, GETREGS, PROCESS_STOP}

    def __init__(self, conexao):
        super().__init__(conexao)
        self.anexado = False
        self.pid = None
        self.threads_vistos = frozenset()

    def _comando(self, cmd, corpo=b""):
        if cmd == PROCESS_STOP and (len(corpo) != 5 or corpo[4] != 1):
            raise ErroPs5Debug("somente parar o processo; retomar/matar bloqueados")
        return super()._comando(cmd, corpo)

    def anexar(self, pid):
        if self.anexado or pid <= 0:
            raise ErroPs5Debug("anexo invalido")
        self._comando(ATTACH, struct.pack("<I", pid))
        self.anexado, self.pid = True, pid

    def parar(self):
        if not self.anexado:
            raise ErroPs5Debug("depurador nao anexado")
        self._comando(PROCESS_STOP, struct.pack("<IB", self.pid, 1))

    def listar_threads(self):
        if not self.anexado:
            raise ErroPs5Debug("depurador nao anexado")
        self._comando(THREAD_LIST)
        n = struct.unpack("<I", self._receber(4))[0]
        if not 0 < n <= MAX_THREADS:
            raise ErroPs5Debug("quantidade de threads invalida")
        ids = struct.unpack("<%dI" % n, self._receber(n * 4))
        if len(set(ids)) != n:
            raise ErroPs5Debug("thread duplicada")
        self.threads_vistos = frozenset(ids)
        return ids

    def registradores(self, tid):
        if tid not in self.threads_vistos:
            raise ErroPs5Debug("thread fora da lista")
        self._comando(GETREGS, struct.pack("<I", tid))
        d = self._receber(176)
        return {"rbp": struct.unpack_from("<Q", d, 80)[0],
                "rip": struct.unpack_from("<Q", d, 136)[0],
                "rsp": struct.unpack_from("<Q", d, 160)[0]}

    def desanexar(self):
        if self.anexado:
            self._comando(DETACH)
            self.anexado, self.pid = False, None


def conferir_retrato(antes, depois, regs, site):
    if not antes or sorted(antes) != sorted(depois) or set(regs) != set(antes):
        raise Recusa("lista de threads mudou durante a coleta")
    dentro = [tid for tid, r in regs.items() if site <= r["rip"] < site + SITE_BYTES]
    return {"threads": len(antes), "rip_no_site": len(dentro),
            "inventario_estavel": True, "pilhas_analisadas": False}


def principal(argv=None):
    p = argparse.ArgumentParser(description="Parada curta do processo para diagnostico; SEM patch")
    p.add_argument("--ps5", help="endereco atual, nao salvo")
    p.add_argument("--so-desanexar", action="store_true", help="solta sessao de depurador pendente")
    a = p.parse_args(argv)
    if not a.ps5:
        p.error("--ps5 e obrigatorio")
    cliente = escuta = retorno = None
    reg = {"data": datetime.datetime.now().isoformat(timespec="seconds"),
           "sem_escrita": True, "sem_patch": True}
    try:
        cliente = ClienteParada.conectar(a.ps5, tempo=15.0)
        if a.so_desanexar:
            cliente._comando(DETACH)
            reg["resultado"] = "desanexar_enviado"
        else:
            pid, _ = encontrar_jogo(cliente)
            base, _ = localizar_eboot(cliente.mapas(pid))
            escuta = abrir_escuta(tempo=15.0)
            cliente.anexar(pid)
            retorno, _ = escuta.accept()
            retorno.settimeout(1.0)
            cliente.parar()
            antes = cliente.listar_threads()
            regs = {tid: cliente.registradores(tid) for tid in antes}
            depois = cliente.listar_threads()
            reg.update(conferir_retrato(antes, depois, regs, base + SITE_RVA))
            reg["resultado"] = "ok"
    except (Recusa, ErroPs5Debug, OSError, socket.timeout) as exc:
        reg.update(resultado="parou", motivo=str(exc))
    finally:
        if cliente is not None:
            try:
                cliente.desanexar()
                reg["desanexado"] = True
            except (ErroPs5Debug, OSError):
                reg["desanexado"] = False
            cliente.fechar()
        if retorno is not None:
            retorno.close()
        if escuta is not None:
            escuta.close()
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "parada_script_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=1, ensure_ascii=False)
    print("resultado=%s threads=%s desanexado=%s" % (
        reg["resultado"], reg.get("threads"), reg.get("desanexado")))
    print("Log:", nome)
    return 0 if reg["resultado"] in ("ok", "desanexar_enviado") and reg.get("desanexado") else 2


if __name__ == "__main__":
    raise SystemExit(principal())
