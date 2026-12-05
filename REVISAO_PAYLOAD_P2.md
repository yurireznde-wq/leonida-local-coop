# Revisão do payload próprio de P2 — 03/12/2026

**Estado: não executar.** Esta revisão foi feita somente no PC, sem acesso ao PS5. Fonte: `implementacao/p2-probe-proprio/main.cpp` e logs em `logs/p2_probe_20261203_125211.json` e `p2_probe_20261203_125257.json`.

**Atualização 03/12/2026:** criado `prototipos/transacao_hook.py` para simular instalação e rollback com leitura de volta. Quatro testes locais passaram. É apenas um modelo; não corrige o ELF v1 nem valida escrita na memória do console.

1. A instalação escreve a cave e depois o GOT. Se uma dessas escritas falha, o programa retorna imediatamente **sem tentar restaurar** a outra área.
2. Ao terminar, as escritas de restauração do GOT e da cave não têm retorno conferido nem leitura de volta. A mensagem “GOT/cave restaurados” pode ser falsa.
3. O retorno de `PLAYER_PED_ID` é usado para `CLONE_PED` sem validação da entidade. Uma tentativa anterior registrou entidade inválida.
4. `CLONE_PED` e `DELETE_ENTITY` não têm formato nem resultado confirmados para este alvo. A mensagem de remoção do P2 é escrita mesmo quando a chamada de exclusão falha.
5. O log anterior mostrou restauração da cave recusada (`0xF0000001`). A verificação posterior de leitura encontrou GOT fora da cave e cave zerada no processo atual, mas isso não resolve a falha de rollback do programa.
6. A [implementação pública do invoker do Vice Mod Menu](https://github.com/Kuroosh/vice-mod-menu-ps5/blob/main/src/invoker.cpp) só despacha nativas se houver uma thread de script real ativa (`HasScriptThread`). Nosso `main.cpp` não verifica esse contexto antes de `PLAYER_PED_ID`. **Inferência:** isso pode explicar o retorno inválido; não é diagnóstico confirmado no console. O repositório de referência não declara licença nesta revisão, então estudar sem copiar implementação.
7. A [referência do injector](https://github.com/Kuroosh/vice-mod-menu-ps5/blob/main/src/injector.cpp) prepara proteção de memória para a cave antes da escrita e verifica por leitura o cabeçalho antes de instalar o GOT; também restaura os ponteiros antes de sobrescrever um stub antigo. Nosso probe não tem essas garantias. Isso **não** autoriza copiar a implementação nem prova que ela seja segura no firmware do usuário.

**Critérios antes de qualquer nova execução:** remover a dependência de escrever na cave se essa página não permitir restauração; garantir rollback em toda saída; verificar por leitura o valor restaurado do GOT e da área de código; demonstrar um contexto de thread de script válido e validar a ABI/retorno das nativas em etapas separadas; confirmar a exclusão do clone antes de declarar sucesso. Cada etapa no PS5 precisa de proposta concreta, aviso e concordância específica. O código de GTA V ou de outros menus serve de referência, não prova compatibilidade com GTA VI.

**Decisão técnica nesta revisão:** não adaptar o ELF v1 por pequenos remendos: a falha de restauração da cave, o contexto de script ausente e a limpeza do clone não verificada são problemas de arquitetura. Projetar uma v2 que recuse qualquer escrita até validar versão, páginas/proteções, contexto de script e rotina de rollback; testar cada parte no PC e apresentar o artefato e o risco antes de nova carga no PS5. O ELF v1 permanece marcado **não executar**.
