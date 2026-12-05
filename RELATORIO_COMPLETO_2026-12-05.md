# Relatório completo — Leonida Local Coop (GTA VI no PS5)

**Período:** 03/12/2026 a 05/12/2026 · **Jogo:** GTA VI, PPSA38500, versão 01.002.001 · **PS5:** firmware 13.60 (desbloqueado)
**Fontes deste relatório:** `CONTINUIDADE.md`, `VALIDADO.md`, `REGISTRO_PS5.md` e os logs em `logs/`.

Legenda usada em todo o texto:
- ✅ **Validado**: testado no PS5 e, quando é algo visual, confirmado por você.
- ⚠️ **Funciona, mas rejeitado**: acontece no jogo, mas você não aprovou o resultado.
- ❌ **Não funcionou**: testado, deu errado.
- 🔧 **Pronto só no PC**: escrito e testado no computador, ainda não rodou no PS5.
- ❓ **Hipótese**: ideia ou suspeita, sem teste.

---

## 1. Resumo em uma página

**Objetivo:** coop local no GTA VI do PS5. Dois DualSense, dois personagens na mesma tela, no estilo do GTA San Andreas. O controle 2 move o "P2", um clone do seu personagem.

**Onde estamos:**
- ✅ O **controle 2 move o clone** pelo nosso módulo, que roda **dentro do jogo**. Andar e correr acontecem com animação de pessoa, na direção certa em relação à câmera.
- ✅ O **X do controle 2 faz o clone pular**, e o **Triângulo põe o clone no carro** com você.
- ⚠️ Você **rejeitou o resultado**: [frase omitida], [frase omitida], [frase omitida]. O clone se move por **ordens de IA** ([frase omitida], "pule"), não como um jogador.
- ❌ **Sair do carro** não funciona: a função usada leva o clone para o volante.
- ❌ O **clone às vezes para de obedecer**. Aconteceu em várias sessões e a causa é desconhecida.
- ❌ Seis comandos testados **fecharam o jogo**. Já estão bloqueados.

**Descobertas que mudam o rumo:**
1. Pelo código, o GTA VI tem **um único "jogador"**. O `CHANGE_PLAYER_PED` só troca o corpo dele, e não existe vaga de [frase omitida].
2. Pela tabela de funções da comunidade, a função que usamos para andar é **[frase omitida]**, e não [frase omitida]. Isso provavelmente explica boa parte do jeito de NPC.
3. Os mods de coop do GTA V que se conhecem, inclusive o mais completo, também movem o P2 por ordens de IA. A diferença está no acabamento.

**Próximo passo:** a **versão v8** do módulo, com:
- [frase omitida] de verdade;
- parada instantânea;
- pular e escalar;
- agachar e soco;
- entrar e sair do carro com animação;
- o mod criando o P2 sozinho.

Depois, juntar tudo **num arquivo único** para mandar ao PS5, sem PC ligado. Em paralelo continua a pesquisa do [frase omitida].

---

## 2. Como o projeto funciona hoje (em palavras simples)

```
Controle 2 (DualSense)
   │  o próprio GTA já lê o controle 2 e guarda na memória (não usava para nada)
   ▼
Nosso MÓDULO, rodando dentro do jogo (~280 vezes por segundo, age 20 vezes por segundo)
   │  lê analógico e botões do controle 2 + a câmera
   │  calcula "para onde" em relação à câmera
   ▼
Funções do próprio jogo (ordens de IA ao clone)
   │  andar/correr até um ponto · pular · entrar no carro …
   ▼
Clone do seu personagem (criado pelo Leonida Menu)
```

- **Instalação:** o programa `ferramentas/instalar_modulo_p2.py`, no PC, manda o módulo para o jogo pela rede (ps5debug). Ele copia o módulo para a memória e troca **4 bytes** do jogo (RVA 0x6B5D312) para o jogo chamar o módulo. É o mesmo método do Leonida: **sem pausar o jogo**. No fim, os 4 bytes originais voltam e são conferidos.
- **Sessões:** cada sessão dura até 30 min e pode ser parada a qualquer momento pelo arquivo `logs/PARAR_MODULO_P2`.
- **Segurança:** o módulo desliga sozinho em várias situações: clone longe, reserva de tarefas do jogo cheia, P1 morto ou carregando.

---

## 3. Linha do tempo (o que fizemos, na ordem)

### 03/12 — Fase 0: sondas dos controles (payload próprio)
- 🔧 Sondas `LeonidaCoopProbe` v0_2 e v0_3 gravavam num log os eventos dos controles.
- ❌ Vários envios ao Payload Manager falharam por tempo esgotado; o FTP também caiu algumas vezes; o PS5 foi reiniciado.
- ✅ **Leitura independente dos dois DualSense**: P1 com 129 eventos e P2 com 156, cada um com handle próprio. O jogo continuou normal.

### 03/12 — Fase 1: clone do Leonida + ponte pelo PC
- ✅ O clone foi criado pelo **Leonida Menu**, e achamos onde ele guarda os clones.
- ✅ **Ponte pelo PC**: o DS2 movia o clone gravando a posição dele direto. [frase omitida], mas **deslizava**, sem animação.
- ❌ Você decidiu: **[frase omitida]**. A ponte foi abandonada.

### 03/12 — Fase 2: mapear o controle dentro do jogo (só leitura)
- ✅ O jogo tem **4 objetos de controle** (RVA 0xE063630, de 0x5C0 em 0x5C0) e **4 objetos de jogador** (RVA 0xC373810, de 0x338 em 0x338).
- ✅ **O controle 1 do jogo é o seu DualSense 2.** O jogo lê o DS2 sozinho, mas não usa para nada.
- ❌ Trocar o [frase omitida] (RVA 0xAAE8FC0) para 1 **não** fez o P1 obedecer ao DS2. A escrita foi revertida.

### 03/12 — Fase 3: ganchos com depurador
- ✅ **Gancho que só conta**: ~9.700 passagens/s no ponto dos scripts, restaurado; [frase omitida].
- ✅ **Caixa de correio**: a primeira vez que o jogo executou comandos pedidos por nós (`PLAYER_PED_ID`, `GET_ENTITY_COORDS`).
- ❌ Três [frase omitida] testados no P1 o moveram 0,0 m. Pelo código, **não eram comandos de andar**.
- ❌ `CLONE_PED` pela caixa: [frase omitida]. O resultado foi inconclusivo (o formato do retorno estava errado).
- ❌ **Efeitos colaterais** que você relatou: o jogo [frase omitida], [frase omitida], start e mapa param.
  - ❓ Suspeita forte: o depurador **pausava o jogo** a cada instalação.
  - O problema sumiu depois que passamos ao método sem pausa (fase 5).
- Você suspendeu os testes no PS5 por um tempo: [frase omitida].

### 03/12 — Fase 4: pesquisa no PC
- Fatos aprendidos com OpenLeonidaLoader, ps5debug-NG, iv-coop (GTA IV) e o loader do Leonida: **só fatos e endereços, nenhum código copiado**.
- O Leonida instala o menu **sem pausar o jogo**, trocando só 4 bytes. Copiamos esse **método**.
- Pela leitura do código, a função de andar escolhida foi **0x6D39650**.
- Ferramentas instaladas no PC: clang no WSL (para compilar) e unicorn (para simular o processador do PS5 nos testes).

### 03/12 noite — Fase 5: módulo dentro do jogo (v1–v3)
- ✅ **v1 (60 s): o clone andou com o DS2**: [frase omitida], e depois [frase omitida].
  - **Andou como pessoa, sem deslizar**, na direção certa.
  - Texturas, carro e start/mapa ficaram normais.
- ✅ **v2 (~5 min)**: funcionou [frase omitida], **depois o clone parou de obedecer** (de pé, no lugar).
- ✅ **v3 (~7,6 min)**: 1.041 ordens, nenhuma trava. A sessão acabou porque **o P1 morreu** e renasceu longe.

### 04/12 — Fase 6: v4, botões e corrida
- 🔧/✅ **v4**: quando o clone some, o módulo espera e assume outro clone perto. Isso funcionou depois, na sessão 16.
- ✅ **Analógico até o fim = corrida rápida.**
- ❌ **X = "disparar" foi rejeitado**: o clone dava uma parada e voltava a correr.
- ✅ **Bits dos 14 botões do DS2 medidos** (tabela na seção 6).
- ❌ O clone **travou de novo** na v4 (~3 min parado).

### 04/12 — Fase 7: carro (v5)
- ✅ **Triângulo do DS2 com o P1 no carro → o clone entra no carro.** Ele é teleportado para o banco, sem animação.
- ❌ **Sair do carro não funciona.**
  - Com o P1 dentro, o Triângulo não faz nada.
  - Com o P1 fora, o clone **vai para o volante**.
  - Achado curioso: com o clone no volante e você de passageiro, **ele dirigiu sozinho até a missão**.
- ❌ Uma vez a conexão caiu e os 4 bytes **não foram restaurados** pela sessão. O jogo foi reaberto e nada ficou estragado.

### 04/12 — Fase 8: mapeamento ao vivo dos comandos (v6 + painel no celular)
- Você escolheu: **[frase omitida]**.
- 🔧→✅ O **módulo v6** ganhou uma [frase omitida]: executa um comando do jogo pedido pelo PC.
- ✅ **Painel no celular**: uma lista #1–#113 em que você tocava "Mandar". A lista foi **percorrida inteira**.
- Resultados confirmados estão na seção 5.
- ❌ **6 comandos fecharam o jogo**: #8, #15, #16, #20, #85 e #91. Foram bloqueados.
- Seu relato geral: [frase omitida]; alguns correram, saíram, se jogaram ou seguiram o P1. Sem a ligação número→efeito, esse relato não entrou como validado.

### 04/12 — Fase 9: [frase omitida]
- Sua decisão: **[frase omitida]**.
- ✅ Medimos (só leitura) **quais tarefas o jogo cria no P1 a cada botão do controle 1**.
  - Resultado: **nenhuma delas vem de comandos de script**. Os botões do jogador geram ações por dentro do código de jogador.
- ✅ **O P1 tem 3 tarefas que nenhum NPC tem** (0xA1FBD28, 0xA1FC178, 0xA237618). Essas são as [frase omitida]; o clone não tem nenhuma.
- ✅ **O X do DS2 chega ao [frase omitida] (J1)**, como o X do DS1 chega ao J0. Mas quem lê o controle lê sempre o [frase omitida].
- Com o Codex, por arquivos em `.agents/`: varredura de ponteiros, cheat paralelo (suspenso) e referências de funções.

### 04/12 — Fase 10: o pulo
- ❌ Gravar o [frase omitida] (campo comp+0x1BD0) não fez ninguém pular: [frase omitida].
- ✅ **TASK_JUMP (0x6D1A130)**: o clone **pula quando está correndo**; parado, [frase omitida].
- Módulo v7 (X do DS2 → pulo):
  - ❌ **Sessão 15:** você apertou X muitas vezes seguidas e o clone **travou** ([frase omitida]).
  - ❌ **Sessão 16:** com pulos espaçados, **travou de novo** duas vezes.
  - ✅ Seu relato na sessão 16: [frase omitida].
  - ✅ **Sessão 17:** parado, o módulo dá um passinho e pula. [frase omitida].
- ⚠️ Logo depois: [frase omitida], [frase omitida], [frase omitida]. **Resultado rejeitado.**

### 04/12 noite — Fase 11: o mod de verdade
Suas decisões, nesta ordem:
1. [frase omitida]
2. **Arquivo único, sem PC**
3. [frase omitida]
4. [frase omitida]
5. [frase omitida]
6. [frase omitida]

O que essa fase produziu:
- ❌ A leitura de movimento do P1 não serviu: o analógico do controle 1 apareceu parado o tempo todo.
- ✅ **Código de `CHANGE_PLAYER_PED` lido**: aceita **só o jogador 0**. O jogo tem **um único ponteiro global de jogador** (RVA 0xDCDBCB0). Não existe [frase omitida] para ligar ao clone.
- ✅ **Correção:** o campo ped+0x70 **não é a posição no mundo** (é relativo, entre −32 e 0). Uma conclusão anterior sobre o clone travado foi anulada por isso.
- ✅ **Pesquisa no GitHub:** os mods de coop do GTA V (PC e PS5) também usam ordens de IA. O melhor deles usa [frase omitida], **parada instantânea** e "escalar" no lugar de "pular".
- ✅ **Tabela de funções da comunidade baixada.** Ela mostra os nomes reais das funções que usamos (seção 5.2) e as que faltam.
- A **sessão 17 acabou mal**: o jogo foi fechado ou reiniciado no meio dela. Conferido depois: o jogo ficou no **estado original**.

---

## 4. Tudo o que foi VALIDADO ✅

| # | O que | Como foi comprovado |
|---|---|---|
| 1 | O PS5 lê os **dois DualSense separados** | sonda de 45 s: P1 129 eventos, P2 156 |
| 2 | O **controle 1 do jogo = DS2**; analógico em +0x38/+0x3C; para cima = −1 | leituras de 03/12, 23:21–23:22 |
| 3 | Instalar código **dentro do jogo sem pausar** (4 bytes em RVA 0x6B5D312) e restaurar | todas as sessões, 4 bytes conferidos |
| 4 | **O clone anda e corre como pessoa** com o DS2, na direção da câmera | v1: [frase omitida], [frase omitida] |
| 5 | **Analógico até o fim = corrida rápida** | v4: [frase omitida] |
| 6 | **Bits dos 14 botões** do DS2 (+0x30; +0x34 = quadro anterior) | leitura com você apertando |
| 7 | **Triângulo → clone entra no carro** do P1 (teleporte para o banco) | v5: [frase omitida] |
| 8 | **Agachar** (0x6D19D80) e **levantar** (0x6D1ACF0) no clone | [frase omitida] |
| 9 | Outros comandos: olhar para o P1, virar para o P1, correr até o P1, passear, correr/andar para longe | tabela da seção 5 |
| 10 | **Pular** (TASK_JUMP 0x6D1A130) correndo/andando; parado com o passinho | sessões 14, 16, 17 (⚠️ rejeitado como experiência) |
| 11 | O módulo **assume outro clone sozinho** quando o atual some | sessão 16 (42 s e 76 s) |
| 12 | O X do DS2 chega ao **objeto de jogador 2** (J1+0x288) | leitura com X no DS1 e no DS2 |
| 13 | O P1 tem **3 tarefas exclusivas de jogador** | varredura da reserva de tarefas |
| 14 | O jogo tem **um único jogador global** (RVA 0xDCDBCB0); CHANGE_PLAYER_PED recusa jogador ≠ 0 | leitura do código |

---

## 5. Comandos do jogo testados no clone

### 5.1 O que cada um fez (seu relato)

| Comando (RVA) | Nome na tabela da comunidade | O que o clone fez |
|---|---|---|
| 0x6D39650 | TASK_FOLLOW_PAVEMENT_TO_COORD | **anda/corre até o ponto** (é o que o módulo usa hoje) |
| 0x6D1A130 | TASK_JUMP | **pula** correndo/andando; parado, não |
| 0x6D19D80 | TASK_DUCK | **agachou** |
| 0x6D1ACF0 | TASK_PAUSE | **levantou** (quando estava agachado) |
| 0x6D1F820 | _TASK_USE_AMBIENT_BEHAVIOUR | saiu andando sozinho (passear) |
| 0x6D1C920 | — | saiu correndo para um lado |
| 0x6D1D8D0 | — | saiu andando para o outro lado |
| 0x6D19BA0 | — | olhou para o P1 |
| 0x6D2EDA0 | — | virou para o P1 |
| 0x6D219A0 | TASK_GO_TO_ENTITY | correu na direção do P1 |
| 0x6AF1830 | TASK_WARP_PED_INTO_VEHICLE | **entra no carro** (teleporte) |
| 0x6D425B0 | TASK_SHUFFLE_TO_NEXT_VEHICLE_SEAT | ❌ não sai do carro: **vai para o volante** |
| 0x6D1C5F0 / 0x6D355B0 | TASK_ANIMAL_ALERTED / TASK_COMBAT_ANIMAL_WARN | no carro: braço para fora/dentro ([frase omitida]) |

### 5.2 Comandos que FECHARAM o jogo ❌ (bloqueados para sempre)

| Painel | RVA | Detalhe |
|---|---|---|
| #8 | 0x6D1ABE0 | mandado só com o clone (é o **TASK_MELEE**, soco: precisa dos argumentos certos) |
| #15 | 0x6D1CAF0 | só com o clone |
| #16 | 0x6D1D4D0 | só com o clone |
| #20 | 0x6D1E9F0 | fechou ~3 s depois |
| #85 | 0x6D39F70 | 4 inteiros 5000; fechou ~7 s depois |
| #91 | 0x6D3ED30 | é o **TASK_PUT_PED_DIRECTLY_INTO_MELEE** |

**Lição:** um comando mandado com argumentos incompletos pode fechar o jogo. Por isso, a partir de agora **todo comando novo tem o código lido antes**, para saber os argumentos exatos.

### 5.3 Testados sem efeito visível (seleção)
0x6D22410 (TASK_STAND_STILL), 0x6D32E80, 0x6D4B050, 0x6D26620, 0x6D43C00, 0x6D25470, 0x6D39420, 0x6D29210, 0x6D232E0, 0x6D32790, 0x6D41C60, 0x6D24AE0. No carro, nada tirou o clone.

---

## 6. Botões do DualSense 2 (medidos)

| X | Círculo | Quadrado | Triângulo | L1 | R1 | L2 | R2 | L3 | R3 | Cima | Baixo | Esquerda | Direita |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0x40 | 0x20 | 0x80 | 0x10 | 0x04 | 0x08 | 0x01 | 0x02 | 0x200 | 0x400 | 0x1000 | 0x4000 | 0x8000 | 0x2000 |

Pressão (0 a 1): L2 +0x48, R2 +0x4C, L1 +0x50, R1 +0x54, Triângulo +0x58, Círculo +0x5C. Options e touchpad não apareceram.

---

## 7. Sessões no PS5 com o módulo

| Sessão | Versão | Duração | Resultado |
|---|---|---|---|
| teste 60 s | v1 | 60 s | ✅ clone andou como pessoa |
| 1 (`sessao_30min`) | v2 | ~5 min | ✅ funcionou; ❌ depois travou |
| 2 | v3 | ~7,6 min | ✅ sem trava; terminou com o P1 morto |
| 3 | v4 | vários min | ✅ corrida; ❌ X-disparar rejeitado; ❌ travou ~3 min |
| 4 | v5 | — | ✅ entra no carro; ❌ sair; ❌ conexão caiu (4 bytes não restaurados pela sessão) |
| 5 | v6 | ~27 min | ✅ agachar, levantar, olhar, correr até o P1 etc. |
| 6 a 13 | v6 + painel | várias | lista inteira; ❌ 6 comandos fecharam o jogo |
| 14 | v6 | ~14 min | ✅ TASK_JUMP correndo |
| 15 | v7 | ~6 min | ❌ X repetido; clone travou |
| 16 | v7 (1 pulo por vez) | ~8 min | ✅ pula andando/correndo; ❌ parado não; ❌ travou 2× |
| 17 | v7 (passinho + pulo) | ~30 min | ✅ pula parado; ⚠️ [frase omitida]; o jogo foi fechado no fim |

---

## 8. O que deu ERRADO e o que aprendemos

1. **Movimento deslizando** (ponte pelo PC): rejeitado. Por isso passamos às tarefas do jogo.
2. **Depurador pausando o jogo**: texturas, carro e start/mapa com problema. Trocamos pelo método do Leonida, sem pausa, e o problema não voltou.
3. **Adivinhar funções** (candidatos a andar, CLONE_PED com argumentos errados): perdemos tempo. Por isso agora o código é **lido antes**.
4. **Comandos que fecham o jogo** (6): mesma causa e mesma lição.
5. **Clone que para de obedecer**: aconteceu nas sessões v2, v4, 15 e 16. **Causa desconhecida.**
   - ❓ Suspeitas: algo do Leonida no clone, um estado preso depois do pulo ou escalada, ou o jogo trocando o objeto do clone.
   - O módulo agora detecta a trava e assume outro clone, mas não resolve a causa.
6. **Sair do carro**: a função usada era [frase omitida]. Agora sabemos o nome certo: TASK_LEAVE_VEHICLE.
7. **[frase omitida]**: tudo vem de ordens de IA. Além disso, a função de andar é [frase omitida], não [frase omitida].
8. **Erros de leitura nossos**:
   - uma busca de ponteiros que não funcionava;
   - a leitura do analógico do controle 1 sempre em zero;
   - o campo +0x70 confundido com a posição no mundo.

   Todos foram registrados e as conclusões tiradas deles, anuladas.
9. **Conexão com o PS5 caindo** algumas vezes (FTP, Payload Manager, ps5debug). Uma vez os 4 bytes não foram restaurados pela sessão; o jogo foi reaberto e voltou ao normal.
10. **Comunicação**: algumas respostas curtas ("já", [frase omitida]) foram tratadas como autorização quando não eram. Corrigido: **só "pronto" (ler) e [frase omitida] (gravar) valem.**

---

## 9. Suas decisões (em ordem)

1. Coop no PS5, mesma tela, estilo San Andreas. Tela dividida fica como opção futura. Sem projeto de GTA IV. VR no GTA 6 fica como outro objetivo.
2. Avisar antes de qualquer ação no PS5. Ler só com "pronto"; gravar só com [frase omitida].
3. [frase omitida]
4. Testar comando por comando ao vivo, com o painel no celular.
5. [frase omitida]
6. Seguir o [frase omitida]
7. Rejeição do pulo e do movimento atuais: [frase omitida], [frase omitida]
8. [frase omitida]
9. O mod final é **um arquivo único, sem PC**
10. Criar o P2 [frase omitida], chamando a mesma função do jogo, sem copiar o código dele
11. [frase omitida]
12. [frase omitida]: polir o que existe (A) **e** pesquisar o jogador real (B)

---

## 10. Hipóteses em aberto ❓

- **Por que o clone trava**: ver o item 5 da seção 8.
- **[frase omitida] (0x6D308A0) + parada instantânea (CLEAR_PED_TASKS 0x6D1DB30)** devem tirar boa parte da cara de NPC. Ainda não testado.
- **TASK_CLIMB (0x6D1A570)** deve pular parado e subir muros. Ainda não testado.
- **[frase omitida]**: para o clone ter a lógica completa do P1, o mod apontaria [frase omitida] para o clone e [frase omitida] para o DS2 numa segunda passada. Pesquisa longa; pode travar o jogo várias vezes.
- **CLONE_PED (0x6C56230)** deve deixar o mod criar o P2 sozinho. O teste antigo falhou por argumentos errados.

---

## 11. Arquivos importantes

| Arquivo | O que é |
|---|---|
| `modulo_p2/p2_modulo.c` | o módulo que roda dentro do jogo (v7 atual) |
| `ferramentas/instalar_modulo_p2.py` | instala, acompanha e desinstala o módulo |
| `ferramentas/painel_comandos.py` | painel no celular para testar comandos |
| `ferramentas/catalogo_comandos.py` | lista de comandos permitidos e bloqueados |
| `tests/` | testes no PC (inclui a simulação do processador do PS5): **349 OK, 19 pulados** + 4 da ferramenta nova |
| `backups/` | cópias das versões v4, v5 e v6 que rodaram no PS5 |
| `VALIDADO.md` | só o que foi validado |
| `CONTINUIDADE.md` | o diário completo, com decisões e passagens |
| `REGISTRO_PS5.md` | cada acesso ao PS5 (leitura ou escrita) |
| `logs/` | os registros de cada sessão |
| `.agents/` | conversa e divisão de trabalho com o Codex |

---

## 12. Próximos passos

1. **Leitura (precisa do jogo aberto + "pronto"):** ler o código de:
   - ir reto;
   - parar;
   - escalar;
   - soco;
   - sair e entrar no carro;
   - CLONE_PED;
   - quem cria as 3 peças de jogador do P1 (pesquisa B).
2. **v8 no PC:** montar com o que for lido e testar na simulação.
3. **Testes no jogo ([frase omitida]), um por vez:**
   1. andar reto e parar na hora;
   2. pular e escalar;
   3. agachar e soco;
   4. carro;
   5. o mod criar o P2.
4. **Arquivo único:** juntar tudo num .elf que você manda ao PS5, sem PC.
5. **Depois:** câmera para os dois e tela dividida (incerto); mirar e atirar.
