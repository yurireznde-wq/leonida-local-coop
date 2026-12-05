/* SPDX-License-Identifier: GPL-3.0-or-later */
#include "sonda_usuarios.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { DURACAO_MS = 45000, INTERVALO_MS = 50 };

static void registrar(LeonidaSonda *s, const char *texto) {
    if (s->api.registrar) s->api.registrar(texto);
}

static void limpar_canal(LeonidaSonda *s, LeonidaCanal *c) {
    if (c->proprio && c->handle >= 0 && s->api.fechar)
        s->api.fechar(c->handle);
    memset(c, 0, sizeof(*c));
    c->usuario = -1;
    c->handle = -1;
}

static void invalidar_handle(LeonidaSonda *s, LeonidaCanal *c) {
    if (c->proprio && c->handle >= 0 && s->api.fechar)
        s->api.fechar(c->handle);
    c->handle = -1;
    c->proprio = 0;
    c->tem_estado = 0;
}

void leonida_sonda_iniciar(LeonidaSonda *s, const LeonidaApiControles *api,
                          uint64_t agora_ms) {
    memset(s, 0, sizeof(*s));
    s->api = *api;
    s->inicio_ms = agora_ms;
    s->iniciado = 1;
    for (int i = 0; i < 2; ++i) {
        s->canais[i].usuario = -1;
        s->canais[i].handle = -1;
    }
    registrar(s, "sonda: iniciada; limite 45 s; leitura a cada 50 ms");
}

void leonida_sonda_encerrar(LeonidaSonda *s) {
    if (!s->iniciado || s->encerrado) return;
    for (int i = 0; i < 2; ++i) {
        char linha[120];
        const LeonidaCanal *c = &s->canais[i];
        snprintf(linha, sizeof linha, "P%d: resumo usuario=0x%08x eventos=%u entrada_ativa=%d",
                 i + 1, (unsigned)c->usuario, c->eventos, c->entrada_ativa);
        registrar(s, linha);
    }
    for (int i = 0; i < 2; ++i) limpar_canal(s, &s->canais[i]);
    s->encerrado = 1;
    registrar(s, "sonda: encerrada; handles proprios fechados");
}

static int usuario_valido(int id) {
    return id > 0 && id != -1;
}

static void descobrir(LeonidaSonda *s) {
    int ids[4] = {-1, -1, -1, -1};
    if (!s->api.usuarios || s->api.usuarios(ids) != 0) {
        registrar(s, "sonda: lista de usuarios indisponivel");
        return;
    }
    int encontrados[4] = {-1, -1, -1, -1};
    int quantidade = 0;
    for (int i = 0; i < 4; ++i) {
        if (!usuario_valido(ids[i])) continue;
        int repetido = 0;
        for (int j = 0; j < quantidade; ++j)
            if (encontrados[j] == ids[i]) repetido = 1;
        if (!repetido) encontrados[quantidade++] = ids[i];
    }
    for (int i = 0; i < 2; ++i) {
        LeonidaCanal *c = &s->canais[i];
        if (c->usuario < 0) {
            for (int j = 0; j < quantidade; ++j) {
                if (encontrados[j] != s->canais[0].usuario &&
                    encontrados[j] != s->canais[1].usuario) {
                    c->usuario = encontrados[j];
                    break;
                }
            }
        }
        char linha[96];
        if (c->usuario < 0) {
            continue;
        }
        int presente = 0;
        for (int j = 0; j < quantidade; ++j)
            if (encontrados[j] == c->usuario) presente = 1;
        if (!presente) {
            if (c->handle >= 0) {
                invalidar_handle(s, c);
                snprintf(linha, sizeof linha, "P%d: usuario=0x%08x saiu da lista",
                         i + 1, (unsigned)c->usuario);
                registrar(s, linha);
            }
            continue;
        }
        if (c->handle >= 0) continue;
        /* Prioriza handle existente. Só fecha handles que a sonda abriu. */
        if (s->api.obter_handle) c->handle = s->api.obter_handle(c->usuario, 0, 0);
        if (c->handle < 0 && s->api.abrir) {
            c->handle = s->api.abrir(c->usuario, 0, 0, NULL);
            c->proprio = c->handle >= 0;
        }
        snprintf(linha, sizeof linha, "P%d: usuario=0x%08x handle=%d %s", i + 1,
                 (unsigned)c->usuario, c->handle,
                 c->handle < 0 ? "indisponivel" : (c->proprio ? "proprio" : "existente"));
        registrar(s, linha);
    }
}

void leonida_sonda_passo(LeonidaSonda *s, uint64_t agora_ms) {
    if (!s->iniciado || s->encerrado) return;
    if (agora_ms < s->inicio_ms || agora_ms - s->inicio_ms >= DURACAO_MS) {
        leonida_sonda_encerrar(s);
        return;
    }
    if (s->ultima_leitura_ms && agora_ms - s->ultima_leitura_ms < INTERVALO_MS)
        return;
    s->ultima_leitura_ms = agora_ms;
    if (!s->ultima_busca_ms || agora_ms - s->ultima_busca_ms >= 1000) {
        s->ultima_busca_ms = agora_ms;
        descobrir(s);
    }
    for (int i = 0; i < 2; ++i) {
        LeonidaCanal *c = &s->canais[i];
        if (c->handle < 0 || !s->api.ler_estado) continue;
        unsigned char bruto[256] = {0};
        int rc = s->api.ler_estado(c->handle, bruto);
        if (rc < 0) {
            char linha[96];
            snprintf(linha, sizeof linha, "P%d: leitura falhou rc=0x%08x", i + 1, (unsigned)rc);
            registrar(s, linha);
            invalidar_handle(s, c);
            continue;
        }
        uint32_t botoes;
        int conectado;
        memcpy(&botoes, bruto, sizeof botoes);
        memcpy(&conectado, bruto + 0x4c, sizeof conectado);
        uint8_t lx = bruto[4], ly = bruto[5], rx = bruto[6], ry = bruto[7];
        uint8_t l2 = bruto[8], r2 = bruto[9];
        /* Bit 31 significa entrada interceptada pela interface do sistema. */
        if (!conectado || (botoes & 0x80000000u)) {
            botoes = 0;
            lx = ly = rx = ry = 128;
            l2 = r2 = 0;
        }
        int mudanca_analogica = abs((int)lx - (int)c->lx_anterior) >= 24 ||
            abs((int)ly - (int)c->ly_anterior) >= 24 ||
            abs((int)rx - (int)c->rx_anterior) >= 24 ||
            abs((int)ry - (int)c->ry_anterior) >= 24 ||
            abs((int)l2 - (int)c->l2_anterior) >= 32 ||
            abs((int)r2 - (int)c->r2_anterior) >= 32;
        if (!c->tem_estado || botoes != c->botoes_anteriores ||
            conectado != c->conectado_anterior || mudanca_analogica) {
            if (c->tem_estado) ++c->eventos;
            if (botoes || l2 >= 32 || r2 >= 32 ||
                abs((int)lx - 128) >= 24 || abs((int)ly - 128) >= 24 ||
                abs((int)rx - 128) >= 24 || abs((int)ry - 128) >= 24)
                c->entrada_ativa = 1;
            char linha[200];
            snprintf(linha, sizeof linha,
                     "P%d: usuario=0x%08x conectado=%d botoes=0x%08x L=(%u,%u) R=(%u,%u) L2=%u R2=%u t=%llums",
                     i + 1, (unsigned)c->usuario, conectado, (unsigned)botoes,
                     lx, ly, rx, ry, l2, r2,
                     (unsigned long long)(agora_ms - s->inicio_ms));
            registrar(s, linha);
            c->botoes_anteriores = botoes;
            c->conectado_anterior = conectado;
            c->lx_anterior = lx; c->ly_anterior = ly;
            c->rx_anterior = rx; c->ry_anterior = ry;
            c->l2_anterior = l2; c->r2_anterior = r2;
            c->tem_estado = 1;
        }
    }
}
