"""Comandos de movimento do GTA VI (PPSA38500 01.002.001) e o formato dos argumentos.

Origem (03/12/2026, so leitura no PC, nada testado no PS5 com estes formatos):
  - o menu embutido no LeonidaLoader usa 3 destes comandos nos segurancas
    (funcao `peds_tick`); o formato abaixo copia o que ele monta;
  - "ir reto ate o ponto" foi identificado lendo o codigo do proprio comando:
    ele chama a mesma funcao de "dar tarefa" (RVA 0x30584D0) com o tipo 0x41 e
    um construtor da mesma familia dos outros (RVA 0x787C4A0). Le o personagem
    em 0x00, o destino em 0x10, velocidade (float) em 0x20, tempo (int, -1 ou
    >0) em 0x24, e dois floats em 0x28/0x2C. Os campos de 4 bytes vem COLADOS,
    diferente dos outros comandos (espacos de 8 bytes).
Os 3 candidatos testados antes (0x6D46EE0, 0x6D4C320, 0x6D48160) nao chamam a
funcao de dar tarefa: nao eram comandos de andar.
"""
import math
import struct

from sonda_leitura_p1 import Recusa

# tipo de tarefa (ecx na chamada a RVA 0x30584D0) entre parenteses
IR_RETO_ATE_PONTO = 0x6D39650        # (0x41) leitura do codigo; nunca executado
IR_ATE_ENTIDADE = 0x6D219A0          # (0x57) usado pelo menu nos segurancas
SEGUIR_COM_DESLOCAMENTO = 0x6D3C070  # (0x44) usado pelo menu nos segurancas
VIRAR_PARA_DIRECAO = 0x6D29CD0       # (0x02) usado pelo menu nos segurancas
COMANDOS = frozenset({IR_RETO_ATE_PONTO, IR_ATE_ENTIDADE, SEGUIR_COM_DESLOCAMENTO, VIRAR_PARA_DIRECAO})

# reserva de tarefas: o menu so da tarefa se usados + 400 < capacidade
RVA_RESERVA_TAREFAS = 0xD827100      # ponteiro global (menu: gptr(0xDC27100) com base 0x400000)
FOLGA_RESERVA = 400

ANDAR, CORRER, DISPARAR = 1.0, 2.0, 3.0   # valores que o menu usa
SEM_DIRECAO_FINAL = 40000.0                # "qualquer direcao" no GTA V
TEMPO_MAX_MS = 60000


def _entidade(h):
    if len(h) != 16 or not any(h):
        raise Recusa("identificador de personagem invalido")
    return bytes(h)


def _finito(*vs):
    if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in vs):
        raise Recusa("numero invalido")


def _velocidade(v):
    _finito(v)
    if not 0.0 <= v <= DISPARAR:
        raise Recusa("velocidade fora de 0..3")
    return float(v)


def _tempo(ms):
    if not isinstance(ms, int) or not (ms == -1 or 0 < ms <= TEMPO_MAX_MS):
        raise Recusa("tempo deve ser -1 ou 1..%d ms" % TEMPO_MAX_MS)
    return ms


def _slot_f(v):
    return struct.pack("<fI", v, 0)


def args_ir_reto(ped, destino, velocidade, tempo_ms, direcao_final=SEM_DIRECAO_FINAL, deslize=0.0):
    """IR_RETO_ATE_PONTO: 0x30 bytes, campos de 4 bytes colados a partir de 0x20."""
    x, y, z = destino
    _finito(x, y, z, direcao_final, deslize)
    return (_entidade(ped) + struct.pack("<4f", x, y, z, 0.0)
            + struct.pack("<fiff", _velocidade(velocidade), _tempo(tempo_ms), direcao_final, deslize))


def args_ir_ate_entidade(ped, alvo, velocidade, distancia=3.0, tempo_ms=-1):
    """Como o menu: 0x20 tempo, 0x28 distancia de parada, 0x30 velocidade; 7 espacos."""
    _finito(distancia)
    return (_entidade(ped) + _entidade(alvo) + struct.pack("<q", _tempo(tempo_ms))
            + _slot_f(distancia) + _slot_f(_velocidade(velocidade))), 7


def args_seguir(ped, alvo, dx, dy, velocidade, raio=0.4, tempo_ms=-1, persistir=True):
    """Como o menu: deslocamento {dx,dy,0,0}, velocidade, tempo, raio, persistir; 14 espacos."""
    _finito(dx, dy, raio)
    corpo = (_entidade(ped) + _entidade(alvo) + struct.pack("<4f", dx, dy, 0.0, 0.0)
             + _slot_f(_velocidade(velocidade)) + struct.pack("<q", _tempo(tempo_ms))
             + _slot_f(raio) + struct.pack("<Q", 1 if persistir else 0))
    return corpo.ljust(0x70, b"\0"), 14


def args_virar(ped, direcao_graus, tempo_ms=1000):
    """Como o menu: direcao em 0x10, tempo em 0x18; 4 espacos."""
    _finito(direcao_graus)
    return _entidade(ped) + _slot_f(direcao_graus % 360.0) + struct.pack("<q", _tempo(tempo_ms)), 4


def reserva_de_tarefas(cliente, pid, base):
    """So leitura. Devolve (tem_folga, usados, capacidade)."""
    ptr = struct.unpack("<Q", cliente.ler(pid, base + RVA_RESERVA_TAREFAS, 8))[0]
    if not ptr:
        return False, 0, 0
    capacidade, usados = struct.unpack("<II", cliente.ler(pid, ptr + 0xC, 8))
    return usados + FOLGA_RESERVA < capacidade, usados, capacidade
