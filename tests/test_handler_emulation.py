import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import verify_artifacts as artifacts  # noqa: E402

try:
    from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM
    from unicorn.arm64_const import (
        UC_ARM64_REG_LR,
        UC_ARM64_REG_PC,
        UC_ARM64_REG_X0,
        UC_ARM64_REG_X1,
    )
except ImportError:  # pragma: no cover - exercised when unicorn is absent
    Uc = None
    UC_ARCH_ARM64 = UC_MODE_ARM = None
    UC_ARM64_REG_LR = UC_ARM64_REG_PC = UC_ARM64_REG_X0 = UC_ARM64_REG_X1 = None

RET = b"\xc0\x03\x5f\xd6"  # AArch64 RET

CODE_BASE = 0x100000000
REQUEST_ADDR = CODE_BASE + 0x2000
IO_ADDR = REQUEST_ADDR + 0x100
DATA_ADDR = REQUEST_ADDR + 0x200
SENTINEL = CODE_BASE + 0x10000
ORIGINAL_HANDLER = 0x10000EDEC
TARGET = 0x19C02D600

REQUEST = struct.Struct("<BBHHH")


@unittest.skipUnless(Uc is not None, "unicorn is not installed")
class HandlerEmulationTests(unittest.TestCase):
    def setUp(self):
        self.code = artifacts.parse_c_array(ROOT / "resources" / "handler_t8027_rw.h")

    def _run(self, request: bytes, io_data: bytes = b"") -> tuple[int, int, Uc]:
        uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        uc.mem_map(CODE_BASE, 0x2000)  # code + literal magic
        uc.mem_map(REQUEST_ADDR, 0x1000)
        uc.mem_map(0x10000E000, 0x1000)  # original-handler fallback page
        uc.mem_map(SENTINEL, 0x1000)
        uc.mem_map(TARGET & ~0xFFF, 0x1000)

        uc.mem_write(CODE_BASE, self.code)
        uc.mem_write(REQUEST_ADDR, request)
        uc.mem_write(ORIGINAL_HANDLER, RET)
        uc.mem_write(SENTINEL, RET)
        uc.mem_write(IO_ADDR, struct.pack("<Q", DATA_ADDR))
        if io_data:
            uc.mem_write(DATA_ADDR, io_data)

        uc.reg_write(UC_ARM64_REG_X0, REQUEST_ADDR)
        uc.reg_write(UC_ARM64_REG_X1, IO_ADDR)
        uc.reg_write(UC_ARM64_REG_LR, SENTINEL)
        uc.reg_write(UC_ARM64_REG_PC, CODE_BASE)
        uc.emu_start(CODE_BASE, SENTINEL, count=10000)

        x0 = uc.reg_read(UC_ARM64_REG_X0)
        io_ptr = struct.unpack("<Q", uc.mem_read(IO_ADDR, 8))[0]
        return x0, io_ptr, uc

    @staticmethod
    def _request(direction: int, request: int, value: int, index: int, length: int) -> bytes:
        return REQUEST.pack(direction, request, value, index, length)

    def test_custom_test_returns_the_literal_string(self):
        req = self._request(0xC1, 0x0A, 0, 0, 9)
        x0, io_ptr, uc = self._run(req)
        self.assertEqual(x0, 9)
        self.assertEqual(io_ptr, CODE_BASE + 0xA4)
        self.assertEqual(bytes(uc.mem_read(io_ptr, 9)), b"usbliter8")

    def test_custom_read_returns_the_t8027_pointer(self):
        req = self._request(0xC1, 0x0B, 0x9C02, 0xD600, 0x40)
        x0, io_ptr, _uc = self._run(req)
        self.assertEqual(x0, 0x40)
        self.assertEqual(io_ptr, TARGET)

    def test_custom_write_copies_bytes_to_the_target(self):
        req = self._request(0x21, 0x0C, 0x9C02, 0xD600, 4)
        payload = b"\xDE\xAD\xBE\xEF"
        x0, _io_ptr, uc = self._run(req, payload)
        self.assertEqual(x0, 0)
        self.assertEqual(bytes(uc.mem_read(TARGET, 4)), payload)

    def test_legacy_high_half_setter_is_ignored(self):
        req = self._request(0x21, 0x0C, 0xFFFF, 0xFFFF, 4)
        payload = b"\x11\x22\x33\x44"
        x0, _io_ptr, uc = self._run(req, payload)
        self.assertEqual(x0, 0)
        self.assertEqual(bytes(uc.mem_read(TARGET, 4)), b"\x00\x00\x00\x00")

    def test_zero_length_write_returns_without_copying(self):
        req = self._request(0x21, 0x0C, 0x9C02, 0xD600, 0)
        x0, _io_ptr, _uc = self._run(req, b"\xAA\xBB")
        self.assertEqual(x0, 0)

    def test_unknown_request_falls_back_to_the_original_handler(self):
        req = self._request(0x21, 0x07, 0, 0, 0)
        x0, _io_ptr, _uc = self._run(req)
        # The fallback is a tail branch to HANDLE_USB_REQ; the emulated
        # original handler is a RET, so x0 still holds the request pointer.
        self.assertEqual(x0, REQUEST_ADDR)


if __name__ == "__main__":
    unittest.main()
