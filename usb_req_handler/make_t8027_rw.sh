#!/bin/bash
# Build the T8027 RW-only handler on macOS.
#
# Result: 174 bytes, fits the conservative 188-byte shellcode window.
# It provides CUSTOM_TEST / CUSTOM_READ / CUSTOM_WRITE but deliberately
# drops CUSTOM_DEMOTE / CUSTOM_BOOT.  The default firmware still uses the
# 116-byte handler_t8027.h; enable the RW-only variant with
# -DT8027_RW_ONLY=ON when configuring CMake.
set -euo pipefail

cd "$(dirname "$0")"

mkdir -p build

clang -arch arm64 handler.c -Os -DHANDLER_RW_ONLY=1 \
    -Wl,-preload -nostdlib -e _custom_handle_usb_req \
    -Wl,-order_file,symorder.txt \
    -Itargets/t8027 \
    -o build/handler_t8027_rw.o

python3 ../tools/macho_text.py \
    build/handler_t8027_rw.o build/handler_t8027_rw.bin

{
    echo '// T8027 RW-only handler: CUSTOM_TEST / CUSTOM_READ / CUSTOM_WRITE, no demote/boot.'
    echo '// 174 bytes, fits the conservative 188-byte window after shellcode_t8027.'
    printf 'const '
    xxd -i -n handler_t8027_rw build/handler_t8027_rw.bin
} > ../resources/handler_t8027_rw.h

wc -c build/handler_t8027_rw.bin
shasum -a 256 build/handler_t8027_rw.bin
echo 'wrote ../resources/handler_t8027_rw.h'
