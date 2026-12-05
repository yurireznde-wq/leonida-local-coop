#include "fluxo_diagnostico_p2.h"

LeonidaResultadoDiagnostico leonida_diagnosticar_p1(
    LeonidaVerificacaoP2 verificacao,
    const LeonidaOperacoesDiagnostico *operacoes) {
    if (!operacoes || !operacoes->instalar || !operacoes->ler_p1 ||
        !operacoes->limpar || leonida_p2_avaliar(&verificacao) == LEONIDA_P2_RECUSADO)
        return LEONIDA_DIAG_RECUSADO;

    if (operacoes->instalar(operacoes->contexto) != 0)
        return LEONIDA_DIAG_RESTAURACAO_INCERTA;

    uint64_t ped = 0;
    int leitura = operacoes->ler_p1(operacoes->contexto, &ped);
    int limpeza = operacoes->limpar(operacoes->contexto);
    if (limpeza != 0)
        return LEONIDA_DIAG_RESTAURACAO_INCERTA;
    if (leitura != 0)
        return LEONIDA_DIAG_FALHA;

    verificacao.ped_retornado = ped;
    return leonida_p2_avaliar(&verificacao) == LEONIDA_P2_P1_CONFIRMADO
        ? LEONIDA_DIAG_P1_VALIDO : LEONIDA_DIAG_P1_INVALIDO;
}
