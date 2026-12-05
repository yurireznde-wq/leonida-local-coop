#ifndef LEONIDA_P2_NATIVAS_H
#define LEONIDA_P2_NATIVAS_H

#include "ponte_nativas.h"
#include "camera_compartilhada.h"
#include <stdint.h>

typedef enum {
    LEONIDA_NATIVA_P1_PED = 0,
    LEONIDA_NATIVA_CLONE_PED,
    LEONIDA_NATIVA_CREATE_PED,
    LEONIDA_NATIVA_DELETE_ENTITY
} LeonidaNativaP2;

typedef struct {
    uint64_t hash;
    uint64_t handler_rva;
    int confirmado;
} LeonidaDefinicaoP2;

int leonida_p2_obter_definicao(LeonidaNativaP2 nativa,
                               LeonidaDefinicaoP2 *definicao);
int leonida_p2_criar_contexto(const LeonidaPerfil *perfil,
                               LeonidaArgs *args,
                               uint32_t ped_base,
                               LeonidaPosicao posicao,
                               float heading);

#endif
