#ifndef LEONIDA_MOVIMENTO_P2_H
#define LEONIDA_MOVIMENTO_P2_H

/* Movimento PROVISORIO do P2: analogico esquerdo do controle 2 -> direcao
 * (heading) e velocidade, relativas a camera compartilhada. Sem animacao de
 * andar: o personagem "desliza". Serve so para provar o conceito ate acharmos
 * nativas de tarefa. Modelo no PC; nenhuma chamada ao jogo. */

typedef struct {
    unsigned char lx, ly;   /* bytes do ScePad: 0..255, centro 128, ly baixo = para frente */
    int correr;             /* 1 = botao de correr segurado */
    float yaw_camera;       /* radianos, mesma convencao de camera_quadro.h */
    float velocidade_z;     /* velocidade vertical atual (mantida: gravidade/pulo) */
} LeonidaEntradaP2;

typedef struct {
    int movendo;
    float heading_graus;    /* 0 = +Y, cresce para a esquerda, 0..360 */
    float vx, vy, vz;       /* metros por segundo */
} LeonidaMovimentoP2;

/* 0 = ok; -1 = entrada invalida. Sem movimento: movendo=0, vx=vy=0, heading inalterado (0). */
int leonida_movimento_p2(const LeonidaEntradaP2 *e, LeonidaMovimentoP2 *s);

#endif
