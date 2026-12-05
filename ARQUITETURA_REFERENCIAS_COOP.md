# Arquitetura de referência para Leonida Local Coop — 03/12/2026

## O que foi examinado

1. [GTA V PS5 Local Coop](https://github.com/Dhinesh0906/gta-v-ps5-local-coop), já presente em `referencias/gta-v-ps5-local-coop/`: projeto GPL-3.0 que declara dois DualSense, P2 controlável e split-screen para **GTA V PPSA04264 01.011.001**. O próprio README limita quais versões de firmware foram testadas; 13.60 no loader novo não tem novo teste confirmado. Estudamos a fonte de `bridge.c` e `coop-session.c`, sem executar seus ELFs nem copiar código para Leonida.
2. [TwoPlayerMod](https://github.com/BenjaminFaal/TwoPlayerMod), GPL-3.0: GTA V de PC, cria um ped secundário para controle por gamepad. Confirma o padrão de um personagem extra controlado por camada própria; não valida endereços nem chamadas do GTA VI.
3. [SA:COOP](https://github.com/Karimov-Akbar/sa-coop), com fonte e licença: mostra o trabalho adicional para missões, veículos, cutscenes e saves. É coop em instâncias de rede, não uma implementação pronta para uma tela/um PS5.
4. [VI-Patch](https://github.com/ZiZc3/VI-Patch): referência específica de GTA VI/PS5 para câmera e controles. Não implementa dois personagens locais por si só.
5. [Vice Mod Menu para GTA VI](https://github.com/Kuroosh/vice-mod-menu-ps5/blob/main/src/invoker.cpp): o despachante público só chama nativas quando detecta uma thread de script válida. É evidência de arquitetura, não prova de que a implementação deles funciona no nosso console. Licença não confirmada nesta revisão: não copiar código.

## Conclusão técnica

O GTA V PS5 Local Coop executa suas chamadas de jogo numa **thread de script existente** e mantém P2 como personagem extra com leitura própria do segundo controle. Sua câmera e split-screen são módulos separados. Em Leonida, a leitura independente dos dois controles e a leitura direta da posição do personagem P1 **já funcionaram**. A sequência que falta é: (1) provar contexto de script no GTA VI, (2) confirmar o identificador de P1 por chamada nativa nesse contexto, (3) criar/remover um ped extra com confirmação, (4) conduzir P2 pelo controle 2, (5) ajustar a câmera compartilhada. É **inferência de arquitetura**, não validação de coop no GTA VI.

O `p2_probe.py` e o ELF v1 tentaram chamar `PLAYER_PED_ID` pela rota ligada à leitura do controle. O log da tentativa registrou entidade inválida. Isso **não invalida** as leituras anteriores dos dois DualSense nem a leitura direta da posição do personagem P1. A ausência de contexto de script é uma hipótese plausível para a falha **dessa chamada nativa**, ainda não demonstrada como causa única. O ELF v1 permanece **não executar**.

## Próximo experimento proposto

Desenhar no PC uma sonda de diagnóstico que **não cria P2**: comprova a versão, encontra uma thread de script válida, chama apenas a identificação de P1, compara com a leitura independente já conhecida e restaura qualquer gancho com verificação. Antes de carregar no PS5, revisar o código/ELF e obter autorização específica. Nenhum arquivo do jogo ou save deve ser modificado.

## Limite de reutilização

Reaproveitar ideias de arquitetura e testes. Se alguma fonte GPL-3.0 for incorporada literalmente, manter licença, avisos e fonte correspondente. Não distribuir arquivos do jogo. Projetos de PC, GTA V e San Andreas não fornecem endereços válidos para GTA VI no PS5.
