#include "camera_quadro.h"
#include <math.h>

static LeonidaVetor cruz(LeonidaVetor a, LeonidaVetor b) {
    LeonidaVetor r = { a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x };
    return r;
}

static float comprimento(LeonidaVetor v) { return sqrtf(v.x * v.x + v.y * v.y + v.z * v.z); }

static int normalizar(LeonidaVetor *v) {
    float c = comprimento(*v);
    if (!isfinite(c) || c < 1e-4f) return -1;
    v->x /= c; v->y /= c; v->z /= c;
    return 0;
}

int leonida_camera_quadro(const LeonidaCameraSaida *saida, const LeonidaCameraAjuste *ajuste,
                          LeonidaQuadroCamera *quadro) {
    if (!saida || !ajuste || !quadro) return -1;
    if (!isfinite(saida->centro.x) || !isfinite(saida->centro.y) || !isfinite(saida->centro.z) ||
        !isfinite(saida->distancia) || saida->distancia <= 0 ||
        !isfinite(ajuste->yaw) || !isfinite(ajuste->pitch) ||
        !isfinite(ajuste->altura_alvo) || !isfinite(ajuste->chao_minimo) ||
        fabsf(ajuste->pitch) > 1.4f) return -1;

    LeonidaVetor alvo = { saida->centro.x, saida->centro.y, saida->centro.z + ajuste->altura_alvo };
    float cp = cosf(ajuste->pitch);
    LeonidaVetor frente = { -sinf(ajuste->yaw) * cp, cosf(ajuste->yaw) * cp, sinf(ajuste->pitch) };
    LeonidaVetor pos = { alvo.x - frente.x * saida->distancia,
                         alvo.y - frente.y * saida->distancia,
                         alvo.z - frente.z * saida->distancia };
    if (pos.z < ajuste->chao_minimo) {
        /* Nao atravessar o chao: sobe a camera e volta a mirar no alvo. */
        pos.z = ajuste->chao_minimo;
        frente.x = alvo.x - pos.x; frente.y = alvo.y - pos.y; frente.z = alvo.z - pos.z;
        if (normalizar(&frente)) return -1;
    }
    LeonidaVetor zcima = { 0, 0, 1 };
    LeonidaVetor direita = cruz(frente, zcima);
    if (normalizar(&direita)) return -1;
    LeonidaVetor cima = cruz(direita, frente);
    if (normalizar(&cima)) return -1;

    quadro->direita = direita;
    quadro->frente = frente;
    quadro->cima = cima;
    quadro->posicao = pos;
    return 0;
}
