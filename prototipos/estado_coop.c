#include "estado_coop.h"

unsigned leonida_coop_passo(LeonidaEstadoCoop *e,
                           const LeonidaObservacaoCoop *o) {
    if (!e || !o) return LEONIDA_ACAO_NENHUMA;
    if (e->fase < LEONIDA_DESLIGADO || e->fase > LEONIDA_ATIVO)
        e->fase = LEONIDA_DESLIGADO;

    if (e->fase != LEONIDA_DESLIGADO &&
        (o->pedir_saida || !o->offline || !o->cena_livre || !o->p2_conectado)) {
        unsigned acoes = LEONIDA_ACAO_BLOQUEAR_P2;
        if (e->fase >= LEONIDA_ATIVANDO_CAMERA || o->camera_ativa)
            acoes |= LEONIDA_ACAO_RESTAURAR_CAMERA;
        if (e->fase >= LEONIDA_CRIANDO_P2 || o->p2_criado)
            acoes |= LEONIDA_ACAO_REMOVER_P2;
        e->fase = LEONIDA_DESLIGADO;
        return acoes;
    }

    switch (e->fase) {
    case LEONIDA_DESLIGADO:
        if (o->pedir_inicio && o->offline && o->cena_livre &&
            o->p2_conectado && !o->pausado) {
            e->fase = LEONIDA_CRIANDO_P2;
            return LEONIDA_ACAO_CRIAR_P2;
        }
        return LEONIDA_ACAO_NENHUMA;
    case LEONIDA_CRIANDO_P2:
        if (o->p2_criado) {
            e->fase = LEONIDA_ATIVANDO_CAMERA;
            return LEONIDA_ACAO_ATIVAR_CAMERA |
                   (o->pausado ? LEONIDA_ACAO_BLOQUEAR_P2 : 0);
        }
        return LEONIDA_ACAO_BLOQUEAR_P2;
    case LEONIDA_ATIVANDO_CAMERA:
        if (o->camera_ativa) e->fase = LEONIDA_ATIVO;
        return o->pausado || e->fase != LEONIDA_ATIVO
            ? LEONIDA_ACAO_BLOQUEAR_P2 : LEONIDA_ACAO_NENHUMA;
    case LEONIDA_ATIVO:
        return o->pausado ? LEONIDA_ACAO_BLOQUEAR_P2 : LEONIDA_ACAO_NENHUMA;
    }
    return LEONIDA_ACAO_NENHUMA;
}
