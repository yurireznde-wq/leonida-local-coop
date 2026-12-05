#ifndef LEONIDA_ETAPA_P2_H
#define LEONIDA_ETAPA_P2_H

#include "ponte_nativas.h"
#include <stdint.h>

/* Portao local para a primeira etapa real. Nao instala gancho nem chama jogo. */
typedef struct {
    const LeonidaPerfil *perfil;
    int processo_confirmado;
    int memoria_original_confirmada;
    int pagina_codigo_gravavel_e_restauravel;
    int thread_script_confirmada;
    uint64_t ped_retornado;
    uint64_t ped_lido;
} LeonidaVerificacaoP2;

typedef enum {
    LEONIDA_P2_RECUSADO = -1,
    LEONIDA_P2_DIAGNOSTICO_P1 = 0,
    LEONIDA_P2_P1_CONFIRMADO = 1
} LeonidaEtapaP2;

LeonidaEtapaP2 leonida_p2_avaliar(const LeonidaVerificacaoP2 *v);

#endif
