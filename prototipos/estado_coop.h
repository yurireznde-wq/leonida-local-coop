#ifndef LEONIDA_ESTADO_COOP_H
#define LEONIDA_ESTADO_COOP_H

/* Prototipo de fluxo. Nao chama o jogo nem define atalhos de botoes. */
typedef enum {
    LEONIDA_DESLIGADO,
    LEONIDA_CRIANDO_P2,
    LEONIDA_ATIVANDO_CAMERA,
    LEONIDA_ATIVO
} LeonidaFaseCoop;

enum {
    LEONIDA_ACAO_NENHUMA = 0,
    LEONIDA_ACAO_CRIAR_P2 = 1,
    LEONIDA_ACAO_ATIVAR_CAMERA = 2,
    LEONIDA_ACAO_RESTAURAR_CAMERA = 4,
    LEONIDA_ACAO_REMOVER_P2 = 8,
    LEONIDA_ACAO_BLOQUEAR_P2 = 16
};

typedef struct {
    int offline, cena_livre, p2_conectado, pausado;
    int pedir_inicio, pedir_saida;
    int p2_criado, camera_ativa;
} LeonidaObservacaoCoop;

typedef struct { LeonidaFaseCoop fase; } LeonidaEstadoCoop;

unsigned leonida_coop_passo(LeonidaEstadoCoop *estado,
                           const LeonidaObservacaoCoop *observacao);

#endif
