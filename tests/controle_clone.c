#include "../prototipos/controle_clone.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>

typedef struct { int chamadas, falhar; uint64_t entidade; LeonidaMovimentoP2 ultimo; } Falso;
static int aplicar(void *ctx, uint64_t entidade, const LeonidaMovimentoP2 *m) {
    Falso *f = ctx;
    f->chamadas++;
    f->entidade = entidade;
    f->ultimo = *m;
    return f->falhar ? -1 : 0;
}

int main(void) {
    LeonidaControleClone estado = {0};
    Falso f = {0};
    LeonidaQuadroP2 q = {
        .agora_ms = 1000, .entrada_ms = 1000, .entidade = 0x1234,
        .entidade_confirmada = 1, .controle_conectado = 1,
        .contexto_script_confirmado = 1,
        .entrada = { .lx = 128, .ly = 0, .yaw_camera = 0, .velocidade_z = -1 }
    };
    assert(leonida_controle_clone_passo(&estado, &q, aplicar, &f) == 1);
    assert(f.chamadas == 1 && f.entidade == q.entidade && f.ultimo.vy > 1.5f);
    q.agora_ms = 1200;
    assert(leonida_controle_clone_passo(&estado, &q, aplicar, &f) == 1);
    assert(f.chamadas == 2 && f.ultimo.vx == 0 && f.ultimo.vy == 0 &&
           f.ultimo.vz == -1 && !estado.em_movimento);
    assert(leonida_controle_clone_passo(&estado, &q, aplicar, &f) == 0);
    assert(f.chamadas == 2);
    q.agora_ms = q.entrada_ms = 1300;
    assert(leonida_controle_clone_passo(&estado, &q, aplicar, &f) == 1);
    q.entidade = 0x5678;
    assert(leonida_controle_clone_passo(&estado, &q, aplicar, &f) == -1);
    assert(estado.bloqueado && f.chamadas == 3);
    estado = (LeonidaControleClone){0};
    q.entidade = 0x1234;
    assert(leonida_controle_clone_passo(&estado, &q, aplicar, &f) == 1);
    f.falhar = 1;
    q.controle_conectado = 0;
    assert(leonida_controle_clone_passo(&estado, &q, aplicar, &f) == -2);
    assert(estado.bloqueado);
    estado = (LeonidaControleClone){0};
    f.falhar = 0;
    q.controle_conectado = 1;
    assert(leonida_controle_clone_passo(&estado, &q, aplicar, &f) == 1);
    q.controle_conectado = 0;
    q.entrada.velocidade_z = NAN;
    assert(leonida_controle_clone_passo(&estado, &q, aplicar, &f) == -2);
    assert(estado.bloqueado);
    puts("Controle clone: movimento, sinal antigo, troca de entidade e falha OK.");
    return 0;
}
