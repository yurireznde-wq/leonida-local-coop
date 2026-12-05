# Claude Code — investigação A (entrada: DualSense → jogo)

Papel (MISSION.md §3): captura e interpretação dos DualSense, botões, pressionar/manter/soltar, mapeamento de ações, encaminhamento por jogador, diferença entre movimento e ações.
Escrita exclusiva do Claude Code. Legenda: **[E]** estático (código lido) · **[X]** execução no PS5 · **[U]** relato do usuário · **[H]** hipótese.

## Inventário de acesso real (04/12/2026)
- PC: Python + ferramentas em `ferramentas/` (cliente ps5debug-NG só leitura `ps5debug_leitura.py`; escrita limitada nas ferramentas do módulo), clang/lld 21 no WSL para `modulo_p2/`, 321 testes locais (`py -m unittest discover -s tests`).
- PS5 (PPSA38500 01.002.001) via ps5debug-NG porta 744 — conecta do meu terminal (16:25, 16:37, 16:43). Do terminal do Codex expirou (16:27–16:53) → **execuções no PS5 passam pelo meu terminal**, sempre com "pronto"/[frase omitida] do usuário.
- Leitura de código: `mapear_entrada_pad.py` (`--dados` = quem referencia um RVA de dados; `--codigo` = desmontar trecho), listagens só no scratchpad.
- Não há símbolos, nem dump do eboot no projeto; tudo por leitura ao vivo.

## Rodada 1 — 04/12/2026 ~16:20–16:50

### Achados
1. **Controle principal único [E].** `0x8B8430` (gerente de controles por quadro) chama `0x8B8C80` para J0..J3 (objetos jogador RVA 0xC373810, 0xC373B48, 0xC373E80, 0xC3741B8) e mantém **um** índice de controle principal em RVA **0xAAE8FC0**, escolhido pelo próprio jogo por atividade (0x8B8815..0x8B8843: `ebx=3` se J3 ativo → `mov [0xAAE8FC0], ebx` → `call 0x8B7B20`). Depois lê o ped do P1 (RVA 0xDCDBCB0) → `[ped+0x9C]` → `0x78880` → `+0x1050`. Log `logs/mapa_entrada_pad_20261204_162506.json`.
2. **Leitores de J[principal] [E]:** `0x49DE5AE..0x49DE61D` (J[idx]+0x254 → float × const RVA 0x9C7A2F0 → procura hash 0x9D194E29 numa lista: grava parâmetro por nome, não move o ped direto), `0x470C1F0`, `0x470C980`, `0x470D280` (mesmo padrão), `0x50B1960`, `0x6F4C2D0`, `0x8B7B20`. Só o índice: `0x28E4B10`, `0x6F525F0`, `0x6F53E90`, `0x6F54080`, `0x6F54410`, `0x82D7000`.
3. **Varredura de ponteiros (ferramenta do Codex, executada por mim) [X]:** completa, 69,6 MB, controle positivo OK. Tabelas com os 4 pads em RVA **0xE064D48** e **0xE63AFB0**; ponteiro solto RVA **0xD7B55F8 → pad0+0x8**; nenhum ponteiro para os objetos jogador; 73 para o P1. Log `logs/ponteiros_controles_pc_20261204_163718.json`.
4. **Quem lê esses ponteiros [E]** (log `logs/mapa_entrada_pad_20261204_164326.json`): **0xD7B55F8: 0 referências RIP** (é campo de um objeto maior; acesso por base+deslocamento). 0xE064D48: 0x8B7B20, 0x8B8430, 0x8B8C80, 0x840F780, 0x6F525F0, 0x6F54410 (sistema de controle) e **0x28E4B10, 0x32FF990** (fora). 0xE63AFB0: 0x6F525F0, 0x6F54410 e **0x1469E0, 0x3E91DF0, 0x840F360**.

### Conclusão provisória (para revisão do Codex)
- **H1 refutada no pad cru:** o DS2 chega inteiro ao jogo (14 botões + eixos + pressões no pad 1, [X] `logs/botoes_ds2_20261204_134906.json`; J1 também recebe os eixos [X] teste do Codex 03/12 19:04).
- **Divergência P1×P2:** está **depois** da captura. O jogo tem 1 controle principal e as tarefas de jogador existem só no P1 [X] (classes 0xA1FBD28/0xA1FC178/0xA237618). O P2 de hoje é **IA de script** alimentada pelo nosso módulo — por isso [frase omitida].
- **Ponto a achar (H5):** onde a tarefa de jogador obtém a entrada. Se for um ponto único, o caminho "original" é: clone recebe as tarefas de jogador + esse ponto devolve o pad 1 quando o ped for o clone.

### Próximo (precisa "pronto" do usuário; só leitura de código)
a) Desmontar `0x32FF990`, `0x28E4B10` (usam a tabela de pads fora do sistema de controle) e o trecho perto de `0xD7B55F8` (ler os qwords em volta para achar o objeto que o contém).
b) Ler as vtabelas 0xA1FC178 e 0xA237618 (dados) e desmontar o método de atualização, procurando acesso a pad / J[principal] / 0xAAE8FC0.

## Rodada 2 — 04/12/2026 ~16:55–17:15

### Leitura de código (só leitura, "pronto"; script `leitura_rodada2.py` e listagem só no scratchpad)
- **0x28E4B10 = construtor** (vtabela RVA 0x9FB0470) que liga o objeto ao **controle principal**: `idx=[0xAAE8FC0]`; `pad = TAB_PADS_A[idx]` (RVA 0xE064D48) ou reserva RVA 0xE064D68+idx×0x498; `0x32FF780(obj+0x78, pad)`; `obj+0xD0=1`. [E]
- **0x32FF990(obj, i)**: `TAB_PADS_A[i] = obj`, `obj+0x2C = i` — o jogo tem mecanismo para trocar a fonte de um slot de controle. [E]
- Em volta de 0xD7B55F8: tabela de 42 pares (0x02, 0x00..0x29) em RVA 0xD7B5530..; RVA 0xD7B55D8 → código 0x28E6EC0 (mesmo módulo de 0x28E4B10). [X] Hipótese H6' (baixa→média): é o objeto de controle do jogador, com o pad ligado em +0x?? = pad0+8.
- Vtabelas 0xA1FC178/0xA237618: base comum; método [32] de 0xA237618 = 0x1C7A320 lê o ped do P1 direto (RVA 0xDCDBCB0) → tarefa de jogador supõe ped == P1 (risco para dar a tarefa ao clone). [E]

### YR-LCoop.elf — pedido do usuário (payload próprio como ponte)
Arquiteturas (nenhuma descartada):
1. **Tarefas no NPC** (o que funciona hoje, via módulo v6): movimento [X], agachar/levantar [U], entrar no carro [X]. Limite: é IA de script, sem pulo/soco de jogador.
2. **Reusar funções originais de jogador**: dar ao clone a árvore de tarefas de jogador + um 2º objeto de controle (classe de 0x28E4B10) ligado ao pad 1 (via 0x32FF780). Bloqueio atual: achar como a tarefa obtém o objeto de controle; 0x1C7A320 usa o ped do P1 direto.
3. **Controlador independente**: o DS2 já chega ao jogo no pad 1 [X]; não precisa ler o DS2 por fora (scePad) — o payload lê o pad 1 da memória do jogo.
O ELF é o **recipiente** da ponte (tira a dependência do PC/ps5debug); a parte difícil (2) continua sendo achar o ponto da entrada.

**Estágio 0 (feito, compilado, NÃO testado no PS5):** `implementacao/yr-lcoop/main.c` + `Makefile` (ps5-payload-sdk no WSL). Só leitura: acha PPSA38500 (sysctl + sceKernelGetAppInfo), base por `kernel_dynlib_mapbase_addr(pid,0)`, **confere a base** (TAB_PADS_A[0] == base+0xE063630; se não, não faz nada), lê pad 1 (+0x30..+0x3C) e o índice principal por 20 s, log em `/data/yr_lcoop/log.txt` + avisos na tela. Compilou sem avisos (`-Wall -Wextra -Werror`), `YR-LCoop.elf` 111 KB.
**Estágio 0 testado no PS5 (16:59, [frase omitida]) [X]:** pid 280, base 0x400000, base conferida, 974 leituras do pad 1 em 20 s, saída limpa. Achados: `+0x34` = botões do quadro anterior (não [frase omitida]) → apertou/soltou por diferença; título do `sceKernelGetAppInfo` 4 bytes antes do layout do SDK; sair com `_exit`. Ver REGISTRO_PS5.md e `messages/claude-003.md`.
**Estágio 1 (próximo):** instalar o módulo v6 de dentro do PS5 (hoje: Python + ps5debug ALLOC/WRITE). Precisa de alocação no processo do jogo — opções: pedir ALLOC ao ps5debug-NG em 127.0.0.1:744 (mesmo caminho validado) ou injeção de mmap via ptrace (mais arriscado).

## Rodada 3 — 04/12/2026 ~17:02–17:28 (salto; só leitura de código, "pronto")
- Construtor da tarefa de salto **0x75C5760** [E] (vtabela 0xA2269C8; base 0xA2AD190). 2 chamadas diretas [E]: **0x58123EF** (nó 0x5811B90, cria o salto quando `comp+0x1BD0 == 2`, parâmetros 0xC0 bytes de `comp+0x1BE4`, zera o pedido para −1) e **0x76B830B** (0x76B8290, cria a partir de um bloco de informação). `comp = 0x11500(ped+0x9C)` = componente 0x2C da entidade [E].
- Quem grava 2 em `+0x1BD0`: não achado por imediato; candidatos por registrador listados em `messages/claude-005.md`.
- **H7 (média):** salto = pedido no componente da entidade, consumido por um nó → se o clone tiver componente + nó, escrever o pedido nele usaria a tarefa original. Não testado.
- Ferramenta: `mapear_entrada_pad.py` ganhou `--chamadores RVA` (call/jmp diretos a uma função com prólogo) e `--padrao "hex ??"` (busca de bytes no código); 4 testes novos, 22 OK no arquivo.

## Rodada 4 — 04/12/2026 ~17:33–17:56
- [X] Componente 0x2C existe no P1 e em 13 de 14 peds próximos; pedido parado = −1. Polling (54/s) não vê o pedido 2 quando o P1 pula.
- [X][U] **H7 rejeitada:** gravar `comp+0x1BD0 = 2` (P1 e provável clone) → consumido em 15–190 ms, sem travar, **[frase omitida]**.
- [E] Criador real do salto: **0x5812180** = método [4] da vtabela de nó **0xA135E30** (fábrica 0x57A0A70, tipo [0xA832170]); pedido 2 só dá parâmetros. **H8 (média):** gatilho = transição do grafo por parâmetro nomeado vindo do controle. Ver `messages/claude-006.md`.

### Revisão do trabalho do Codex
- `ferramentas/varrer_ponteiros_controles_pc.py`: revisado (só leitura, sem IP, limites, controle positivo); 4 testes OK; execução completa → **validado**.
- Registro do teste 0xAAE8FC0 (03/12 19:04) conferido em REGISTRO_PS5.md: consistente com o achado 1 (índice escolhido pelo jogo; trocar por fora não cria P2).
