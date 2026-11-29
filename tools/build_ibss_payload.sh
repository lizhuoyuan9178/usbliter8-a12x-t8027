#!/usr/bin/env bash
# Build the T8027/17.7 tethered boot payloads from an already-extracted iBSS.
# This does not touch a device and does not commit any Apple binary.
#
# Required external tools are supplied explicitly; none are bundled here:
#   img4              (spironolactone / libimg4)
#   iBoot64Patcher2   (iBoot64Patcher_cryptic, iOS 17-capable)
#   iBootpatch2       (pwnerblu/iBootpatch2 build for this iBoot)
#
# Example:
#   tools/build_ibss_payload.sh \
#     --ibss /tmp/iBSS.j320.17.7.im4p \
#     --key-file keys/iPad8,5.txt \
#     --version 17.7 \
#     --work-dir /tmp/t8027-boot \
#     --img4 /tmp/spironolactone/Darwin/img4 \
#     --patcher /tmp/spironolactone/Darwin/iBoot64Patcher_cryptic \
#     --bootpatcher /tmp/iBootpatch2/iBootpatch2
set -euo pipefail

IBSS=""
KEY_FILE=""
VERSION=""
WORK_DIR=""
IMG4=""
PATCHER=""
BOOTPATCHER=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --ibss) IBSS="$2"; shift 2 ;;
    --key-file) KEY_FILE="$2"; shift 2 ;;
    --version) VERSION="$2"; shift 2 ;;
    --work-dir) WORK_DIR="$2"; shift 2 ;;
    --img4) IMG4="$2"; shift 2 ;;
    --patcher) PATCHER="$2"; shift 2 ;;
    --bootpatcher) BOOTPATCHER="$2"; shift 2 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done

for value in "$IBSS" "$KEY_FILE" "$VERSION" "$WORK_DIR" "$IMG4" "$PATCHER" "$BOOTPATCHER"; do
  if [[ -z "$value" ]]; then
    echo "missing required argument" >&2
    exit 2
  fi
done

for tool in "$IBSS" "$KEY_FILE" "$IMG4" "$PATCHER" "$BOOTPATCHER"; do
  if [[ ! -e "$tool" ]]; then
    echo "missing file: $tool" >&2
    exit 2
  fi
done

KEY_LINE=$(grep -E "^\s*ibss-${VERSION}\s*:" "$KEY_FILE" | head -n 1 | cut -d':' -f2 | xargs || true)
if [[ -z "$KEY_LINE" ]]; then
  echo "missing ibss-${VERSION} in $KEY_FILE" >&2
  exit 2
fi
if [[ ! "$KEY_LINE" =~ ^[0-9a-fA-F]{96}$ ]]; then
  echo "ibss-${VERSION} must be 96 hex characters" >&2
  exit 2
fi

mkdir -p "$WORK_DIR"
RAW="$WORK_DIR/iBSS.raw"
PATCH="$WORK_DIR/iBSS.patch"
PATCHBOOT="$WORK_DIR/iBSS.patchboot"
BOOT="$WORK_DIR/iBSS.boot"
IBEC="$WORK_DIR/iBEC.im4p"

"$IMG4" -i "$IBSS" -o "$RAW" -k "$KEY_LINE"
"$PATCHER" "$RAW" "$PATCH"
"$PATCHER" "$RAW" "$PATCHBOOT" -b "-v"
"$BOOTPATCHER" "$PATCHBOOT" "$BOOT"
"$IMG4" -i "$PATCH" -o "$IBEC" -A -T ibec

for file in "$RAW" "$PATCH" "$PATCHBOOT" "$BOOT" "$IBEC"; do
  if [[ ! -s "$file" ]]; then
    echo "empty output: $file" >&2
    exit 2
  fi
done

echo "Built T8027/17.7 payloads in $WORK_DIR"
for file in "$RAW" "$PATCH" "$PATCHBOOT" "$BOOT" "$IBEC"; do
  if command -v shasum >/dev/null 2>&1; then
    shasum -a 256 "$file"
  else
    sha256sum "$file"
  fi
done

