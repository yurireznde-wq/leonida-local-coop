#ifndef LEONIDA_DIAGNOSTICO_P1_INTEGRADO_H
#define LEONIDA_DIAGNOSTICO_P1_INTEGRADO_H

#include "fluxo_diagnostico_p2.h"
#include "gancho_memoria.h"

typedef struct {
    LeonidaVerificacaoP2 verificacao;
    LeonidaMemoria memoria;
    LeonidaGanchoMemoria *gancho; /* estrutura iniciada com zeros */
    uint64_t cave, got;
    const uint8_t *codigo;
    size_t tamanho_codigo;
    void *contexto_leitura;
    int (*ler_p1)(void *contexto, uint64_t *ped);
} LeonidaDiagnosticoP1;

LeonidaResultadoDiagnostico leonida_diagnostico_p1_integrado(
    const LeonidaDiagnosticoP1 *config);

#endif
