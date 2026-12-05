"""Ensaio em memoria do PC. Nao conecta ao PS5 nem implementa instalador real.

Verifica alguns invariantes e simula falhas parciais. A cobertura de threads,
retornos de pilha, escrita atomica e restauracao remota continuam nao provadas.
"""
from dataclasses import dataclass

from trampolim_script import Recusa, montar


@dataclass(frozen=True)
class ThreadParada:
    tid: int
    rip: int
    retornos: tuple[int, ...]
    parada_confirmada: bool = False
    pilha_completa: bool = False


class FalhaSimulada(Exception):
    pass


class RestauracaoFalhou(Exception):
    pass


class MemoriaSimulada:
    def __init__(self, originais: bytes, falha_em: str | None = None):
        self.site = bytearray(originais)
        self.trampolim = bytearray()
        self.contador = bytearray(8)
        self.falha_em = falha_em
        self.parado = True
        self.passos = []

    def escrever(self, campo: str, dados: bytes, etapa: str):
        alvo = getattr(self, campo)
        self.passos.append(etapa)
        if self.falha_em == etapa + "_conexao":
            alvo[:max(1, len(dados) // 2)] = dados[:max(1, len(dados) // 2)]
            raise OSError("conexao simulada interrompida")
        if self.falha_em == etapa:
            alvo[:max(1, len(dados) // 2)] = dados[:max(1, len(dados) // 2)]
            raise FalhaSimulada(etapa)
        alvo[:] = dados


def conferir_threads(site: int, tamanho: int, antes: tuple[ThreadParada, ...],
                     depois: tuple[ThreadParada, ...]):
    """Recusa inventario instavel ou RIP/retorno dentro dos bytes substituidos."""
    ids_antes = [t.tid for t in antes]
    ids_depois = [t.tid for t in depois]
    if not ids_antes or len(set(ids_antes)) != len(ids_antes) or sorted(ids_antes) != sorted(ids_depois):
        raise Recusa("inventario de threads incompleto ou alterado")
    for thread in depois:
        if not thread.parada_confirmada or not thread.pilha_completa:
            raise Recusa("estado parado ou pilha completa nao comprovados")
        if site <= thread.rip < site + tamanho:
            raise Recusa("thread executando o trecho substituido")
        if any(site <= retorno < site + tamanho for retorno in thread.retornos):
            raise Recusa("retorno pendente para o trecho substituido")


def ensaiar(memoria: MemoriaSimulada, site: int, esperados: bytes, tramp: int,
             contador: int, antes: tuple[ThreadParada, ...],
             depois: tuple[ThreadParada, ...], montar_codigo=montar):
    """Simula instalacao e retirada imediata; nunca deixa o patch como resultado."""
    if not memoria.parado:
        raise Recusa("processo simulado nao esta parado")
    conferir_threads(site, len(esperados), antes, depois)
    if bytes(memoria.site) != esperados:
        raise Recusa("bytes originais mudaram")
    patch, codigo = montar_codigo(site, esperados, tramp, contador)[:2]
    erro = None
    try:
        memoria.escrever("trampolim", codigo, "trampolim")
        memoria.escrever("contador", bytes(8), "contador")
        memoria.escrever("site", patch, "patch")
        memoria.passos.append("verificar")
        if memoria.falha_em == "verificar" or bytes(memoria.site) != patch:
            raise FalhaSimulada("verificar")
    except Exception as exc:
        erro = exc
    try:
        memoria.escrever("site", esperados, "restaurar")
        if bytes(memoria.site) != esperados:
            raise RestauracaoFalhou("releitura da restauracao divergiu")
    except Exception as exc:
        raise RestauracaoFalhou("restauracao simulada falhou; manter parado") from exc
    memoria.parado = False
    memoria.passos.append("retomar")
    if erro is not None:
        raise erro
    return tuple(memoria.passos)




