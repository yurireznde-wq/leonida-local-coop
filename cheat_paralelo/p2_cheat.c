/* Cheat P2 paralelo, estagio 1: encadeia o tick v6 sem trocar sua logica.
 * Le CPad1 e a entidade escolhida pelo modulo v6; registra bordas de X.
 * Ainda nao envia salto: falta identificar o parametro do grafo do personagem.
 * Nao instalar sozinho. O launcher precisa conferir o v6 e preencher ponteiros.
 */
#include <stdint.h>

typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;

#define RVA_CONTROLES 0xE063630ull
#define PASSO_CONTROLE 0x5C0ull
#define BOTAO_X 0x40u
#define DESL_LIGADO 0x0Cu
#define DESL_ESCOLHIDO 0x34u
#define DESL_PED 0xB8u
#define DESL_PROCURANDO 0x144u

typedef struct {
    char marca[8];
    u32 versao;
    volatile u32 ligado;
    u64 base;
    u64 tick_movimento;
    u64 estado_movimento;
    u32 indice_controle;
    volatile u32 pronto;
    volatile u32 botoes_anteriores;
    volatile u32 botoes_atuais;
    volatile u32 x_eventos;
    volatile u32 alvo_valido;
    volatile u64 chamadas;
    volatile u8 alvo[16];
} CheatP2;

CheatP2 g_cheat = {
    .marca = {'L','C','O','O','P','P','2','C'},
    .versao = 1,
    .indice_controle = 1,
};
/* Permite reutilizar o leitor de ELF do instalador v6, sem mudar seu arquivo. */
extern CheatP2 g_p2 __attribute__((alias("g_cheat")));

static void copiar_alvo(volatile u8 *dest, const volatile u8 *origem) {
    for (u32 i = 0; i < 16; i++) dest[i] = origem[i];
}

static void atualizar_entrada(u32 botoes, int alvo_valido) {
    u32 anterior = g_cheat.botoes_anteriores;
    g_cheat.botoes_atuais = botoes;
    g_cheat.botoes_anteriores = botoes;
    if (!g_cheat.pronto) {
        g_cheat.pronto = 1;  /* botao ja segurado ao ligar nao aciona */
        return;
    }
    if (alvo_valido && (botoes & ~anterior & BOTAO_X))
        __atomic_fetch_add(&g_cheat.x_eventos, 1, __ATOMIC_RELAXED);
}

void p2_tick(void) {
    /* O movimento validado vem primeiro. Nunca troca o indice global do P1. */
    u64 velho = g_cheat.tick_movimento;
    if (velho && velho != (u64)(uintptr_t)&p2_tick)
        ((void (*)(void))(uintptr_t)velho)();
    __atomic_fetch_add(&g_cheat.chamadas, 1, __ATOMIC_RELAXED);
    if (!g_cheat.ligado || !g_cheat.base || !g_cheat.estado_movimento || g_cheat.indice_controle != 1)
        return;
    const volatile u8 *m = (const volatile u8 *)(uintptr_t)g_cheat.estado_movimento;
    u32 modulo_ligado = *(const volatile u32 *)(m + DESL_LIGADO);
    int32_t escolhido = *(const volatile int32_t *)(m + DESL_ESCOLHIDO);
    u32 procurando = *(const volatile u32 *)(m + DESL_PROCURANDO);
    int valido = modulo_ligado && escolhido >= 0 && !procurando;
    g_cheat.alvo_valido = (u32)valido;
    if (valido) copiar_alvo(g_cheat.alvo, m + DESL_PED);
    const volatile u32 *pad = (const volatile u32 *)(uintptr_t)
        (g_cheat.base + RVA_CONTROLES + (u64)g_cheat.indice_controle * PASSO_CONTROLE + 0x30);
    atualizar_entrada(*pad, valido);
}
