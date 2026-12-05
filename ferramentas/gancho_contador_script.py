"""Passo 1 do canal de comandos: gancho que SO CONTA, instalado e desfeito.

ALTERA O CODIGO DO JOGO NA MEMORIA (nunca arquivos nem saves). Pode fechar ou
travar o GTA VI. Rodar so com aviso ao usuario e o "pronto" dele.

Ciclo de `--executar` (um so por execucao):
  1. confere PPSA38500 e os 15 bytes em RVA F954C5 (antes de `call r12`);
  2. aloca 1 pagina (arena comum, ja testada) e escreve nela o trampolim:
        lock inc qword [contador]      ; nao usa pilha nem registrador
        movsxd rcx, [rax-0x4f0]        ; as 2 instrucoes originais, copiadas
        mov [rax+rcx*8-0x8f4], r13d
        jmp F954D4                     ; volta para o call r12 intacto
     As flags mudam, mas a proxima instrucao e um `call`, em que elas nao
     valem (ABI). Nada aponta para a pagina ainda; le de volta e confere;
  3. anexa o depurador, PARA o processo, le o RIP de todas as threads e so
     segue se nenhuma estiver DENTRO dos 15 bytes (no inicio pode);
  4. escreve `jmp trampolim` + 10 NOP, le de volta, solta o jogo;
  5. le o contador por alguns segundos (prova de que o jogo passa por ali);
  6. para de novo, confere as threads, escreve os 15 bytes originais, le de
     volta, solta. A pagina NAO e liberada (pode haver thread dentro dela; ela
     continua valida e volta para o codigo original). Some quando o jogo fecha.

Tudo fica so na memoria: fechar o jogo desfaz qualquer resto.
`--restaurar` (emergencia) reconhece o nosso desvio pela marca na pagina e
devolve os bytes originais; se o ponto estiver diferente de tudo, nao mexe.
O endereco do PS5 e passado na hora e nunca gravado.
"""
import argparse
import datetime
import json
import os
import socket
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from capstone import Cs, CS_ARCH_X86, CS_MODE_64  # noqa: E402

from diagnosticar_parada_script import ClienteParada, DETACH  # noqa: E402
from ps5debug_leitura import MAGIC, SUCESSO, ErroPs5Debug  # noqa: E402
from sonda_leitura_p1 import Recusa, encontrar_jogo, localizar_eboot  # noqa: E402
from sondar_alocacao_script import CMD_PROC_ALLOC, PAGINA, avaliar  # noqa: E402
from verificar_desvios_script import ASSINATURA_ANTES, SITE_ANTES_RVA  # noqa: E402
from vigiar_leitura_pad import abrir_escuta  # noqa: E402

CMD_PROC_WRITE = 0xBDAA0003
TAMANHO_SITE = 15
MARCA = b"LCOOPCNT"
DESLOC_MARCA = 0x30
DESLOC_CONTADOR = 0x40
TENTATIVAS_PARADA = 5


class EscritaIncerta(ErroPs5Debug):
    pass


# ----------------------------------------------------------------- bytes
def _rel32(seguinte, destino):
    d = destino - seguinte
    if not -(1 << 31) <= d < (1 << 31):
        raise Recusa("salto fora de 2 GiB")
    return struct.pack("<i", d)


def montar(site, pagina, originais):
    """Devolve (patch de 15 bytes, conteudo da pagina ate o contador inclusive)."""
    if originais != ASSINATURA_ANTES:
        raise Recusa("bytes do ponto diferentes da assinatura")
    if pagina % PAGINA or pagina <= 0 or site <= 0:
        raise Recusa("enderecos invalidos")
    contador = pagina + DESLOC_CONTADOR
    codigo = bytearray(b"\xf0\x48\xff\x05")                # lock inc qword [rip+d]
    codigo += _rel32(pagina + 8, contador)
    codigo += originais
    codigo += b"\xe9" + _rel32(pagina + len(codigo) + 5, site + TAMANHO_SITE)
    if len(codigo) > DESLOC_MARCA:
        raise Recusa("trampolim grande demais")
    conteudo = (bytes(codigo).ljust(DESLOC_MARCA, b"\xcc") + MARCA).ljust(DESLOC_CONTADOR, b"\xcc")
    conteudo += b"\0" * 8
    patch = b"\xe9" + _rel32(site + 5, pagina) + b"\x90" * 10
    return patch, conteudo


def destino_do_patch(site, bytes_site):
    """Se o ponto tem o formato do nosso desvio, devolve a pagina; senao None."""
    if len(bytes_site) != TAMANHO_SITE or bytes_site[0] != 0xE9 or bytes_site[5:] != b"\x90" * 10:
        return None
    return site + 5 + struct.unpack_from("<i", bytes_site, 1)[0]


def desmontar(dados, endereco):
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    return [(i.address, i.mnemonic, i.op_str) for i in md.disasm(dados, endereco)]


def rips_no_meio(regs, site):
    """Threads com RIP dentro dos 15 bytes, exceto o inicio (que e seguro)."""
    return [tid for tid, r in regs.items() if site < r["rip"] < site + TAMANHO_SITE]


# ----------------------------------------------------------------- cliente
class ClienteGancho(ClienteParada):
    """Depurador restrito + escrita SO em duas faixas: a pagina alocada nesta
    execucao e os 15 bytes do ponto (apenas o patch ou os bytes originais)."""

    permitidos = ClienteParada.permitidos | {CMD_PROC_WRITE, CMD_PROC_ALLOC}

    def __init__(self, conexao):
        super().__init__(conexao)
        self.site = None
        self.pagina = None
        self.patch = None

    def preparar(self, site, pagina, patch):
        self.site, self.pagina, self.patch = site, pagina, patch

    def alocar(self, pid):
        self._comando(CMD_PROC_ALLOC, struct.pack("<II", pid, PAGINA))
        endereco = struct.unpack("<Q", self._receber(8))[0]
        if not endereco:
            raise ErroPs5Debug("alocacao retornou nulo")
        return endereco

    def escrever(self, pid, endereco, dados):
        na_pagina = (self.pagina is not None and self.pagina <= endereco and
                     endereco + len(dados) <= self.pagina + PAGINA)
        no_site = (self.site is not None and endereco == self.site and
                   dados in (self.patch, ASSINATURA_ANTES))
        if not dados or not (na_pagina or no_site):
            raise ErroPs5Debug("escrita recusada: fora das faixas liberadas")
        corpo = struct.pack("<IQI", pid, endereco, len(dados))
        self._c.sendall(struct.pack("<III", MAGIC, CMD_PROC_WRITE, len(corpo)) + corpo)
        if struct.unpack("<I", self._receber(4))[0] != SUCESSO:
            raise ErroPs5Debug("PS5 recusou a escrita; nada enviado")
        self._c.sendall(dados)
        status = struct.unpack("<I", self._receber(4))[0]
        if status != SUCESSO:
            raise EscritaIncerta("escrita nao confirmada (0x%08X)" % status)


# ----------------------------------------------------------------- fluxo
def com_jogo_parado(cliente, pid, site, acao, reg, etapa):
    """Anexa, para, confere RIPs; se ok executa `acao()`; SEMPRE solta."""
    for tentativa in range(1, TENTATIVAS_PARADA + 1):
        escuta = abrir_escuta(tempo=15.0)
        retorno = None
        try:
            cliente.anexar(pid)
            retorno, _ = escuta.accept()
            retorno.settimeout(1.0)
            cliente.parar()
            antes = cliente.listar_threads()
            regs = {tid: cliente.registradores(tid) for tid in antes}
            meio = rips_no_meio(regs, site)
            reg[etapa + "_threads"] = len(antes)
            if not meio:
                acao()
                reg[etapa + "_tentativas"] = tentativa
                return
            reg[etapa + "_thread_no_meio"] = reg.get(etapa + "_thread_no_meio", 0) + 1
        finally:
            try:
                cliente.desanexar()
            except (ErroPs5Debug, OSError):
                reg[etapa + "_desanexar_falhou"] = True
                raise
            finally:
                if retorno is not None:
                    retorno.close()
                escuta.close()
        time.sleep(0.05)
    raise Recusa("sempre havia thread dentro do ponto; nada escrito em " + etapa)


def ciclo(cliente, segundos, reg):
    pid, _ = encontrar_jogo(cliente)
    if cliente.info(pid)["titulo"] != "PPSA38500":
        raise Recusa("titulo inesperado")
    base, _ = localizar_eboot(cliente.mapas(pid))
    site = base + SITE_ANTES_RVA
    if cliente.ler(pid, site, TAMANHO_SITE) != ASSINATURA_ANTES:
        raise Recusa("assinatura do ponto mudou (outro gancho ou versao?)")

    pagina = cliente.alocar(pid)
    situacao = avaliar(site, pagina, cliente.mapas(pid))
    reg["pagina"] = situacao
    if not all(situacao.values()):
        raise Recusa("pagina alocada nao serve (alcance/permissoes); nada escrito no codigo")
    patch, conteudo = montar(site, pagina, ASSINATURA_ANTES)
    cliente.preparar(site, pagina, patch)
    cliente.escrever(pid, pagina, conteudo)
    if cliente.ler(pid, pagina, len(conteudo)) != conteudo:
        raise Recusa("trampolim nao conferiu na leitura; codigo do jogo intacto")
    reg["trampolim_ok"] = True

    contador = pagina + DESLOC_CONTADOR

    def instalar():
        cliente.escrever(pid, site, patch)
        lido = cliente.ler(pid, site, TAMANHO_SITE)
        if lido != patch:
            reg["leitura_apos_instalar"] = "diferente"
            if lido != ASSINATURA_ANTES:
                cliente.escrever(pid, site, ASSINATURA_ANTES)
            raise Recusa("patch nao conferiu; originais escritos de volta")
        reg["instalado"] = True

    com_jogo_parado(cliente, pid, site, instalar, reg, "instalar")

    leituras = []
    t0 = time.monotonic()
    while time.monotonic() - t0 < segundos:
        time.sleep(1.0)
        leituras.append(struct.unpack("<Q", cliente.ler(pid, contador, 8))[0])
    reg["contador"] = leituras

    def restaurar():
        cliente.escrever(pid, site, ASSINATURA_ANTES)
        if cliente.ler(pid, site, TAMANHO_SITE) != ASSINATURA_ANTES:
            raise ErroPs5Debug("restauracao nao conferiu")
        reg["restaurado"] = True

    com_jogo_parado(cliente, pid, site, restaurar, reg, "restaurar")
    reg["contador_final"] = struct.unpack("<Q", cliente.ler(pid, contador, 8))[0]


def restaurar_emergencia(cliente, reg):
    pid, _ = encontrar_jogo(cliente)
    base, _ = localizar_eboot(cliente.mapas(pid))
    site = base + SITE_ANTES_RVA
    atual = cliente.ler(pid, site, TAMANHO_SITE)
    if atual == ASSINATURA_ANTES:
        reg["estado"] = "ja_original"
        return
    pagina = destino_do_patch(site, atual)
    if pagina is None or pagina % PAGINA:
        reg["estado"] = "desconhecido_nao_mexi"
        raise Recusa("ponto nao e o original nem o nosso desvio: feche o jogo")
    if cliente.ler(pid, pagina + DESLOC_MARCA, len(MARCA)) != MARCA:
        reg["estado"] = "desvio_sem_nossa_marca_nao_mexi"
        raise Recusa("desvio de outro programa: feche o jogo")
    patch, _ = montar(site, pagina, ASSINATURA_ANTES)
    if patch != atual:
        raise Recusa("desvio nao confere")
    cliente.preparar(site, None, patch)

    def restaurar():
        cliente.escrever(pid, site, ASSINATURA_ANTES)
        if cliente.ler(pid, site, TAMANHO_SITE) != ASSINATURA_ANTES:
            raise ErroPs5Debug("restauracao nao conferiu")
        reg["estado"] = "restaurado"

    com_jogo_parado(cliente, pid, site, restaurar, reg, "restaurar")


def principal(argv=None):
    p = argparse.ArgumentParser(description="Gancho que so conta (altera codigo na memoria)")
    p.add_argument("--ps5", required=True, help="endereco atual; nao e gravado")
    p.add_argument("--executar", action="store_true", help="so com o 'pronto' do usuario")
    p.add_argument("--restaurar", action="store_true", help="emergencia: desfaz o nosso desvio")
    p.add_argument("--segundos", type=float, default=10.0)
    a = p.parse_args(argv)
    if not (a.executar or a.restaurar):
        print("Sem --executar/--restaurar: nenhuma conexao.")
        return 2
    if not 1 <= a.segundos <= 60:
        p.error("--segundos entre 1 e 60")
    reg = {"data": datetime.datetime.now().isoformat(timespec="seconds"),
           "modo": "restaurar" if a.restaurar else "ciclo"}
    cliente = None
    try:
        cliente = ClienteGancho.conectar(a.ps5, tempo=15.0)
        if a.restaurar:
            restaurar_emergencia(cliente, reg)
        else:
            ciclo(cliente, a.segundos, reg)
        reg["resultado"] = "ok"
    except (Recusa, ErroPs5Debug, OSError, socket.timeout) as exc:
        reg.update(resultado="parou", motivo="%s: %s" % (type(exc).__name__, exc))
        if reg.get("instalado") and not reg.get("restaurado"):
            reg["ATENCAO"] = "desvio pode estar ativo: rodar --restaurar ou fechar o jogo"
    finally:
        if cliente is not None:
            if cliente.anexado:
                try:
                    cliente._comando(DETACH)
                except (ErroPs5Debug, OSError):
                    reg["desanexar_final_falhou"] = True
            cliente.fechar()
    pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.join(pasta, "gancho_contador_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(nome, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=1, ensure_ascii=False)
    for k, v in reg.items():
        print("%s: %s" % (k, v))
    print("Log:", nome)
    return 0 if reg["resultado"] == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(principal())
