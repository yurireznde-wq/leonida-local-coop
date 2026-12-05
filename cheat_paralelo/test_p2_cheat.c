#include <assert.h>
#include <stdint.h>

#include "p2_cheat.c"

static int movimentos;
static void tick_antigo(void) { movimentos++; }

int main(void) {
    u8 pad[0x40] = {0};
    u8 estado[0x210] = {0};
    g_cheat.base = (u64)(uintptr_t)(pad + 0x30) - RVA_CONTROLES - PASSO_CONTROLE - 0x30;
    g_cheat.tick_movimento = (u64)(uintptr_t)&tick_antigo;
    g_cheat.estado_movimento = (u64)(uintptr_t)estado;
    g_cheat.ligado = 1;
    *(u32 *)(estado + DESL_LIGADO) = 1;
    *(int32_t *)(estado + DESL_ESCOLHIDO) = 0;
    estado[DESL_PED] = 0xAA;

    *(u32 *)(pad + 0x30) = BOTAO_X;
    p2_tick();
    assert(g_cheat.x_eventos == 0 && movimentos == 1 && g_cheat.alvo_valido);
    assert(g_cheat.alvo[0] == 0xAA);
    *(u32 *)(pad + 0x30) = 0;
    p2_tick();
    *(u32 *)(pad + 0x30) = BOTAO_X;
    for (int i = 0; i < 5; i++) p2_tick();
    assert(g_cheat.x_eventos == 1 && movimentos == 7);

    *(u32 *)(estado + DESL_PROCURANDO) = 1;
    *(u32 *)(pad + 0x30) = 0;
    p2_tick();
    *(u32 *)(pad + 0x30) = BOTAO_X;
    p2_tick();
    assert(g_cheat.x_eventos == 1 && !g_cheat.alvo_valido && movimentos == 9);

    g_cheat.ligado = 0;
    p2_tick();
    assert(movimentos == 10);
    return 0;
}
