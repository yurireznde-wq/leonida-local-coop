#ifndef LEONIDA_GANCHO_QUADROS_H
#define LEONIDA_GANCHO_QUADROS_H

#include "ponte_nativas.h"
#include <stdint.h>

/* Modelo local de um gancho minimo que conta quadros e se remove sozinho.
 * Nao instala hook, nao altera memoria e nao chama nativas do jogo. */
typedef enum {
    LEONIDA_GANCHO_DESLIGADO,
    LEONIDA_GANCHO_ATIVO,
    LEONIDA_GANCHO_REMOVIDO
} LeonidaEstadoGancho;

typedef struct {
    LeonidaEstadoGancho estado;
    uint32_t limite_quadros;
    uint32_t quadros;
    const LeonidaPerfil *perfil;
} LeonidaGanchoQuadros;

int leonida_gancho_iniciar(LeonidaGanchoQuadros *gancho,
                           const LeonidaPerfil *perfil,
                           uint32_t limite_quadros);
int leonida_gancho_passo(LeonidaGanchoQuadros *gancho);
void leonida_gancho_cancelar(LeonidaGanchoQuadros *gancho);

#endif
