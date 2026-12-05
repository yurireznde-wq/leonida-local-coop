#include "camera_compartilhada.h"
#include <math.h>

static float limitar(float x, float minimo, float maximo) {
    return x < minimo ? minimo : (x > maximo ? maximo : x);
}

static int posicao_valida(LeonidaPosicao p) {
    return isfinite(p.x) && isfinite(p.y) && isfinite(p.z);
}

int leonida_camera_atualizar(LeonidaCameraEstado *estado,
                            LeonidaPosicao p1, LeonidaPosicao p2,
                            float distancia_base, float separacao_maxima,
                            float dt_segundos, LeonidaCameraSaida *saida) {
    if (!estado || !saida || !posicao_valida(p1) || !posicao_valida(p2) ||
        !isfinite(distancia_base) || distancia_base <= 0 ||
        !isfinite(separacao_maxima) || separacao_maxima <= 0 ||
        !isfinite(dt_segundos) || dt_segundos < 0) return -1;

    float dx = p2.x - p1.x, dy = p2.y - p1.y, dz = p2.z - p1.z;
    float separacao = sqrtf(dx * dx + dy * dy + dz * dz);
    if (!isfinite(separacao)) return -1;
    LeonidaPosicao alvo = {
        p1.x + dx * 0.5f, p1.y + dy * 0.5f, p1.z + dz * 0.5f
    };
    float distancia_alvo = distancia_base *
        limitar(1.12f + 0.38f * separacao / separacao_maxima, 1.12f, 1.50f);
    int longe = separacao > separacao_maxima;

    if (!estado->inicializada) {
        estado->centro = alvo;
        estado->distancia = distancia_alvo;
        estado->inicializada = 1;
    } else {
        float passo = limitar(dt_segundos * 4.0f, 0.0f, 1.0f);
        estado->centro.x += (alvo.x - estado->centro.x) * passo;
        estado->centro.y += (alvo.y - estado->centro.y) * passo;
        estado->centro.z += (alvo.z - estado->centro.z) * passo;
        estado->distancia += (distancia_alvo - estado->distancia) * passo;
    }
    saida->centro = estado->centro;
    saida->distancia = estado->distancia;
    saida->separados_demais = longe;
    return 0;
}
