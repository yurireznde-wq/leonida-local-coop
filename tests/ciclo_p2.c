#include "../prototipos/ciclo_p2.h"
#include <assert.h>
#include <stdio.h>

typedef struct {
    int criado, falha_criar, falha_existe, falha_remover, leituras;
} MundoFalso;
static int criar(void *ctx, uint64_t p1, uint64_t *p2) {
    MundoFalso *m = ctx;
    assert(p1 == 77);
    if (m->falha_criar) return -1;
    m->criado = 1; *p2 = 88; return 0;
}
static int existe(void *ctx, uint64_t p2, int *resultado) {
    MundoFalso *m = ctx;
    assert(p2 == 88);
    m->leituras++;
    if (m->falha_existe) return -1;
    *resultado = m->criado;
    return 0;
}
static int remover(void *ctx, uint64_t p2) {
    MundoFalso *m = ctx;
    assert(p2 == 88);
    if (m->falha_remover) return -1;
    m->criado = 0; return 0;
}
int main(void) {
    LeonidaPerfil p = {"PPSA38500", "01.002.001", 0x400000,
                       LEONIDA_VEC3_16_BYTES, 1};
    LeonidaVerificacaoP2 v = {&p, 1, 1, 1, 1, 77, 77};
    MundoFalso m = {0};
    LeonidaOperacoesP2 o = {&m, criar, existe, remover};
    LeonidaEstadoCicloP2 s = {0};
    assert(leonida_ciclo_p2(&v, &o, &s) == LEONIDA_CICLO_OK);
    assert(!m.criado && !s.propriedade_incerta && m.leituras == 2);

    m.falha_existe = 1;
    assert(leonida_ciclo_p2(&v, &o, &s) == LEONIDA_CICLO_LIMPEZA_INCERTA);
    assert(s.propriedade_incerta);
    assert(leonida_ciclo_p2(&v, &o, &s) == LEONIDA_CICLO_RECUSADO);

    s = (LeonidaEstadoCicloP2){0}; m = (MundoFalso){0};
    m.falha_remover = 1;
    assert(leonida_ciclo_p2(&v, &o, &s) == LEONIDA_CICLO_LIMPEZA_INCERTA);
    assert(m.criado && s.propriedade_incerta);

    s = (LeonidaEstadoCicloP2){0}; m = (MundoFalso){0};
    m.falha_criar = 1;
    assert(leonida_ciclo_p2(&v, &o, &s) == LEONIDA_CICLO_LIMPEZA_INCERTA);
    assert(s.propriedade_incerta);

    s = (LeonidaEstadoCicloP2){0}; m = (MundoFalso){0};
    v.thread_script_confirmada = 0;
    assert(leonida_ciclo_p2(&v, &o, &s) == LEONIDA_CICLO_RECUSADO);
    assert(!m.criado);
    puts("Ciclo P2: criar, confirmar, remover e falhas simuladas OK.");
    return 0;
}
