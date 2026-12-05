#include "../sonda/sonda_usuarios.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static int ids[4] = {0x10000001, 0x10000002, -1, -1};
static uint32_t botoes[2] = {0, 0};
static int conectado[2] = {1, 1};
static unsigned char lx[2] = {128, 128};
static int fechado[2] = {0, 0};
static char linhas[32][128];
static int nlinhas;

static int usuarios(int saida[4]) { memcpy(saida, ids, sizeof ids); return 0; }
static int obter(int usuario, int tipo, int indice) {
    assert(tipo == 0 && indice == 0);
    return usuario == ids[0] ? 10 : -1;
}
static int abrir(int usuario, int tipo, int indice, const void *param) {
    assert(tipo == 0 && indice == 0 && param == NULL);
    return usuario == ids[1] ? 20 : -1;
}
static int ler(int handle, void *saida) {
    unsigned char *p = saida;
    assert(handle == 10 || handle == 20);
    int i = handle == 20;
    memcpy(p, &botoes[i], 4);
    p[4] = lx[i];
    p[5] = p[6] = p[7] = 128;
    memcpy(p + 0x4c, &conectado[i], 4);
    return 0;
}
static int fechar(int handle) {
    assert(handle == 20);
    fechado[1]++;
    return 0;
}
static void registrar(const char *linha) {
    if (nlinhas < 32) {
        snprintf(linhas[nlinhas], sizeof linhas[nlinhas], "%s", linha);
        nlinhas++;
    }
}
static int viu(const char *trecho) {
    for (int i = 0; i < nlinhas; ++i)
        if (strstr(linhas[i], trecho)) return 1;
    return 0;
}

int main(void) {
    LeonidaApiControles api = {usuarios, obter, abrir, ler, fechar, registrar};
    LeonidaSonda s;
    leonida_sonda_iniciar(&s, &api, 1000);
    leonida_sonda_passo(&s, 1000);
    assert(s.canais[0].usuario != s.canais[1].usuario);
    assert(s.canais[0].handle == 10 && s.canais[1].handle == 20);
    assert(s.canais[0].proprio == 0 && s.canais[1].proprio == 1);
    assert(viu("P1: usuario=0x10000001 conectado=1 botoes=0x00000000"));
    assert(viu("P2: usuario=0x10000002 conectado=1 botoes=0x00000000"));

    botoes[1] = 0x4000;
    leonida_sonda_passo(&s, 1020); /* intervalo ainda não passou */
    assert(!viu("botoes=0x00004000"));
    leonida_sonda_passo(&s, 1050);
    assert(viu("P2: usuario=0x10000002 conectado=1 botoes=0x00004000"));
    assert(!viu("P1: usuario=0x10000001 conectado=1 botoes=0x00004000"));

    lx[1] = 220;
    leonida_sonda_passo(&s, 1100);
    assert(viu("P2: usuario=0x10000002 conectado=1 botoes=0x00004000 L=(220,128)"));
    assert(!viu("P1: usuario=0x10000001 conectado=1 botoes=0x00000000 L=(220,128)"));

    botoes[0] = 0x80000001u; /* interceptado pelo sistema */
    leonida_sonda_passo(&s, 1150);
    assert(!viu("botoes=0x80000001"));

    ids[1] = ids[0]; /* usuário duplicado não pode virar P2 */
    leonida_sonda_passo(&s, 2000);
    assert(s.canais[1].usuario == 0x10000002 && s.canais[1].handle == -1);
    assert(fechado[1] == 1);
    ids[1] = 0x10000002;
    leonida_sonda_passo(&s, 3000);
    assert(s.canais[1].usuario == ids[1] && s.canais[1].handle == 20);
    conectado[1] = 0;
    leonida_sonda_passo(&s, 3050);
    assert(viu("P2: usuario=0x10000002 conectado=0 botoes=0x00000000"));
    conectado[1] = 1;
    botoes[1] = 0;
    lx[1] = 128;
    leonida_sonda_passo(&s, 3100);
    assert(viu("P2: usuario=0x10000002 conectado=1 botoes=0x00000000"));

    leonida_sonda_passo(&s, 11000);
    assert(!s.encerrado); /* 10 s não encerram mais a janela */
    leonida_sonda_passo(&s, 45999);
    assert(!s.encerrado);
    leonida_sonda_passo(&s, 46000);
    assert(s.encerrado && fechado[0] == 0 && fechado[1] == 2);
    assert(viu("P1: resumo usuario=0x10000001"));
    assert(viu("P2: resumo usuario=0x10000002"));
    puts("Sonda de usuarios: separacao, limite de tempo e limpeza OK.");
    return 0;
}
