#!/usr/bin/env python3
"""Run the committed T8027 RW-only handler under Unicorn.

This is a host-side test harness, not a device emulator.  It executes the
actual AArch64 handler bytes from resources/handler_t8027_rw.h with a
synthetic usb_device_request and a mapped target page.
"""

from __future__ import annotations

import struct
from pathlib import Path

try:
    from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM
    from unicorn.arm64_const import (
        UC_ARM64_REG_LR,
        UC_ARM64_REG_PC,
        UC_ARM64_REG_X0,
        UC_ARM64_REG_X1,
    )
except ImportError as exc:  # pragma: no cover - import guard for hosts without unicorn
    raise ImportError("handler_emulator requires the 'unicorn' package") from exc

from verify_artifacts import parse_c_array

ROOT = Path(__file__).resolve().parents[1]
RET = b"\xc0\x03\x5f\xd6"  # AArch64 RET

CODE_BASE = 0x100000000
REQUEST_ADDR = CODE_BASE + 0x2000
IO_ADDR = REQUEST_ADDR + 0x100
DATA_ADDR = REQUEST_ADDR + 0x200
SENTINEL = CODE_BASE + 0x10000
ORIGINAL_HANDLER = 0x10000EDEC
TARGET_BASE = 0x19C02D000
TARGET_ADDR = TARGET_BASE + 0x600


class HandlerEmulator:
    def __init__(self, code: bytes | None = None, target_addr: int = TARGET_ADDR):
        if code is None:
            code = parse_c_array(ROOT / "resources" / "handler_t8027_rw.h")
        self.code = code
        self.target_addr = target_addr
        self._target_base = target_addr & ~0xFFF
        self.uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        self._map_pages()
        self.uc.mem_write(CODE_BASE, code)
        self.uc.mem_write(ORIGINAL_HANDLER, RET)
        self.uc.mem_write(SENTINEL, RET)

    def _map_pages(self) -> None:
        self.uc.mem_map(CODE_BASE, 0x2000)
        self.uc.mem_map(REQUEST_ADDR, 0x1000)
        self.uc.mem_map(0x10000E000, 0x1000)
        self.uc.mem_map(SENTINEL, 0x1000)
        self.uc.mem_map(self._target_base, 0x1000)

    def invoke(self, request: bytes, data: bytes = b"") -> tuple[int, int]:
        """Call custom_handle_usb_req and return (x0, io_buffer_pointer)."""
        self.uc.mem_write(REQUEST_ADDR, request)
        self.uc.mem_write(IO_ADDR, struct.pack("<Q", DATA_ADDR))
        if data:
            self.uc.mem_write(DATA_ADDR, data)

        self.uc.reg_write(UC_ARM64_REG_X0, REQUEST_ADDR)
        self.uc.reg_write(UC_ARM64_REG_X1, IO_ADDR)
        self.uc.reg_write(UC_ARM64_REG_LR, SENTINEL)
        self.uc.reg_write(UC_ARM64_REG_PC, CODE_BASE)
        self.uc.emu_start(CODE_BASE, SENTINEL, count=10000)

        x0 = self.uc.reg_read(UC_ARM64_REG_X0)
        io_ptr = struct.unpack("<Q", self.uc.mem_read(IO_ADDR, 8))[0]
        return x0, io_ptr

    def read(self, addr: int, length: int) -> bytes:
        return bytes(self.uc.mem_read(addr, length))

    def write(self, addr: int, data: bytes) -> None:
        self.uc.mem_write(addr, data)

    def read_target(self, length: int) -> bytes:
        return self.read(self.target_addr, length)

    def write_target(self, data: bytes) -> None:
        self.write(self.target_addr, data)


def build_request(direction: int, request: int, value: int, index: int, length: int) -> bytes:
    return struct.pack("<BBHHH", direction, request, value, index, length)
