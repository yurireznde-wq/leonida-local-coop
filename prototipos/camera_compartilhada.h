#ifndef LEONIDA_CAMERA_COMPARTILHADA_H
#define LEONIDA_CAMERA_COMPARTILHADA_H

/* Modelo matematico no PC. Nenhum endereco ou chamada do jogo. */
typedef struct { float x, y, z; } LeonidaPosicao;
typedef struct { LeonidaPosicao centro; float distancia; int inicializada; } LeonidaCameraEstado;
typedef struct { LeonidaPosicao centro; float distancia; int separados_demais; } LeonidaCameraSaida;

/* Retorna 0 com parametros validos; -1 se algum valor for invalido. */
int leonida_camera_atualizar(LeonidaCameraEstado *estado,
                            LeonidaPosicao p1, LeonidaPosicao p2,
                            float distancia_base, float separacao_maxima,
                            float dt_segundos, LeonidaCameraSaida *saida);

#endif
