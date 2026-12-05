# Testes e resultados

| Data | Agente | Teste/evidencia | Resultado | Limite |
|---|---|---|---|---|
| 2026-12-03/04 | Claude | Modulo P2 no PS5; VALIDADO.md e logs de sessao | Clone andou/correu animado com DS2; P1 preservado segundo usuario | Nao retestado nesta rodada |
| 2026-12-04 | Claude | logs/botoes_ds2_20261204_134906.json | 14 bits medidos no controle 1 | Nao comprova acao no P2 |
| 2026-12-04 | Claude com scanner Codex | logs/ponteiros_controles_pc_20261204_163718.json | 69.615.616 bytes, 8.498 blocos, positivo OK | So memoria gravavel da imagem; nao inclui heap |

| 2026-12-04 | Codex | unittest scanner | 4 OK | Local; sem PS5 |
| 2026-12-04 | Codex | unittest modulo P2 emulado | 48 OK, 11 pulados (LEONIDA_LOADER ausente) | Nao confirma baseline atual no console |


| 2026-12-04 | Claude, revisado por Codex | YR-LCoop.elf estagio 0 no PS5; REGISTRO_PS5.md, claude-003/004 | 974 leituras de CPad1 em 20 s; base e tabela conferidas; mdbg sem attach | Versao corrigida nao reenviada; escreve arquivo de log no PS5 |
| 2026-12-04 | Codex | `py -I -m unittest discover -s tests -p test_varrer_instancias_controle.py` | 2 OK | Simulacao local; scanner nao executado no PS5, heap excluido |

| 2026-12-04 | Codex | `py -I -m unittest discover -s tests -p test_ler_pedido_salto.py` | 2 OK | Simulacao da conta do componente e transicao do pedido; sem console |

| 2026-12-04 | Codex | `py -I -m unittest discover -s tests -p test_ponte_botoes_p2.py`; py_compile | 5 OK; sintaxe OK | Ponte separada, nao testada no PS5; movimento v6 preservado por hash |
| 2026-12-04 | Claude, revisado por Codex | `logs/teste_pedido_salto_20261204_174054.json` e `_174115.json` | Pedido 2 consumido em P1 e ped proximo; nenhuma tarefa alvo confirmada | Ped proximo nao identificado como clone; efeito visual nao observado |

| 2026-12-04 | Codex | `wsl -- bash -lc '... bash build.sh'` em `cheat_paralelo/` | ELF ET_DYN x86-64 compilado; teste C executavel passou | PC apenas; modulo registra X, nao envia salto nem foi instalado |
| 2026-12-04 | Codex | `py -m unittest cheat_paralelo.test_instalar -v` | 3 OK: instala/restaura, falha na ativacao restaura v6, gancho alterado recusado | Cliente falso; nenhuma escrita/acesso no PS5 |
