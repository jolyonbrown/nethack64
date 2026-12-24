#!/bin/sh
# LLVM IR of NetHack's game files for tools/measure/bytecode_model.py (panel experiment 3).
#
# clang's msp430 target gives 16-bit int and pointers, like the C64 build; -Oz -fno-inline keeps
# every function separate (a bytecode would not inline), and the C64 build's own headers and
# defines are used so the same code is compiled.  Platform files (c64*.c, screen80.c, video.c,
# rng.c, sys.c) are left out: they would stay native under any bytecode.
#
#   tools/measure/bytecode_ir.sh [BUILD_DIR [OUT_DIR]]   default build/bank-c64-sq7h, build/bytecode-ir
set -eu
B=${1:-build/bank-c64-sq7h}
OUT=${2:-build/bytecode-ir}
LIBC=build/bytecode-libc
mkdir -p "$OUT"
rm -rf "${LIBC:?}"
cp -r "$B/fakelibc" "$LIBC"
# Oscar64's headers use C++-style struct names; clang's own stdarg, stddef and limits are used
rm -f "$LIBC/stdarg.h" "$LIBC/stddef.h" "$LIBC/limits.h"
sed -i 's/^struct FILE;/typedef struct FILE FILE;/' "$LIBC/stdio.h"
sed -i 's/^div_t div/struct div_t div/; s/^ldiv_t ldiv/struct ldiv_t ldiv/' "$LIBC/stdlib.h"
sed -i '1i #include <stdbool.h>' "$LIBC/ctype.h"
n=0
for f in $(grep '^src/' "$B/compile.args"); do
  b=$(basename "$f" .c)
  src=""
  for d in port/src port/win/tty; do [ -f "$d/$b.c" ] && src="$d/$b.c"; done
  [ -n "$src" ] || continue
  clang --target=msp430 -Oz -fno-inline -std=gnu89 -w -fno-builtin \
    -DC64 -Dregister= -DNOFLOAT -DNH_PORT_MAIN -DNH_PORT_SYS \
    -I "$B/inc" -I "$B/stub" -I src/hal -isystem "$LIBC" \
    -S -emit-llvm -o "$OUT/$b.ll" "$src"
  n=$((n + 1))
done
echo "$n files -> $OUT"
