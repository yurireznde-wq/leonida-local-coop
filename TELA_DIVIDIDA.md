# Leonida Local Coop — controles, câmera e tela dividida

**03/12/2026. Estado:** estudo de fonte e proposta de arquitetura no PC. Nenhuma funcionalidade abaixo foi implementada ou testada no GTA VI. Não acessar o PS5 sem aviso prévio e sem o usuário dizer que está pronto; ver [REGISTRO_PS5.md](REGISTRO_PS5.md).

## Direção aprovada pelo usuário

**Aprovado em 03/12/2026:** o jogo alvo é **GTA VI no PS5**, usando o cooperativo de San Andreas como referência visual: **dois personagens na mesma tela** e câmera um pouco mais afastada para mostrar os dois. Tela dividida não é o objetivo inicial; fica como possibilidade futura se a câmera compartilhada limitar demais a movimentação.

```text
Dois DualSense → dois usuários → duas entradas → dois personagens no mesmo mundo
                                               ├─ câmera compartilhada → uma vista
                                               └─ duas câmeras → duas vistas → composição horizontal
```

[frase omitida] significa produzir **duas vistas da mesma simulação**, não instalar duas cópias do jogo. Em princípio, um ELF pode fazer a adaptação em tempo de execução, como a base de GTA V: carrega código, localiza funções da versão suportada e altera comportamento **na memória**. Isso evita editar arquivos instalados, mas continua tendo risco de travamento e exige validação exata de título, atualização e firmware. Não há prova de que a técnica de GTA V funcione em `PPSA38500 01.002.001`.

## O que a base de GTA V realmente mostra

O [README do autor](https://github.com/Dhinesh0906/gta-v-ps5-local-coop) descreve dois DualSense em usuários distintos, segundo personagem e split-screen horizontal com P2 acima de P1, alternável enquanto P2 continua ativo. A fonte local em `referencias/gta-v-ps5-local-coop/source/loader043/trainers/` contém `coop-session.c` (P2 e entrada), `coop-camera.h` e `coop-camera-handlers.h` (câmera), `coop-split-compositor.c` e `coop-split-present.c` (duas vistas e apresentação) e `console-split-stage.h` (validação e publicação da etapa gráfica). O código usa endereços, layouts, buffers e guardas da versão específica de GTA V; **não transportar esses valores para GTA VI**. O autor relata 13.60 para o loader antigo 040; o guarda de câmera do 043 não foi retestado nessa versão.

## Protótipo local da câmera compartilhada

`prototipos/camera_compartilhada.c/.h` calcula o ponto médio de P1/P2, afasta a câmera de forma progressiva e limitada e sinaliza quando a distância entre os personagens supera um limite. Suaviza o movimento para evitar saltos bruscos. Não move personagens nem chama funções do jogo. Os coeficientes de zoom (12% a 50% acima da distância base) são **proposta de software**, não valores aprovados visualmente ou medidos no GTA VI. `tests/camera_compartilhada.cmd` compilou e passou verificações simuladas de centro, aumento de distância, limite e entrada inválida em 03/12/2026. O encaixe com a câmera real do jogo continua desconhecido.

## Comandos propostos

O protótipo `prototipos/estado_coop.c/.h` modela o fluxo **desligado → criando P2 → ativando câmera → ativo**. Ele gera pedidos de criação, ativação, bloqueio e limpeza, mas não chama funções do GTA VI. O teste `tests/estado_coop.cmd` passou no PC em 03/12/2026: recusou início fora do modo offline, não repetiu a criação de P2, bloqueou entradas na pausa e pediu restauração da câmera e remoção de P2 após desconexão. O adaptador real ainda deverá confirmar propriedade dos recursos antes de limpar qualquer coisa. Atalhos de botões permanecem em aberto.

| Ação | Estado esperado | Condição antes de aceitar |
| --- | --- | --- |
| Ativar/desativar P2 por comando de P1 | Criar ou limpar o segundo personagem | Ambos os controles identificados; jogo offline em área livre; sem menu ou cena bloqueante. |
| Alternar câmera compartilhada / split | Manter P2 ativo e trocar apenas a apresentação | Segunda câmera e composição já validadas; restauração pronta se falhar. |
| Recentralizar P2 | Trazer P2 de volta após distância excessiva ou perda de câmera | Posição segura e regras de missão/veículo conhecidas. |
| Encerrar coop | Devolver câmera, entrada e recursos ao jogo | Limpeza testada após desconexão, troca de personagem, morte e saída do jogo. |

Atalhos de botões **a definir após testar** as entradas reais. A base GTA V usa duplo R3 de P1 para P2 e menu para split; copiar a combinação sem verificar conflitos no GTA VI seria prematuro. Nenhum comando será enviado ao jogo nesta etapa de PC.

## Desafios da tela dividida

1. **Segundo personagem:** P2 deve existir e responder ao DualSense 2 sem roubar P1. Essa é a etapa essencial; duas câmeras sozinhas não criam coop.
2. **Câmera e apresentação:** localizar no GTA VI uma forma segura de atualizar duas câmeras e entregar duas imagens ao compositor. O código de GTA V mostra uma possibilidade, não uma API estável.
3. **Desempenho:** duas vistas podem aumentar o trabalho de renderização e de streaming do mundo. Medir taxa de quadros e estabilidade no console; não prometer resolução ou FPS antes do teste.
4. **HUD e áudio:** escolher HUD legível para cada metade, evitar menus sobrepostos e definir o ouvinte de áudio. A base GTA V deixa o áudio em P1; isso é referência, não decisão para GTA VI.
5. **Cenas especiais:** veículos, missões, cutscenes, troca de personagem, interiores e grande distância entre P1/P2 podem quebrar câmera ou streaming. Definir limites e saída limpa.
6. **Reversão:** desligar split deve restaurar a vista original; encerrar coop deve liberar recursos sem afetar save ou arquivos do jogo.

## Ordem de prova no PS5, quando o usuário estiver pronto

| Marco | Observação necessária | Acesso previsto |
| --- | --- | --- |
| 1. Entrada | Dois IDs e eventos exclusivos de cada DualSense | Diagnóstico curto; explicar antes, sem arquivo do jogo. |
| 2. P2 mínimo | Movimento separado em modo história offline | Requer estudo da versão do jogo e proposta específica antes de qualquer alteração de memória. |
| 3. Câmera compartilhada | Ambos visíveis e retorno seguro à câmera original | Teste reversível, com critérios de saída. |
| 4. Ajuste da câmera única | Ambos visíveis com leve afastamento, sem corte em curvas, veículos e interiores | Medir no jogo e ajustar limites com o usuário. |
| 5. Split opcional | Duas vistas, controles, HUD, áudio e desempenho observados | Somente se a câmera única não atender ao objetivo e após nova decisão. |

**Arquivos do jogo:** nenhuma etapa pressupõe editá-los. Se surgir uma necessidade real, parar, explicar exatamente o arquivo e a alternativa, e obter concordância expressa. Preservar licenças GPL das bases; não distribuir executável, assets ou saves protegidos do jogo. GTA Online está fora do escopo.
