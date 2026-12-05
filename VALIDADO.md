# VALIDADO — Leonida Local Coop (GTA VI PPSA38500 01.002.001, PS5)

Só entra aqui o que foi **testado no PS5** e, quando visual, **confirmado pelo usuário**.
Propostas e coisas só simuladas no PC ficam no CONTINUIDADE.md. Pedido do usuário em
04/12/2026: [frase omitida].

## P2 controlado pelo DualSense 2, com movimento real — VALIDADO (03/12/2026)

**O que funciona:** o clone criado pelo Leonida Menu anda e corre **como pessoa (não desliza)**,
pelo analógico esquerdo do DualSense 2, **na direção certa em relação à câmera**, enquanto o P1
continua no DualSense 1. Com o jogo seguindo normal (texturas, entrar no carro, start/mapa).

**Como:** módulo próprio que roda **dentro do jogo** (`modulo_p2/`), instalado por
`ferramentas/instalar_modulo_p2.py` como o Leonida instala o dele: aloca 1 página, copia a imagem
e troca só os 4 bytes do destino de `call trava` no tratador de `GET_ENTITY_COORDS`
(RVA 0x6B5D312). **Sem depurador e sem pausar o jogo.** No fim, os 4 bytes originais voltam.

| Teste no PS5 | Evidência | Resultado |
|---|---|---|
| Leitura (23:21–23:22) | logs `modulo_p2_20261203_232119.json`, `..._232301.json` | Controle 1 do jogo = DS2; analógico em +0x38/+0x3C; **para cima = −1** |
| Leitura (23:31) | log `modulo_p2_20261203_233208.json` | **X do DS2 = 0x40** em +0x30 |
| Módulo v1, 60 s (23:24) | log `modulo_p2_20261203_232552.json` | 24 tarefas, 0 erros; usuário: [frase omitida]; depois **[frase omitida]**: andou como pessoa, direção certa, jogo normal |
| Módulo v2, ~5 min (23:34) | `logs/sessao_30min.txt`, log `..._233951.json` | 453 tarefas, 0 erros; [frase omitida]; depois o clone parou de obedecer (de pé, no lugar) — **causa não descoberta** |
| Módulo v3, ~7,6 min (23:46) | `logs/sessao_30min_2.txt`, log `..._235414.json` | 1041 tarefas, 0 erros, **nenhuma trava**; terminou porque o **P1 morreu** e renasceu a ~5 km (relato do usuário) |

Medidas no PS5: o jogo chama o gancho ~286–343 vezes/s; relógio (rdtsc) ~1,59 GHz; reserva de
tarefas usada ~215–266 de 2500. Em todas as sessões os 4 bytes foram **restaurados e conferidos**.

**Parâmetros validados:** controle 1; zona morta 0,2; corre a partir de 0,75; tarefa
`IR_RETO_ATE_PONTO` (RVA 0x6D39650) com 2000 ms, renovada a cada 0,8 s ou 20°; parar = tarefa
de 500 ms no lugar; limite de 40 m do P1.

**Uso:** jogo com Leonida e um clone perto do P1, ps5debug-NG ligado, e
`py ferramentas/instalar_modulo_p2.py --ps5 <endereço> --loader <LeonidaLoader_v0.3b1.elf> --executar --duracao 1800`
(`--listar` só lê). Parar antes: criar o arquivo `logs/PARAR_MODULO_P2`.

**Sessão v4 (04/12/2026), relato do usuário:** "ele já corre disparado no joystick; se eu aperto e
seguro o X ele para e corre disparado de novo" → **validado: analógico todo = corrida rápida**.
**Rejeitado: X = disparar** (troca de velocidade recomeça a tarefa e o clone dá uma parada; não
acrescenta nada). Desde então o X fica **desligado por padrão** (`--botao-disparar 0`).

## Botões do DualSense 2 no objeto de controle 1 — VALIDADO (04/12/2026, só leitura)

`+0x30` = botões segurados; `+0x34` = botões apertados neste quadro. **Correção 04/12/2026 17:00 (YR-LCoop.elf no PS5, 55 mudanças):** `+0x34` é o estado de botões do **quadro anterior** (sempre igual ao `+0x30` da leitura anterior); apertou = `+0x30 & ~+0x34`, soltou = `+0x34 & ~+0x30`. Medido com o usuário
apertando na ordem (log `logs/botoes_ds2_20261204_134906.json`):

| X | Círculo | Quadrado | Triângulo | L1 | R1 | L2 | R2 | L3 | R3 | Cima | Baixo | Esquerda | Direita |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0x40 | 0x20 | 0x80 | 0x10 | 0x04 | 0x08 | 0x01 | 0x02 | 0x200 | 0x400 | 0x1000 | 0x4000 | 0x8000 | 0x2000 |

Pressão (float 0–1): L2 `+0x48`, R2 `+0x4C`, L1 `+0x50`, R1 `+0x54`, Triângulo `+0x58`,
Círculo `+0x5C`. Options e Touchpad **não apareceram** (provavelmente 0x800 e 0x100; não medido).

## Triângulo do DS2 põe o clone no carro do P1 — VALIDADO só a ENTRADA (04/12/2026)

Módulo v5 (reserva de 2 páginas, também funcionou). Com o P1 dentro de um carro e o clone perto,
Triângulo no DS2 → o clone é colocado no carro (`SET_PED_INTO_VEHICLE` RVA 0x6AF1830, banco −2).
Evidência: `logs/sessao_30min_4.txt` (entradas aos 33 s e 182 s) + relato do usuário.
**A saída não funciona:** 0x6D425B0 leva o clone para o volante (não é [frase omitida]).

## Comandos identificados testando ao vivo no clone (módulo v6, caixa de teste) — 04/12/2026

| Comando (RVA) | Argumentos usados | O que o clone fez (relato do usuário) |
|---|---|---|
| 0x6D19D80 (tarefa tipo 0x29) | clone, int 5000 | **agachou**, igual ao Círculo |
| 0x6D1ACF0 (tarefa tipo 0x8A) | clone, int 5000 (clone agachado) | **levantou** |
| 0x6D1F820 (tarefa tipo 0x4) | só o clone | **saiu andando** sozinho (2 vezes) |
| 0x6D1C920 (tarefa tipo 0x3A) | clone, alvo P1 | **saiu correndo para um lado** (talvez fugir do P1) |
| 0x6D1D8D0 (tarefa tipo 0xF7) | clone, alvo P1 | **saiu andando para o outro lado** (2ª vez) |
| 0x6D19BA0 (tarefa tipo 0xD) | clone, alvo P1, int 5000 | **olhou para o P1** (2ª vez) |
| 0x6D219A0 (tarefa tipo 0x57) | clone, alvo P1, int 10000, f 2,0, f 2,0 | **correu na direção do P1** ([frase omitida] na 3ª vez; 5ª vez: [frase omitida]); nem todo envio aparece (talvez só quando o P1 está longe) |
| 0x6D2EDA0 (tarefa tipo 0x4C) | clone, alvo P1, int 5000 | **virou para o P1** (2ª vez) |
| 0x6D1A130 (TASK_JUMP, hash comunitário 0xFB1F984EF51BF79E; vtabela final 0xA229C88) | clone, zeros, int 5000 | **pulou quando estava correndo** ([frase omitida], 04/12 ~18:30, sessão 14); parado: [frase omitida]. Pelo X do DS2 (módulo v7, sessão 16, ~18:50): [frase omitida]; o log confirma: 3 pulos parado, altura sem mudança |

No carro (clone de passageiro), 0x6D19BA0, 0x6D1C5F0, 0x6D355B0, 0x6D2E960, 0x6D221F0, 0x6D24E20,
0x6D425B0 (modo 16) **não tiraram o clone do carro** (sessão `logs/sessao_30min_5.txt`).

## X do DualSense 2 faz o clone pular — FUNCIONA, mas o usuário REJEITOU como experiência (04/12/2026 ~18:55, sessão 17)

**Correção ~18:57:** logo depois o usuário disse [frase omitida] / [frase omitida]. O pulo acontece, mas o clone se comporta
como NPC (ordens de IA). Não é o objetivo ([frase omitida]: P2 agindo como jogador). Fica como fato técnico, não como solução aceita.

Módulo v7 (`modulo_p2/`, ELF da sessão 17 registrado no REGISTRO_PS5.md). X do DS2 (borda, a pé) → TASK_JUMP 0x6D1A130 no clone
(clone, zeros, int 5000); as ordens de andar ficam travadas por 0,9 s; no máximo 1 pulo por janela.
- **Andando/correndo:** pula na hora (relato da sessão 16: [frase omitida]).
- **Parado:** o módulo anda 3 m para a frente da câmera e pula 0,3 s depois, porque o TASK_JUMP sozinho não
  pula com o clone parado. Relato do usuário: [frase omitida]. Log `logs/sessao_30min_17.txt`:
  6 pulos com o analógico solto, posição andando ~0,5–1 m em cada um, nenhum travamento.
- **Não validado:** o clone parou de obedecer 2 vezes na sessão 16 (em 20 s e 68 s); a causa é desconhecida e
  ainda não se repetiu na sessão 17.

## Ainda NÃO validado

- **Por que o clone travou** na sessão v2.
- **Módulo v4** (cópia em `backups/modulo_p2_v4_20261204/`; rodou no PS5 em 04/12 ~13:40, veja REGISTRO_PS5.md): em vez de
  desligar quando o clone some ou o P1 morre/renasce longe, espera e assume sozinho um clone
  perto do P1 lido ao vivo da tabela do Leonida. Só emulado no PC (287 testes OK). O núcleo do
  movimento é o mesmo das versões validadas. A v4 rodou no PS5 (corrida validada acima), mas a
  espera/troca de clone **não foi exercitada lá**. Os binários exatos de
  v1–v3 não foram guardados (foram recompilados por cima); o comportamento deles está nos logs.
- **Módulo v5** (04/12/2026, agora em `modulo_p2/`; a v4 continua no backup): Triângulo do DS2
  põe o clone no carro do P1 e tira dele; usa 2 páginas. Só emulado no PC (295 testes OK).
- **Módulo v7 além do pulo** (v6 + instalador em `backups/modulo_p2_v6_20261204/`): o resto (andar e carro)
  é o mesmo código da v6; o pulo está validado acima.
- Câmera compartilhada, carro, mirar/atirar, tela dividida, VR.
