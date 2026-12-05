# Continuar Leonida Local Coop no Codex

Atualizado em 03/12/2026, ~19:20, pelo Claude Code, a pedido do usuário. Complementa `CONTINUAR_NO_CLAUDE_CODE.md` (que é de 10:48 e ficou como histórico). **A fonte da verdade é o [CONTINUIDADE.md](CONTINUIDADE.md)**; leia a "Passagem" do topo e depois as notas de 19:12, 19:07, 18:50 e 18:47. Todo acesso ao console está em [REGISTRO_PS5.md](REGISTRO_PS5.md). As regras do projeto estão em [CLAUDE.md](CLAUDE.md).

## Onde estamos

- **Objetivo:** coop local offline no modo história do GTA VI (PS5, `PPSA38500`, versão `01.002.001`): dois DualSense, dois personagens, uma tela. **O coop não existe ainda.**
- **Funciona (validado pelo usuário):** o clone criado pelo Leonida Menu desliza com o DualSense 2 ([frase omitida]), **sem animação de andar**. É `ferramentas/ponte_clone_controle.py`, que ainda lê o DualSense 2 pelo PC (USB).
- **O que o usuário quer:** um segundo personagem com as **funções reais** do P1 (andar com animação, correr, pular, carro), e não um clone com uma função feita à mão por vez.
- **Por que não basta escrever na memória:** o jogo só tem **um cérebro de jogador**. Escrever posição ou "ritmo" no clone não anima nem comanda. O caminho escolhido pelo usuário é **mandar comandos do próprio jogo** (andar até um ponto, entrar no carro...) numa thread de script, como o coop de GTA V faz. Falta a [frase omitida] para isso.

## O que a sessão de 03/12 descobriu (leia o PERFIL_ALVO.json, chave `entradaEScripts`)

1. **Controles:** 4 objetos de controle em RVA `0xE063630` + i×`0x5C0`. Analógico esquerdo em `+0x38/+0x3C` (floats de -1 a 1), botões em `+0x30`. O **controle 1 é o DualSense 2, e o jogo já o lê** (testado ao vivo).
2. **Jogadores:** 4 objetos em RVA `0xC373810` + j×`0x338`, com inteiros de -128 a 127 em `+0x254..+0x260` (para cima é negativo). A função `0x8B8C80` os preenche para os jogadores 0 **e 1**. **Só o jogador 0 tem leitor** (RVA `0x49DE5DD`/`0x49DE64A`): não há segundo cérebro.
3. **Refutado:** o índice global em `0xAAE8FC0` não faz o P1 obedecer ao DualSense 2 (escrito e revertido).
4. **Âncora da caixa de correio (interpretação, não testada além da leitura):** os scripts chamam cada comando em `call r12`, **RVA `0xF954D4`**, na thread de scripts. Um desvio ali (trampolim) permitiria rodar chamadas nossas na thread certa.

## Próximo passo (aguarda o "pronto" do usuário)

**Etapa 1, só leitura:** conferir `0xF954D4` a fundo (bytes, o que `r12` e `rdi` guardam, chamadas por quadro), achar espaço executável livre para o trampolim e **verificar se o Leonida Menu já desviou esse ponto**. Só depois, com "sim" específico, a etapa 2 (desvio que apenas conta chamadas, para provar estabilidade), a 3 (caixa de correio com `PLAYER_PED_ID`) e a 4 (tarefas). Das etapas 2 em diante o código do jogo é alterado e **pode travar**: guardar bytes originais e confirmar a restauração.

## Como rodar

- **Testes no PC:** `py -I -m unittest discover -s tests -p "test_*.py"` (147 passam). Precisa de `pygame-ce` e `capstone`.
- **Ferramentas (todas pedem `--ps5 ENDERECO`, que não é gravado; peça ao usuário na hora):**
  - `ferramentas/mapear_entrada_pad.py`: `--dados RVAs`, `--codigo RVA --tamanho N --listagem ARQ`, `--desvio RVA`. Só leitura.
  - `ferramentas/amostrar_objeto_pad.py`: lê os objetos de controle várias vezes por segundo e acha os campos do analógico. Só leitura.
  - `ferramentas/vigiar_leitura_pad.py` e `ferramentas/achar_chamada_script.py`: usam o **depurador** (anexam ao jogo por poucos segundos, escutam a porta 755 do PC, **sempre soltam o jogo**). Emergência: `vigiar_leitura_pad.py --ps5 ... --so-desanexar`. O Windows já libera o Python na porta 755.
  - `ferramentas/teste_trocar_jogador.py`: escreve 4 bytes; modo de emergência `--voltar-a-zero`.
- Listagens de código e amostras brutas vão **só para o scratchpad**, fora do projeto. O log do projeto guarda apenas RVAs.

## Não fazer

- Não afirmar que o coop funciona. Não gravar o IP do PS5. Não repetir payload no mesmo boot. Não carregar `LeonidaP2Probe_v1.elf` (falha de restauração documentada).
- **Não desmontar o interior do Leonida Menu para acioná-lo por fora**: essa linha foi interrompida e descartada (registrada em CONTINUIDADE.md). Observar o que o menu faz pela tela e pelo log dele continua permitido.
- Leituras ao vivo foram liberadas pelo usuário nesta sessão ([frase omitida]). **Escrita, depurador e mudança de código pedem o "sim" dele.**
