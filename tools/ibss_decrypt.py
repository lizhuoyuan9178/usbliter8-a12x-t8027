#!/usr/bin/env python3
"""Decrypt and decompress a target iBSS using a Surrealra1n-style key file.

This is an optional Phase-2 helper. It requires the third-party `pyimg4`
package; the core Phase-0 resolver and test suite are stdlib-only.

Usage:
  python3 tools/ibss_decrypt.py \
    --im4p iBSS.j320.17.7.im4p \
    --key-file keys/iPad8,5.txt \
    --version 17.7 \
    --output /tmp/iBSS.j320.17.7.macho
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path
from typing import Iterable, Optional


def read_ibss_key(path: Path, version: str) -> tuple[bytes, bytes]:
    pattern = re.compile(
        rf"^\s*ibss-{re.escape(version)}\s*:\s*([0-9a-fA-F]{{96}})\s*$", re.M
    )
    match = pattern.search(path.read_text(errors="replace"))
    if not match:
        raise ValueError(f"{path}: missing 96-hex ibss-{version} line")
    blob = match.group(1)
    return bytes.fromhex(blob[:32]), bytes.fromhex(blob[32:])


def decrypt_ibss(im4p: Path, key_file: Path, version: str, output: Path) -> dict:
    try:
        from pyimg4 import IM4P
        from pyimg4.parser import Keybag
        from pyimg4.types import KeybagType
    except ImportError as exc:
        raise RuntimeError(
            "pyimg4 is required: python3 -m venv /tmp/pyimg4-venv && "
            "/tmp/pyimg4-venv/bin/pip install pyimg4"
        ) from exc

    iv, key = read_ibss_key(key_file, version)
    image = IM4P(im4p.read_bytes())
    original_compression = image.payload.compression
    image.payload.decrypt(
        Keybag(iv=iv, key=key, type_=KeybagType.PRODUCTION)
    )
    if original_compression != 0 and image.payload.compression == 0:
        raise RuntimeError(
            "decryption did not produce a compressed payload; "
            "the iBSS key is wrong or the image format changed"
        )
    if image.payload.compression != 0:
        image.payload.decompress()
    data = bytes(image.payload.output()[0])
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(data)
    return {
        "size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "head": data[:16].hex(),
        "output": str(output),
    }


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--im4p", required=True)
    parser.add_argument("--key-file", required=True)
    parser.add_argument("--version", required=True, help="target version, e.g. 17.7")
    parser.add_argument("--output", required=True)
    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        result = decrypt_ibss(
            Path(args.im4p), Path(args.key_file), args.version, Path(args.output)
        )
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for name, value in result.items():
        print(f"{name}: {value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
