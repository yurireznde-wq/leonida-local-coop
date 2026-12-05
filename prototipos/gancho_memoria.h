#ifndef LEONIDA_GANCHO_MEMORIA_H
#define LEONIDA_GANCHO_MEMORIA_H

#include <stddef.h>
#include <stdint.h>

#define LEONIDA_CODIGO_MAX 512

typedef struct {
    void *ctx;
    int (*ler)(void *ctx, uint64_t endereco, void *destino, size_t tamanho);
    int (*escrever)(void *ctx, uint64_t endereco, const void *dados, size_t tamanho);
} LeonidaMemoria;

typedef struct {
    LeonidaMemoria memoria;
    uint64_t cave, got;
    uint8_t original_cave[LEONIDA_CODIGO_MAX];
    uint8_t original_got[8];
    size_t tamanho_codigo;
    int sujo, instalado;
} LeonidaGanchoMemoria;

/* Inicializar a estrutura com zeros antes do primeiro uso. */

/* Retornos: 0 sucesso; -1 recusado/falha com rollback confirmado;
 * -2 restauracao incerta: nao iniciar outro teste neste processo. */
int leonida_memoria_instalar(LeonidaGanchoMemoria *g, LeonidaMemoria memoria,
                            uint64_t cave, uint64_t got,
                            const uint8_t *codigo, size_t tamanho);
int leonida_memoria_restaurar(LeonidaGanchoMemoria *g);

#endif
