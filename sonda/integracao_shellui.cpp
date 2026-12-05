/* SPDX-License-Identifier: GPL-3.0-or-later
 * Ponto de integração para um componente que já executa dentro de SceShellUI.
 * Não é um payload independente. A função tick deve ser chamada pelo loop
 * existente do componente depois de inicializar libScePad/UserService.
 */
#include "sonda_usuarios.h"

#include <cstdio>
#include <ctime>

extern "C" {
int sceUserServiceGetLoginUserIdList(int ids[4]);
int scePadGetHandle(int usuario, int tipo, int indice);
int scePadOpen(int usuario, int tipo, int indice, const void *param);
int scePadReadState(int handle, void *dados);
int scePadClose(int handle);
}

static void registrar_linha(const char *linha) {
    FILE *arq = std::fopen("/system_tmp/leonida_coop_pads.log", "a");
    if (!arq) return;
    std::fprintf(arq, "%s\n", linha);
    std::fclose(arq);
}

extern "C" void leonida_shellui_probe_tick(void) {
    static LeonidaSonda sonda{};
    struct timespec ts{};
    if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0) return;
    const uint64_t agora_ms = (uint64_t)ts.tv_sec * 1000u + (uint64_t)ts.tv_nsec / 1000000u;
    if (!sonda.iniciado) {
        LeonidaApiControles api{
            sceUserServiceGetLoginUserIdList,
            scePadGetHandle,
            scePadOpen,
            scePadReadState,
            scePadClose,
            registrar_linha,
        };
        leonida_sonda_iniciar(&sonda, &api, agora_ms);
    }
    leonida_sonda_passo(&sonda, agora_ms);
}
