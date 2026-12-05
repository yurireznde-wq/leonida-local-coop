# Mapa de entrada

Fonte de verdade para bits observados: VALIDADO.md, secao Botoes do DualSense 2. A captura independente dos botoes foi validada em 04/12/2026; o envio de cada acao ao P2 ainda nao.

| Entrada DS2 | Campo / mascara observada | Estado da acao em P2 |
|---|---|---|
| Analogo esquerdo | CPad1 +0x38/+0x3C | Movimento animado validado pelo usuario em sessoes anteriores |
| X | CPad1 +0x30, 0x40 | Captura validada; salto nao implementado/validado |
| Circulo | CPad1 +0x30, 0x20 | Captura validada; acao original do P2 pendente |
| Quadrado | CPad1 +0x30, 0x80 | Captura validada; acao original do P2 pendente |
| Triangulo | CPad1 +0x30, 0x10 | Entrada no carro por comando provisoria; saida nao funciona |

Demais bits e pressao: ver VALIDADO.md; ainda nao associar automaticamente cada bit a uma acao do jogo.

## Captura bruta DS2 observada no PS5 (VALIDADO.md; log botoes_ds2_20261204_134906.json)

`CPad1 = base+0xE063630+0x5C0`. Em +0x30: mascara segurada; em +0x34: estado dos botoes no quadro anterior (corrigido pelo teste do YR-LCoop.elf no PS5 em 04/12). `apertou = atual & ~anterior`; `soltou = anterior & ~atual`; `manteve = atual & anterior`. O log de 20 s teve 974 leituras e 55 mudancas; +0x34 correspondeu ao +0x30 anterior em todas essas mudancas. Uma amostragem anterior teve 1293/1296 correspondencias, portanto nao pressupor leitura atomica do par em toda amostra. A fonte do modulo (`p2_modulo.c:357-361`) implementa borda de aperto. Botao X como salto no jogo e uma associacao de contexto; no P2 ainda sem execucao.

| Botao | Mascara em +0x30 | Acao P2 validada |
|---|---:|---|
| L1 | 0x04 | Nao |
| R1 | 0x08 | Nao |
| L2 | 0x01 | Nao |
| R2 | 0x02 | Nao |
| L3 | 0x200 | Nao |
| R3 | 0x400 | Nao |
| Cima | 0x1000 | Nao |
| Baixo | 0x4000 | Nao |
| Esquerda | 0x8000 | Nao |
| Direita | 0x2000 | Nao |

Pressao em float 0..1 observada: L2 +0x48, R2 +0x4C, L1 +0x50, R1 +0x54, Triangulo +0x58, Circulo +0x5C. Options e Touchpad nao medidos. P1 X em `logs/tarefas_p1_20261204_150348.json` coincide com nova tarefa de vtable 0xA2269C8, mas uma amostra nao identifica a funcao.

Proposta alternativa 2026-12-04: ponte de botoes `ferramentas/ponte_botoes_p2.py` observa CPad1 pelo modulo v6 e envia Circulo ao clone (agachar/levantar por comandos validados previamente). Apenas testes locais 5 OK; nao declarar acao pelo controle 2 como validada ate teste PS5 e relato visual. X = 0x40 continua observado, salto sem acionamento nesta ponte.
