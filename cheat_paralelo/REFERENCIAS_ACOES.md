# Natives dos anexos — conferência estática (04/12/2026)

Fonte consultada: [NotHGM/gta6-hash-database, `data/natives/natives.tsv`](https://raw.githubusercontent.com/NotHGM/gta6-hash-database/main/data/natives/natives.tsv). Ela agrega tabelas comunitárias; hash e handler listados **não provam efeito nem assinatura no nosso PS5**. O campo de parâmetros vazio abaixo significa que a tabela não os fornece.

| Ação | Hash | Handler PS5 01.002.001 | Parâmetros na tabela | Estado no Leonida |
|---|---|---|---|---|
| `TASK_JUMP` | `0xFB1F984EF51BF79E` | `0x6D1A130` | vazio | Não executada no clone; pulo pendente |
| `IS_PED_JUMPING` | `0xFF5F4068312543A6` | `0x6C373F0` | vazio | Não executada |
| `TASK_SET_CROUCH_MOVEMENT` | `0x19790927DA74AB5D` | `0x6D221F0` | vazio | Este hash/assinatura não foi testado no cheat paralelo |
| `TASK_ENTER_VEHICLE` A | `0x3020D780C1CFFDD7` | `0x6AE1070` | `Entity ped, Entity veh` (likely) | Não testada; carro atual usa teleporte |
| `TASK_ENTER_VEHICLE` B | `0xB92F63573DF1AF55` | `0x6AECBE0` | vazio | Não testada |
| `_GIVE_WEAPON_TO_PED_WITH_OPTIONS` | `0xF6B90B9A3B4F8493` | `0x6D860F0` | vazio | Não testada |
| `_GIVE_WEAPON_COLLECTION_TO_PED` | `0x338DA2FB7665FB50` | `0x6D7A0B0` | `Entity ped, Hash item, int p2` (listing-guess) | Não testada |

O anexo `gta6_npc_acoes_extras.cpp` é referência: declara `invoke` e `WAIT`, mas não os implementa. As chamadas de pulo com três booleanos, os dois caminhos de dar arma e o fallback para escalar são hipóteses; não conectar diretamente ao módulo do PS5. O resumo do anexo diz que agachar/levantar já funciona, mas `VALIDADO.md` deste projeto não registra esse teste no cheat paralelo. Também não registra entrada animada no veículo, arma, mira ou tiro.

O v6 atual roda em 20 Hz, renova a ordem de andar após 0,8 s na mesma direção e cria tarefa com duração de 2 s (`modulo_p2/p2_modulo.c`). Uma nova tarefa de salto pode ser cancelada por ordem posterior de andar, mas **a pausa de 900 ms ainda é hipótese**. Para testar é preciso: conferir a assinatura real de `TASK_JUMP` no handler `0x6D1A130`, identificar a Entity do clone corretamente, garantir que o v6 não reenvie andar/parar durante a janela, executar uma única tentativa autorizada, observar `IS_PED_JUMPING`/posição/tarefa e restaurar o v6. Nenhum acesso ao PS5 foi feito nesta revisão.
