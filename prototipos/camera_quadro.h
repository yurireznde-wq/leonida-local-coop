#ifndef LEONIDA_CAMERA_QUADRO_H
#define LEONIDA_CAMERA_QUADRO_H

/* Converte a saida de camera_compartilhada (centro + distancia) no quadro que o
 * jogo usa: vetores direita/frente/cima e posicao. Convencao descrita nos
 * comentarios publicos da freecam do VI-Patch para 01.002.001: Z para cima,
 * direita = frente x cima, yaw 0 olha para +Y, yaw positivo gira para a esquerda.
 * Modelo matematico no PC. Nenhum endereco ou escrita no jogo. */
#include "camera_compartilhada.h"

typedef struct { float x, y, z; } LeonidaVetor;

typedef struct {
    LeonidaVetor direita, frente, cima, posicao;
} LeonidaQuadroCamera;

typedef struct {
    float yaw;            /* radianos */
    float pitch;          /* radianos; negativo olha para baixo */
    float altura_alvo;    /* metros acima do centro para onde a camera olha */
    float chao_minimo;    /* z minimo permitido para a camera (chao + margem) */
} LeonidaCameraAjuste;

/* 0 = ok; -1 = entrada invalida ou camera olhando reto para cima/baixo. */
int leonida_camera_quadro(const LeonidaCameraSaida *saida, const LeonidaCameraAjuste *ajuste,
                          LeonidaQuadroCamera *quadro);

#endif
