#include "ponte_nativas.h"
#include <string.h>

static int texto_igual(const char *a, const char *b) {
    return a && b && strcmp(a, b) == 0;
}

int leonida_perfil_aceito(const LeonidaPerfil *perfil) {
    if (!perfil || !perfil->base_eboot) return -1;
    if (!texto_igual(perfil->titulo, "PPSA38500")) return -1;
    if (!texto_igual(perfil->versao, "01.002.001")) return -1;
    if (perfil->vec3 != LEONIDA_VEC3_3_ESPACOS && perfil->vec3 != LEONIDA_VEC3_16_BYTES) return -1;
    return 0;
}

void leonida_args_iniciar(LeonidaArgs *a, const LeonidaPerfil *perfil) {
    memset(a, 0, sizeof(*a));
    a->perfil = perfil;
}

static void colocar(LeonidaArgs *a, uint64_t v) {
    if (a->usados >= LEONIDA_MAX_ESPACOS) { a->estouro = 1; return; }
    a->espacos[a->usados++] = v;
}

static uint32_t bits_float(float f) {
    uint32_t u; memcpy(&u, &f, 4); return u;
}

void leonida_args_u64(LeonidaArgs *a, uint64_t v) { colocar(a, v); }

void leonida_args_float(LeonidaArgs *a, float v) { colocar(a, bits_float(v)); }

void leonida_args_entity(LeonidaArgs *a, uint32_t entity) {
    colocar(a, entity);
    if (a->perfil && a->perfil->entity_dois_espacos) colocar(a, 0);
}

void leonida_args_vec3(LeonidaArgs *a, float x, float y, float z) {
    if (a->perfil && a->perfil->vec3 == LEONIDA_VEC3_16_BYTES) {
        colocar(a, (uint64_t)bits_float(x) | ((uint64_t)bits_float(y) << 32));
        colocar(a, (uint64_t)bits_float(z));
    } else {
        colocar(a, bits_float(x)); colocar(a, bits_float(y)); colocar(a, bits_float(z));
    }
}

int leonida_chamar_funcao(const LeonidaArgs *a, LeonidaNativa f, uint64_t resultado[4]) {
    if (!a || !f || !resultado || a->estouro) return -1;
    if (leonida_perfil_aceito(a->perfil) != 0) return -1;
    uint64_t copia[LEONIDA_MAX_ESPACOS];
    memcpy(copia, a->espacos, sizeof(copia));
    for (int i = 0; i < 4; i++) resultado[i] = 0;
    LeonidaContexto c;
    memset(&c, 0, sizeof(c));
    c.resultado = resultado;
    c.quantidade = a->usados;
    c.args = copia;
    f(&c);
    /* Mesma regra da base GTA V: copiar vetores temporarios para o destino. */
    for (uint32_t n = 0; n < c.vetores && n < 4; n++) {
        if (c.destino[n]) {
            c.destino[n][0] = c.temp[n].x;
            c.destino[n][2] = c.temp[n].y;
            c.destino[n][4] = c.temp[n].z;
        }
    }
    return 0;
}

int leonida_chamar(const LeonidaArgs *a, uint64_t rva, uint64_t limite_rva,
                   uint64_t resultado[4]) {
    if (!a || !rva || !limite_rva || rva >= limite_rva) return -1;
    if (leonida_perfil_aceito(a->perfil) != 0) return -1;
    LeonidaNativa f = (LeonidaNativa)(uintptr_t)(a->perfil->base_eboot + rva);
    return leonida_chamar_funcao(a, f, resultado);
}
