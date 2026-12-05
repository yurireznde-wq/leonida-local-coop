#include "movimento_p2.h"
#include <math.h>

#define ZONA_MORTA 0.18f
#define ANDAR_MS 1.6f
#define CORRER_MS 5.5f
#define PI_F 3.14159265f

static float eixo(unsigned char v) {
    float x = ((float)v - 128.0f) / 127.5f;
    return x < -1 ? -1 : (x > 1 ? 1 : x);
}

int leonida_movimento_p2(const LeonidaEntradaP2 *e, LeonidaMovimentoP2 *s) {
    if (!e || !s || !isfinite(e->yaw_camera) || !isfinite(e->velocidade_z)) return -1;
    s->movendo = 0; s->heading_graus = 0; s->vx = 0; s->vy = 0; s->vz = e->velocidade_z;

    float lado = eixo(e->lx), frente = -eixo(e->ly);
    float forca = sqrtf(lado * lado + frente * frente);
    if (forca < ZONA_MORTA) return 0;
    if (forca > 1) { lado /= forca; frente /= forca; forca = 1; }
    float escala = (forca - ZONA_MORTA) / (1 - ZONA_MORTA);

    float sy = sinf(e->yaw_camera), cy = cosf(e->yaw_camera);
    /* frente da camera no plano = (-sin, cos); direita = (cos, sin). */
    float dx = -sy * frente + cy * lado;
    float dy =  cy * frente + sy * lado;
    float n = sqrtf(dx * dx + dy * dy);
    if (n < 1e-6f) return 0;
    dx /= n; dy /= n;

    float rapidez = (e->correr ? CORRER_MS : ANDAR_MS) * escala;
    float h = atan2f(-dx, dy) * 180.0f / PI_F;
    if (h < 0) h += 360.0f;
    s->movendo = 1; s->heading_graus = h;
    s->vx = dx * rapidez; s->vy = dy * rapidez;
    return 0;
}
