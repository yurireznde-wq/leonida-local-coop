#include "p2_nativas.h"
#include "camera_compartilhada.h"
#include <math.h>

int leonida_p2_obter_definicao(LeonidaNativaP2 nativa,
                               LeonidaDefinicaoP2 *definicao) {
    if (!definicao) return -1;
    LeonidaDefinicaoP2 r = {0};
    switch (nativa) {
    case LEONIDA_NATIVA_P1_PED:
        r.hash = 0x6471F11FF69D8A77ULL;
        r.handler_rva = 0x06C7C1D0ULL;
        r.confirmado = 1;
        break;
    case LEONIDA_NATIVA_CLONE_PED:
        r.hash = 0xF6BF758C39719D5AULL;
        r.handler_rva = 0x06C56230ULL;
        r.confirmado = 0;
        break;
    case LEONIDA_NATIVA_CREATE_PED:
        r.hash = 0xC3A8018F37C83A00ULL;
        r.handler_rva = 0x06C3A540ULL;
        r.confirmado = 0;
        break;
    case LEONIDA_NATIVA_DELETE_ENTITY:
        r.hash = 0x18DF83E9A16B15F6ULL;
        r.handler_rva = 0x06B6CA10ULL;
        r.confirmado = 0;
        break;
    default:
        return -1;
    }
    *definicao = r;
    return 0;
}

int leonida_p2_criar_contexto(const LeonidaPerfil *perfil,
                               LeonidaArgs *args,
                               uint32_t ped_base,
                               LeonidaPosicao posicao,
                               float heading) {
    if (!perfil || !args || !isfinite(posicao.x) || !isfinite(posicao.y) ||
        !isfinite(posicao.z) || !isfinite(heading)) return -1;
    if (leonida_perfil_aceito(perfil) != 0) return -1;

    LeonidaDefinicaoP2 clone;
    if (leonida_p2_obter_definicao(LEONIDA_NATIVA_CLONE_PED, &clone) != 0 ||
        !clone.confirmado)
        return -1;

    leonida_args_iniciar(args, perfil);
    leonida_args_entity(args, ped_base);
    leonida_args_u64(args, 1);
    leonida_args_u64(args, 1);
    leonida_args_u64(args, 0);
    if (args->estouro) return -1;
    (void)posicao;
    (void)heading;
    return 0;
}
