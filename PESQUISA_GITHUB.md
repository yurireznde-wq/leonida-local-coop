# Leonida Local Coop — projetos relacionados no GitHub

**Pesquisa em 02/12/2026.** Objetivo: GTA VI offline no PS5 13.60 com dois DualSense, dois personagens, câmera compartilhada e eventual split-screen. Confirmei a existência dos repositórios e as declarações de seus autores. **Não executei jogos, payloads, controles nem testes no PS5 do usuário.** Resultados em README/release são relatos dos autores.

## Bases mais próximas

| Projeto | O que documenta | Como pode ajudar | Limite conhecido |
| --- | --- | --- | --- |
| [GTA V PS5 Local Coop](https://github.com/Dhinesh0906/gta-v-ps5-local-coop) | Código `source/`, licença GPL-3.0 e releases; autor relata P2 controlável com dois DualSense e split-screen horizontal em GTA V PS5 `PPSA04264 01.011.001`. | Base estrutural mais próxima para entrada, personagem, câmeras e saída dividida em PS5. | **É GTA V, não GTA VI.** Autor diz que loader 040 funcionou em 13.60; novo loader 043/guarda de câmera não foi retestado em 13.60. Paridade de P2, FPS e reinício frio não comprovados. |
| [TwoPlayerMod](https://github.com/BenjaminFaal/TwoPlayerMod) | Fonte GPL-3.0 para segundo personagem com gamepad USB em GTA V PC, via ScriptHookV .NET. | Organização da entrada e ações de P2. | PC, não PS5; README não comprova split-screen nem P2 completo. |
| [DLuz GTA5 Cooperativo](https://github.com/dluzgames/DLuz-GTA5-Cooperativo) | Autor anuncia coop local e split-screen em GTA V PC; release descreve correção de P2 controlando P1. | Lista de falhas/fluxos a verificar: atribuição de controles, troca de modo de câmera. | Repositório apresenta instaladores/arquivos compilados e produto comercial; não usar como base de código sem fonte e licença claras. Alegações não testadas aqui. |

## Coop de San Andreas e outros GTA

| Projeto | O que oferece | Limite para o nosso caso |
| --- | --- | --- |
| [SA:COOP](https://github.com/Karimov-Akbar/sa-coop) | Código e releases para 2–4 jogadores na história de GTA SA `1.0 US` no PC **em instâncias ligadas por rede**. | Bom para arquitetura de personagem, missão, veículo e save; não é dois jogadores no mesmo PS5 nem split-screen. |
| [SACoop de Parricidium](https://github.com/Parricidium/SACoop) | Projeto pré-alpha de coop de história no GTA SA PC, com fonte e lista explícita do que funciona/falta. | Rede/instâncias separadas; o próprio autor diz que ainda não fez teste real completo entre amigos. |
| [gta-coop de Multiplayer Everything](https://github.com/multiplayereverything/gta-coop) | Derivado de CoopAndreas, GPL-3.0, coop de história de GTA SA PC pela rede. | Referência de sincronização, não de split-screen em PS5. |
| [sa-coop-de](https://github.com/RAZORRZR0/sa-coop-de) | Port experimental para San Andreas Definitive Edition no PC. | Outra versão/plataforma; não comprova coop local em uma tela. |
| [GTACoop](https://github.com/Guad/GTACoop) | Coop pela rede para GTA V PC; estudar limites de estado e sincronização. | Não é uma solução de dois controles numa única instância de GTA VI PS5. |

## Entrada e infraestrutura PS5

| Projeto | Uso possível | Limite conhecido |
| --- | --- | --- |
| [AnyController](https://github.com/BallerIsLeet/AnyController) | Código de controles virtuais DualSense; autor declara teste em PS5 13.60 e múltiplos controles. | Para controles alternativos, não cria P2 no GTA VI. Com dois DualSense nativos, pode ser desnecessário. |
| [Ghostpad](https://github.com/srbraboo/Ghostpad) | Pesquisa/código sobre controle virtual e atribuição a usuário PS5. | Não substitui lógica de personagem e câmera do jogo. |
| [ps5-dualsense-overlay](https://github.com/erickdavestech/ps5-dualsense-overlay) | Overlay que mostra eventos de DualSense; autor declara teste em 13.60. | Referência diagnóstica, não coop. |
| [ps5-payload-sdk](https://github.com/ps5-payload-dev/sdk) | Ferramentas de build para payload PS5 referidas pelo projeto GTA V Local Coop. | SDK não fornece integração de GTA VI pronta. |

## O que ainda não foi demonstrado

- Nenhum repositório desta lista comprova **GTA VI PS5 modo história com dois personagens locais e split-screen** no console do usuário.
- No projeto GTA V PS5, a evidência de 13.60 descrita pelo autor diz respeito ao loader original 040; não estender a confirmação para outros loaders, versões do jogo ou GTA VI.
- Coop pela rede em San Andreas/PC resolve parte da lógica de múltiplos jogadores, mas não demonstra duas câmeras e duas viewports numa instância de GTA VI.
- “Leonida Mod Menu” continua sendo apenas um nome citado, sem repositório correspondente confirmado nesta pesquisa. “Vice Mod Menu” encontrado é [vice-mod-menu-ps5](https://github.com/Kuroosh/vice-mod-menu-ps5), de GTA VI, mas seu README não descreve coop local.

## Ordem de reaproveitamento

1. Examinar a fonte do **GTA V PS5 Local Coop** por módulos: identidade dos dois controles, criação/controle de P2, câmera compartilhada, segunda câmera e composição da tela. Registrar quais partes dependem do título e versão de GTA V.
2. Usar **TwoPlayerMod** e os projetos de San Andreas apenas para padrões de entrada, estado do personagem, veículos, missões e recuperação de erros.
3. Validar em etapas no ambiente do usuário: dois DualSense identificados separadamente; P2 controlável; câmera compartilhada; duas viewports; split-screen e HUD. Cada etapa exige resultado observado antes da próxima.
4. Conferir licença e avisos antes de copiar código ou publicar derivados. Não distribuir assets, executáveis ou arquivos protegidos do jogo; não atuar em GTA Online.

## Método quando surgir uma dificuldade

Antes de criar um módulo, procurar no GitHub pelo erro e por nomes próximos: `GTA VI`, `GTA V`, `San Andreas`, `PS5 local coop`, `two player`, `split screen`, `DualSense`, câmera e firmware. Ler código, issues e notas de release do autor. Comparar a versão do jogo e o ambiente de teste com o nosso; anotar o que é reaproveitável e o que só serve de referência. Se uma base compatível existir, começar por ela. Registrar testes nossos separadamente das alegações dos autores.

**Pendências:** inspecionar código dos módulos prioritários; confirmar licenças de qualquer trecho usado; testar no PS5. **Próximo passo:** análise de fonte do GTA V PS5 Local Coop, sem executar payloads nesta fase de pesquisa.

## Ampliação da busca — 02/12/2026

| Projeto | Parte que pode ajudar | Limite verificado na documentação |
| --- | --- | --- |
| [ps5-mcp](https://github.com/leolobato/ps5-mcp) | Fonte e notas de pesquisa sobre controle virtual e atribuição de usuário; autor relata validação em firmware 13.60. | Voltado a controle remoto/captura; não cria P2 no GTA VI. Não precisamos de pad virtual se dois DualSense nativos forem lidos separadamente. |
| [ProsperoLight](https://github.com/BlackBearRevived/ProsperoLight) | Código e [notas de DualSense](https://github.com/BlackBearRevived/ProsperoLight/blob/main/docs/DUALSENSE.md) para descobrir usuários, preservar slots e tratar desconexão/reconexão. | É cliente Moonlight para PS5; outro aplicativo e outra rota de entrada, não mod de GTA. |
| [RAGECOOP-V](https://github.com/RAGECOOP/RAGECOOP-V) | Fonte de coop em GTA V PC com sincronização de jogador, NPC, veículos e projéteis. | Cada jogador usa outra instância pela rede; não resolve câmera compartilhada ou tela dividida numa única instância PS5. |
| [Nucleus Co-op](https://github.com/SplitScreen-Me/splitscreenme-nucleus) | Código GPL-3.0 para distribuir controles e compor janelas de várias instâncias no PC. | O próprio projeto diz que não adiciona coop a jogo solo; requer jogo com rede/LAN ou outro mod. Não se aplica diretamente ao PS5. |
| [True-GTA](https://github.com/PhialsBasement/True-GTA) | Modelo de teste automatizado de patches: bytes originais, endereços e detecção de sobreposição com VI-Patch. | Não implementa segundo jogador. GPL-3.0; aproveitamento de código exige cumprir a licença. |

**Resultado da ampliação:** encontrei referências melhores para atribuição dos controles e verificação de patches, mas nenhuma prova pública nesta busca de coop local de GTA VI no PS5. Repositórios associados à redistribuição de builds proprietárias/vazadas não entram como base do projeto. Nenhum dos cinco projetos acima foi executado neste PC ou console.

## Diagnóstico de entrada — pesquisa em 03/12/2026

| Fonte original | Achado útil | Limite para a sonda P1/P2 |
| --- | --- | --- |
| [ps5-dualsense-overlay](https://github.com/erickdavestech/ps5-dualsense-overlay) | Fonte GPL-3.0-or-later e release cujo autor declara teste em 13.60. Seu `probe/README.md` documenta que um payload isolado não abriu o DualSense (`0x809B0081`); o renderer em `SceShellUI` usa `scePadOpen`/`scePadReadState`. Cópia local no commit `e1de419707860a8da01d3604b0b5632771159756`. | A implementação publicada observa o usuário em primeiro plano, não dois usuários simultâneos. Seu build requer ambiente POSIX, SDK e dependências; ainda não reproduzido neste PC. |
| [PS5-Suite](https://github.com/manos555555/PS5-Suite) | Fonte GPL-3.0, commit local `9aebf59fa756dd2b7e86987debf1e72520a3c43d`; o código de `padinfo` lista usuários e tenta ler controle por ponte remota. | Escolhe um controle e usa attach/chamada remota em processo do sistema. O próprio código menciona falha histórica ao abrir vários handles; não foi executado nem usado como base binária neste PS5. |
| [Ghostpad](https://github.com/srbraboo/Ghostpad) | Pesquisa de controles virtuais e leitura em contexto de outro processo, commit local `f6c75494d00e4362052071b3fabe88c40e9b6203`. | O README cita `hidDumper`, mas essa pasta não apareceu na cópia do HEAD consultado. Não prova leitura de dois DualSense neste equipamento. |
| [ps5debug-NG](https://github.com/Pharaoh2k/ps5debug-NG) | Protocolo público de depuração e chamadas remotas, commit local `8c399cf80ce9a70153ddf79316354b5b4fc765ec`. | A porta do serviço não estava ativa; chamadas remotas podem interferir no processo alvo. Não foi iniciado. |

Essas fontes orientaram uma [sonda de software](sonda/README.md) própria e limitada no tempo. O teste no PC não valida a ABI real, a posse do controle em `SceShellUI` nem o firmware do usuário. Preservar as licenças GPL de qualquer derivação.
