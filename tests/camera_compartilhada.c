#include "../prototipos/camera_compartilhada.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>

int main(void) {
    LeonidaCameraEstado e = {0};
    LeonidaCameraSaida s;
    LeonidaPosicao a = {0, 0, 0}, b = {2, 0, 0};
    assert(leonida_camera_atualizar(&e, a, b, 4, 10, 0.016f, &s) == 0);
    assert(fabsf(s.centro.x - 1) < 0.001f);
    assert(s.distancia > 4 && s.distancia < 6 && !s.separados_demais);
    float antes = s.distancia;
    b.x = 8;
    assert(leonida_camera_atualizar(&e, a, b, 4, 10, 0.016f, &s) == 0);
    assert(s.distancia > antes && s.distancia < 6);
    b.x = 20;
    assert(leonida_camera_atualizar(&e, a, b, 4, 10, 1, &s) == 0);
    assert(s.separados_demais && fabsf(s.distancia - 6) < 0.001f);
    assert(leonida_camera_atualizar(&e, a, b, 0, 10, 1, &s) == -1);
    assert(fabsf(e.distancia - 6) < 0.001f);
    puts("Camera compartilhada: centro, zoom, limite e entrada invalida OK.");
    return 0;
}
