# Estudo no PC: segundo personagem e câmera (03/12/2026)

## Atualização de 03/12/2026 — criação de P2 ainda não pronta para PS5

A [pesquisa pública do ViceHook sobre criação de entidades](https://github.com/0x000NULL/vicehook/blob/main/docs/SPAWNING.md) afirma que, **na versão Xbox 1.0.2.1 sob VIctory**, a criação usa chamadas assíncronas que devolvem um objeto de tarefa; o personagem só aparece depois, e liberar a tarefa cedo pode causar falha. O mesmo projeto relata testes de spawn no jogo nessa plataforma. **Isso não foi verificado no PS5 PPSA38500 01.002.001**; offsets e tokens da versão Xbox não podem ser transplantados.

Essa evidência enfraquece a proposta anterior de chamar `CREATE_PED`/`CLONE_PED` como se o retorno já fosse uma entidade. `prototipos/p2_nativas.c` foi corrigido para **recusar** preparar `CLONE_PED` enquanto não estiver confirmado. O teste `tests/modulo_coop.cmd` passou após a correção. A leitura dos dois DualSense e da posição de P1 permanece validada; o bloqueio é a criação do personagem na thread de script e a confirmação do resultado no GTA VI do PS5.

Na fonte pública atual do Vice Mod Menu PS5, `Invoker::HasScriptThread()` depende de `scrThreadReady`, mas não encontramos atribuição que ative esse campo na fonte examinada. Portanto, esse repositório demonstra uma **guarda pretendida**, não um teste nosso de chamadas nativas funcionais. O teste anterior de `PLAYER_PED_ID` inválido continua sem causa única demonstrada.

**Próxima etapa necessária antes de criar P2 no console:** identificar uma rota de thread de script da versão PS5 e o ciclo de criação/remoção específico dela, com confirmação de entidade e limpeza. Só depois compilar um ELF de teste. O ELF v1 continua não executar.

**Feito pelo Claude Code, só no PC.** Nenhum acesso ao PS5. Nenhum código de terceiros foi copiado para o projeto. Tudo abaixo é **leitura de fonte** e **proposta**. Nada foi testado no jogo.

## 1. Como a base GTA V PS5 faz o coop

Fonte: `referencias/gta-v-ps5-local-coop`, commit `3beaec7`, GPL-3.0, pasta `source/loader043/trainers/`.

| Camada | O que faz | Arquivo |
| --- | --- | --- |
| 1. Entrada no jogo | O payload acha o processo do GTA V e lê a tabela de funções de script. Em seguida troca **um** ponteiro: o de `PLAYER_ID` usado pelo script fixo `main_persistent` (índice 858). Assim o código do mod roda **dentro da thread de script, a cada quadro**, e depois chama a função original. | `console-autoload.c` (`find_native_slot`, `install_*`) |
| 2. Ponte | O código injetado recebe uma [frase omitida] (mailbox) em memória e chama funções do jogo por **endereço fixo**. Cada chamada passa um contexto `{resultado, nº de args, args}`. | `bridge.c`, `coop-session.c` (macro `N(...)`) |
| 3. Funções do jogo usadas | São ~200 funções nativas com endereço fixo de `PPSA04264 01.011.001`, geradas offline por um script. Exemplos: `CREATE_PED`, `REQUEST_MODEL`, `TASK_GO_STRAIGHT_TO_COORD`, `CREATE_CAM`, `RENDER_SCRIPT_CAMS`. | `coop-native-handlers.h` |
| 4. Lógica do P2 | O fluxo é: carregar modelo → criar personagem perto do P1 → marcá-lo como entidade de missão → blip "Player 2" → mover por *tasks* conforme o controle 2 → renascer perto do ponto da morte → limpar tudo ao sair. | `coop-session.c` (`begin_model`, `spawn_character`, `respawn_tick`) |
| 5. Câmera | O mod cria uma câmera de script própria (`DEFAULT_SCRIPTED_CAMERA`), põe ela em órbita, aponta para o personagem e liga com `RENDER_SCRIPT_CAMS`. Se outra câmera assumir, ele desiste e devolve a câmera normal. | `coop-session.c` (`camera_tick`), `coop-camera-hold.c` |

**O que dá para aproveitar como ideia (GPL-3.0):** a ordem dos passos, as checagens de segurança (rede desligada, controle neutro, modelo válido, distância do chão, devolver câmera, limpar entidades) e a matemática da órbita. **O que não serve para o GTA VI:** todos os endereços, o índice 858, o nome do script e o layout de entrada de 402 ações.

## 2. O que existe publicamente para GTA VI `PPSA38500 01.002.001`

| Projeto | O que mostra | Limite |
| --- | --- | --- |
| [vice-mod-menu-ps5](https://github.com/Kuroosh/vice-mod-menu-ps5) (testado pelo autor em 13.60) | Tem `invoker.cpp` e `natives.hpp`. A lista de nativas foi gerada para **01.002.001**, com *hash* e endereço de cada uma. As chamadas rodam na **thread principal do jogo**, através de um gancho na entrada GOT de `scePadReadState` que aponta para um *code cave*. O payload pede a chamada por um bloco compartilhado e espera a resposta. Os argumentos usam 16 espaços de 8 bytes (Entity e Vector3 ocupam 2). O spawner de veículos usa funções internas da engine, não `CREATE_VEHICLE`. | **Sem licença:** só estudar, **não copiar código**. `CREATE_PED` está marcado pelo autor apenas como "likely". Na parte lida (~40 kB de 1,9 MB) **não apareceu nenhuma nativa de câmera (`*_CAM*`) nem de controle**. Não cria personagens. |
| [VI-Patch](https://github.com/ZiZc3/VI-Patch) (já está no seu Payload Manager) | São *patches* de bytes (XML ou ELF) para 01.002.001/002. Incluem freecam, primeira pessoa, FOV da terceira pessoa e troca de modelo da Lucia por Mandy/Vicky. | Não usa nativas nem cria personagem. A licença não aparece. A freecam mostra que a câmera pode ser alterada por *patch*, mas o método não está documentado. |

**Conclusão:** no GTA VI as funções de script parecem seguir o mesmo modelo RAGE do GTA V (hash + função + contexto de argumentos). Isso é inferência a partir do código do Vice Mod Menu e **não foi verificado no seu console**. Os hashes são diferentes dos do GTA V. Os endereços valem só para `01.002.001`. Ninguém mostrou publicamente um segundo personagem ou uma câmera de script funcionando no GTA VI.

## 3. Equivalência GTA V → GTA VI

| Peça | GTA V (base) | GTA VI: o que se sabe | Situação |
| --- | --- | --- | --- |
| Rodar código a cada quadro na thread certa | Troca do ponteiro de `PLAYER_ID` no script persistente | Gancho GOT em `scePadReadState` + code cave (Vice Mod Menu) | Rota pública existe; **não testada aqui** |
| Chamar nativas | Endereço fixo + contexto | Endereço relativo ao eboot + 16 espaços | Rota pública existe; **não testada aqui** |
| Ler o controle 2 | `scePad` em usuário separado | Nossa sonda v0_3 leu P1 e P2 separados | **Testado no PS5 (03/12)** |
| Criar P2 | `REQUEST_MODEL` → `CREATE_PED` | `REQUEST_MODEL`, `HAS_MODEL_LOADED` e `CREATE_PED` ("likely") listados; `CLONE_PED` listado | Endereço sem confirmação |
| Mover P2 | `TASK_GO_STRAIGHT_TO_COORD`, `TASK_JUMP`… | Há nativas `TASK_*` (entrar em veículo, animação); `TASK_GO_*` não foi visto | **Desconhecido** |
| Câmera compartilhada | `CREATE_CAM` + `RENDER_SCRIPT_CAMS` | Não vista na parte lida | **Desconhecido: maior lacuna** |

## 4. Proposta de caminho (não aprovada, não testada)

**Etapa A, no PC, sem console:**
1. Ler `natives.hpp` inteiro e procurar `CAM`, `RENDER_SCRIPT_CAMS`, `TASK_GO`, `CREATE_PED`, `CLONE_PED` e `SET_PED_AS_GROUP`. Anotar a confiança que o autor dá a cada uma.
2. Escrever **nosso próprio** módulo de chamada de nativas com base na base GPL-3.0 do GTA V, sem código do Vice Mod Menu. Ele deve recusar rodar se o jogo não for `PPSA38500 01.002.001`.
3. Ligar os protótipos `prototipos/estado_coop.c` e `camera_compartilhada.c` a esse módulo, ainda em teste simulado.

**Etapa B, no PS5, cada passo com seu aviso e sua aprovação:**
1. **Só leitura:** chamar `PLAYER_PED_ID` + `GET_ENTITY_COORDS` e gravar no log. Não cria nada.
2. **P2 parado:** criar um personagem perto do P1 em área aberta e apagá-lo depois de 10 s. Não salvar o jogo durante o teste.
3. **P2 andando:** mover o P2 com o analógico do controle 2.
4. **Câmera:** só depois de encontrar as nativas de câmera, ou o método da freecam do VI-Patch.

**Riscos:** o jogo pode travar; salvar com o P2 existindo pode gravar algo estranho; o gancho de `scePadReadState` mexe exatamente na leitura de controle, que é o que estamos usando. Por isso cada etapa da parte B precisa de aprovação específica e deve rodar uma vez por boot.

## 5. Busca na lista completa e na freecam do VI-Patch (03/12/2026, continuação)

Fiz só leitura de arquivos públicos na web, sem salvar nada e sem copiar código.

**Lista de nativas do Vice Mod Menu (`include/natives.hpp`, 01.002.001):** tem **6.631 entradas** com hash e endereço, mas só **~105 têm nome**. As outras 6.426 estão em `UNKNOWN`.
- **CAMERA:** só 2 entradas, ambas sem nome e marcadas "guess". Nenhum `CREATE_CAM`/`RENDER_SCRIPT_CAMS` identificado.
- **TASK:** apenas `TASK_ENTER_VEHICLE`, `TASK_WARP_PED_INTO_VEHICLE`, `TASK_PLAY_ANIM`, `STOP_ANIM_TASK` e `CLEAR_PED_TASKS_IMMEDIATELY`. **Não há `TASK_GO_*`**, ou seja, nenhuma função de [frase omitida].
- **PED:** `CREATE_PED` ("likely") e `CLONE_PED` (copia um personagem existente e dispensa carregar modelo). **ENTITY:** `GET_ENTITY_COORDS`, `SET_ENTITY_VELOCITY`, `SET_ENTITY_HEADING`, `DELETE_ENTITY`, `FREEZE_ENTITY_POSITION`, `SET_ENTITY_INVINCIBLE`, entre outras.
- O `natives.json` de origem não está publicado (404), então não dá para saber como os nomes foram atribuídos.

**Freecam do VI-Patch (`src/asm/freecam.asm`, de SoftCastleCode; comentários lidos):** ela documenta, para 01.002.001, **onde o jogo monta o quadro final da câmera**. É um ponto na atualização de câmera/viewport em que a freecam grava os vetores direita/frente/cima e a posição, antes de a imagem ir para a tela. A freecam também mostra:
- Um ponto na atualização dos controles, logo depois de o jogo atualizar **4 objetos de controle (CPad)**. A freecam lê o pad 1 ali e zera a entrada dele enquanto está ligada.
- As páginas de código do PS5 são **só execução**: ler código causa travamento. Por isso todo valor precisa ir embutido nas instruções.
- O layout do pad 1 (botões, analógicos) e o tempo de quadro.

**O que isso muda no plano (proposta):**
1. **Câmera compartilhada sem nativas de câmera.** No mesmo ponto em que a freecam grava a câmera, nosso código gravaria uma câmera posicionada atrás e acima do **ponto médio entre P1 e P2**, olhando para ele. A distância cresce quando eles se afastam. É exatamente o que `prototipos/camera_compartilhada.c` já calcula no PC. Isso **não foi testado** e depende de ler a posição do P2.
2. **P2 por `CLONE_PED`** (nomeado) ou `CREATE_PED` ("likely"). Os dois são candidatos; **nenhum foi confirmado**.
3. **Mover o P2:** sem `TASK_GO_*`, uma alternativa provisória seria `SET_ENTITY_HEADING` + `SET_ENTITY_VELOCITY` a partir do analógico do controle 2. Vai parecer "deslizar" sem animação de andar, mas serve para provar o conceito. Animação real exige identificar mais nativas.
4. **Os 4 CPad** sugerem que o jogo já atualiza mais de um controle. Investigar se o pad 2 do jogo corresponde ao nosso DualSense 2. É **inferência**, não verificada.

**Conflito a evitar:** a área de código extra (code cave) usada pelo Vice Mod Menu (`0x08F6A800`, até 0x1800 bytes) **se sobrepõe** às do VI-Patch (giroscópio `0x8F6A600–0x8F6ABxx`, freecam `0x8F6B000`). Nosso código precisará de uma área própria. Também não devemos rodar nosso teste junto com a freecam, o giroscópio ou o Vice Mod Menu.

**Licenças:** o VI-Patch não tem arquivo LICENSE (o método de FOV que ele usa é creditado como GPL-3). O Vice Mod Menu também não tem licença. Dos dois só tiramos **informação** (onde fica cada coisa); escrevemos nosso próprio código. Cada endereço precisa ser conferido na versão do jogo antes de qualquer uso.

## 6. Módulo próprio no PC (03/12/2026)

O usuário disse "bora" e confirmou o objetivo: **controlar o segundo personagem na mesma tela do primeiro**. Código novo, escrito para este projeto, em `prototipos/`:

| Arquivo | O que faz |
| --- | --- |
| `ponte_nativas.h/.c` | Monta os argumentos e chama uma nativa por `base do eboot + endereço`. **Recusa** se o jogo não for `PPSA38500 01.002.001`, se passar de 16 argumentos ou se o endereço for inválido. O formato de Entity/Vector3 é configurável (estilo GTA V ou a alegação pública para GTA VI), porque **ainda não sabemos qual é o certo**. |
| `camera_quadro.h/.c` | Transforma o centro e a distância calculados por `camera_compartilhada.c` nos vetores direita/frente/cima/posição, na convenção da freecam (Z para cima, yaw 0 = +Y). Não deixa a câmera passar do chão. |
| `movimento_p2.h/.c` | Converte o analógico esquerdo do controle 2 em direção e velocidade relativas à câmera, com zona morta, andar e correr. É provisório: o P2 desliza, sem animação. |

**Teste realizado no PC:** `tests/modulo_coop.cmd` compilou com `-Wall -Wextra -Werror` e passou nos 4 grupos (ponte, quadro da câmera, movimento, integração simulada de 2 s com P2 andando e a câmera acompanhando). Os testes antigos `camera_compartilhada.cmd` e `estado_coop.cmd` continuam passando. **Nada disso valida o jogo:** nenhum endereço foi usado de verdade e nada rodou no PS5.

**Ainda falta, antes de qualquer teste no console:** (1) um jeito próprio de rodar código na thread do jogo (gancho), sem colidir com VI-Patch e Vice Mod Menu; (2) confirmar no console o formato dos argumentos com uma chamada só de leitura (`PLAYER_PED_ID` + `GET_ENTITY_COORDS`); (3) confirmar `CLONE_PED` ou `CREATE_PED`; (4) o gancho de câmera.

## 7. Primeiro teste no console: só leitura, do PC (03/12/2026)

**Ferramenta pronta, não executada no PS5:** `ferramentas/sonda_leitura_p1.py`, que usa `ferramentas/ps5debug_leitura.py`. Ela fala com o **ps5debug-NG** (porta 744; já aparece no Payload Manager do usuário). Foi escrita a partir do `PROTOCOL.md` público.
- **Trava de leitura:** o cliente só tem 4 comandos (listar processos, info, mapa de memória, ler até 64 KiB). Escrever, chamar função, alocar ou depurar é bloqueado **antes** de enviar.
- **Guardas:** só segue se achar `eboot.bin` com `PPSA38500` e se o tamanho do eboot for `0x0E7C8000`. Também lê 7 bytes nos dois pontos documentados pela freecam do VI-Patch. Se forem os bytes originais, a versão bate. Se começarem com `E9`, algum patch (freecam) está ativo. Se forem outros, ela **para**.
- **O que lê:** o quadro da câmera (`+0x0D826970`) e o personagem do jogador (ponteiro em `+0x0DCDBCB0`, 1 KiB). Faz 20 leituras em 10 s enquanto o usuário anda em linha reta. Depois procura no PC qual campo é a posição: o que anda junto com a câmera e fica a menos de 15 m dela.
- **Log** em `logs/leitura_p1_<data>.json`, **sem o endereço do PS5**.
- **Teste no PC:** `py -m unittest tests/test_sonda_leitura_p1.py` passou nos 5 testes. Eles rodam contra um PS5 falso local e cobrem: fluxo completo achando a posição, escrita bloqueada sem envio, versão errada recusada, patch detectado, bytes desconhecidos recusados e leitura grande bloqueada.

**Para rodar no console (precisa de aviso e "pronto" do usuário):** jogo aberto no modo história offline, sem freecam, giroscópio do VI-Patch ou Vice Mod Menu ativos. Será preciso **iniciar o ps5debug-NG pelo Payload Manager**, o que é execução de payload e pede concordância específica; na sessão anterior a porta dele não estava ativa. O comando é `py ferramentas/sonda_leitura_p1.py --ps5 <endereço>`.

**Riscos conhecidos:** a leitura não altera o jogo. O próprio ps5debug-NG é um payload que fica rodando; nunca foi iniciado neste projeto e pode ter efeitos que não conhecemos.

## 8. Escolha do gancho para rodar código no jogo (proposta, nada escrito no console)

- **Onde rodar a cada quadro:** há duas opções documentadas publicamente.
  - (a) A entrada GOT de `scePadReadState` (usada pelo Vice Mod Menu). Basta trocar um ponteiro de dados, sem alterar código, e roda na thread principal justamente quando o jogo lê o controle.
  - (b) O ponto de atualização dos 4 CPad (usado pela freecam do VI-Patch), que altera código.

  **Preferência: (a)**, só quando o Vice Mod Menu **não** estiver carregado. A sonda de leitura confere se (b) está alterado.
- **Onde pôr nosso código:** não usar as áreas `0x8F6A600–0x8F6C0xx`, porque VI-Patch e Vice Mod Menu se sobrepõem ali. Proposta: pedir memória própria ao ps5debug-NG (`PROC_ALLOC`). Como as páginas de código do PS5 são só execução, os dados do nosso código ficam numa área separada de leitura/escrita.
- **Ordem:** (1) sonda só de leitura; (2) gancho que **só conta quadros**, sem chamar nativas, e se remove sozinho; (3) uma chamada `PLAYER_PED_ID` comparada com o ponteiro lido em (1), para confirmar o formato dos argumentos; (4) `CLONE_PED`/`CREATE_PED`; (5) câmera. Cada passo tem aviso e aprovação próprios.

## 9. Resultado da sonda só de leitura no console (03/12/2026)

**Testado no PS5 do usuário, só leitura.** Detalhes em `REGISTRO_PS5.md`.
- Versão `01.002.001` confirmada: imagem `executable` em `0x400000`, tamanho `0xE7C8000`. Os pontos da freecam estão originais.
- **Posição do P1 = `ped + 0x70`** (x, y, z). A matriz do personagem está em `+0x40..+0x7F` (direita, frente, cima, posição).
- O **quadro da câmera** tem o layout que a freecam descreve (4 vetores de 4 floats, posição em `+0x30`).
- Com isso, `camera_quadro.c` já tem as duas pontas de que precisa: onde ler o P1 e o formato onde gravar a câmera. Ainda falta: a posição do P2 (depende de criar o P2), o gancho e a escrita no quadro da câmera.
