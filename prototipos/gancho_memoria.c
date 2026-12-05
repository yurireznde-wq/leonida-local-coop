#include "gancho_memoria.h"
#include <string.h>

static int gravar_conferir(LeonidaGanchoMemoria *g, uint64_t endereco,
                          const void *dados, size_t tamanho) {
    uint8_t retorno[LEONIDA_CODIGO_MAX];
    if (tamanho > sizeof(retorno) ||
        g->memoria.escrever(g->memoria.ctx, endereco, dados, tamanho) != 0 ||
        g->memoria.ler(g->memoria.ctx, endereco, retorno, tamanho) != 0)
        return -1;
    return memcmp(retorno, dados, tamanho) == 0 ? 0 : -1;
}

int leonida_memoria_restaurar(LeonidaGanchoMemoria *g) {
    if (!g || !g->memoria.ler || !g->memoria.escrever) return -2;
    if (!g->sujo) return 0;
    /* Primeiro desliga o desvio. Se isto falha, nao remove codigo em uso. */
    if (gravar_conferir(g, g->got, g->original_got, 8) != 0) return -2;
    if (gravar_conferir(g, g->cave, g->original_cave, g->tamanho_codigo) != 0)
        return -2;
    g->sujo = 0;
    g->instalado = 0;
    return 0;
}

int leonida_memoria_instalar(LeonidaGanchoMemoria *g, LeonidaMemoria memoria,
                            uint64_t cave, uint64_t got,
                            const uint8_t *codigo, size_t tamanho) {
    if (!g || !memoria.ler || !memoria.escrever || !codigo || tamanho == 0 ||
        tamanho > LEONIDA_CODIGO_MAX || cave == got || g->sujo) return -1;
    g->memoria = memoria;
    g->cave = cave;
    g->got = got;
    g->tamanho_codigo = tamanho;
    if (memoria.ler(memoria.ctx, cave, g->original_cave, tamanho) != 0 ||
        memoria.ler(memoria.ctx, got, g->original_got, 8) != 0)
        return -1;
    for (size_t i = 0; i < tamanho; ++i)
        if (g->original_cave[i] != 0) return -1;
    uint64_t original = 0;
    memcpy(&original, g->original_got, 8);
    if (original == 0 || original == cave) return -1;

    uint8_t desvio[8];
    memcpy(desvio, &cave, 8);
    g->sujo = 1; /* A escrita pode acontecer mesmo se a chamada disser falha. */
    if (gravar_conferir(g, cave, codigo, tamanho) != 0 ||
        gravar_conferir(g, got, desvio, 8) != 0)
        return leonida_memoria_restaurar(g) == 0 ? -1 : -2;
    g->instalado = 1;
    return 0;
}
