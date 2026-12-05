#include "etapa_p2.h"

LeonidaEtapaP2 leonida_p2_avaliar(const LeonidaVerificacaoP2 *v) {
    if (!v || leonida_perfil_aceito(v->perfil) != 0 ||
        !v->processo_confirmado || !v->memoria_original_confirmada ||
        !v->pagina_codigo_gravavel_e_restauravel ||
        !v->thread_script_confirmada)
        return LEONIDA_P2_RECUSADO;

    /* Uma nativa devolvendo 0 ou outro personagem nao autoriza CLONE_PED. */
    if (!v->ped_retornado || !v->ped_lido || v->ped_retornado != v->ped_lido)
        return LEONIDA_P2_DIAGNOSTICO_P1;
    return LEONIDA_P2_P1_CONFIRMADO;
}
