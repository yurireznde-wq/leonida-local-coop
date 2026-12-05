# Hipoteses e evidencias

| ID | Hipotese | Evidencia | Estado |
|---|---|---|---|
| H1 | Apenas analogicos do DS2 sao capturados | Contradita por medicao de 14 botoes em VALIDADO.md e logs/botoes_ds2_20261204_134906.json | Rejeitada para captura; nao prova execucao de acoes |
| H2 | A estrutura de jogador 1 e atualizada, mas a logica de acao usa um unico jogador principal | REGISTRO_PS5.md 03/12 18:57-19:06; COORDENACAO 04/12 16:40 | Forte para caminho observado, ainda incompleta para todas as acoes |
| H3 | RVA 0xD7B55F8, apontando a CPad0+0x8, seleciona o controle do jogador | Log da varredura completa; sem xrefs de leitura ainda | Candidata, nao confirmada |
| H4 | O clone e NPC sem contexto de jogador | Movimento usa tarefa de NPC em modulo_p2; arvores de P1 tem classes exclusivas | Candidata; identidade/necessidade exata nao demonstradas |

- Correcao 2026-12-04, Codex: 0 xrefs RIP para 0xD7B55F8 nao identifica seu papel; H3 permanece baixa confianca. As classes so-do-P1 sao exclusivas apenas nas 3 fotos observadas. 
- H5 (salto): vtable 0xA2269C8 apareceu uma vez no mesmo instante de X do DS1 (21,03 s); candidato de salto, nao confirmado. Proximo: repetir X isolado, ler vtable/metodo e observar efeito.


- H6 (novo, 2026-12-04): objeto D7B55xx e da classe 0x9FB0470. Nao sustentado: qword D7B55D8 aponta codigo 0x28E6EC0 e D7B55F8 aponta CPad0+8; falta ler inicio/vtable. Baixa confianca.
- H7 (novo): transplantar tarefa A237618 para clone reutiliza P1. Risco concreto no codigo lido pelo Claude: metodo [32] 0x1C7A320 cita ped global P1. Efeito no clone nao testado; nao executar sem associacao objeto->ped comprovada.


Atualizacao 2026-12-04: H6 enfraquecida pela leitura do Claude de 0xD7B54F8..0xD7B56F8, sem qword base+0x9FB0470. Scanner de qword exato preparado no PC e testado, ainda nao executado no PS5. H5 permanece candidata de uma unica coincidencia com X; a busca de xrefs para a vtable deve identificar o construtor antes de qualquer teste de tarefa no clone.

- 2026-12-04, correcao de IDs: H7 ja nomeava o risco de transplantar A237618 e acessar P1 global. O Claude chamou H7 o caminho por pedido em componente 0x2C; para manter IDs unicos, registrar esse caminho como **H8**. Evidencia: vtable 0xA2269C8, construtor 0x75C5760, no 0x5811B90 consome pedido 2. Ainda hipotese de salto (um X) e de aplicabilidade ao clone (componente/no nao lidos). Teste de leitura preparado pelo Claude; nao executado no PS5.

- Correcao 2026-12-04 apos teste visual do usuario: H8 (pedido 2 isolado no componente dispara salto) **rejeitada**; o campo e consumido sem pulo. Novo caminho H9: no 0x5812180/vt 0xA135E30 de grafo cria tarefa 0xA2269C8 quando a condicao de parametro for atendida; identificar parametro X e frame de cada ped. Leitura de codigo do Claude, ainda sem validacao de P2. Cheat paralelo criado para receber essa ligacao quando conhecida; so conta X por enquanto.
