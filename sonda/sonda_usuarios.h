#ifndef LEONIDA_SONDA_USUARIOS_H
#define LEONIDA_SONDA_USUARIOS_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* SPDX-License-Identifier: GPL-3.0-or-later
 * Diagnóstico para ser chamado dentro de SceShellUI. Não usa endereços do jogo.
 * O código de integração com o PS5 deve fornecer estas funções do libSce.
 */
typedef struct {
    int (*usuarios)(int ids[4]);
    int (*obter_handle)(int usuario, int tipo, int indice);
    int (*abrir)(int usuario, int tipo, int indice, const void *param);
    int (*ler_estado)(int handle, void *dados);
    int (*fechar)(int handle);
    void (*registrar)(const char *linha);
} LeonidaApiControles;

typedef struct {
    int usuario;
    int handle;
    int proprio;
    uint32_t botoes_anteriores;
    int conectado_anterior;
    int tem_estado;
    uint8_t lx_anterior, ly_anterior, rx_anterior, ry_anterior;
    uint8_t l2_anterior, r2_anterior;
    unsigned eventos;
    int entrada_ativa;
} LeonidaCanal;

typedef struct {
    LeonidaApiControles api;
    LeonidaCanal canais[2];
    uint64_t inicio_ms;
    uint64_t ultima_leitura_ms;
    uint64_t ultima_busca_ms;
    int iniciado;
    int encerrado;
} LeonidaSonda;

void leonida_sonda_iniciar(LeonidaSonda *sonda, const LeonidaApiControles *api,
                          uint64_t agora_ms);
void leonida_sonda_passo(LeonidaSonda *sonda, uint64_t agora_ms);
void leonida_sonda_encerrar(LeonidaSonda *sonda);

#ifdef __cplusplus
}
#endif

#endif
