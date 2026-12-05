"""Resume um log da sonda sem afirmar que há coop funcional no jogo."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

STATE = re.compile(
    r"P([12]): usuario=(0x[0-9a-fA-F]{8}) conectado=([01]) "
    r"botoes=(0x[0-9a-fA-F]{8}) L=\((\d+),(\d+)\) "
    r"R=\((\d+),(\d+)\) L2=(\d+) R2=(\d+) t=(\d+)ms"
)


def analisar(texto: str) -> dict:
    grupos = []
    atual = None
    for linha in texto.splitlines():
        if linha.startswith("sonda: iniciada"):
            atual = {"ids": {1: set(), 2: set()}, "ligado": {1: False, 2: False},
                     "ativo": {1: False, 2: False}, "erros": [], "encerrada": False}
            grupos.append(atual)
        if atual is None:
            continue
        if "leitura falhou" in linha or "indisponivel" in linha:
            atual["erros"].append(linha)
        if linha.startswith("sonda: encerrada"):
            atual["encerrada"] = True
        match = STATE.search(linha)
        if match is None:
            continue
        p = int(match[1])
        atual["ids"][p].add(match[2].lower())
        ligado = match[3] == "1"
        atual["ligado"][p] |= ligado
        botoes = int(match[4], 16)
        eixos = [int(match[i]) for i in range(5, 9)]
        gatilhos = [int(match[9]), int(match[10])]
        atual["ativo"][p] |= ligado and (
            botoes != 0 or any(abs(v - 128) >= 24 for v in eixos)
            or any(v >= 32 for v in gatilhos)
        )
    if not grupos:
        raise ValueError("Nenhuma sessão da sonda encontrada")
    sessao = grupos[-1]
    dois_ids = all(len(sessao["ids"][p]) == 1 for p in (1, 2)) and (
        sessao["ids"][1] != sessao["ids"][2]
    )
    return {"usuarios_distintos": dois_ids,
            "dois_conectados": all(sessao["ligado"].values()),
            "atividade_em_ambos": all(sessao["ativo"].values()),
            "encerrada": sessao["encerrada"],
            "erros": sessao["erros"]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    args = parser.parse_args()
    resultado = analisar(args.log.read_text(encoding="utf-8", errors="replace"))
    for chave, valor in resultado.items():
        print(f"{chave}: {valor}")
    print("A ausência de mistura P1/P2 exige pressionar cada controle isoladamente e conferir os tempos do log.")


if __name__ == "__main__":
    main()
