#!/bin/bash
# Build the T8027 firmware with the 174-byte RW-only handler.
#
# Requires PICO_SDK_PATH and arm-none-eabi-gcc.  On this Mac the firmware
# build is normally run on the Linux VM; this script is kept here so the
# exact variant is reproducible.
#
#   PICO_SDK_PATH=/home/user/pico-sdk ./build_t8027_rw.sh
#   PICO_BOARD=waveshare_rp2350_usb_a ./build_t8027_rw.sh
set -euo pipefail

cd "$(dirname "$0")"
: "${PICO_SDK_PATH:?set PICO_SDK_PATH to the pico-sdk checkout}"

BUILD_DIR="${1:-build-t8027-rw}"
PICO_BOARD="${PICO_BOARD:-pico2}"
CMAKE_GENERATOR="${CMAKE_GENERATOR:-Unix Makefiles}"

cmake -G "$CMAKE_GENERATOR" -S . -B "$BUILD_DIR" \
    -DPICO_BOARD="$PICO_BOARD" \
    -DPICO_SDK_PATH="$PICO_SDK_PATH" \
    -DT8027_RW_ONLY=ON

cmake --build "$BUILD_DIR" -j"$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4)"

python3 tools/elf_to_uf2.py \
    "$BUILD_DIR/usbliter8.elf" \
    "$BUILD_DIR/usbliter8-t8027-rw-only.uf2"

ls -lh "$BUILD_DIR/usbliter8-t8027-rw-only.uf2"
