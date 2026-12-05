# Estado da missao

Nao usar percentual de conclusao.

| Prioridade | Estado em 2026-12-04 | Evidencia |
|---|---|---|
| P0 movimento P2 | Validado em sessoes anteriores; baseline atual nao repetido | VALIDADO.md |
| P1 captura de botoes DS2 | 14 botoes medidos; soltar/manter por acao ainda pendente | VALIDADO.md |
| P2 salto | Pendente | Sem teste validado no clone |
| P3-P10 | Pendentes ou parcialmente exploradas | VALIDADO.md e REGISTRO_PS5.md |

Bloqueio para novo PS5: CLAUDE.md do projeto exige aviso e nova prontidao antes de cada acesso, e concordancia especifica para escrita. Trabalho local segue.

Atualizacao Codex 2026-12-04: modulo atual preservado e testes locais passaram (48, 11 pulados). P0 continua validado historicamente, mas nao retestado agora. P2 salto: candidato de classe 0xA2269C8 apos X do P1, sem confirmacao funcional. Proxima leitura requer novo pronto; nenhuma escrita proposta.


Atualizacao 2026-12-04, Codex: estagio 0 do YR-LCoop.elf foi testado no PS5 pelo Claude com autorizacao; leitura do CPad1 e `mdbg_copyout` validados, modulo v6 nao foi alterado por mim. +0x34 e estado anterior, corrigido em INPUT_MAP.md. Scanner exato da vtable 0x9FB0470 preparado e 2 testes locais OK; aguarda nova prontidao para leitura no PS5. Salto continua pendente; primeiro rastrear construtor e donos da tarefa candidata 0xA2269C8.

Atualizacao 2026-12-04, Codex apos claude-005: construtor 0x75C5760 e no consumidor 0x5811B90 mapeados pelo Claude por leitura de codigo; associacao da tarefa a salto e uso no clone ainda nao validados. Ferramenta `ler_pedido_salto.py` revisada, 2 testes locais OK. Proxima leitura: confirmar componente, handle e no no clone, observar pedido no P1 e parametros; resultado negativo de polling de rede nao e conclusivo. Sem escrita e sem PS5 pelo Codex.

Atualizacao 2026-12-04, Codex: `ferramentas/ponte_botoes_p2.py` e alternativa separada para Circulo DS2 -> agachar/levantar no clone via comandos do jogo previamente testados. 5 testes locais OK; nao executada no PS5. Nao e segundo player slot nem copia da logica completa do P1. X/salto permanece sem envio, pois escrever pedido 2 sozinho foi consumido sem tarefa do alvo comprovada. Baseline v6 preservado. Teste da ponte no PS5 aguarda consentimento especifico e revisao do Claude.

Atualizacao 2026-12-04: proposta de teste da ponte Circulo suspensa apos questionamento do usuario; nao foi executada no PS5. Arquivo permanece prototipo local; foco em segundo contexto de jogador e acao original do salto. Claude avisado em codex-009; modulo v6 preservado.

Atualizacao 2026-12-04, Codex: novo `cheat_paralelo/` isolado compila/testa no PC, encadeia em principio a funcao de movimento v6 e le X do DS2/Entity P2; nenhum salto enviado e nenhum PS5. Pedido 2 isolado rejeitado por teste visual do usuario ([frase omitida]). Instalador reversivel preparado e 3 testes locais OK, mas ainda sem teste no PS5. Texto externo recebido cita `TASK_JUMP` como pista alternativa; hash, ABI e efeito no clone nao conferidos. Proxima dependencia: validar native de salto ou parametro X do grafo antes de implementar backend.

Atualizacao 2026-12-04, Codex apos novos anexos: tabela primaria NotHGM confirma `TASK_JUMP` hash `0xFB1F984EF51BF79E` -> handler PS5 RVA `0x6D1A130`; `IS_PED_JUMPING` -> `0x6C373F0`. ABI e efeito no clone nao documentados; no cheat continua sem salto. Trava de movimento 900 ms sugerida pelo anexo e hipotese. `cheat_paralelo/REFERENCIAS_ACOES.md` e mensagem codex-012 registram evidencias e proxima leitura. Nenhum acesso PS5 nesta revisao.

Atualizacao 2026-12-04, Codex apos claude-008: Claude confirmou `TASK_JUMP` no clone correndo em sessao v6 e implementou X -> pulo em `modulo_p2/` v7. Sessao 15 fez muitos pulos e clone travou; corrigiu para 1 pulo por janela de 0,9 s e iniciou sessao 16. Codex revisou codigo e rodou teste local especifico de repeticao, OK. Log local da sessao 16 mostra clone antigo parado desde inicio, novo clone assumido aos 42 s e andando por mais de 2 min com pulos enviados. Confirmacao visual do pulo na sessao 16 pendente. `cheat_paralelo/` suspenso para nao duplicar gancho; nenhum acesso PS5 pelo Codex.
