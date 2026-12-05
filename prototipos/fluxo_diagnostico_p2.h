#ifndef LEONIDA_FLUXO_DIAGNOSTICO_P2_H
#define LEONIDA_FLUXO_DIAGNOSTICO_P2_H

#include "etapa_p2.h"

/* Fluxo de PC. Callback de instalacao deve fazer seu proprio rollback se
 * retornar falha; limpar deve verificar por leitura que a restauracao ocorreu. */
typedef struct {
    void *contexto;
    int (*instalar)(void *contexto);
    int (*ler_p1)(void *contexto, uint64_t *ped);
    int (*limpar)(void *contexto);
} LeonidaOperacoesDiagnostico;

typedef enum {
    LEONIDA_DIAG_RECUSADO = -1,
    LEONIDA_DIAG_FALHA = -2,
    LEONIDA_DIAG_RESTAURACAO_INCERTA = -3,
    LEONIDA_DIAG_P1_INVALIDO = 0,
    LEONIDA_DIAG_P1_VALIDO = 1
} LeonidaResultadoDiagnostico;

LeonidaResultadoDiagnostico leonida_diagnosticar_p1(
    LeonidaVerificacaoP2 verificacao,
    const LeonidaOperacoesDiagnostico *operacoes);

#endif
