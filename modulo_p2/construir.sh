#!/usr/bin/env bash
# Compila o modulo P2 (rodar no WSL Ubuntu com clang/lld 21). Saida: build/p2_modulo.elf
# (ET_DYN ligada em 0, codigo so com enderecos relativos ao RIP, cabe em uma pagina).
# O mesmo arquivo e o que o emulador do PC testa (tests/test_modulo_p2_emulado.py).
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p build
clang -target x86_64-pc-freebsd12-elf -ffreestanding -fno-builtin -nostdlib -fPIC -Os \
      -std=gnu17 -fno-math-errno -fno-stack-protector -mno-red-zone -fvisibility=hidden \
      -fno-asynchronous-unwind-tables -fno-jump-tables \
      -Wall -Wextra -Werror -c p2_modulo.c -o build/p2_modulo.o
ld.lld -shared -Bsymbolic --no-undefined -z max-page-size=0x1000 --build-id=none \
       --hash-style=sysv -e p2_tick -T p2.ld build/p2_modulo.o -o build/p2_modulo.elf
echo "ok: build/p2_modulo.elf"
