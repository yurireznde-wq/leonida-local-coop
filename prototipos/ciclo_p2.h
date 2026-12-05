#ifndef LEONIDA_CICLO_P2_H
#define LEONIDA_CICLO_P2_H

#include "etapa_p2.h"
#include <stdint.h>

/* Funcoes do jogo devem ser implementadas no contexto de script valido.
 * Este modulo nao chama enderecos do GTA VI nem instala hook. */
typedef struct {
    void *ctx;
    int (*criar)(void *ctx, uint64_t p1, uint64_t *p2);
    int (*existe)(void *ctx, uint64_t p2, int *existe);
    int (*remover)(void *ctx, uint64_t p2);
} LeonidaOperacoesP2;

typedef enum {
    LEONIDA_CICLO_RECUSADO = -1,
    LEONIDA_CICLO_CRIACAO_FALHOU = -2,
    LEONIDA_CICLO_LIMPEZA_INCERTA = -3,
    LEONIDA_CICLO_OK = 0
} LeonidaResultadoCicloP2;

typedef struct {
    uint64_t p2;
    int propriedade_incerta;
} LeonidaEstadoCicloP2;

LeonidaResultadoCicloP2 leonida_ciclo_p2(
    const LeonidaVerificacaoP2 *verificacao,
    const LeonidaOperacoesP2 *operacoes,
    LeonidaEstadoCicloP2 *estado);

#endif
