/* Teste da rotina original do projeto Dhinesh0906/gta-v-ps5-local-coop.
 * Este arquivo inclui o codigo GPL-3.0 da copia Git local, sem modifica-lo.
 * Nao testa GTA VI, PS5 nem controles fisicos.
 */
#include "../referencias/gta-v-ps5-local-coop/source/loader043/trainers/coop-input.h"

int _fltused = 0; /* Suporte exigido pelo linker MSVC para operacoes float. */
static int failures;
static void check(int condition, const char *name) {
    (void)name;
    if (!condition) failures++;
}
static void neutral(unsigned char report[256]) {
    unsigned i;
    for (i = 0; i < 256; i++) report[i] = 0;
    report[4] = report[5] = report[6] = report[7] = 128;
    report[0x4c] = 1;
}
int main(void) {
    int users[4] = {11, 22, -1, -1};
    CoopInput p2 = {0};
    unsigned char report[256];

    check(coop_secondary_user(users, 11) == 22, "P2 usa usuario diferente de P1");
    users[1] = -1;
    check(coop_secondary_user(users, 11) == -1, "sem usuario P2, entrada recusada");
    check(coop_secondary_user(users, -1) == -1, "P1 invalido, entrada recusada");

    neutral(report);
    coop_input_update(&p2, report, 1, 0);
    check(p2.armed == 1 && p2.pressed == 0, "estado neutro arma P2 sem acao");
    report[0] = 1;
    coop_input_update(&p2, report, 1, 0);
    check(p2.pressed == 1 && p2.held == 1, "botao novo gera um pressionamento");

    coop_input_update(&p2, report, 0, 0);
    check(p2.armed == 0 && p2.held == 0, "desconexao zera a entrada");
    coop_input_update(&p2, report, 1, 0);
    check(p2.armed == 0 && p2.pressed == 0, "botao ja segurado nao vira acao na reconexao");
    neutral(report);
    coop_input_update(&p2, report, 1, 0);
    check(p2.armed == 1 && p2.pressed == 0, "P2 rearma apenas apos soltar");
    report[0] = 1;
    coop_input_update(&p2, report, 1, 0);
    check(p2.pressed == 1, "novo pressionamento apos rearme funciona");

    neutral(report);
    coop_input_update(&p2, report, 1, 1);
    check(p2.armed == 0 && p2.held == 0, "bloqueio pausa P2");

    return failures;
}
