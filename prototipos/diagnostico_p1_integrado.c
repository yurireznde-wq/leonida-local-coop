#include "diagnostico_p1_integrado.h"

static int instalar(void *ctx) {
    const LeonidaDiagnosticoP1 *c = ctx;
    return leonida_memoria_instalar(c->gancho, c->memoria, c->cave, c->got,
                                   c->codigo, c->tamanho_codigo);
}
static int ler_p1(void *ctx, uint64_t *ped) {
    const LeonidaDiagnosticoP1 *c = ctx;
    return c->ler_p1(c->contexto_leitura, ped);
}
static int limpar(void *ctx) {
    const LeonidaDiagnosticoP1 *c = ctx;
    return leonida_memoria_restaurar(c->gancho);
}

LeonidaResultadoDiagnostico leonida_diagnostico_p1_integrado(
    const LeonidaDiagnosticoP1 *config) {
    if (!config || !config->gancho || !config->ler_p1 || !config->memoria.ler ||
        !config->memoria.escrever || !config->codigo || !config->tamanho_codigo)
        return LEONIDA_DIAG_RECUSADO;
    LeonidaOperacoesDiagnostico ops = {
        (void *)config, instalar, ler_p1, limpar
    };
    return leonida_diagnosticar_p1(config->verificacao, &ops);
}
