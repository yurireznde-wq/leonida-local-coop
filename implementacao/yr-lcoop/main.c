/* YR-LCoop.elf — estagio 0 (SO LEITURA).
 *
 * Ponte DS2 -> GTA VI -> clone do Leonida, feita como payload proprio (ps5-payload-sdk).
 * Este estagio NAO escreve nada no jogo: so prova, rodando no proprio PS5, que o payload
 *   1) acha o processo do GTA VI (PPSA38500),
 *   2) acha a base da imagem e confere a base por um valor conhecido
 *      (TAB_PADS_A[0] == base + RVA_PAD0, medido em 04/12/2026),
 *   3) le o DualSense 2 (pad 1) e o indice do controle principal por DURACAO_S segundos.
 * Resultado em /data/yr_lcoop/log.txt (pegar por FTP) e na saida do elfldr.
 *
 * Fatos usados (todos medidos no PS5 01.002.001, ver .agents/INPUT_MAP.md e VALIDADO.md):
 *   pads crus RVA 0xE063630 + i*0x5C0; +0x30 segurados, +0x34 borda, +0x38/+0x3C analogico;
 *   TAB_PADS_A RVA 0xE064D48; indice principal RVA 0xAAE8FC0; ped do P1 RVA 0xDCDBCB0.
 */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <stdbool.h>
#include <unistd.h>
#include <time.h>
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/sysctl.h>
#include <sys/user.h>

#include <ps5/kernel.h>
#include <ps5/mdbg.h>

#define TITULO          "PPSA38500"
#define RVA_PAD0        0xE063630UL
#define PASSO_PAD       0x5C0UL
#define RVA_TAB_PADS_A  0xE064D48UL
#define RVA_IDX_PRINC   0xAAE8FC0UL
#define RVA_PED_P1      0xDCDBCB0UL
#define DURACAO_S       20
#define PASTA           "/data/yr_lcoop"
#define ARQ_LOG         PASTA "/log.txt"

typedef struct app_info {
  uint32_t app_id;
  uint64_t unknown1;
  uint32_t app_type;
  char     title_id[10];
  char     unknown2[0x3c];
} app_info_t;

int sceKernelGetAppInfo(pid_t pid, app_info_t *info);
int sceNotificationSend(int userId, bool isLogged, const char *payload);

static FILE *g_log;

static void registrar(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
#include <stdarg.h>
static void registrar(const char *fmt, ...) {
  va_list ap;
  va_start(ap, fmt);
  vprintf(fmt, ap);
  va_end(ap);
  if (g_log) {
    va_start(ap, fmt);
    vfprintf(g_log, fmt, ap);
    va_end(ap);
    fflush(g_log);
  }
}

static void avisar(const char *texto) {
  char json[1024];
  snprintf(json, sizeof json,
           "{\"rawData\":{\"viewTemplateType\":\"InteractiveToastTemplateB\",\"channelType\":\"Downloads\","
           "\"useCaseId\":\"IDC\",\"toastOverwriteType\":\"No\",\"isImmediate\":true,\"priority\":100,"
           "\"viewData\":{\"message\":{\"body\":\"YR-LCoop: %s\"}}},"
           "\"createdDateTime\":\"2026-12-04T00:00:00.000Z\",\"localNotificationId\":\"5017001\"}", texto);
  sceNotificationSend(0xFE, true, json);
}

/* pid do processo cujo title_id e TITULO; -1 se nao achar */
static pid_t achar_jogo(void) {
  int mib[4] = {CTL_KERN, KERN_PROC, KERN_PROC_PROC, 0};
  size_t tam = 0;
  if (sysctl(mib, 4, NULL, &tam, NULL, 0)) return -1;
  static uint8_t buf[1 << 20];
  if (tam > sizeof buf) tam = sizeof buf;
  if (sysctl(mib, 4, buf, &tam, NULL, 0)) return -1;
  for (size_t off = 0; off + sizeof(struct kinfo_proc) <= tam;) {
    struct kinfo_proc *ki = (struct kinfo_proc *)(buf + off);
    if (ki->ki_structsize <= 0) break;
    app_info_t ai;
    memset(&ai, 0, sizeof ai);
    int r = sceKernelGetAppInfo(ki->ki_pid, &ai);
    /* o deslocamento do titulo nesta estrutura nao bate com o exemplo do SDK neste firmware
       (medido 04/12/2026: o exemplo mostrava "38500" sem o "PPSA"); procura o titulo no bloco todo */
    const uint8_t *bruto = (const uint8_t *)&ai;
    bool achou = false;
    for (size_t k = 0; !r && k + 9 <= sizeof ai; k++)
      if (!memcmp(bruto + k, TITULO, 9)) { achou = true; break; }
    if (achou) {
      registrar("  GTA VI: pid=%d nome=%s\n", (int)ki->ki_pid, ki->ki_comm);
      return ki->ki_pid;
    }
    off += ki->ki_structsize;
  }
  return -1;
}

/* encerra sem rodar destrutores de bibliotecas (evita o erro "resource deadlock" visto ao sair) */
static void sair(int cod) {
  if (g_log) fclose(g_log);
  fflush(stdout);
  _exit(cod);
}

static int ler(pid_t pid, intptr_t end, void *dst, size_t n) {
  return mdbg_copyout(pid, end, dst, n);
}

int main(void) {
  mkdir(PASTA, 0777);
  g_log = fopen(ARQ_LOG, "w");
  registrar("YR-LCoop estagio 0 (so leitura)\n");

  pid_t pid = achar_jogo();
  if (pid < 0) {
    registrar("ERRO: GTA VI (%s) nao esta aberto\n", TITULO);
    avisar("GTA VI nao encontrado");
    sair(1);
  }
  intptr_t base = kernel_dynlib_mapbase_addr(pid, 0);
  registrar("pid=%d base=0x%lx\n", (int)pid, (long)base);
  if (!base) {                       /* revisao do Codex: a funcao devolve 0 se falhar */
    avisar("base da imagem nao encontrada: nada feito");
    sair(4);
  }

  uint64_t tab0 = 0, ped = 0;
  if (ler(pid, base + RVA_TAB_PADS_A, &tab0, 8) || ler(pid, base + RVA_PED_P1, &ped, 8)) {
    registrar("ERRO: leitura falhou\n");
    avisar("leitura falhou");
    sair(2);
  }
  bool base_ok = tab0 == (uint64_t)(base + RVA_PAD0);
  registrar("TAB_PADS_A[0]=0x%lx esperado=0x%lx -> %s; ped_P1=0x%lx\n", (unsigned long)tab0,
            (unsigned long)(base + RVA_PAD0), base_ok ? "BASE OK" : "BASE ERRADA", (unsigned long)ped);
  if (!base_ok || !ped) {
    avisar("base nao conferiu: nada feito");
    sair(3);
  }
  avisar("ligado (so leitura). Aperte botoes no DS2 por 20 s");

  const intptr_t pad1 = base + RVA_PAD0 + PASSO_PAD;
  uint32_t ant_bot = 0xFFFFFFFF;
  int32_t ant_idx = -2;
  float ant_ax = 9.0f, ant_ay = 9.0f;
  double ultimo_eixo = -1.0;
  int amostras = 0, mudancas = 0, falhou = 0;
  struct timespec t0, t;
  clock_gettime(CLOCK_MONOTONIC, &t0);
  for (;;) {
    clock_gettime(CLOCK_MONOTONIC, &t);
    double dt = (t.tv_sec - t0.tv_sec) + (t.tv_nsec - t0.tv_nsec) / 1e9;
    if (dt >= DURACAO_S) break;
    uint8_t p[0x40];
    int32_t idx = 0;
    if (ler(pid, pad1 + 0x30, p, sizeof p) || ler(pid, base + RVA_IDX_PRINC, &idx, 4)) {
      registrar("%6.2fs ERRO de leitura; parando\n", dt);
      falhou = 1;
      break;
    }
    amostras++;
    uint32_t seg, borda;
    float ax, ay;
    memcpy(&seg, p + 0x0, 4);
    memcpy(&borda, p + 0x4, 4);
    memcpy(&ax, p + 0x8, 4);
    memcpy(&ay, p + 0xC, 4);
    /* +0x34 = botoes do quadro anterior (medido 04/12 16:59): apertou/soltou por diferenca */
    uint32_t apertou = seg & ~borda, soltou = borda & ~seg;
    /* eixo: registra mudanca > 0,1, no maximo 5 vezes por segundo (revisao do Codex) */
    bool eixo = (ax - ant_ax > 0.1f || ant_ax - ax > 0.1f || ay - ant_ay > 0.1f || ant_ay - ay > 0.1f) &&
                dt - ultimo_eixo >= 0.2;
    if (seg != ant_bot || idx != ant_idx || eixo) {
      registrar("%6.2fs DS2 segurados=0x%04x apertou=0x%04x soltou=0x%04x analog=(%.2f,%.2f) principal=%d\n", dt,
                seg, apertou, soltou, ax, ay, idx);
      ant_bot = seg;
      ant_idx = idx;
      if (eixo) {
        ant_ax = ax;
        ant_ay = ay;
        ultimo_eixo = dt;
      }
      mudancas++;
    }
    usleep(20000);
  }
  registrar("fim: %d amostras, %d mudancas, %s\n", amostras, mudancas, falhou ? "FALHOU" : "ok");
  avisar(falhou ? "parou por erro de leitura" : "terminou (so leitura). Log em /data/yr_lcoop/log.txt");
  sair(falhou ? 5 : 0);
  return 0;
}
