# Cheat P2 paralelo — estágio local

**Estado em 04/12/2026:** o Claude implementou X → `TASK_JUMP` diretamente no `modulo_p2/` v7 e iniciou teste no PS5. Este protótipo paralelo fica suspenso para não instalar dois ganchos nem duplicar o comando X durante essa sessão. A v7 usa o mesmo clone e preserva o movimento; consulte `VALIDADO.md` e `REGISTRO_PS5.md` para o resultado real.

`p2_cheat.c` é um módulo separado para **encadear** o tick do módulo de movimento v6, ler o X do DualSense 2 e acompanhar a Entity do clone que o v6 escolheu. Não troca o índice principal nem escreve no P1.

**Estado atual:** compila e tem teste C local; não está instalado no PS5. `x_eventos` é somente uma contagem. O salto não é enviado: o teste de 04/12 mostrou que escrever o pedido 2 isolado no componente é descartado e não faz ninguém pular. É necessário identificar o parâmetro do grafo de comportamento que representa o X e a instância desse grafo no P2.

`build.sh` produz `build/p2_cheat.elf` no WSL e executa `test_p2_cheat.c`. `instalar.py` prepara um encadeamento reversível com o v6: confere marca, versão, destino do gancho e ponteiros; grava a página separada; no encerramento, devolve o destino da chamada ao v6. Os três testes em `test_instalar.py` simulam instalação, restauração e falha na ativação. **O instalador não foi executado no PS5.** Ainda falta validar a coexistência ao vivo e implementar uma ação de salto confirmada. Não carregar o ELF diretamente: ele depende de `base`, `tick_movimento` e `estado_movimento` preenchidos pelo instalador.

O texto externo "GTA 6 no PS5: controles, nomes internos e NPC no segundo controle" (recebido em 04/12) cita `TASK_JUMP` e `TASK_SET_CROUCH_MOVEMENT` como pistas. As assinaturas e o código de teste citados nele não foram validados no nosso build. O DS2 já é visível na memória do jogo e o v6 já move o clone; por isso o caminho de XInput/scePad do texto não substitui o trabalho validado. Antes de ativar uma native, confirmar hash, endereço, formato da Entity e argumentos na versão PPSA38500 01.002.001.

Fonte de verdade: `VALIDADO.md`, `REGISTRO_PS5.md` e `.agents/`. O módulo v6 e o `YR-LCoop.elf` do Claude não foram alterados.

Conferência dos novos anexos e hashes: [REFERENCIAS_ACOES.md](REFERENCIAS_ACOES.md).
