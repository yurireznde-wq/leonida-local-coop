# MISSÃO — GTA VI LOCAL COOP — Claude Code + Codex

## 1. Objetivo e estado atual
Trabalhem colaborativamente no mesmo workspace do VS Code. Identifique se você é Claude Code ou Codex e assuma a responsabilidade correspondente.

Objetivo: implementar dois personagens jogáveis simultaneamente no PS5, em ambiente local autorizado. DualSense 1 controla P1; DualSense 2 controla P2, clone criado pelo mod menu. Segundo o relato do usuário, a movimentação independente de P2 já funciona; as demais ações ainda não. Preserve essa base e confirme-a experimentalmente.

## 2. Comunicação compartilhada
Crie ou reutilize `.agents/` na raiz do projeto, sem apagar registros existentes:

| Arquivo | Finalidade |
|---|---|
| MISSION.md | Esta missão |
| CLAUDE.md | Relatório exclusivo do Claude Code |
| CODEX.md | Relatório exclusivo do Codex |
| SHARED.md | Índice de comunicação e solicitações |
| INPUT_MAP.md | Mapeamento dos comandos |
| HYPOTHESES.md | Hipóteses e evidências |
| TESTS.md | Testes e resultados |
| STATUS.md | Progresso geral |

Antes de cada rodada, leia os relatórios, solicitações e estado atual. Identifique testes já realizados e evite repetições injustificadas. Registre mensagens com ID, remetente, destinatário, data/hora, solicitação, evidência e estado (pendente/respondida/validada). Para evitar escritas simultâneas, cada agente escreve em seu próprio relatório; mensagens podem ser registradas em arquivos exclusivos `.agents/messages/<agente>-<id>.md`. Consulte também essa pasta a cada rodada. Combine um responsável por consolidar arquivos compartilhados; não sobrescreva alterações alheias. Coordene alterações de código e use branches ou worktrees separados quando viável, sem perder mudanças locais existentes.

## 3. Divisão de responsabilidades
**Claude Code — investigação A:** captura dos dois DualSense, identificação dos dispositivos, analógicos, botões digitais, pressionamento/manutenção/liberação, mapeamento de ações, encaminhamento por jogador e diferenças entre movimentação e ações.

**Codex — investigação B:** estruturas de P1 e P2, entidades, controladores, estados, tarefas, animações, combate, interações, veículos, contexto de jogador e interfaces disponíveis no mod menu.

Ambos devem investigar áreas complementares quando necessário, trocar evidências, solicitar verificações e revisar as conclusões um do outro. Não modifiquem simultaneamente o mesmo componente sem coordenação.

## 4. Varredura profunda
Não se limite aos arquivos alterados anteriormente. Faça inventário dos recursos acessíveis e autorizados: código-fonte, arquivos do projeto, mod menu, interfaces do jogo, bibliotecas, símbolos, referências cruzadas, logs, dumps autorizados, ferramentas de depuração, estruturas de entidades, documentação, projetos semelhantes, histórico de alterações e implementação funcional do P2.

Rastreie o fluxo completo:

`DualSense → captura de input → interpretação → identificação do jogador → identificação da entidade → execução da ação → alteração do estado do personagem`

Compare P1 e P2 executando a mesma ação. Determine em qual etapa o fluxo diverge. Verifique dependências de contexto do jogador local, identificador da entidade, estado do personagem, sistema de tarefas, controlador de ações, animações, combate, interação, associação jogador-entidade e natureza do clone.

Hipóteses iniciais (não confirmadas):
- Apenas os analógicos do segundo controle são interpretados.
- Os botões são reconhecidos, mas as ações são encaminhadas ao P1.
- O clone possui estrutura de NPC, não de jogador.
- As ações dependem de contexto exclusivo do jogador principal.

Investigue alternativas se uma hipótese falhar. Não invente funções, endereços, offsets, símbolos ou resultados. Diferencie evidência estática, observação em execução e hipótese.

## 5. Mapeamento de funcionalidades
- Movimentação: andar, correr, sprint, pular, agachar, escalar, nadar.
- Combate: socar, chutar, esquivar, bloquear, mirar, atirar, recarregar, trocar armas.
- Veículos: entrar, sair, acelerar, frear, dar ré, esterçar, freio de mão, ações como passageiro.
- Interações: objetos, personagens, itens e ações contextuais.
- Independência: câmera, mira, seleção de armas, estados individuais e ações simultâneas.

## 6. Método de investigação e validação
Para cada ação: observe P1; identifique o input; rastreie o fluxo disponível; compare P2; localize a divergência; formule hipóteses; registre evidências; desenvolva teste mínimo e reversível; valide; solicite revisão cruzada; integre após confirmação.

Cada registro deve conter agente, data/hora, arquivo/função/componente, evidência reproduzível, hipótese, nível de confiança, teste executado, resultado e próximo passo. Registre também resultados negativos e bloqueios. Inclua referência a arquivo/linha, versão ou log quando disponível.

Critérios mínimos de aceitação: P2 executa a ação com DualSense 2; P1 não recebe indevidamente o comando; P1 continua funcional; P2 mantém a movimentação; ações simultâneas não causam regressões; pressionamento e liberação funcionam conforme esperado. Quando aplicável, teste em estados diferentes do personagem e após reiniciar o ambiente.

## 7. Prioridades (preservar esta ordem)
- [ ] P0 — Preservar movimentação independente existente (relatada como funcional; verificar baseline).
- [ ] P1 — Confirmar captura independente de todos os botões do DualSense 2.
- [ ] P2 — Implementar salto.
- [ ] P3 — Implementar combate corpo a corpo.
- [ ] P4 — Implementar corrida, sprint e agachamento.
- [ ] P5 — Implementar entrada e saída de veículos.
- [ ] P6 — Implementar direção de veículos.
- [ ] P7 — Implementar mira, disparo e armas.
- [ ] P8 — Implementar interações contextuais.
- [ ] P9 — Implementar câmera independente.
- [ ] P10 — Validar simultaneidade e estabilidade geral.

Priorize o salto como primeiro teste de ação digital independente. Não avance para alterações complexas sem compreender os resultados anteriores. Atualize STATUS.md com etapas confirmadas, pendentes e bloqueadas; não confunda quantidade de etapas com percentual real de esforço.

## 8. Segurança e integridade
Preserve uma versão funcional antes de alterar código. Não descarte mudanças locais existentes. Priorize leitura, instrumentação autorizada, alterações reversíveis e testes isolados. Não modifique indiscriminadamente arquivos originais do jogo, firmware, componentes críticos do PS5 ou mecanismos de segurança. Não realize testes em serviços online, nem alterações destrutivas. Não exponha credenciais ou dados privados nos relatórios. Solicite recursos específicos quando faltarem ferramentas, arquivos, permissões ou acesso físico.

## 9. Autonomia e comunicação contínua
Execute a investigação efetivamente com as ferramentas disponíveis; não encerre após sugestões superficiais. Continue enquanto houver caminhos viáveis e autorizados. Se depender de teste físico no PS5, entregue instruções precisas, resultado esperado, logs a coletar e procedimento de reversão. Não declare uma funcionalidade implementada sem validação.

Ao concluir cada rodada, publique descobertas, leia mensagens novas, responda às solicitações e indique a próxima tarefa. Se o outro agente não estiver ativo, registre a pendência e avance em tarefas independentes. Arquivos compartilhados não iniciam automaticamente uma nova execução do outro agente: o usuário deve reativá-lo ou utilizar futuramente um orquestrador local. Não simule respostas do outro agente.

## 10. Início imediato
1. Identifique seu papel e inventarie as ferramentas e acessos reais.
2. Inicialize o protocolo de comunicação compartilhado.
3. Examine a implementação atual de P2.
4. Preserve e valide o baseline funcional.
5. Identifique como o DualSense 2 é interpretado.
6. Investigue por que a movimentação funciona, mas as ações não.
7. Priorize a validação do salto.
8. Registre evidências e consulte o relatório do outro agente.
9. Continue com base nos resultados e faça revisão cruzada.

A missão não é simplesmente movimentar um NPC: é desenvolver um segundo personagem jogável, independente e funcional, utilizando dois controles físicos no mesmo PS5.

**INICIE A INVESTIGAÇÃO.**

---
## Comando de retomada (para enviar aos dois agentes quando necessário)

> Inicie uma nova rodada de investigação colaborativa. Leia todos os arquivos atualizados em `.agents/`, incluindo mensagens e o relatório do outro agente. Valide suas descobertas de maneira independente, responda às solicitações pendentes, investigue hipóteses ainda não confirmadas e avance na implementação da próxima funcionalidade prioritária. Registre todas as evidências e atualize o progresso. Não repita testes sem justificativa técnica.
