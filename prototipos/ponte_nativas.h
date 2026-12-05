#ifndef LEONIDA_PONTE_NATIVAS_H
#define LEONIDA_PONTE_NATIVAS_H

/* Ponte propria para chamar nativas do jogo. Codigo escrito para este projeto.
 * NADA aqui foi testado no PS5. O formato do contexto segue a base GTA V (GPL-3.0);
 * para GTA VI ele e HIPOTESE. Por isso a forma de empacotar Entity/Vector3 e
 * configuravel e precisa ser confirmada no console antes de qualquer uso real. */
#include <stdint.h>

typedef struct { float x, y, z, w; } LeonidaVec4;

/* Contexto igual ao da base GTA V: resultado, quantidade, argumentos, vetores. */
typedef struct {
    uint64_t *resultado;
    uint32_t quantidade, pad0;
    uint64_t *args;
    uint32_t vetores, pad1;
    float *destino[4];
    LeonidaVec4 temp[4];
} LeonidaContexto;

typedef void (*LeonidaNativa)(LeonidaContexto *);

typedef enum {
    LEONIDA_VEC3_3_ESPACOS = 0,   /* estilo GTA V: x, y, z em tres espacos de 8 bytes */
    LEONIDA_VEC3_16_BYTES = 1     /* alegacao publica p/ GTA VI: x,y,z,w em dois espacos */
} LeonidaFormatoVec3;

typedef struct {
    const char *titulo;           /* precisa ser "PPSA38500" */
    const char *versao;           /* precisa ser "01.002.001" */
    uint64_t base_eboot;          /* endereco de carga do eboot no processo */
    LeonidaFormatoVec3 vec3;
    int entity_dois_espacos;      /* 1 = Entity ocupa dois espacos (alegacao publica) */
} LeonidaPerfil;

#define LEONIDA_MAX_ESPACOS 16

typedef struct {
    uint64_t espacos[LEONIDA_MAX_ESPACOS];
    uint32_t usados;
    int estouro;
    const LeonidaPerfil *perfil;
} LeonidaArgs;

/* Retorna 0 se o perfil e exatamente o jogo/versao alvo; -1 caso contrario. */
int leonida_perfil_aceito(const LeonidaPerfil *perfil);

void leonida_args_iniciar(LeonidaArgs *a, const LeonidaPerfil *perfil);
void leonida_args_u64(LeonidaArgs *a, uint64_t v);
void leonida_args_float(LeonidaArgs *a, float v);
void leonida_args_entity(LeonidaArgs *a, uint32_t entity);
void leonida_args_vec3(LeonidaArgs *a, float x, float y, float z);

/* Chama a nativa em base_eboot + rva. Retorna 0 e preenche resultado[0..3];
 * -1 se perfil recusado, argumentos estourados, rva zero ou fora do limite. */
int leonida_chamar(const LeonidaArgs *a, uint64_t rva, uint64_t limite_rva,
                   uint64_t resultado[4]);

/* Para testes no PC: troca o calculo de endereco por um ponteiro direto. */
int leonida_chamar_funcao(const LeonidaArgs *a, LeonidaNativa f, uint64_t resultado[4]);

#endif
