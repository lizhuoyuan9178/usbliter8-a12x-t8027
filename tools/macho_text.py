#!/usr/bin/env python3
"""Extract a raw section from a 64-bit Mach-O file.

This is a small replacement for `vmacho -f` on machines that only have the
Xcode command line tools.  The usbliter8 handler build needs the bytes of
__TEXT,__text, not the Mach-O container.
"""

import argparse
import hashlib
import struct
import sys
from pathlib import Path


MH_MAGIC_64 = 0xFEEDFACF
LC_SEGMENT_64 = 0x19


def align_up(value: int, alignment: int) -> int:
    if alignment <= 1:
        return value
    return (value + alignment - 1) & ~(alignment - 1)


def read_section(path: Path, want_seg: str, want_sect: str) -> bytes:
    data = path.read_bytes()
    if len(data) < 32:
        raise ValueError(f"{path}: too small to be Mach-O")

    magic = struct.unpack_from("<I", data, 0)[0]
    if magic != MH_MAGIC_64:
        raise ValueError(f"{path}: not a little-endian 64-bit Mach-O (magic=0x{magic:08x})")

    (_magic, _cputype, _cpusubtype, _filetype,
     ncmds, sizeofcmds, _flags, _reserved) = struct.unpack_from("<IiiIIIII", data, 0)

    offset = 32
    for _ in range(ncmds):
        if offset + 8 > len(data):
            raise ValueError(f"{path}: truncated load command")
        cmd, cmdsize = struct.unpack_from("<II", data, offset)
        if cmdsize < 8 or offset + cmdsize > len(data):
            raise ValueError(f"{path}: bad load command size {cmdsize}")

        if cmd == LC_SEGMENT_64:
            if cmdsize < 72:
                raise ValueError(f"{path}: short LC_SEGMENT_64")
            segname = data[offset + 8:offset + 24].decode("ascii", "replace").rstrip("\x00")
            nsects = struct.unpack_from("<I", data, offset + 64)[0]
            sect_off = offset + 72
            for _s in range(nsects):
                if sect_off + 80 > offset + cmdsize:
                    raise ValueError(f"{path}: section table overruns segment command")
                sectname = data[sect_off:sect_off + 16].decode("ascii", "replace").rstrip("\x00")
                s_segname = data[sect_off + 16:sect_off + 32].decode("ascii", "replace").rstrip("\x00")
                size = struct.unpack_from("<Q", data, sect_off + 40)[0]
                fileoff = struct.unpack_from("<I", data, sect_off + 48)[0]
                if s_segname == want_seg and sectname == want_sect:
                    end = fileoff + size
                    if end > len(data):
                        raise ValueError(f"{path}: section extends past EOF")
                    return data[fileoff:end]
                sect_off += 80

        offset += cmdsize

    raise ValueError(f"{path}: section {want_seg},{want_sect} not found")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--segment", default="__TEXT")
    parser.add_argument("--section", default="__text")
    args = parser.parse_args()

    try:
        raw = read_section(args.input, args.segment, args.section)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(raw)
    print(f"{args.output}: {len(raw)} bytes  sha256={hashlib.sha256(raw).hexdigest()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
