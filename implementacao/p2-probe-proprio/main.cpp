#include <ps5/kernel.h>
#include <ps5/mdbg.h>

#include <sys/types.h>
#include <sys/sysctl.h>
#include <sys/user.h>
#include <sys/mman.h>
#include <unistd.h>
#include <fcntl.h>
#include <cstdio>
#include <cstring>
#include <vector>
#include <array>

static constexpr uint64_t kImageSize = 0x0E7C8000ULL;
static constexpr uint64_t kGOTPad = 0x0A3EA780ULL;
static constexpr uint64_t kCave = 0x08F6A800ULL;
static constexpr uint64_t kCheatTable = 0x09ECE1D0ULL;

static constexpr uint64_t kHandlerPlayerPed = 0x06C7C1D0ULL;
static constexpr uint64_t kHandlerClonePed = 0x06C56230ULL;
static constexpr uint64_t kHandlerDeleteEntity = 0x06B6CA10ULL;

static constexpr uint64_t kSharedSize = 4096;
static constexpr uint64_t kRpcPending = 0;
static constexpr uint64_t kRpcSeq = 4;
static constexpr uint64_t kRpcTarget = 8;
static constexpr uint64_t kRpcArgCount = 16;
static constexpr uint64_t kRpcArgs = 24;
static constexpr uint64_t kRpcRet = 152;
static constexpr uint64_t kRpcContext = 192;

struct Shared {
  volatile uint32_t pending;
  volatile uint32_t seq;
  uint64_t target;
  uint32_t argCount;
  uint32_t pad;
  uint64_t args[16];
  uint64_t ret[4];
  uint64_t ctx[16];
};

static_assert(sizeof(Shared) <= kSharedSize, "RPC shared block demasiado grande");

static void log_line(const char* text) {
  std::fprintf(stderr, "%s\n", text);
  int fd = open("/data/leonida_p2_probe.log", O_WRONLY | O_CREAT | O_APPEND, 0600);
  if (fd >= 0) {
    write(fd, text, std::strlen(text));
    write(fd, "\n", 1);
    close(fd);
  }
}

static bool read_mem(pid_t pid, uint64_t addr, void* dst, size_t len) {
  return mdbg_copyout(pid, static_cast<intptr_t>(addr), dst, len) == 0 ||
         kernel_proc_copyout(pid, static_cast<intptr_t>(addr), dst, len) == 0;
}

static bool write_mem(pid_t pid, uint64_t addr, const void* src, size_t len) {
  return mdbg_copyin(pid, src, static_cast<intptr_t>(addr), len) == 0 ||
         kernel_proc_copyin(pid, src, static_cast<intptr_t>(addr), len) == 0;
}

static bool find_target(pid_t& pid, uint64_t& base) {
  int mib[4] = {CTL_KERN, KERN_PROC, KERN_PROC_PROC, 0};
  size_t size = 0;
  if (sysctl(mib, 4, nullptr, &size, nullptr, 0) != 0 || size == 0) return false;
  std::vector<uint8_t> buf(size);
  if (sysctl(mib, 4, buf.data(), &size, nullptr, 0) != 0) return false;

  for (size_t off = 0; off < size;) {
    auto* ki = reinterpret_cast<struct kinfo_proc*>(buf.data() + off);
    if (ki->ki_structsize <= 0) break;
    off += static_cast<size_t>(ki->ki_structsize);
    if (!std::strstr(ki->ki_comm, "eboot")) continue;

    uint32_t handle = 0;
    if (kernel_dynlib_handle(ki->ki_pid, "eboot.bin", &handle) != 0) continue;
    intptr_t candidate = kernel_dynlib_mapbase_addr(ki->ki_pid, handle);
    if (candidate <= 0) continue;

    uint64_t table[16] = {};
    if (!read_mem(ki->ki_pid, static_cast<uint64_t>(candidate) + kCheatTable,
                  table, sizeof(table))) continue;
    bool exact = table[2] == static_cast<uint64_t>(candidate) + 0x053775C0ULL &&
                 table[3] == static_cast<uint64_t>(candidate) + 0x05377AC0ULL &&
                 table[4] == static_cast<uint64_t>(candidate) + 0x05377D50ULL &&
                 table[6] == static_cast<uint64_t>(candidate) + 0x053780C0ULL;
    if (!exact) continue;
    pid = ki->ki_pid;
    base = static_cast<uint64_t>(candidate);
    return true;
  }
  return false;
}

static void replace_placeholder(std::vector<uint8_t>& code,
                                uint64_t placeholder, uint64_t value) {
  const uint8_t* p = reinterpret_cast<const uint8_t*>(&placeholder);
  for (size_t i = 0; i + 8 <= code.size(); ++i) {
    if (std::memcmp(code.data() + i, p, 8) == 0) {
      std::memcpy(code.data() + i, &value, 8);
      return;
    }
  }
}

static std::vector<uint8_t> build_cave_stub(uint64_t shared, uint64_t origPad) {
  std::vector<uint8_t> c = {
    0x55,0x48,0x89,0xe5,                 // push rbp; mov rbp,rsp
    0x57,0x56,                            // push rdi;rsi
    0x53,                                 // push rbx
    0x41,0x54,                            // push r12
    0x41,0x55,                            // push r13
    0x41,0x56,                            // push r14
    0x41,0x57,                            // push r15
    0x48,0xb8,                            // mov rax, shared
  };
  const uint64_t ph1 = 0x1122334455667788ULL;
  c.insert(c.end(), reinterpret_cast<const uint8_t*>(&ph1),
           reinterpret_cast<const uint8_t*>(&ph1) + 8);
  c.insert(c.end(), {0x83,0x38,0x01});    // cmp dword [rax],1
  c.push_back(0x75); c.push_back(0);      // jne original
  c.insert(c.end(), {0xc7,0x00,0x02,0x00,0x00,0x00}); // pending=2

  c.insert(c.end(), {0x48,0xba});
  const uint64_t phRet = 0x5566778899AABBCCULL;
  c.insert(c.end(), reinterpret_cast<const uint8_t*>(&phRet),
           reinterpret_cast<const uint8_t*>(&phRet) + 8);
  c.insert(c.end(), {0x48,0x89,0x90,0xc0,0x00,0x00,0x00}); // ctx.return=ret

  c.insert(c.end(), {0x44,0x8b,0x58,0x10}); // r11d=[rax+16]
  c.insert(c.end(), {0x44,0x89,0x98,0xc8,0x00,0x00,0x00}); // ctx.argcount

  c.insert(c.end(), {0x48,0x8b,0x50,0x18}); // rdx=[rax+24]
  c.insert(c.end(), {0x48,0x89,0x90,0xd0,0x00,0x00,0x00}); // ctx.args

  c.insert(c.end(), {0x49,0x8b,0xb8,0x08,0x00,0x00,0x00}); // r15=[rax+8]
  c.insert(c.end(), {0x48,0x8d,0xb8,0xc0,0x00,0x00,0x00}); // rdi=ctx
  c.insert(c.end(), {0x41,0xff,0xd7}); // call r15

  c.insert(c.end(), {0xc7,0x00,0x00,0x00,0x00,0x00}); // pending=0
  c.insert(c.end(), {0xff,0x40,0x04}); // inc seq

  size_t jne = 0;
  for (size_t i = 0; i + 2 < c.size(); ++i) {
    if (c[i] == 0x75) { jne = i; break; }
  }
  size_t originalLabel = c.size();
  c.push_back(0x5e); c.push_back(0x5f); // pop rsi;rdi
  c.insert(c.end(), {0x48,0xb8});
  const uint64_t ph2 = 0x8877665544332211ULL;
  c.insert(c.end(), reinterpret_cast<const uint8_t*>(&ph2),
           reinterpret_cast<const uint8_t*>(&ph2) + 8);
  c.push_back(0xff); c.push_back(0xd0); // call rax
  c.insert(c.end(), {0x41,0x5f,0x41,0x5e,0x41,0x5d,0x41,0x5c});
  c.insert(c.end(), {0x5b,0x58,0x5d,0xc3});

  int rel = static_cast<int>(originalLabel - (jne + 2));
  c[jne + 1] = static_cast<uint8_t>(rel);
  replace_placeholder(c, ph1, shared);
  replace_placeholder(c, phRet, shared + kRpcRet);
  replace_placeholder(c, ph2, origPad);
  return c;
}

static bool find_zero_rw(pid_t pid, uint64_t base, uint64_t& addr) {
  int mib[4] = {CTL_KERN, KERN_PROC, KERN_PROC_VMMAP, pid};
  size_t size = 0;
  if (sysctl(mib, 4, nullptr, &size, nullptr, 0) != 0 || size == 0) return false;
  std::vector<uint8_t> buf(size);
  if (sysctl(mib, 4, buf.data(), &size, nullptr, 0) != 0) return false;
  std::array<uint8_t, kSharedSize> probe{};

  for (size_t off = 0; off < size;) {
    auto* vm = reinterpret_cast<struct kinfo_vmentry*>(buf.data() + off);
    if (vm->kve_structsize <= 0) break;
    off += static_cast<size_t>(vm->kve_structsize);
    if (vm->kve_start < base || vm->kve_end > base + kImageSize) continue;
    if ((vm->kve_protection & (KVME_PROT_READ|KVME_PROT_WRITE)) !=
        (KVME_PROT_READ|KVME_PROT_WRITE)) continue;
    if (vm->kve_end - vm->kve_start < kSharedSize) continue;

    uint64_t p = vm->kve_start;
    for (; p + kSharedSize <= vm->kve_end; p += kSharedSize) {
      if (!read_mem(pid, p, probe.data(), probe.size())) continue;
      bool zero = true;
      for (uint8_t b : probe) if (b != 0) { zero = false; break; }
      if (zero) { addr = p; return true; }
    }
  }
  return false;
}

static bool rpc_native(pid_t pid, uint64_t shared,
                       uint64_t base, uint64_t handler,
                       const uint64_t* args, uint32_t argCount,
                       uint64_t ret[4]) {
  Shared s{};
  if (!read_mem(pid, shared, &s, sizeof(s))) return false;
  uint32_t seq = s.seq;

  s.pending = 1;
  s.seq = seq;
  s.target = base + handler;
  s.argCount = argCount;
  for (uint32_t i = 0; i < argCount && i < 16; ++i) s.args[i] = args[i];
  s.ret[0]=s.ret[1]=s.ret[2]=s.ret[3]=0;
  s.ctx[0]=shared+kRpcRet;
  s.ctx[1]=argCount;
  s.ctx[2]=shared+kRpcArgs;
  s.ctx[3]=0;

  if (!write_mem(pid, shared, &s, sizeof(s))) return false;
  for (int i = 0; i < 6000; ++i) {
    if (!read_mem(pid, shared, &s, sizeof(s))) return false;
    if (s.pending == 0 && s.seq != seq) {
      ret[0]=s.ret[0]; ret[1]=s.ret[1]; ret[2]=s.ret[2]; ret[3]=s.ret[3];
      return true;
    }
    usleep(1000);
  }
  return false;
}

int main() {
  pid_t pid = -1;
  uint64_t base = 0;
  if (!find_target(pid, base)) {
    log_line("PPSA38500 nao encontrado");
    return 1;
  }

  const uint64_t got = base + kGOTPad;
  const uint64_t cave = base + kCave;
  uint64_t originalPad = 0;
  uint64_t shared = 0;
  if (!read_mem(pid, got, &originalPad, 8)) {
    log_line("GOT inacessivel");
    return 2;
  }
  if (!find_zero_rw(pid, base, shared)) {
    log_line("Shared RW zero nao encontrada");
    return 3;
  }

  std::array<uint8_t,512> caveZero{};
  if (!read_mem(pid, cave, caveZero.data(), caveZero.size()) ||
      caveZero != std::array<uint8_t,512>{}) {
    log_line("Cave nao esta zerada");
    return 4;
  }

  Shared s{};
  s.pending=0; s.seq=0; s.target=0; s.argCount=0;
  if (!write_mem(pid, shared, &s, sizeof(s))) {
    log_line("Shared nao pode ser escrita");
    return 5;
  }
  auto caveCode = build_cave_stub(shared, originalPad);
  if (!write_mem(pid, cave, caveCode.data(), caveCode.size()) ||
      !write_mem(pid, got, &cave, 8)) {
    log_line("Falha ao instalar GOT/cave");
    return 6;
  }

  uint64_t ret[4]={};
  uint64_t p1Args[16]={};
  if (!rpc_native(pid, shared, base, kHandlerPlayerPed,
                  p1Args, 0, ret)) {
    log_line("PLAYER_PED_ID falhou");
  } else {
    char line[128];
    std::snprintf(line,sizeof(line),"P1 lo=%llx hi=%llx",
                  (unsigned long long)ret[0],(unsigned long long)ret[1]);
    log_line(line);

    uint64_t cloneArgs[16]={ret[0],ret[1],1,1,0};
    uint64_t cloneRet[4]={};
    if (rpc_native(pid, shared, base, kHandlerClonePed,
                   cloneArgs, 5, cloneRet) && cloneRet[0]) {
      std::snprintf(line,sizeof(line),"P2 criado lo=%llx hi=%llx",
                    (unsigned long long)cloneRet[0],
                    (unsigned long long)cloneRet[1]);
      log_line(line);
      usleep(10000000);
      uint64_t deleteArgs[16]={cloneRet[0],cloneRet[1]};
      uint64_t deleteRet[4]={};
      rpc_native(pid, shared, base, kHandlerDeleteEntity,
                 deleteArgs, 2, deleteRet);
      log_line("P2 temporario removido");
    } else {
      log_line("CLONE_PED falhou");
    }
  }

  write_mem(pid, got, &originalPad, 8);
  write_mem(pid, cave, caveZero.data(), caveZero.size());
  log_line("GOT/cave restaurados");
  return 0;
}
