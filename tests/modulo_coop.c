/* Testes simulados no PC: ponte de nativas, quadro da camera e movimento do P2.
 * Nenhum teste aqui toca o PS5 ou valida enderecos reais do jogo. */
#include "../prototipos/ponte_nativas.h"
#include "../prototipos/camera_compartilhada.h"
#include "../prototipos/camera_quadro.h"
#include "../prototipos/movimento_p2.h"
#include "../prototipos/gancho_quadros.h"
#include "../prototipos/p2_nativas.h"
#include "../prototipos/etapa_p2.h"
#include "../prototipos/fluxo_diagnostico_p2.h"
#include "../prototipos/diagnostico_p1_integrado.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

#define PERTO(a, b) (fabsf((a) - (b)) < 0.01f)

static uint32_t ultima_qtd;
static uint64_t ultimos[LEONIDA_MAX_ESPACOS];
static float destino_falso[6];

static void nativa_falsa(LeonidaContexto *c) {
    ultima_qtd = c->quantidade;
    memcpy(ultimos, c->args, sizeof(ultimos));
    c->resultado[0] = 0x1234;
    c->vetores = 1;
    c->destino[0] = destino_falso;
    c->temp[0].x = 1; c->temp[0].y = 2; c->temp[0].z = 3;
}

static float como_float(uint64_t v) { uint32_t u = (uint32_t)v; float f; memcpy(&f, &u, 4); return f; }

static void testar_ponte(void) {
    LeonidaPerfil p = { "PPSA38500", "01.002.001", 0x400000, LEONIDA_VEC3_3_ESPACOS, 0 };
    LeonidaArgs a; uint64_t r[4];
    assert(leonida_perfil_aceito(&p) == 0);

    leonida_args_iniciar(&a, &p);
    leonida_args_entity(&a, 77); leonida_args_vec3(&a, 1.5f, -2, 3); leonida_args_float(&a, 90);
    assert(leonida_chamar_funcao(&a, nativa_falsa, r) == 0);
    assert(r[0] == 0x1234 && ultima_qtd == 5 && ultimos[0] == 77);
    assert(como_float(ultimos[1]) == 1.5f && como_float(ultimos[3]) == 3 && como_float(ultimos[4]) == 90);
    assert(destino_falso[0] == 1 && destino_falso[2] == 2 && destino_falso[4] == 3);

    /* Formato alternativo (alegacao publica p/ GTA VI): Entity em 2 espacos, Vec3 em 16 bytes. */
    p.vec3 = LEONIDA_VEC3_16_BYTES; p.entity_dois_espacos = 1;
    leonida_args_iniciar(&a, &p);
    leonida_args_entity(&a, 77); leonida_args_vec3(&a, 1.5f, -2, 3);
    assert(leonida_chamar_funcao(&a, nativa_falsa, r) == 0);
    assert(ultima_qtd == 4 && ultimos[0] == 77 && ultimos[1] == 0);
    assert(como_float(ultimos[2]) == 1.5f && como_float(ultimos[2] >> 32) == -2 && como_float(ultimos[3]) == 3);

    /* Guardas: versao errada, titulo errado, estouro, rva invalido. */
    LeonidaPerfil errado = p; errado.versao = "01.002.002";
    leonida_args_iniciar(&a, &errado);
    assert(leonida_chamar_funcao(&a, nativa_falsa, r) == -1);
    errado = p; errado.titulo = "PPSA04264";
    leonida_args_iniciar(&a, &errado);
    assert(leonida_chamar_funcao(&a, nativa_falsa, r) == -1);
    leonida_args_iniciar(&a, &p);
    for (int i = 0; i < 17; i++) leonida_args_u64(&a, (uint64_t)i);
    assert(a.estouro && leonida_chamar_funcao(&a, nativa_falsa, r) == -1);
    leonida_args_iniciar(&a, &p);
    assert(leonida_chamar(&a, 0, 0x1000, r) == -1);
    assert(leonida_chamar(&a, 0x2000, 0x1000, r) == -1);
    puts("Ponte: empacotamento, retorno, vetores e guardas de versao OK.");
}

static void testar_quadro(void) {
    LeonidaCameraSaida s = { { 0, 0, 0 }, 5, 0 };
    LeonidaCameraAjuste aj = { 0, -0.3f, 1, -100 };
    LeonidaQuadroCamera q;
    assert(leonida_camera_quadro(&s, &aj, &q) == 0);
    /* yaw 0 olha +Y: camera atras (y negativo), acima, direita = +X. */
    assert(q.posicao.y < -4 && q.posicao.z > 1 && PERTO(q.posicao.x, 0));
    assert(PERTO(q.direita.x, 1) && q.frente.y > 0.9f && q.frente.z < 0 && q.cima.z > 0.9f);
    float pv = q.frente.x * q.direita.x + q.frente.y * q.direita.y + q.frente.z * q.direita.z;
    assert(PERTO(pv, 0));
    /* yaw +90 graus gira para a esquerda: passa a olhar -X. */
    aj.yaw = 1.5707963f;
    assert(leonida_camera_quadro(&s, &aj, &q) == 0 && q.frente.x < -0.9f);
    /* Chao: camera nao desce abaixo do minimo e continua mirando o alvo. */
    aj.yaw = 0; aj.pitch = 0.5f; aj.chao_minimo = 0.7f;
    assert(leonida_camera_quadro(&s, &aj, &q) == 0 && PERTO(q.posicao.z, 0.7f) && q.frente.z > 0);
    aj.pitch = 1.5f;
    assert(leonida_camera_quadro(&s, &aj, &q) == -1);
    s.distancia = NAN; aj.pitch = 0;
    assert(leonida_camera_quadro(&s, &aj, &q) == -1);
    puts("Quadro da camera: orientacao, giro, chao e entrada invalida OK.");
}

static void testar_movimento(void) {
    LeonidaEntradaP2 e = { 128, 128, 0, 0, -1 };
    LeonidaMovimentoP2 m;
    assert(leonida_movimento_p2(&e, &m) == 0 && !m.movendo && m.vx == 0 && m.vz == -1);
    e.lx = 140; e.ly = 120;   /* dentro da zona morta */
    assert(leonida_movimento_p2(&e, &m) == 0 && !m.movendo);
    e.lx = 128; e.ly = 0;     /* frente total, camera yaw 0 -> +Y, heading 0 */
    assert(leonida_movimento_p2(&e, &m) == 0 && m.movendo && PERTO(m.vy, 1.6f) && PERTO(m.vx, 0));
    assert(m.heading_graus < 0.5f || m.heading_graus > 359.5f);
    e.correr = 1;
    assert(leonida_movimento_p2(&e, &m) == 0 && PERTO(m.vy, 5.5f));
    e.correr = 0; e.lx = 255; e.ly = 128;   /* direita -> +X, heading 270 */
    assert(leonida_movimento_p2(&e, &m) == 0 && m.vx > 1.5f && PERTO(m.heading_graus, 270));
    e.lx = 128; e.ly = 0; e.yaw_camera = 1.5707963f;   /* camera virada p/ -X: frente vira -X */
    assert(leonida_movimento_p2(&e, &m) == 0 && m.vx < -1.5f && PERTO(m.heading_graus, 90));
    e.yaw_camera = NAN;
    assert(leonida_movimento_p2(&e, &m) == -1);
    puts("Movimento P2: zona morta, andar, correr, direcao relativa a camera OK.");
}

static void testar_integracao(void) {
    /* P1 parado, P2 andando para frente por 2 s: centro acompanha e camera se afasta. */
    LeonidaCameraEstado est = { 0 };
    LeonidaCameraSaida s;
    LeonidaPosicao p1 = { 0, 0, 0 }, p2 = { 2, 0, 0 };
    LeonidaCameraAjuste aj = { 0, -0.3f, 1, -100 };
    LeonidaEntradaP2 e = { 128, 0, 1, 0, 0 };
    LeonidaMovimentoP2 m; LeonidaQuadroCamera q;
    float dist_inicial = 0;
    for (int quadro = 0; quadro < 120; quadro++) {
        assert(leonida_camera_atualizar(&est, p1, p2, 4, 12, 1.0f / 60, &s) == 0);
        if (!quadro) dist_inicial = s.distancia;
        aj.yaw = 0;
        assert(leonida_camera_quadro(&s, &aj, &q) == 0);
        e.yaw_camera = aj.yaw;
        assert(leonida_movimento_p2(&e, &m) == 0);
        p2.x += m.vx / 60; p2.y += m.vy / 60;
    }
    assert(PERTO(p2.y, 11.0f) && s.distancia > dist_inicial && s.centro.y > 3);
    puts("Integracao simulada: P2 anda, centro e distancia da camera acompanham OK.");
}

static void testar_gancho_minimo(void) {
    LeonidaPerfil p = { "PPSA38500", "01.002.001", 0x400000,
                        LEONIDA_VEC3_3_ESPACOS, 0 };
    LeonidaGanchoQuadros g;
    assert(leonida_gancho_iniciar(&g, &p, 3) == 0);
    assert(g.estado == LEONIDA_GANCHO_ATIVO && g.quadros == 0);
    assert(leonida_gancho_passo(&g) == 0 && g.quadros == 1);
    assert(leonida_gancho_passo(&g) == 0 && g.quadros == 2);
    assert(leonida_gancho_passo(&g) == 1);
    assert(g.estado == LEONIDA_GANCHO_REMOVIDO && g.quadros == 3);
    assert(leonida_gancho_passo(&g) == -1);

    assert(leonida_gancho_iniciar(&g, &p, 3601) == -1);
    LeonidaPerfil errado = p; errado.versao = "01.002.002";
    assert(leonida_gancho_iniciar(&g, &errado, 60) == -1);
    assert(leonida_gancho_iniciar(&g, &p, 60) == 0);
    leonida_gancho_cancelar(&g);
    assert(g.estado == LEONIDA_GANCHO_REMOVIDO);
    puts("Gancho minimo: perfil, limite, contagem e remocao unica OK.");
}

static void testar_nativas_p2(void) {
    LeonidaDefinicaoP2 d;
    assert(leonida_p2_obter_definicao(LEONIDA_NATIVA_P1_PED, &d) == 0);
    assert(d.confirmado && d.hash == 0x6471F11FF69D8A77ULL &&
           d.handler_rva == 0x06C7C1D0ULL);
    assert(leonida_p2_obter_definicao(LEONIDA_NATIVA_CLONE_PED, &d) == 0);
    assert(!d.confirmado && d.hash == 0xF6BF758C39719D5AULL);
    assert(leonida_p2_obter_definicao(LEONIDA_NATIVA_CREATE_PED, &d) == 0);
    assert(!d.confirmado && d.hash == 0xC3A8018F37C83A00ULL);

    LeonidaPerfil p = { "PPSA38500", "01.002.001", 0x400000,
                        LEONIDA_VEC3_16_BYTES, 1 };
    LeonidaArgs args;
    LeonidaPosicao pos = { 10, 20, 30 };
    /* CLONE_PED ainda nao foi validado no GTA VI: recusar a preparacao. */
    assert(leonida_p2_criar_contexto(&p, &args, 77, pos, 90) == -1);
    LeonidaPerfil errado = p; errado.versao = "01.002.002";
    assert(leonida_p2_criar_contexto(&errado, &args, 77, pos, 90) == -1);
    puts("Nativas P2: P1 conhecido, clone nao confirmado e perfil bloqueado OK.");
}

static void testar_portao_p2(void) {
    LeonidaPerfil p = { "PPSA38500", "01.002.001", 0x400000,
                        LEONIDA_VEC3_16_BYTES, 1 };
    LeonidaVerificacaoP2 v = { &p, 1, 1, 1, 1, 0, 77 };
    assert(leonida_p2_avaliar(&v) == LEONIDA_P2_DIAGNOSTICO_P1);
    v.ped_retornado = 88;
    assert(leonida_p2_avaliar(&v) == LEONIDA_P2_DIAGNOSTICO_P1);
    v.ped_retornado = 77;
    assert(leonida_p2_avaliar(&v) == LEONIDA_P2_P1_CONFIRMADO);
    v.thread_script_confirmada = 0;
    assert(leonida_p2_avaliar(&v) == LEONIDA_P2_RECUSADO);
    v.thread_script_confirmada = 1;
    v.pagina_codigo_gravavel_e_restauravel = 0;
    assert(leonida_p2_avaliar(&v) == LEONIDA_P2_RECUSADO);
    v.pagina_codigo_gravavel_e_restauravel = 1;
    p.versao = "01.002.002";
    assert(leonida_p2_avaliar(&v) == LEONIDA_P2_RECUSADO);
    puts("Portao P2: recusa condicoes inseguras e P1 divergente OK.");
}

typedef struct {
    int instalacoes, leituras, limpezas;
    int falha_instalar, falha_ler, falha_limpar;
    uint64_t ped;
} DiagnosticoFalso;

static int instalar_falso(void *ctx) {
    DiagnosticoFalso *f = ctx;
    f->instalacoes++;
    return f->falha_instalar ? -1 : 0;
}
static int ler_falso(void *ctx, uint64_t *ped) {
    DiagnosticoFalso *f = ctx;
    f->leituras++;
    *ped = f->ped;
    return f->falha_ler ? -1 : 0;
}
static int limpar_falso(void *ctx) {
    DiagnosticoFalso *f = ctx;
    f->limpezas++;
    return f->falha_limpar ? -1 : 0;
}

static void testar_fluxo_diagnostico(void) {
    LeonidaPerfil p = { "PPSA38500", "01.002.001", 0x400000,
                        LEONIDA_VEC3_16_BYTES, 1 };
    LeonidaVerificacaoP2 v = { &p, 1, 1, 1, 1, 0, 77 };
    DiagnosticoFalso f = { 0 };
    f.ped = 77;
    LeonidaOperacoesDiagnostico o = { &f, instalar_falso, ler_falso, limpar_falso };
    assert(leonida_diagnosticar_p1(v, &o) == LEONIDA_DIAG_P1_VALIDO);
    assert(f.instalacoes == 1 && f.leituras == 1 && f.limpezas == 1);

    f.ped = 0;
    assert(leonida_diagnosticar_p1(v, &o) == LEONIDA_DIAG_P1_INVALIDO);
    f.ped = 88;
    assert(leonida_diagnosticar_p1(v, &o) == LEONIDA_DIAG_P1_INVALIDO);
    f.ped = 77; f.falha_ler = 1;
    assert(leonida_diagnosticar_p1(v, &o) == LEONIDA_DIAG_FALHA);
    assert(f.limpezas == 4);
    f.falha_ler = 0; f.falha_limpar = 1;
    assert(leonida_diagnosticar_p1(v, &o) == LEONIDA_DIAG_RESTAURACAO_INCERTA);
    f.falha_limpar = 0; f.falha_instalar = 1;
    assert(leonida_diagnosticar_p1(v, &o) == LEONIDA_DIAG_RESTAURACAO_INCERTA);
    assert(f.limpezas == 5);
    f.falha_instalar = 0; v.thread_script_confirmada = 0;
    assert(leonida_diagnosticar_p1(v, &o) == LEONIDA_DIAG_RECUSADO);
    assert(f.instalacoes == 6);
    puts("Fluxo diagnostico P1: limpeza e falhas simuladas OK.");
}

typedef struct {
    uint8_t cave[4], got[8];
    uint64_t ped;
    int falha_ler_p1, falha_limpar;
} MemoriaIntegrada;
static int ler_memoria_integrada(void *ctx, uint64_t addr, void *out, size_t n) {
    MemoriaIntegrada *m = ctx;
    if (addr == 100 && n == 4) { memcpy(out, m->cave, n); return 0; }
    if (addr == 200 && n == 8) { memcpy(out, m->got, n); return 0; }
    return -1;
}
static int escrever_memoria_integrada(void *ctx, uint64_t addr,
                                     const void *dados, size_t n) {
    MemoriaIntegrada *m = ctx;
    if (addr == 100 && n == 4) { memcpy(m->cave, dados, n); return 0; }
    if (addr == 200 && n == 8) {
        uint64_t valor; memcpy(&valor, dados, 8);
        if (m->falha_limpar && valor == 300) return -1;
        memcpy(m->got, dados, n); return 0;
    }
    return -1;
}
static int ler_p1_integrado(void *ctx, uint64_t *ped) {
    MemoriaIntegrada *m = ctx;
    *ped = m->ped;
    return m->falha_ler_p1 ? -1 : 0;
}
static void testar_diagnostico_integrado(void) {
    LeonidaPerfil p = { "PPSA38500", "01.002.001", 0x400000,
                        LEONIDA_VEC3_16_BYTES, 1 };
    MemoriaIntegrada m = {0};
    uint64_t original = 300; memcpy(m.got, &original, 8); m.ped = 77;
    LeonidaGanchoMemoria g = {0};
    const uint8_t codigo[4] = {1, 2, 3, 4};
    LeonidaDiagnosticoP1 c = {
        .verificacao = { &p, 1, 1, 1, 1, 0, 77 },
        .memoria = { &m, ler_memoria_integrada, escrever_memoria_integrada },
        .gancho = &g, .cave = 100, .got = 200,
        .codigo = codigo, .tamanho_codigo = 4,
        .contexto_leitura = &m, .ler_p1 = ler_p1_integrado
    };
    assert(leonida_diagnostico_p1_integrado(&c) == LEONIDA_DIAG_P1_VALIDO);
    assert(!g.sujo && m.cave[0] == 0 && memcmp(m.got, &original, 8) == 0);
    m.falha_ler_p1 = 1;
    assert(leonida_diagnostico_p1_integrado(&c) == LEONIDA_DIAG_FALHA);
    assert(!g.sujo && m.cave[0] == 0);
    m.falha_ler_p1 = 0; m.falha_limpar = 1;
    assert(leonida_diagnostico_p1_integrado(&c) == LEONIDA_DIAG_RESTAURACAO_INCERTA);
    assert(g.sujo && m.cave[0] == 1);
    assert(leonida_diagnostico_p1_integrado(&c) == LEONIDA_DIAG_RESTAURACAO_INCERTA);
    m.falha_limpar = 0;
    assert(leonida_memoria_restaurar(&g) == 0);
    c.verificacao.thread_script_confirmada = 0;
    assert(leonida_diagnostico_p1_integrado(&c) == LEONIDA_DIAG_RECUSADO);
    puts("Diagnostico P1 integrado: leitura, limpeza e bloqueios OK.");
}

int main(void) {
    testar_ponte();
    testar_quadro();
    testar_movimento();
    testar_integracao();
    testar_gancho_minimo();
    testar_nativas_p2();
    testar_portao_p2();
    testar_fluxo_diagnostico();
    testar_diagnostico_integrado();
    puts("modulo_coop: todos os testes simulados passaram.");
    return 0;
}
