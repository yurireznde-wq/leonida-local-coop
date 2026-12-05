#include "controle_clone.h"
#include <math.h>

enum { IDADE_MAXIMA_MS = 150 };

int leonida_controle_clone_passo(LeonidaControleClone *estado,
                                const LeonidaQuadroP2 *quadro,
                                LeonidaAplicarMovimento aplicar, void *ctx) {
    if (!estado || !quadro || !aplicar || estado->bloqueado) return -1;
    if (!quadro->entidade_confirmada || !quadro->entidade ||
        !quadro->contexto_script_confirmado) {
        /* Nao enviar comandos para entidade incerta. Se estava andando,
         * a parada tambem e incerta: exigir reinicio/limpeza externa. */
        if (estado->em_movimento) estado->bloqueado = 1;
        return -1;
    }
    if (estado->entidade_ativa && estado->entidade_ativa != quadro->entidade) {
        estado->bloqueado = 1;
        return -1;
    }
    estado->entidade_ativa = quadro->entidade;
    int recente = quadro->controle_conectado &&
                  quadro->agora_ms >= quadro->entrada_ms &&
                  quadro->agora_ms - quadro->entrada_ms <= IDADE_MAXIMA_MS;
    LeonidaMovimentoP2 movimento = {0};
    if (recente && leonida_movimento_p2(&quadro->entrada, &movimento) != 0)
        recente = 0;
    if (!recente || !movimento.movendo) {
        if (!estado->em_movimento) return 0;
        /* Nao zerar a velocidade vertical: preservar gravidade/pulo. */
        movimento.movendo = 0;
        movimento.vx = movimento.vy = 0;
        if (!isfinite(quadro->entrada.velocidade_z)) {
            estado->bloqueado = 1;
            return -2;
        }
        movimento.vz = quadro->entrada.velocidade_z;
        if (aplicar(ctx, quadro->entidade, &movimento) != 0) {
            estado->bloqueado = 1;
            return -2;
        }
        estado->em_movimento = 0;
        return 1;
    }
    if (aplicar(ctx, quadro->entidade, &movimento) != 0) {
        estado->bloqueado = 1;
        return -2;
    }
    estado->em_movimento = 1;
    return 1;
}
