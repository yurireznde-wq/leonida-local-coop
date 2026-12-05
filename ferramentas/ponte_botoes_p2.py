"""Ponte auxiliar DS2 -> acoes conhecidas do clone, sem alterar o modulo v6.

Uso apenas com o modulo P2 v6 ja ativo. A ponte observa a telemetria dele e,
quando Circulo e apertado, pede ao proprio modulo um dos dois comandos do jogo
ja testados no clone: agachar ou levantar. O analogico continua no modulo v6.

X e observado, mas nao executa salto: a chamada original ainda nao tem
parametros e associacao ao clone comprovados. Nenhum acesso ao PS5 sem
--executar. Exige aviso/prontidao e concordancia especifica para os pedidos
que escrevem memoria/mandam tarefas, conforme CLAUDE.md.
"""
import argparse
import json
import struct
import sys
import time

import gancho_caixa_v2 as cv2
import instalar_modulo_p2 as im
from ps5debug_leitura import ErroPs5Debug
from sonda_leitura_p1 import Recusa, encontrar_jogo, localizar_eboot

CIRCULO = 0x20
X = 0x40
AGACHAR = 0x6D19D80
LEVANTAR = 0x6D1ACF0
TEMPO_MS = 5000
INTERVALO = 0.05


class Ponte:
    def __init__(self):
        self.anteriores = None
        self.agachado = False
        self.alvo = None

    def proximo(self, botoes, alvo_valido, a_pe, analogo_neutro=True, alvo=None):
        """Devolve (acao, rva) somente na borda; nunca dirige o P1."""
        atual = int(botoes, 16) if isinstance(botoes, str) else int(botoes)
        if self.anteriores is None:
            self.anteriores = atual  # evita executar botao ja segurado ao ligar
            return None
        apertou = atual & ~self.anteriores
        self.anteriores = atual
        if alvo != self.alvo:
            self.alvo, self.agachado = alvo, False
        if not alvo_valido or not a_pe or not analogo_neutro:
            return None
        if apertou & CIRCULO:
            if self.agachado:
                return "levantar", LEVANTAR
            return "agachar", AGACHAR
        if apertou & X:
            return "salto_pendente", None
        return None

    def confirmar(self, acao, resultado):
        if resultado == "feito" and acao in ("agachar", "levantar"):
            self.agachado = acao == "agachar"


def argumentos():
    """Clone e preenchido no offset zero pelo modulo v6; int32 5000 em +0x10."""
    a = bytearray(0x80)
    struct.pack_into("<i", a, 0x10, TEMPO_MS)
    return bytes(a)


def pedir(m, acao, rva, dormir=time.sleep):
    # pedido_preencher=0x10: tipo 1 (clone), deslocamento 0; n=3 qwords.
    resultado, detalhe = m.pedir(rva, 3, 0x10, argumentos(), dormir)
    return {"acao": acao, "rva": hex(rva), "resultado": resultado, "detalhe": detalhe}


def principal(argv=None, dormir=time.sleep, relogio=time.monotonic):
    p = argparse.ArgumentParser(description="Ponte auxiliar Circulo do DS2 -> clone")
    p.add_argument("--ps5", help="IP atual; usado somente com --executar, nao salvo")
    p.add_argument("--elf", default=im.ELF_PADRAO, help="ELF v6 para identificar o layout do modulo ativo")
    p.add_argument("--duracao", type=float, default=60)
    p.add_argument("--executar", action="store_true", help="conecta e envia tarefas ao clone")
    a = p.parse_args(argv)
    if not a.executar:
        print("Nenhuma conexao. A ponte exige --executar e modulo P2 v6 ja ativo.")
        return 0
    if not a.ps5 or not 5 <= a.duracao <= 600:
        p.error("--executar exige --ps5 e duracao de 5 a 600 s")
    with open(a.elf, "rb") as f:
        elf = im.ler_elf(f.read())
    g, tam = elf["simbolos"]["g_p2"]
    if tam != im.TAM_CONTROLE:
        raise Recusa("layout do ELF nao e o modulo P2 v6")
    c = None
    eventos = []
    try:
        c = cv2.ClienteCaixa2.conectar(a.ps5, tempo=15)
        pid, _ = encontrar_jogo(c)
        if c.info(pid)["titulo"] != "PPSA38500":
            raise Recusa("titulo inesperado")
        base, _ = localizar_eboot(c.mapas(pid))
        estado, pagina = im.estado_ponto(c, pid, base)
        if estado != "modulo_p2" or pagina is None:
            raise Recusa("modulo P2 v6 nao esta ativo; nada enviado")
        cab = c.ler(pid, pagina + g, 12)
        if cab != im.MARCA_MODULO + struct.pack("<I", im.VERSAO):
            raise Recusa("marca/versao do modulo nao confere")
        m = im.Modulo(c, pid, base, pagina, g)
        ponte = Ponte()
        fim = relogio() + a.duracao
        proxima_conferencia = 0.0
        while relogio() < fim:
            if relogio() >= proxima_conferencia:
                if im.estado_ponto(c, pid, base) != ("modulo_p2", pagina):
                    raise Recusa("gancho mudou durante a sessao; parei a ponte")
                proxima_conferencia = relogio() + 0.5
            t = m.telemetria()
            if not t["ligado"]:
                break
            lx, ly = t["analogico"]
            dec = ponte.proximo(t["botoes"], t["escolhido"] >= 0 and not t["procurando"],
                                 not t["no_carro"], abs(lx) < 0.2 and abs(ly) < 0.2,
                                 (t["trocas"], t["escolhido"]))
            if dec:
                acao, rva = dec
                if rva is None:
                    eventos.append({"acao": acao, "resultado": "sem_implementacao_validada"})
                else:
                    evento = pedir(m, acao, rva, dormir)
                    ponte.confirmar(acao, evento["resultado"])
                    eventos.append(evento)
                print(eventos[-1]["acao"], eventos[-1]["resultado"])
            dormir(INTERVALO)
        print(json.dumps({"eventos": eventos, "modulo_preservado": True}, ensure_ascii=False))
        return 0
    except (Recusa, ErroPs5Debug, OSError) as exc:
        print("Ponte parada:", exc)
        return 2
    except KeyboardInterrupt:
        print("Ponte encerrada pelo usuario; modulo de movimento preservado.")
        return 0
    finally:
        if c is not None:
            c.fechar()  # nao desinstala nem desliga o modulo de movimento


if __name__ == "__main__":
    sys.exit(principal())
