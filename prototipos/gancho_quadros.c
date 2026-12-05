#include "gancho_quadros.h"

int leonida_gancho_iniciar(LeonidaGanchoQuadros *gancho,
                           const LeonidaPerfil *perfil,
                           uint32_t limite_quadros) {
    if (!gancho || leonida_perfil_aceito(perfil) != 0 ||
        limite_quadros == 0 || limite_quadros > 3600) {
        if (gancho) {
            gancho->estado = LEONIDA_GANCHO_DESLIGADO;
            gancho->limite_quadros = 0;
            gancho->quadros = 0;
            gancho->perfil = 0;
        }
        return -1;
    }

    gancho->estado = LEONIDA_GANCHO_ATIVO;
    gancho->limite_quadros = limite_quadros;
    gancho->quadros = 0;
    gancho->perfil = perfil;
    return 0;
}

int leonida_gancho_passo(LeonidaGanchoQuadros *gancho) {
    if (!gancho || gancho->estado != LEONIDA_GANCHO_ATIVO) return -1;

    if (gancho->quadros >= gancho->limite_quadros) {
        gancho->estado = LEONIDA_GANCHO_REMOVIDO;
        return 1;
    }

    gancho->quadros++;
    if (gancho->quadros >= gancho->limite_quadros) {
        gancho->estado = LEONIDA_GANCHO_REMOVIDO;
        return 1;
    }
    return 0;
}

void leonida_gancho_cancelar(LeonidaGanchoQuadros *gancho) {
    if (!gancho) return;
    if (gancho->estado == LEONIDA_GANCHO_ATIVO)
        gancho->estado = LEONIDA_GANCHO_REMOVIDO;
}
