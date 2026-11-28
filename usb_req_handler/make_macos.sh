#!/bin/bash
# Build one usb_req_handler target on macOS without vmacho.
#
#   TARGET=t8027 ./make_macos.sh
#   TARGET=t8027 ./make_macos.sh --install   # also rewrite ../resources/handler_<target>.h
#
# The default only writes build/handler_<target>.bin so an experimental
# target cannot silently overwrite a known-good header.
set -euo pipefail

if [[ -z "${TARGET:-}" ]]; then
    echo "no TARGET specified (e.g. TARGET=t8027)" >&2
    exit 2
fi

if [[ ! -d "targets/$TARGET" ]]; then
    echo "targets/$TARGET does not exist" >&2
    exit 2
fi

mkdir -p build

clang -arch arm64 handler.c -Os \
    -Wl,-preload -nostdlib -e _custom_handle_usb_req \
    -Wl,-order_file,symorder.txt \
    -Itargets/$TARGET \
    -o build/handler_$TARGET.o

python3 ../tools/macho_text.py \
    build/handler_$TARGET.o build/handler_$TARGET.bin

if [[ "${1:-}" == "--install" ]]; then
    {
        printf 'const '
        xxd -i -n handler_$TARGET build/handler_$TARGET.bin
    } > ../resources/handler_$TARGET.h
    echo "wrote ../resources/handler_$TARGET.h"
else
    echo "binary only: build/handler_$TARGET.bin"
    echo "pass --install to regenerate ../resources/handler_$TARGET.h"
fi
