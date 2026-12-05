# Leonida Local Coop

**Continuidade entre Codex e Claude Code neste PC:** abrir esta mesma pasta e começar por [CONTINUIDADE.md](CONTINUIDADE.md). [CLAUDE.md](CLAUDE.md) contém as instruções permanentes para o Claude Code.

**Antes de qualquer acesso ao PS5, ler [REGISTRO_PS5.md](REGISTRO_PS5.md). Avisar a ação com antecedência e esperar o usuário dizer que está pronto, inclusive para leitura. Ações invasivas exigem concordância expressa.**

**Controles e duas vistas:** o plano de câmera compartilhada, comandos propostos, desafios de split-screen e critérios de teste estão em [TELA_DIVIDIDA.md](TELA_DIVIDIDA.md). É estudo local, sem alterações no jogo.

**Escolha do usuário em 03/12/2026:** GTA VI com dois personagens na mesma tela, no estilo San Andreas, e câmera ligeiramente mais afastada. Tela dividida fica opcional. O protótipo matemático da câmera passou teste simulado no PC; não foi integrado ao jogo.

**Fluxo local em 03/12/2026:** `prototipos/estado_coop.c/.h` organiza entrada/saída de P2 e câmera, com bloqueio fora do modo offline e limpeza em desconexão. Teste simulado no PC passou. Nenhum comando foi enviado ao jogo.

**Estado em 02/12/2026:** planejamento. Nenhum teste de dois jogadores no PS5 foi registrado.

## Objetivo

Permitir jogo cooperativo local de GTA VI no modo história offline com dois DualSense e dois personagens independentes, preferencialmente Jason e Lucia se o jogo permitir. Começar com câmera compartilhada; pesquisar duas câmeras e split-screen depois.

## Equipamentos informados

- PS5 com firmware 13.60, descrito como desbloqueado.
- Dois controles DualSense.
- Ambiente descrito como capaz de executar ELF e acessar arquivos internos; recursos e compatibilidade ainda não foram validados.

## Arquitetura proposta

```text
DualSense 1 ─┐
            ├→ entradas independentes → jogador 1 e jogador 2
DualSense 2 ─┘                       └→ câmera compartilhada
                                    └→ futuramente: duas câmeras/viewports
```

A entrada independente, o segundo personagem controlável, a participação em missões, as duas câmeras e a renderização em tela dividida são hipóteses a validar separadamente. Não presumir suporte nativo do modo história a dois jogadores.

## Etapas

1. Registrar versão do jogo, título, ferramentas e métodos realmente disponíveis.
2. Demonstrar leitura separada de dois DualSense, inclusive desconexão e reconexão.
3. Investigar a criação e o controle de um segundo personagem em teste offline simples.
4. Implementar câmera compartilhada com regras para distância entre jogadores.
5. Demonstrar duas câmeras e duas viewports em prova de conceito.
6. Avaliar split-screen, HUD, áudio, desempenho, veículos, missões e persistência.

## Validação e testes pendentes

| Teste | Critério | Resultado |
| --- | --- | --- |
| Dois DualSense | Eventos identificados separadamente | Não testado |
| Dois personagens | Movimento simultâneo sem substituir o jogador principal | Não testado |
| Câmera compartilhada | Ambos visíveis nos cenários definidos | Não testado |
| Duas viewports | Imagens independentes e estáveis | Não testado |
| Split-screen | HUD legível e desempenho registrado | Não testado |

## Referências e cautelas

- Possível “GTA V PS5 Local Coop” atribuído a `Dhinesh0906`, “Leonida Mod Menu” e “Vice Mod Menu”: nomes citados na conversa, ainda sem existência, licença, função ou compatibilidade confirmadas para este projeto.
- [VI-Patch](https://github.com/ZiZc3/VI-Patch) é referência para pesquisa de patches de GTA VI; seu README não comprova coop local. Conferir licença antes de reutilizar código.
- Investigar SDKs/ferramentas ELF e recursos da engine RAGE somente por fontes verificáveis. Não inventar APIs, endereços ou resultados. Preservar licenças, não distribuir arquivos protegidos e não atuar em GTA Online.

## Próximo passo

Conferir o ambiente e demonstrar a leitura separada dos dois controles antes de investigar o segundo personagem.

## Pesquisa posterior — 02/12/2026

O repositório [GTA V PS5 Local Coop](https://github.com/Dhinesh0906/gta-v-ps5-local-coop) foi localizado e sua documentação de fonte, licença, compatibilidade e limites foi examinada. Ele é de **GTA V**, e os resultados em 13.60 são relatos do autor sobre versões específicas. A pesquisa ampliada, com projetos de **San Andreas coop**, GTA V PC e entrada de DualSense, está em [PESQUISA_GITHUB.md](PESQUISA_GITHUB.md). Nenhum teste de hardware foi feito aqui.

## Início da adaptação — 02/12/2026

O código GPL-3.0 da base GTA V PS5 foi clonado, sem alterações, em `referencias/gta-v-ps5-local-coop/`. O mapa dos arquivos examinados, dos trechos que podem orientar P2 e das dependências específicas de GTA V está em [ADAPTACAO.md](ADAPTACAO.md). A inspeção foi somente de fonte; não há port nem teste do GTA VI neste ponto.

**Validação de software posterior, em 02/12/2026:** [`tests/entrada_base.c`](tests/entrada_base.c) compilou e executou dez verificações simuladas da rotina original de entrada, todas aprovadas. Isso valida a lógica de seleção/reconexão da base no PC, sem validar controles físicos ou GTA VI. Detalhes e próximos passos em [ADAPTACAO.md](ADAPTACAO.md).

**Alvo confirmado por metadados em 02/12/2026:** `PPSA38500`, atualização `01.002.001`, encontrado por FTP de leitura no PS5. Consulte [PERFIL_ALVO.json](PERFIL_ALVO.json). Ainda não há teste de coop no jogo.

**Sonda de entrada em 03/12/2026:** a lógica para separar dois usuários e observar botões por 10 segundos está em [sonda/README.md](sonda/README.md). Foi compilada e passou teste simulado no PC. A integração com `SceShellUI` e a leitura física dos dois DualSense no PS5 continuam pendentes; não há executável pronto para o console.

**Atualização da integração em 03/12/2026:** a cópia de trabalho do overlay foi compilada com a sonda. A primeira tentativa no PS5 falhou ao resolver um símbolo C/C++; o erro foi corrigido e o novo ELF passou no build e na verificação estática. O console saiu da rede após a tentativa inicial, então o novo ELF não foi executado. Dois controles físicos permanecem não validados. Detalhes em [ADAPTACAO.md](ADAPTACAO.md).
