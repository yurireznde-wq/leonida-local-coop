#ifndef LEONIDA_CONTROLE_CLONE_H
#define LEONIDA_CONTROLE_CLONE_H

#include "movimento_p2.h"
#include <stdint.h>

/* Nucleo do controle P2. Nao possui enderecos nem escreve no PS5.
 * O adaptador real devera confirmar a entidade e executar movimento na thread
 * correta do jogo; nenhum adaptador real foi validado ainda. */
typedef struct {
    uint64_t agora_ms;
    uint64_t entrada_ms;
    uint64_t entidade;        /* identidade atual, nao reutilizar apos exclusao */
    int entidade_confirmada;
    int controle_conectado;
    int contexto_script_confirmado;
    LeonidaEntradaP2 entrada;
} LeonidaQuadroP2;

typedef int (*LeonidaAplicarMovimento)(void *ctx, uint64_t entidade,
                                       const LeonidaMovimentoP2 *movimento);

typedef struct {
    uint64_t entidade_ativa;
    int em_movimento;
    int bloqueado;
} LeonidaControleClone;

/* 1 comando enviado, 0 neutro/sem comando, -1 recusado, -2 parada nao confirmada.
 * A perda da entrada solicita velocidade horizontal zero somente se a mesma
 * entidade ainda estiver validada. Se nao puder comprovar parada, bloqueia. */
int leonida_controle_clone_passo(LeonidaControleClone *estado,
                                const LeonidaQuadroP2 *quadro,
                                LeonidaAplicarMovimento aplicar, void *ctx);

#endif
