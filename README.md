# Leonida Local Coop

**Coop local no estilo GTA San Andreas para o GTA VI no PS5.** Dois controles, dois personagens, a mesma tela: o DualSense 1 joga com o personagem principal e o DualSense 2 controla um segundo personagem ao lado dele.

`GTA VI · PPSA38500 · v01.002.001` · `PS5 · firmware 13.60` · `modo história offline` · `projeto pessoal e experimental`

---

## Destaques

- **Código próprio rodando dentro do GTA VI no PS5.** Um módulo escrito em C é instalado com o jogo em execução, **sem pausar o jogo e sem depurador**. Só 4 bytes do jogo são trocados para que ele chame o módulo; no fim de cada sessão esses 4 bytes são restaurados e conferidos.
- **O DualSense 2 controla um segundo personagem.** Ele anda e corre com **animação real (sem deslizar)**, na direção certa em relação à câmera. Analógico até o fim = corrida.
- **Ações pelo controle 2:** pular (X) e entrar no carro do jogador 1 (Triângulo). Agachar e levantar já foram testados no segundo personagem.
- **Entrada do segundo controle mapeada por completo.** O próprio jogo já lê o DualSense 2 e o guarda na memória sem usá-lo. Estão mapeados o analógico, os 14 botões e a pressão dos gatilhos e botões analógicos.
- **Engenharia reversa do sistema de jogador do GTA VI.**
  - O jogo tem um único jogador global. `CHANGE_PLAYER_PED` aceita apenas o jogador 0.
  - A reserva de tarefas do jogo tem 2.500 vagas.
  - O jogador principal tem 3 tarefas que nenhum outro personagem tem.
- **113 comandos do jogo testados ao vivo** no segundo personagem. Os efeitos confirmados foram catalogados, e os 6 que fecham o jogo foram identificados e bloqueados.
- **Testes automáticos com emulação.** O mesmo binário que roda no PS5 é executado num emulador x86-64 no PC (Unicorn). A suíte tem **360 testes**.
- **17 sessões do módulo no PS5.** Numa delas, de 7,6 minutos, foram 1.041 ordens sem nenhuma falha. Nenhuma sessão deixou o jogo alterado: quando a conexão caiu antes da restauração, o jogo reaberto voltou ao original.

## Situação atual

| Recurso | Situação | Observação |
|---|---|---|
| Os dois DualSense lidos separadamente | ✅ Validado no PS5 | O controle 1 do jogo é o DualSense 2 |
| Segundo personagem anda e corre pelo controle 2 | ✅ Validado no PS5 | Animação real, direção relativa à câmera |
| Corrida com o analógico até o fim | ✅ Validado no PS5 | |
| Pular (X) | ✅ Validado no PS5 | Parado, ele dá um passo e pula |
| Entrar no carro do jogador 1 (Triângulo) | ✅ Validado no PS5 | Vai direto para o banco, ainda sem a animação de entrar |
| Agachar e levantar | ✅ Testado no PS5 | Ainda não ligado a um botão |
| Instalar sem pausar o jogo e restaurar no fim | ✅ Validado no PS5 | Só 4 bytes trocados; restaurados e conferidos ao fim da sessão |
| Movimento com jeito de jogador, não de NPC | 🔄 Em desenvolvimento (v8) | Hoje o segundo personagem obedece a ordens do próprio jogo |
| Sair do carro | ❌ Ainda não funciona | A função usada leva o personagem para o volante |
| Segundo personagem às vezes para de obedecer | ❌ Em investigação | Causa ainda desconhecida |

O registro completo do que foi validado, com evidências, está em [VALIDADO.md](VALIDADO.md). A história inteira, com testes, erros e decisões, está em [RELATORIO_COMPLETO_2026-12-05.md](RELATORIO_COMPLETO_2026-12-05.md).

## Como funciona

```
DualSense 2
   │  o GTA VI já lê o controle 2 e guarda o estado na memória
   ▼
Módulo P2 (C, rodando dentro do jogo)
   │  chamado pelo próprio jogo ~300 vezes por segundo
   │  lê analógico, botões e câmera; calcula a direção em relação à câmera
   ▼
Funções do próprio jogo
   │  andar/correr até um ponto · pular · entrar no carro …
   ▼
Segundo personagem, ao lado do jogador 1
```

Como o GTA VI só tem uma vaga de jogador, o segundo personagem é um clone do personagem principal. Ele é guiado pelo módulo através das funções que o próprio jogo usa para mover personagens.

O módulo se desliga sozinho em situações de risco: personagem longe demais, reserva de tarefas cheia, jogador 1 morto ou carregando.

## Próximos passos (v8)

- **Movimento direto**, seguindo o analógico, com parada imediata ao soltar, para tirar o jeito de NPC.
- **Escalar, agachar (Círculo) e soco.**
- **Entrar e sair do carro** com animação.
- **O próprio mod cria o segundo personagem**, sem depender de menu externo.
- **Câmera que enquadra os dois jogadores**, como no San Andreas.
- **Tudo num único arquivo** enviado ao PS5, sem precisar de PC ligado.

## Como usar (estado atual, para desenvolvedores)

**Requisitos:**
- PS5 desbloqueado no firmware 13.60 com ps5debug-NG;
- GTA VI PPSA38500 v01.002.001;
- Leonida Menu, para criar o clone (o segundo personagem);
- PC com Python 3;
- para compilar o módulo: WSL com clang/lld 21.

```bash
# compilar o módulo (WSL)
bash modulo_p2/construir.sh

# instalar no jogo e rodar por até 30 min (com o clone perto do jogador 1)
py ferramentas/instalar_modulo_p2.py --ps5 <IP do PS5> --loader <LeonidaLoader_v0.3b1.elf> --executar --duracao 1800

# parar antes do tempo: criar o arquivo logs/PARAR_MODULO_P2

# testes no PC
py -m unittest discover -s tests
```

## Estrutura do repositório

| Pasta | Conteúdo |
|---|---|
| [modulo_p2/](modulo_p2/) | O módulo em C que roda dentro do jogo |
| [ferramentas/](ferramentas/) | Instalador do módulo e ferramentas de leitura e mapeamento |
| [tests/](tests/) | Testes automáticos, incluindo a emulação do módulo |
| [logs/](logs/) | Registros das sessões no PS5 |
| [backups/](backups/) | Versões anteriores do módulo (v4–v6) e de sondas |
| [prototipos/](prototipos/), [sonda/](sonda/), [implementacao/](implementacao/), [cheat_paralelo/](cheat_paralelo/) | Protótipos, sondas dos controles e abordagens anteriores |

Documentos: [VALIDADO.md](VALIDADO.md) (só o que foi testado no PS5), [RELATORIO_COMPLETO_2026-12-05.md](RELATORIO_COMPLETO_2026-12-05.md) (tudo, em ordem) e [REGISTRO_PS5.md](REGISTRO_PS5.md) (cada acesso ao console). Na versão pública, as falas registradas durante os testes aparecem como *[frase omitida]*.

## Aviso

Projeto pessoal e experimental, sem relação com a Rockstar Games ou a Take-Two Interactive. Não contém arquivos do jogo. Funciona apenas no modo história offline. Ferramentas de terceiros (Leonida Menu, ps5debug-NG) são usadas apenas como ferramentas; nenhum código delas foi copiado. Pode fechar o jogo: use por sua conta.

## English summary

Local co-op for GTA VI on PS5, in the style of GTA San Andreas. A custom C module runs inside the game (installed live by patching a single 4-byte call target, restored at the end). It reads the second DualSense, which the game already polls, and drives a second character with real walk/run animations relative to the camera. Jump and entering the player's car also work. Tested across 17 module sessions on PS5 (game version 01.002.001, firmware 13.60), with 360 automated tests, including emulation of the same binary. Next: direct movement without the NPC feel, climbing, melee, vehicle exit, a camera that frames both players, and a single self-contained payload.
