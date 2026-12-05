#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p build
clang -target x86_64-pc-freebsd12-elf -ffreestanding -fno-builtin -nostdlib -fPIC -Os \
  -std=gnu17 -fno-stack-protector -mno-red-zone -fvisibility=hidden \
  -fno-asynchronous-unwind-tables -fno-jump-tables -Wall -Wextra -Werror \
  -c p2_cheat.c -o build/p2_cheat.o
ld.lld -shared -Bsymbolic --no-undefined -z max-page-size=0x1000 --build-id=none \
  --hash-style=sysv -e p2_tick -T cheat.ld build/p2_cheat.o -o build/p2_cheat.elf
clang -std=gnu17 -O2 -Wall -Wextra -Werror test_p2_cheat.c -o build/test_p2_cheat
./build/test_p2_cheat
echo "ok: build/p2_cheat.elf; testes C passaram"
