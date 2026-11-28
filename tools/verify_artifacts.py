#!/usr/bin/env python3
"""Software-only checks for the T8027 RW-only artifacts.

This does not test a real iPad.  It checks the committed handler bytes, the
UF2 image, and the known T8027 descriptor limitation so a bad release cannot
silently ship.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

RW_HANDLER_LEN = 174
RW_HANDLER_SHA256 = "a1ecdebff8ca99137a49460deaf6ea894683864f00bae2772e693bf665c571a9"
LEGACY_HANDLER_LEN = 116
UF2_LEN = 50688
UF2_SHA256 = "6ec46df40c69a97bf15f2b4d807cec1ce429e493a2ac397906cb8ecee2111df7"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_c_array(path: Path) -> bytes:
    """Extract the byte array from an xxd -i style C header."""
    text = path.read_text(encoding="utf-8")
    start = text.find("{")
    end = text.find("};", start)
    if start < 0 or end < 0:
        raise ValueError(f"{path}: no C array body found")
    body = text[start + 1:end]
    values = re.findall(r"0x([0-9a-fA-F]{2})", body)
    if not values:
        raise ValueError(f"{path}: no byte literals found")
    return bytes(int(value, 16) for value in values)


def check_artifacts() -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    rw_path = ROOT / "resources" / "handler_t8027_rw.h"
    rw = parse_c_array(rw_path)
    if len(rw) != RW_HANDLER_LEN:
        errors.append(f"{rw_path.name}: {len(rw)} bytes, expected {RW_HANDLER_LEN}")
    if sha256(rw) != RW_HANDLER_SHA256:
        errors.append(f"{rw_path.name}: sha256 {sha256(rw)} != {RW_HANDLER_SHA256}")

    legacy_path = ROOT / "resources" / "handler_t8027.h"
    legacy = parse_c_array(legacy_path)
    if len(legacy) != LEGACY_HANDLER_LEN:
        errors.append(f"{legacy_path.name}: {len(legacy)} bytes, expected {LEGACY_HANDLER_LEN}")

    uf2_path = ROOT / "firmware" / "usbliter8-t8027-rw-only.uf2"
    uf2 = uf2_path.read_bytes()
    if len(uf2) != UF2_LEN:
        errors.append(f"{uf2_path.name}: {len(uf2)} bytes, expected {UF2_LEN}")
    if sha256(uf2) != UF2_SHA256:
        errors.append(f"{uf2_path.name}: sha256 {sha256(uf2)} != {UF2_SHA256}")

    # This is a known limitation, not a build failure.  The T8027 descriptor
    # table is still the A12/T8020 template and must be validated on hardware.
    t8027_desc = parse_c_array(ROOT / "resources" / "descriptors_t8027.h")
    t8020_desc = parse_c_array(ROOT / "resources" / "descriptors_t8020.h")
    if t8027_desc == t8020_desc:
        warnings.append(
            "descriptors_t8027.h is byte-identical to descriptors_t8020.h "
            f"({len(t8027_desc)} bytes); PWND descriptor risk remains."
        )

    return errors, warnings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check T8027 software artifacts")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="treat the known A12-descriptor warning as an error",
    )
    args = parser.parse_args(argv)

    errors, warnings = check_artifacts()
    print("T8027 software artifact check")
    print(f"  repository: {ROOT}")
    print(f"  handler:    {RW_HANDLER_LEN} bytes, sha256 {RW_HANDLER_SHA256}")
    print(f"  UF2:        {UF2_LEN} bytes, sha256 {UF2_SHA256}")

    for warning in warnings:
        print(f"  WARNING: {warning}", file=sys.stderr)
    for error in errors:
        print(f"  ERROR: {error}", file=sys.stderr)

    if args.strict and warnings:
        errors.extend(warnings)

    if errors:
        print("FAIL: software artifact check failed", file=sys.stderr)
        return 1

    print("OK: committed software artifacts match; hardware verification is still required.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
