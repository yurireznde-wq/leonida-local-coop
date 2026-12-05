#include "ciclo_p2.h"

LeonidaResultadoCicloP2 leonida_ciclo_p2(
    const LeonidaVerificacaoP2 *v,
    const LeonidaOperacoesP2 *o,
    LeonidaEstadoCicloP2 *s) {
    if (!v || !o || !s || s->propriedade_incerta ||
        !o->criar || !o->existe || !o->remover ||
        leonida_p2_avaliar(v) != LEONIDA_P2_P1_CONFIRMADO)
        return LEONIDA_CICLO_RECUSADO;

    uint64_t p2 = 0;
    if (o->criar(o->ctx, v->ped_retornado, &p2) != 0) {
        /* Mesmo sem handle, uma chamada falha pode ter criado a entidade. */
        s->p2 = p2; s->propriedade_incerta = 1;
        return LEONIDA_CICLO_LIMPEZA_INCERTA;
    }
    if (!p2 || p2 == v->ped_retornado) {
        s->p2 = p2; s->propriedade_incerta = 1;
        return LEONIDA_CICLO_LIMPEZA_INCERTA;
    }
    s->p2 = p2;
    s->propriedade_incerta = 1;

    int existe = 0;
    int confirmado = o->existe(o->ctx, p2, &existe) == 0 && existe;
    int removido = o->remover(o->ctx, p2) == 0;
    int ainda_existe = 1;
    int conferiu = o->existe(o->ctx, p2, &ainda_existe) == 0;
    if (!removido || !conferiu || ainda_existe)
        return LEONIDA_CICLO_LIMPEZA_INCERTA;
    s->p2 = 0;
    s->propriedade_incerta = 0;
    return confirmado ? LEONIDA_CICLO_OK : LEONIDA_CICLO_CRIACAO_FALHOU;
}
