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
UF2_SHA256 = "925bbc125e5b35c446628afa9249b759baa557aee9dc1667f89b81b1322db0df"
UF2_FAMILY_ID = 0xE48BFF59
UF2_IMAGE_LEN = 47124
UF2_FIRST_ADDR = 0x10000000
UF2_LAST_ADDR = 0x1000B638
UF2_BLOCK_PAYLOAD = 476
RW_HANDLER_UF2_OFFSET = 21793
RW_HANDLER_ELF_OFFSET = 25889
ELF_LEN = 692332
ELF_SHA256 = "f23db004178208e70456826a3a12ae679e1fe53b0bbeda3dd3beaed076d00c0b"
T8027_HEAP_POINTER = 0x19C011728
DESCRIPTOR_POINTER_OFFSETS = (0x18, 0x98, 0x118, 0x1D8)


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


UF2_MAGIC_START0 = 0x0A324655
UF2_MAGIC_START1 = 0x9E5D5157
UF2_MAGIC_END = 0x0AB16F30
UF2_BLOCK_SIZE = 512


def parse_uf2(data: bytes) -> tuple[bytes, int]:
    """Return concatenated payloads and block count from a UF2 image."""
    if len(data) % UF2_BLOCK_SIZE:
        raise ValueError("UF2 length is not a multiple of 512")
    payload = bytearray()
    blocks = 0
    for offset in range(0, len(data), UF2_BLOCK_SIZE):
        block = data[offset:offset + UF2_BLOCK_SIZE]
        start0, start1, _flags, _addr, size, _block_no, _num_blocks, _family, end = (
            int.from_bytes(block[0:4], "little"),
            int.from_bytes(block[4:8], "little"),
            int.from_bytes(block[8:12], "little"),
            int.from_bytes(block[12:16], "little"),
            int.from_bytes(block[16:20], "little"),
            int.from_bytes(block[20:24], "little"),
            int.from_bytes(block[24:28], "little"),
            int.from_bytes(block[28:32], "little"),
            int.from_bytes(block[508:512], "little"),
        )
        if start0 != UF2_MAGIC_START0 or start1 != UF2_MAGIC_START1:
            raise ValueError(f"UF2 block {blocks} has bad start magic")
        if end != UF2_MAGIC_END:
            raise ValueError(f"UF2 block {blocks} has bad end magic")
        if size > 476:
            raise ValueError(f"UF2 block {blocks} payload too large: {size}")
        payload.extend(block[32:32 + size])
        blocks += 1
    return bytes(payload), blocks


def uf2_block_addresses(data: bytes) -> list[int]:
    """Return the target address of every 512-byte UF2 block."""
    return [
        int.from_bytes(data[offset + 12:offset + 16], "little")
        for offset in range(0, len(data), UF2_BLOCK_SIZE)
    ]


def uf2_family_ids(data: bytes) -> set[int]:
    """Return the family IDs stamped in UF2 blocks."""
    families: set[int] = set()
    for offset in range(0, len(data), UF2_BLOCK_SIZE):
        block = data[offset:offset + UF2_BLOCK_SIZE]
        flags = int.from_bytes(block[8:12], "little")
        if flags & 0x2000:  # family ID present
            families.add(int.from_bytes(block[28:32], "little"))
    return families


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

    elf_path = ROOT / "firmware" / "usbliter8-rw-only.elf"
    elf = elf_path.read_bytes()
    if len(elf) != ELF_LEN:
        errors.append(f"{elf_path.name}: {len(elf)} bytes, expected {ELF_LEN}")
    if sha256(elf) != ELF_SHA256:
        errors.append(f"{elf_path.name}: sha256 {sha256(elf)} != {ELF_SHA256}")
    elf_handler_offset = elf.find(rw)
    if elf_handler_offset != RW_HANDLER_ELF_OFFSET:
        errors.append(
            f"{elf_path.name}: RW handler at offset {elf_handler_offset}, "
            f"expected {RW_HANDLER_ELF_OFFSET}"
        )
    if elf.count(rw) != 1:
        errors.append(f"{elf_path.name}: RW handler appears {elf.count(rw)} times, expected once")

    uf2_path = ROOT / "firmware" / "usbliter8-t8027-rw-only.uf2"
    uf2 = uf2_path.read_bytes()
    if len(uf2) != UF2_LEN:
        errors.append(f"{uf2_path.name}: {len(uf2)} bytes, expected {UF2_LEN}")
    if sha256(uf2) != UF2_SHA256:
        errors.append(f"{uf2_path.name}: sha256 {sha256(uf2)} != {UF2_SHA256}")

    try:
        image, blocks = parse_uf2(uf2)
    except ValueError as exc:
        errors.append(f"{uf2_path.name}: {exc}")
    else:
        if blocks != 99:
            errors.append(f"{uf2_path.name}: {blocks} blocks, expected 99")
        addresses = uf2_block_addresses(uf2)
        if addresses:
            if addresses[0] != UF2_FIRST_ADDR:
                errors.append(
                    f"{uf2_path.name}: first block address {addresses[0]:#x} != {UF2_FIRST_ADDR:#x}"
                )
            if addresses[-1] != UF2_LAST_ADDR:
                errors.append(
                    f"{uf2_path.name}: last block address {addresses[-1]:#x} != {UF2_LAST_ADDR:#x}"
                )
            if any(b - a != UF2_BLOCK_PAYLOAD for a, b in zip(addresses, addresses[1:])):
                errors.append(f"{uf2_path.name}: block addresses are not contiguous")
        if len(image) != UF2_IMAGE_LEN:
            errors.append(f"{uf2_path.name}: payload is {len(image)} bytes, expected {UF2_IMAGE_LEN}")
        families = uf2_family_ids(uf2)
        if families != {UF2_FAMILY_ID}:
            errors.append(
                f"{uf2_path.name}: family IDs {families} != {{{UF2_FAMILY_ID:#x}}}"
            )
        handler_offset = image.find(rw)
        if handler_offset != RW_HANDLER_UF2_OFFSET:
            errors.append(
                f"{uf2_path.name}: RW handler at payload offset {handler_offset}, "
                f"expected {RW_HANDLER_UF2_OFFSET}"
            )
        if image.count(rw) != 1:
            errors.append(f"{uf2_path.name}: RW handler appears {image.count(rw)} times, expected once")

    # The T8027 descriptor table is still derived from the A12/T8020 template,
    # but the four heap-list pointer words are retargeted to the T8027 heap
    # object.  This is a static derivation, not a hardware-verified dump.
    t8027_desc = parse_c_array(ROOT / "resources" / "descriptors_t8027.h")
    t8020_desc = parse_c_array(ROOT / "resources" / "descriptors_t8020.h")
    if len(t8027_desc) != 512 or len(t8020_desc) != 512:
        errors.append("descriptor templates must both be 512 bytes")
    else:
        for offset in DESCRIPTOR_POINTER_OFFSETS:
            pointer = int.from_bytes(t8027_desc[offset:offset + 8], "little")
            if pointer != T8027_HEAP_POINTER:
                errors.append(
                    f"descriptors_t8027.h: pointer at {offset:#04x} is {pointer:#x}, "
                    f"expected {T8027_HEAP_POINTER:#x}"
                )
        differing = [i for i, (a, b) in enumerate(zip(t8020_desc, t8027_desc)) if a != b]
        expected = {
            offset + byte
            for offset in DESCRIPTOR_POINTER_OFFSETS
            for byte in range(8)
        }
        if not set(differing).issubset(expected):
            errors.append(
                "descriptors_t8027.h differs from the A12 template outside the "
                f"four pointer words: {differing}"
            )
        warnings.append(
            "descriptors_t8027.h: four heap pointers retargeted to "
            f"{T8027_HEAP_POINTER:#x}; still not hardware-verified."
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
    print(f"  ELF:        {ELF_LEN} bytes, sha256 {ELF_SHA256}")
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
