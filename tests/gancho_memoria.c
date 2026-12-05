#include "../prototipos/gancho_memoria.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

typedef struct {
    uint8_t cave[4];
    uint8_t got[8];
    int falhar_escrita_got, falhar_restauracao_got, falhar_restauracao_cave;
} MemoriaFalsa;

static int ler(void *ctx, uint64_t addr, void *dest, size_t n) {
    MemoriaFalsa *m = ctx;
    if (addr == 100 && n == 4) { memcpy(dest, m->cave, n); return 0; }
    if (addr == 200 && n == 8) { memcpy(dest, m->got, n); return 0; }
    return -1;
}
static int escrever(void *ctx, uint64_t addr, const void *dados, size_t n) {
    MemoriaFalsa *m = ctx;
    if (addr == 100 && n == 4) {
        if (m->falhar_restauracao_cave && memcmp(dados, "\0\0\0\0", 4) == 0)
            return -1;
        memcpy(m->cave, dados, n); return 0;
    }
    if (addr == 200 && n == 8) {
        uint64_t valor; memcpy(&valor, dados, 8);
        if ((m->falhar_escrita_got && valor == 100) ||
            (m->falhar_restauracao_got && valor == 300)) return -1;
        memcpy(m->got, dados, n); return 0;
    }
    return -1;
}
static void preparar(MemoriaFalsa *m, LeonidaGanchoMemoria *g) {
    memset(m, 0, sizeof(*m)); memset(g, 0, sizeof(*g));
    uint64_t original = 300; memcpy(m->got, &original, 8);
}
static void testar(void) {
    const uint8_t codigo[4] = {1, 2, 3, 4};
    MemoriaFalsa m; LeonidaGanchoMemoria g;
    preparar(&m, &g);
    LeonidaMemoria ops = {&m, ler, escrever};
    assert(leonida_memoria_instalar(&g, ops, 100, 200, codigo, 4) == 0);
    assert(g.instalado && g.sujo);
    assert(leonida_memoria_restaurar(&g) == 0);
    assert(!g.instalado && !g.sujo && m.cave[0] == 0);

    preparar(&m, &g); m.falhar_escrita_got = 1;
    assert(leonida_memoria_instalar(&g, ops, 100, 200, codigo, 4) == -1);
    assert(!g.sujo && m.cave[0] == 0);

    preparar(&m, &g);
    assert(leonida_memoria_instalar(&g, ops, 100, 200, codigo, 4) == 0);
    m.falhar_restauracao_got = 1;
    assert(leonida_memoria_restaurar(&g) == -2);
    assert(g.sujo && m.cave[0] == 1);
    m.falhar_restauracao_got = 0;
    assert(leonida_memoria_restaurar(&g) == 0);

    preparar(&m, &g);
    assert(leonida_memoria_instalar(&g, ops, 100, 200, codigo, 4) == 0);
    m.falhar_restauracao_cave = 1;
    assert(leonida_memoria_restaurar(&g) == -2 && g.sujo);
    m.falhar_restauracao_cave = 0;
    assert(leonida_memoria_restaurar(&g) == 0);

    preparar(&m, &g); m.cave[0] = 9;
    assert(leonida_memoria_instalar(&g, ops, 100, 200, codigo, 4) == -1);
    assert(!g.sujo && m.cave[0] == 9);
    puts("Gancho de memoria: instalacao, rollback e falhas simuladas OK.");
}
int main(void) { testar(); return 0; }
