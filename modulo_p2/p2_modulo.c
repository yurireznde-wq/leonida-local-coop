/* Modulo P2 DENTRO do GTA VI (PPSA38500 01.002.001): DualSense 2 -> clone andando.
 *
 * Instalado por ferramentas/instalar_modulo_p2.py do mesmo jeito que o Leonida
 * Menu instala o dele: imagem PIC copiada para uma pagina alocada no jogo + troca
 * dos 4 bytes do destino de `call trava` no tratador de GET_ENTITY_COORDS. O
 * trampolim faz: push rdi; call [p2_tick]; pop rdi; jmp [trava]. Sem depurador,
 * sem pausar o jogo.
 *
 * A cada tique (no maximo `hz` por segundo, na thread de scripts do jogo):
 *   le o analogico esquerdo do controle `indice` (floats -1..1 em +0x38/+0x3C do
 *   objeto de controle, RVA 0xE063630 + i*0x5C0), a camera (RVA 0xD826970), a
 *   posicao do clone e do P1, e manda IR_RETO_ATE_PONTO (RVA 0x6D39650) com a
 *   mesma decisao da ponte Python (ponte_tarefa_controle.Decisor).
 * Seguranca: reentrada bloqueada (atomica); so assume um clone/seguranca da
 * tabela do Leonida a 0,3-40 m do P1; nao deixa o clone se afastar alem de 40 m
 * (so voltar); se o clone sumir, ou o P1 morrer/renascer longe, fica ESPERANDO e
 * relê a tabela do menu ate achar um clone perto do P1; desliga sozinho (erro 3)
 * se a reserva de tarefas ficar sem folga por 20 tiques; nunca manda tarefa sem folga.
 * Desligado pelo PC no meio de uma caminhada: manda uma vez "parar".
 *
 * ESTADO: so emulado no PC (tests/test_modulo_p2_emulado.py). Nunca rodou no PS5.
 * O layout de `Controle` e espelhado em ferramentas/instalar_modulo_p2.py.
 */
#include <stdint.h>

typedef uint8_t u8;
typedef int32_t i32;
typedef uint32_t u32;
typedef uint64_t u64;

#define RVA_CONTROLES        0xE063630ull
#define PASSO_CONTROLE       0x5C0ull
#define RVA_CAMERA           0xD826970ull
#define RVA_RESERVA          0xD827100ull
#define RVA_PLAYER_PED_ID    0x6C7C1D0ull
#define RVA_GET_COORDS       0x6B5D2E0ull
#define RVA_IR_RETO          0x6D39650ull
#define RVA_VEICULO_DO_PED   0x6AEEB50ull    /* GET_VEHICLE_PED_IS_IN(ped, ultimo) -> veiculo (codigo lido) */
#define RVA_POR_NO_VEICULO   0x6AF1830ull    /* SET_PED_INTO_VEHICLE(ped, veiculo, banco) (codigo lido) */
#define RVA_SAIR_DO_VEICULO  0x6D425B0ull    /* tarefa 0xb0 (ped, veiculo, int): no PS5 (04/12) levou o clone ao
                                                volante, NAO tira do carro (parece trocar de banco) */
#define RVA_TASK_JUMP        0x6D1A130ull    /* TASK_JUMP(ped) (hash comunitario 0xFB1F984EF51BF79E): no PS5
                                                (04/12, caixa v6) o clone PULOU quando estava correndo */
#define PULO_PARADO_DECIMOS  3               /* parado: anda 0,3 s antes do pulo (relato: parado o TASK_JUMP nao pula) */
#define TRAVA_PULO_DECIMOS   9              /* 0,9 s sem renovar/parar a caminhada depois do pulo */
#define RVA_CODIGO_MIN       0x1000ull       /* caixa de teste: so chama dentro do codigo do eboot */
#define RVA_CODIGO_MAX       0x8F6C000ull
#define BANCO_QUALQUER_LIVRE (-2)
#define DIST_CARRO           20.0f           /* clone a no maximo 20 m do P1 para entrar no carro dele */

#define ZONA_MORTA      0.2f
#define LIMIAR_CORRER   0.75f
#define COS_RENOVAR     0.93969262f     /* cos(20 graus) */
#define RENOVAR_S       0.8f
#define TEMPO_TAREFA_MS 2000
#define TEMPO_PARAR_MS  500
#define DIST_P1_MAX     40.0f           /* nao se afasta alem disso (pode voltar) */
#define DIST_LIMITE     300.0f          /* alem disso: algo errado, desliga */
#define DIST_P1_MIN     0.3f
#define P1_CADA         10
#define FOLGA_RESERVA   400u
#define MAX_SEM_FOLGA   20
#define MAX_CANDIDATOS  8

enum { ERRO_NENHUM, ERRO_SUMIU, ERRO_LONGE, ERRO_RESERVA, ERRO_P1, ERRO_SEM_CLONE };

typedef struct {
    void *args;
    void *ret;
    i32 n;
    i32 n_dados;
    u8 dados[0x30];
} Contexto;

typedef struct {                                /* offsets fixos: ver instalar_modulo_p2.py */
    char marca[8];                              /* 0x00 "LCOOPP2M" */
    u32 versao;                                 /* 0x08 */
    volatile u32 ligado;                        /* 0x0C PC liga/desliga; modulo desliga se falhar */
    u64 base;                                   /* 0x10 base do eboot */
    u64 tsc_por_s;                              /* 0x18 calibrado pelo PC */
    u32 indice;                                 /* 0x20 controle do P2 (1 = DualSense 2) */
    i32 inverter_y;                             /* 0x24 1 se "para cima" vier +1 */
    u32 hz;                                     /* 0x28 */
    volatile u32 erro;                          /* 0x2C */
    u32 n_candidatos;                           /* 0x30 */
    volatile i32 escolhido;                     /* 0x34 -1 ate escolher */
    u8 candidatos[MAX_CANDIDATOS][16];          /* 0x38 */
    u8 ped[16];                                 /* 0xB8 */
    volatile u64 chamadas, tiques, comandos, sem_folga, ultimo_tsc;   /* 0xC8..0xF0 */
    volatile float lx, ly, pos[3], destino[3], vel, dist_p1;          /* 0xF0..0x118 */
    u32 mascara_disparar;                       /* 0x118 botao que dispara (0 = desligado) */
    volatile u32 botoes;                        /* 0x11C ultimo valor lido em +0x30 */
    volatile u32 travado;                       /* 0x120 janelas de 3 s andando sem sair do lugar */
    volatile u32 travado_agora;                 /* 0x124 1 enquanto o clone nao obedece */
    u64 tabela[2];                              /* 0x128 tabelas do Leonida (clones, segurancas); 0 = nao usar */
    u32 passo[2];                               /* 0x138 passo de cada tabela */
    u32 n_tabela;                               /* 0x140 entradas por tabela (8) */
    volatile u32 procurando;                    /* 0x144 1 = esperando um clone perto do P1 */
    volatile u32 trocas;                        /* 0x148 quantas vezes assumiu um clone */
    u32 mascara_pular;                          /* 0x14C v7: botao que pula (0x40 = X; 0 = desligado) */
    u32 mascara_carro;                          /* 0x150 botao que entra/sai do carro do P1 (0x10 = Triangulo) */
    volatile u32 no_carro;                      /* 0x154 1 = clone dentro de um veiculo */
    volatile u32 entradas, saidas;              /* 0x158, 0x15C */
    /* --- v6: caixa de teste de comandos (o PC pede, o modulo executa no proximo tique) */
    volatile u32 pedido;                        /* 0x160 PC: 1 = executar; modulo: 2 = feito, 3 = recusado */
    u32 pedido_n;                               /* 0x164 argumentos de 8 bytes (1..16) */
    u64 pedido_rva;                             /* 0x168 tratador do comando */
    u32 pedido_preencher;                       /* 0x170 4 bytes: (tipo<<4)|(desl/8); tipo 1 clone, 2 P1, 3 carro do P1, 4 carro do clone */
    volatile u32 pedidos_feitos;                /* 0x174 */
    u8 pedido_args[0x80];                       /* 0x178 */
    volatile u8 pedido_ret[16];                 /* 0x1F8 */
    volatile u32 pedido_motivo;                 /* 0x208 recusa: 1 comando fora do codigo, 2 sem folga, 3 carro/alvo ausente, 4 n invalido */
    volatile u32 pulos;                         /* 0x20C v7: quantos TASK_JUMP mandados */
} Controle;

_Static_assert(sizeof(Contexto) == 0x48, "Contexto");
_Static_assert(sizeof(Controle) == 0x210, "Controle");
_Static_assert(__builtin_offsetof(Controle, pedido_args) == 0x178, "pedido_args");
_Static_assert(__builtin_offsetof(Controle, tabela) == 0x128, "tabela");
_Static_assert(__builtin_offsetof(Controle, candidatos) == 0x38, "candidatos");
_Static_assert(__builtin_offsetof(Controle, chamadas) == 0xC8, "chamadas");
_Static_assert(__builtin_offsetof(Controle, lx) == 0xF0, "lx");

Controle g_p2 = {
    .marca = {'L', 'C', 'O', 'O', 'P', 'P', '2', 'M'}, .versao = 7, .indice = 1, .hz = 20, .mascara_disparar = 0, .mascara_carro = 0x10,
    .mascara_pular = 0x40,
    .escolhido = -1,
};

static int g_dentro;
static u64 g_ultimo_tique, g_ultimo_cmd, g_pulo_ate, g_pulo_em;   /* g_pulo_em: pulo agendado (0 = nenhum) */
static int g_andando, g_sem_folga_seguidos, g_tem_p1;
static u8 g_p1_id[16];
static u32 g_bt_ant;
static u32 g_contagem;
static float g_dir[2], g_vel_ant, g_p1[3], g_ref[2];
static u32 g_parado_ticks;

static inline void ler(u64 e, void *d, u32 n) {
    const volatile u8 *s = (const volatile u8 *)e;
    u8 *o = (u8 *)d;
    for (u32 i = 0; i < n; i++) o[i] = s[i];
}
static inline u64 rdtsc(void) {
    u32 lo, hi;
    __asm__ volatile("rdtsc" : "=a"(lo), "=d"(hi));
    return ((u64)hi << 32) | lo;
}
static void zerar(void *p, u32 n) { volatile u8 *b = (volatile u8 *)p; while (n--) *b++ = 0; }
static void copiar(volatile void *d, const volatile void *s, u32 n) {
    volatile u8 *o = d; const volatile u8 *i = s; while (n--) *o++ = *i++;
}
static int finito(float v) { return v == v && v < 1e30f && v > -1e30f; }
static float raiz(float v) { return __builtin_sqrtf(v); }

static void chamar(u64 rva, void *args, i32 n, void *ret) {
    Contexto c;
    zerar(&c, sizeof c);
    c.args = args;
    c.ret = ret;
    c.n = n;
    ((void (*)(Contexto *))(g_p2.base + rva))(&c);
}

static int coords(const volatile u8 *id, float out[3]) {
    u8 a[24];
    float r[4] = {0, 0, 0, 0};
    copiar(a, id, 16);
    zerar(a + 16, 8);
    a[16] = 1;
    chamar(RVA_GET_COORDS, a, 3, r);
    for (int i = 0; i < 3; i++)
        if (!finito(r[i]) || r[i] > 50000 || r[i] < -50000) return 0;
    if (r[0] == 0 && r[1] == 0 && r[2] == 0) return 0;
    out[0] = r[0]; out[1] = r[1]; out[2] = r[2];
    return 1;
}

static float dist2_p1(const float p[3]) {
    float dx = p[0] - g_p1[0], dy = p[1] - g_p1[1], dz = p[2] - g_p1[2];
    return dx * dx + dy * dy + dz * dz;
}

static int reserva_com_folga(void) {
    u64 ptr = 0;
    u32 cap_usados[2] = {0, 0};
    ler(g_p2.base + RVA_RESERVA, &ptr, 8);
    if (!ptr) return 0;
    ler(ptr + 0xC, cap_usados, 8);
    return cap_usados[1] + FOLGA_RESERVA < cap_usados[0];
}

/* 1 = tarefa enviada; 0 = reserva sem folga (nada enviado; tenta de novo no proximo tique) */
static int ir_reto(const float destino[3], float vel, i32 tempo_ms) {
    struct { u8 ped[16]; float alvo[4]; float vel; i32 tempo; float direcao; float deslize; } a;
    if (!reserva_com_folga()) {
        g_p2.sem_folga++;
        if (++g_sem_folga_seguidos >= MAX_SEM_FOLGA) { g_p2.erro = ERRO_RESERVA; g_p2.ligado = 0; }
        return 0;
    }
    g_sem_folga_seguidos = 0;
    copiar(a.ped, g_p2.ped, 16);
    a.alvo[0] = destino[0]; a.alvo[1] = destino[1]; a.alvo[2] = destino[2]; a.alvo[3] = 0;
    a.vel = vel; a.tempo = tempo_ms; a.direcao = 40000.0f; a.deslize = 0.0f;
    u8 ret[16];
    chamar(RVA_IR_RETO, &a, 6, ret);
    g_p2.comandos++;
    copiar(g_p2.destino, destino, 12);
    g_p2.vel = vel;
    return 1;
}

static void parar_aqui(const float pos[3]) {
    if (ir_reto(pos, 1.0f, TEMPO_PARAR_MS)) g_andando = 0;
}

static int atualizar_p1(void) {
    u8 r[16], z[8] = {0};
    chamar(RVA_PLAYER_PED_ID, z, 0, r);
    if (!coords(r, g_p1)) return 0;
    copiar(g_p1_id, r, 16);
    g_tem_p1 = 1;
    return 1;
}

static int nao_nulo(const u8 *h) { int a = 0; for (int k = 0; k < 16; k++) a |= h[k]; return a != 0; }

/* veiculo em que `id` esta agora (0 = a pe) */
static int veiculo_de(const volatile u8 *id, u8 out[16]) {
    u8 a[24];
    copiar(a, id, 16);
    zerar(a + 16, 8);                          /* ultimo = falso: so o veiculo atual */
    zerar(out, 16);
    chamar(RVA_VEICULO_DO_PED, a, 3, out);
    return nao_nulo(out);
}

static void entrar_no_carro(const u8 veic[16]) {
    struct { u8 ped[16]; u8 veic[16]; i32 banco; i32 pad; } a;
    copiar(a.ped, g_p2.ped, 16);
    copiar(a.veic, veic, 16);
    a.banco = BANCO_QUALQUER_LIVRE; a.pad = 0;
    u8 ret[16];
    chamar(RVA_POR_NO_VEICULO, &a, 5, ret);
    g_p2.entradas++;
}

static void sair_do_carro(const u8 veic[16]) {
    struct { u8 ped[16]; u8 veic[16]; i32 modo; i32 pad; } a;
    if (!reserva_com_folga()) { g_p2.sem_folga++; return; }
    copiar(a.ped, g_p2.ped, 16);
    copiar(a.veic, veic, 16);
    a.modo = 0; a.pad = 0;                     /* saida normal */
    u8 ret[16];
    chamar(RVA_SAIR_DO_VEICULO, &a, 5, ret);
    g_p2.saidas++;
}

/* v7: TASK_JUMP no clone, com os mesmos argumentos do teste que funcionou (painel #5):
   ped em 0x00, zeros em 0x10..0x27, int 5000 em 0x28; 6 argumentos de 8 bytes */
static void pular(u64 agora) {
    struct { u8 ped[16]; u64 zeros[3]; i32 tempo; i32 pad; } a;
    if (!reserva_com_folga()) { g_p2.sem_folga++; return; }
    zerar(&a, sizeof a);
    copiar(a.ped, g_p2.ped, 16);
    a.tempo = 5000;
    u8 ret[16];
    chamar(RVA_TASK_JUMP, &a, 6, ret);
    g_p2.pulos++;
    g_p2.comandos++;
    g_pulo_ate = agora + g_p2.tsc_por_s / 10 * TRAVA_PULO_DECIMOS;
}

/* v7: clone parado -> anda para a frente da camera e agenda o pulo para daqui a 0,3 s
   (o TASK_JUMP so pulou com o clone andando ou correndo; relato do usuario 04/12) */
static void pular_parado(const float pos[3], u64 agora) {
    float cam[16];
    ler(g_p2.base + RVA_CAMERA, cam, 64);
    float fx = cam[4], fy = cam[5], nf = raiz(fx * fx + fy * fy);
    if (!(nf > 0.1f)) return;
    fx /= nf; fy /= nf;
    float destino[3] = {pos[0] + fx * 3.0f, pos[1] + fy * 3.0f, pos[2]};
    if (!ir_reto(destino, 1.0f, TEMPO_TAREFA_MS)) return;
    g_dir[0] = fx; g_dir[1] = fy; g_vel_ant = 1.0f; g_andando = 1; g_ultimo_cmd = agora;
    g_pulo_em = agora + g_p2.tsc_por_s / 10 * PULO_PARADO_DECIMOS;
    g_pulo_ate = g_pulo_em;                    /* ate pular: o analogico solto nao para o passo */
}

/* caixa de teste: executa UM comando pedido pelo PC (a lista permitida fica no PC) */
static void executar_pedido(void) {
    u8 a[0x80], ret[16];
    u32 n = g_p2.pedido_n, motivo = 0;
    u64 rva = g_p2.pedido_rva;
    copiar(a, g_p2.pedido_args, sizeof a);
    if (rva < RVA_CODIGO_MIN || rva >= RVA_CODIGO_MAX) motivo = 1;
    else if (n < 1 || n > 16) motivo = 4;
    else if (!reserva_com_folga()) motivo = 2;
    for (int k = 0; k < 4 && !motivo; k++) {
        u32 b = (g_p2.pedido_preencher >> (8 * k)) & 0xFF, tipo = b >> 4, desl = (b & 0xF) * 8;
        if (!b) continue;
        if (desl + 16 > sizeof a) { motivo = 4; break; }
        u8 h[16];
        if (tipo == 1) copiar(h, g_p2.ped, 16);
        else if (tipo == 2) copiar(h, g_p1_id, 16);
        else if (tipo == 3) { if (!veiculo_de(g_p1_id, h)) motivo = 3; }
        else if (tipo == 4) { if (!veiculo_de(g_p2.ped, h)) motivo = 3; }
        else motivo = 4;
        if (!motivo) copiar(a + desl, h, 16);
    }
    if (motivo) {
        g_p2.pedido_motivo = motivo;
        g_p2.pedido = 3;
        return;
    }
    zerar(ret, 16);
    chamar(rva, a, (i32)n, ret);
    copiar(g_p2.pedido_ret, ret, 16);
    g_p2.pedido_motivo = 0;
    g_p2.pedidos_feitos++;
    g_andando = 0;                             /* o analogico solto nao sobrescreve o comando */
    g_p2.pedido = 2;
}

/* relê as tabelas do Leonida (o usuario pode apagar/criar clones durante a sessao) */
static void recarregar_candidatos(void) {
    u32 n = 0;
    for (int t = 0; t < 2; t++) {
        if (!g_p2.tabela[t] || !g_p2.passo[t]) continue;
        for (u32 i = 0; i < g_p2.n_tabela && i < 8 && n < MAX_CANDIDATOS; i++) {
            u8 h[16];
            ler(g_p2.tabela[t] + (u64)i * g_p2.passo[t], h, 16);
            int algum = 0;
            for (int k = 0; k < 16; k++) algum |= h[k];
            if (algum) copiar(g_p2.candidatos[n++], h, 16);
        }
    }
    if (g_p2.tabela[0] || g_p2.tabela[1]) g_p2.n_candidatos = n;
}

static void procurar(const float *pos) {
    if (pos && g_andando) parar_aqui(pos);
    g_andando = 0;
    g_pulo_em = 0;
    g_p2.escolhido = -1;
    g_p2.procurando = 1;
    g_p2.travado_agora = 0;
}

static int escolher_clone(void) {
    u32 n = g_p2.n_candidatos < MAX_CANDIDATOS ? g_p2.n_candidatos : MAX_CANDIDATOS;
    for (u32 i = 0; i < n; i++) {
        float p[3];
        if (!coords(g_p2.candidatos[i], p)) continue;
        float d2 = dist2_p1(p);
        if (d2 > DIST_P1_MIN * DIST_P1_MIN && d2 < DIST_P1_MAX * DIST_P1_MAX) {
            copiar(g_p2.ped, g_p2.candidatos[i], 16);
            g_p2.escolhido = (i32)i;
            g_p2.procurando = 0;
            g_p2.trocas++;
            g_andando = 0;
            g_pulo_em = 0;
            g_ref[0] = p[0]; g_ref[1] = p[1];
            g_parado_ticks = 0;
            g_p2.travado_agora = 0;
            return 1;
        }
    }
    return 0;
}

static void tique(u64 agora) {
    float pos[3], st[2], cam[16], ultima[3];
    u32 bt = 0;
    if (!g_tem_p1 || g_contagem % P1_CADA == 0) {
        if (!atualizar_p1()) {                 /* P1 morto/carregando: so espera */
            copiar(ultima, g_p2.pos, 12);
            if (g_andando) parar_aqui(ultima);
            return;
        }
    }
    g_contagem++;
    if (g_p2.escolhido < 0) {                  /* esperando: relê o menu a cada ~0,5 s */
        if (g_contagem % P1_CADA != 1) return;
        recarregar_candidatos();
        if (!escolher_clone()) { g_p2.procurando = 1; return; }
    }
    if (!coords(g_p2.ped, pos)) { procurar(0); return; }
    copiar(g_p2.pos, pos, 12);
    float d2 = dist2_p1(pos);
    g_p2.dist_p1 = raiz(d2);
    if (d2 > DIST_LIMITE * DIST_LIMITE) { procurar(pos); return; }   /* P1 renasceu/viajou longe */
    if (g_p2.pedido == 1) executar_pedido();

    u64 obj = g_p2.base + RVA_CONTROLES + g_p2.indice * PASSO_CONTROLE;
    ler(obj + 0x30, &bt, 4);
    g_p2.botoes = bt;
    u32 apertou = bt & ~g_bt_ant;
    g_bt_ant = bt;
    {   /* carro: Triangulo entra no carro do P1 / sai do carro */
        u8 vc[16], vp[16];
        int dentro = veiculo_de(g_p2.ped, vc);
        g_p2.no_carro = (u32)dentro;
        if (g_p2.mascara_carro && (apertou & g_p2.mascara_carro)) {
            if (dentro) sair_do_carro(vc);
            else if (d2 < DIST_CARRO * DIST_CARRO && veiculo_de(g_p1_id, vp)) {
                if (g_andando) parar_aqui(pos);
                entrar_no_carro(vp);
                dentro = veiculo_de(g_p2.ped, vc);
                g_p2.no_carro = (u32)dentro;
            }
        }
        if (dentro) {                          /* no carro: analogico ignorado */
            g_andando = 0;
            g_pulo_em = 0;
            g_parado_ticks = 0;
            g_ref[0] = pos[0]; g_ref[1] = pos[1];
            return;
        }
    }
    /* 1 pulo por janela: X repetido no meio do pulo/escalada nao manda outro */
    if (g_pulo_em && agora >= g_pulo_em) {
        g_pulo_em = 0;
        pular(agora);
    } else if (g_p2.mascara_pular && (apertou & g_p2.mascara_pular) && agora >= g_pulo_ate && !g_pulo_em) {
        if (g_andando) pular(agora);
        else pular_parado(pos, agora);
    }
    ler(obj + 0x38, st, 8);
    float lx = st[0], ly = g_p2.inverter_y ? -st[1] : st[1];      /* ly: para cima = -1 */
    g_p2.lx = lx; g_p2.ly = ly;
    float intens = (finito(lx) && finito(ly)) ? raiz(lx * lx + ly * ly) : 0.0f;
    {   /* deteccao: soma os tiques com o analogico empurrado (mesmo em toques curtos)
           sem o clone sair 0,5 m do lugar; 3 s assim = "parou de obedecer" */
        float mx = pos[0] - g_ref[0], my = pos[1] - g_ref[1];
        if (mx * mx + my * my > 0.25f) {
            g_ref[0] = pos[0]; g_ref[1] = pos[1];
            g_parado_ticks = 0;
            g_p2.travado_agora = 0;
        } else if (intens >= ZONA_MORTA && ++g_parado_ticks > 3 * g_p2.hz) {
            g_p2.travado++;
            g_p2.travado_agora = 1;
            g_parado_ticks = 0;
        }
    }
    if (agora < g_pulo_ate) return;            /* pulando: nao cancela o pulo com andar/parar */
    if (intens < ZONA_MORTA) {
        if (g_andando) parar_aqui(pos);
        return;
    }
    ler(g_p2.base + RVA_CAMERA, cam, 64);
    float rx = cam[0], ry = cam[1], fx = cam[4], fy = cam[5];
    float nr = raiz(rx * rx + ry * ry), nf = raiz(fx * fx + fy * fy);
    if (!(nr > 0.1f) || !(nf > 0.1f)) return;
    rx /= nr; ry /= nr; fx /= nf; fy /= nf;
    float ux = lx / intens, uy = ly / intens;
    float wx = rx * ux - fx * uy, wy = ry * ux - fy * uy;
    float n = raiz(wx * wx + wy * wy);
    if (!(n > 1e-6f)) return;
    wx /= n; wy /= n;
    float vel = (g_p2.mascara_disparar && (bt & g_p2.mascara_disparar)) ? 3.0f
              : intens >= LIMIAR_CORRER ? 2.0f : 1.0f;
    float seg = (float)(agora - g_ultimo_cmd) / (float)g_p2.tsc_por_s;
    if (g_andando && vel == g_vel_ant && wx * g_dir[0] + wy * g_dir[1] > COS_RENOVAR && seg < RENOVAR_S)
        return;
    float avanco = 3.0f * vel;                                     /* 3 / 6 / 9 m */
    float destino[3] = {pos[0] + wx * avanco, pos[1] + wy * avanco, pos[2]};
    float d2_dest = dist2_p1(destino);
    if (d2_dest > DIST_P1_MAX * DIST_P1_MAX && d2_dest > d2) {      /* longe: so deixa voltar */
        if (g_andando) parar_aqui(pos);
        return;
    }
    if (ir_reto(destino, vel, TEMPO_TAREFA_MS)) {
        g_dir[0] = wx; g_dir[1] = wy; g_vel_ant = vel; g_andando = 1; g_ultimo_cmd = agora;
    }
}

void p2_tick(void) {
    u64 agora = rdtsc();
    g_p2.chamadas++;
    g_p2.ultimo_tsc = agora;
    if (!g_p2.base || !g_p2.tsc_por_s || !g_p2.hz) return;
    if (!g_p2.ligado && !g_andando) return;
    if (agora - g_ultimo_tique < g_p2.tsc_por_s / g_p2.hz) return;
    if (__atomic_exchange_n(&g_dentro, 1, __ATOMIC_ACQUIRE)) return;
    g_ultimo_tique = agora;
    if (g_p2.ligado) {
        g_p2.tiques++;
        tique(agora);
    } else {
        float pos[3];                       /* desligado pelo PC no meio de uma caminhada */
        if (g_p2.escolhido >= 0 && coords(g_p2.ped, pos)) parar_aqui(pos);
        g_andando = 0;
    }
    __atomic_store_n(&g_dentro, 0, __ATOMIC_RELEASE);
}

/* o compilador pode gerar chamadas a memset/memcpy mesmo sem libc */
void *memset(void *d, int c, unsigned long n) {
    volatile u8 *p = d; while (n--) *p++ = (u8)c; return d;
}
void *memcpy(void *d, const void *s, unsigned long n) {
    u8 *o = d; const u8 *i = s; while (n--) *o++ = *i++; return d;
}
