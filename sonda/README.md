# Sonda de dois DualSense — estágio de software

**Estado em 03/12/2026:** lógica compilada e testada no PC com respostas simuladas. **Não é um ELF pronto**, não foi injetada nem executada no PS5 e não comprova dois controles físicos.

**Atualização em 03/12/2026:** há agora um ELF compilado em `../implementacao/ps5-dualsense-overlay-leonida/dist/Common_FPS_PS5_v1.2.1.elf`. A primeira versão foi enviada ao Payload Manager e tentou carregar no PS5, mas o log mostrou um símbolo C/C++ não resolvido; a coleta não iniciou. A declaração foi corrigida, o build passou novamente e o símbolo está definido no renderer. Depois da primeira tentativa, o console deixou de responder na rede; **não foi feita segunda execução**. O funcionamento dos controles físicos segue não testado. Não usar a primeira versão carregada no PS5.

**Decisão do usuário:** fazer os próximos testes no PS5 somente quando ele estiver em casa. O console está provavelmente desligado, então a falta de rede não comprova falha causada pela sonda. No PC, o bootstrap foi limitado a uma tentativa por processo `SceShellUI`; o build mais recente passou com SHA-256 `40b487e7f44d1c13e40e9cc8dd5a732b530bed9d471c71a71496768e3292185b`. Esse novo arquivo não foi enviado ao PS5.

## O que a sonda faz

- Lista até quatro usuários locais e escolhe os dois primeiros identificadores distintos.
- Para cada usuário, tenta obter o handle já aberto em `SceShellUI`; se não houver, tenta abrir um handle padrão (tipo 0, índice 0). Fecha somente os handles que ela abriu.
- Lê o estado a cada 50 ms por até 45 s e registra mudanças de botões separadas por `P1` e `P2` em `/system_tmp/leonida_coop_pads.log`.
- Ignora botões quando o controle está desconectado ou a entrada foi interceptada pela interface do PS5. Repete a descoberta de usuário no máximo uma vez por segundo.
- Não acessa arquivos ou memória do GTA VI. A leitura dentro de `SceShellUI` ainda pode afetar a interface; a integração precisa ser testada antes de uso contínuo.

## Como integrar

`sonda_usuarios.c/.h` são a lógica independente. `integracao_shellui.cpp` fornece as chamadas `sceUserServiceGetLoginUserIdList`, `scePadGetHandle`, `scePadOpen`, `scePadReadState`, `scePadClose` e a gravação do log. A cópia de trabalho em `../implementacao/ps5-dualsense-overlay-leonida/` já chama `leonida_shellui_probe_tick()` no ciclo existente do renderer. Um ELF comum isolado não deve ser usado para esta sonda: o projeto [ps5-dualsense-overlay](https://github.com/erickdavestech/ps5-dualsense-overlay/blob/main/probe/README.md) documenta a falha de `scePadOpen` fora do processo que detém o controle.

A base mais próxima é o renderer de [ps5-dualsense-overlay](https://github.com/erickdavestech/ps5-dualsense-overlay), que já roda em `SceShellUI` e lê o usuário em primeiro plano. O build da cópia de trabalho passou com SDK v0.43, etaHEN no commit fixado pelo projeto e shsrv v0.20. O verificador da base aprovou os artefatos; isso **não prova execução correta no console**. Não copiar endereços, ganchos ou perfis de GTA V para o jogo alvo.

## Critério do teste físico futuro

1. Verificar que `P1` e `P2` mostram usuários diferentes e `conectado=1`.
2. Pressionar um botão só no primeiro DualSense; procurar mudança somente na linha `P1`.
3. Pressionar um botão só no segundo; procurar mudança somente em `P2`.
4. Confirmar a linha de encerramento após 45 s e que o jogo e os controles seguem normais.

O log não guarda nomes de contas, apenas IDs numéricos do sistema e máscaras de botões. Se a abertura ou leitura de P2 falhar, registrar o código retornado e interromper a integração até investigar a causa. Não deduzir sucesso de uma simples lista de dois usuários.

`analisar_log.py CAMINHO_DO_LOG` resume a última sessão: IDs distintos, conexão, atividade dos dois controles, encerramento e erros. Ele **não consegue provar ausência de mistura** sem a sequência física de botões isolados.

## Teste executado no PC

`tests/sonda_usuarios.cmd` compila a lógica com Zig C e roda `tests/sonda_usuarios.c`. O teste simula usuários distintos, botão exclusivo de P2, limite de 50 ms, entrada interceptada, duplicação temporária de usuário, redescoberta, encerramento em 45 s e fechamento apenas de handles próprios. Isso valida a lógica simulada, **não** as chamadas reais do PS5, o formato do relatório no firmware 13.60 ou a interação com o jogo.

Licença deste código: GPL-3.0-or-later, em linha com o SDK e as bases de pesquisa GPL. Preservar os avisos e publicar o código correspondente se for distribuído como derivado.
