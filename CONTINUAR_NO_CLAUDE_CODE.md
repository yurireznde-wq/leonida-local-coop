# Continuar Leonida Local Coop no Claude Code

> **Atualização de 03/12/2026, ~15:30:** o Codex parou às 15:19, quando ia preparar o teste de movimento do clone, e não deixou passagem. O Claude Code retomou e montou no PC `ferramentas/teste_mover_clone.py`: ensaio só de leitura e, com `--escrever`, uma escrita de posição de 1 m com restauração. Os 28 testes do PC passaram. **O estado atual e o próximo passo estão na primeira nota do [CONTINUIDADE.md](CONTINUIDADE.md)**. As seções abaixo são de 10:48 e foram mantidas como histórico. Desde então, o clone foi criado, identificado por comparação e excluído. Também ficou comprovado que o DualSense 2 não navega no Leonida Menu.
>
> **Atualização de 03/12/2026, 16:10:** achada a fonte da posição do clone, `[[ped+0x38]+0x20]+0xc0`. `ferramentas/ponte_clone_controle.py` faz o clone deslizar com o DualSense 2 ligado ao PC por USB. **Validado pelo usuário: [frase omitida].** Detalhes e próximos passos estão no topo do CONTINUIDADE.md.

Abra a pasta principal **`[nome]`** no Claude Code deste PC. Ela contém `Leonida Local Coop`, `LeonidaVR` e `PROJETO_GTA_VI.md`. Codex e Claude Code devem trabalhar nos mesmos arquivos, sem criar cópia do projeto. O [CLAUDE.md da pasta principal](../CLAUDE.md) aponta para os projetos; o [CLAUDE.md deste projeto](CLAUDE.md) contém regras específicas; [CONTINUIDADE.md](CONTINUIDADE.md) contém o estado atualizado; [REGISTRO_PS5.md](REGISTRO_PS5.md) contém todas as ações e limites para o console; [ADAPTACAO.md](ADAPTACAO.md) guarda a pesquisa e os testes.

## Resultado confirmado em 03/12/2026

- Projeto alvo: cooperativo local offline no modo história do GTA VI para PS5; dois DualSense, dois personagens independentes na mesma tela, câmera compartilhada um pouco afastada. Split-screen é opcional depois.
- O ELF local de 45 s está em `implementacao/ps5-dualsense-overlay-leonida/dist/Common_FPS_PS5_v1.2.1.elf`, SHA-256 `532fb0e09fc2a72e57a9789bb2caedaa5e29c73f9a63cb8e8849185d43d828e1`. Foi copiado para `/mnt/usb1/pldmgr/LeonidaCoopProbe_v0_3.elf` e para `/data/leonida_coop/LeonidaCoopProbe_v0_3.elf`. A cópia USB foi iniciada **uma vez** neste boot; a cópia interna foi recusada pelo Payload Manager por estar fora de `/data/pldmgr` e não iniciou.
- O log da sonda confirmou **entrada independente dos dois DualSense**: P1 teve 129 eventos, P2 teve 156; ambos `entrada_ativa=1`. O usuário confirmou que o jogo continuou normal. Não há segundo personagem nem coop funcional implementados. Não recarregar o payload neste boot.
- A antiga `v0_2` foi removida do Payload Manager por pedido do usuário e está salva no PC em `backups/LeonidaCoopProbe_v0_2.elf`. Uploads HTTP da `v0_3` para o gerenciador falharam; a rota USB funcionou.

## Próximo trabalho

1. Trabalhar **no PC**: estudar fontes já clonadas em `referencias/`, especialmente a base de coop de GTA V PS5, sem assumir compatibilidade com GTA VI. Reusar padrões de entrada de P2 e investigar como localizar, com segurança, os pontos de criação do segundo personagem e de câmera compartilhada na versão alvo `PPSA38500 01.002.001`.
2. Manter separados **testado**, **relato do usuário** e **proposta**. Não afirmar que coop já funciona. Os protótipos de estado e câmera em `prototipos/` passaram apenas testes simulados no PC.
3. Antes de **qualquer** acesso ao PS5, inclusive leitura, explicar exatamente ação, caminho, possível mudança e risco, e esperar o usuário dizer que está pronto. Para executar ELF, tocar memória, jogo ou saves, pedir concordância específica. Não repetir payload no mesmo boot. Registrar resultado em `REGISTRO_PS5.md` e passagem breve em `CONTINUIDADE.md`. Não guardar IP ou dados pessoais nesses MDs.
4. Preservar licenças das referências e não distribuir arquivos protegidos do jogo.

## Mensagem para iniciar no Claude Code

> Leia `CLAUDE.md`, `CONTINUIDADE.md`, `REGISTRO_PS5.md`, `ADAPTACAO.md` e `CONTINUAR_NO_CLAUDE_CODE.md`. Continue o Leonida Local Coop pelo trabalho no PC. A entrada dos dois DualSense foi validada no PS5, mas ainda falta segundo personagem e câmera. Não faça nenhuma ação no PS5 sem me avisar e esperar eu dizer que estou pronto. Atualize os MDs com cada decisão e teste real.
