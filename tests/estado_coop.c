#include "../prototipos/estado_coop.h"
#include <assert.h>
#include <stdio.h>

int main(void) {
    LeonidaEstadoCoop e = {LEONIDA_DESLIGADO};
    LeonidaObservacaoCoop o = {0};
    o.pedir_inicio = 1;
    o.p2_conectado = 1;
    o.cena_livre = 1;
    assert(leonida_coop_passo(&e, &o) == 0); /* bloqueia online */
    o.offline = 1;
    assert(leonida_coop_passo(&e, &o) == LEONIDA_ACAO_CRIAR_P2);
    assert(e.fase == LEONIDA_CRIANDO_P2);
    assert(leonida_coop_passo(&e, &o) == LEONIDA_ACAO_BLOQUEAR_P2);
    o.p2_criado = 1;
    assert(leonida_coop_passo(&e, &o) == LEONIDA_ACAO_ATIVAR_CAMERA);
    assert(e.fase == LEONIDA_ATIVANDO_CAMERA);
    o.camera_ativa = 1;
    assert(leonida_coop_passo(&e, &o) == 0);
    assert(e.fase == LEONIDA_ATIVO);
    o.pausado = 1;
    assert(leonida_coop_passo(&e, &o) == LEONIDA_ACAO_BLOQUEAR_P2);
    o.pausado = 0;
    o.p2_conectado = 0;
    unsigned a = leonida_coop_passo(&e, &o);
    assert((a & LEONIDA_ACAO_RESTAURAR_CAMERA) != 0);
    assert((a & LEONIDA_ACAO_REMOVER_P2) != 0);
    assert(e.fase == LEONIDA_DESLIGADO);
    assert(leonida_coop_passo(&e, &o) == 0);
    puts("Estado coop: entrada offline, P2, camera, pausa e limpeza OK.");
    return 0;
}
