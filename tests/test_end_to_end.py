import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

try:
    import unicorn  # noqa: F401
    from handler_emulator import HandlerEmulator, build_request
except ImportError:  # pragma: no cover - exercised when unicorn is absent
    HandlerEmulator = None
    build_request = None

import usbliter8rw as client  # noqa: E402

PWND_SERIAL = "PWND:[usbliter8]"
TARGET = "0x19C02D600"


class EmulatedPwndDevice:
    def __init__(self):
        self.emu = HandlerEmulator()
        self.serial = PWND_SERIAL
        self.calls = []

    def ctrl_transfer(
        self,
        bmRequestType,
        bRequest,
        wValue=0,
        wIndex=0,
        data_or_wLength=None,
        timeout=None,
    ):
        self.calls.append((bmRequestType, bRequest, wValue, wIndex, data_or_wLength, timeout))
        if bRequest == 0x0A:
            req = build_request(bmRequestType, bRequest, wValue, wIndex, 9)
            _ret, ptr = self.emu.invoke(req)
            return self.emu.read(ptr, 9)
        if bRequest == 0x0B:
            length = int(data_or_wLength)
            req = build_request(bmRequestType, bRequest, wValue, wIndex, length)
            _ret, ptr = self.emu.invoke(req)
            return self.emu.read(ptr, length)
        if bRequest == 0x0C:
            payload = bytes(data_or_wLength) if isinstance(data_or_wLength, (bytes, bytearray)) else b""
            req = build_request(bmRequestType, bRequest, wValue, wIndex, len(payload))
            self.emu.invoke(req, payload)
            return None
        raise AssertionError(f"unexpected request 0x{bRequest:02x}")


@unittest.skipUnless(HandlerEmulator is not None, "unicorn is not installed")
class EndToEndTests(unittest.TestCase):
    def setUp(self):
        self.dev = EmulatedPwndDevice()

    def _patch_device(self):
        return mock.patch.object(client, "find_pwnd_device", return_value=(self.dev, PWND_SERIAL))

    def test_client_test_command_through_emulated_handler(self):
        with self._patch_device():
            with redirect_stdout(io.StringIO()):
                client.cmd_test(SimpleNamespace(serial=None))
        self.assertEqual(self.dev.calls[0][1], 0x0A)

    def test_client_read_command_through_emulated_handler(self):
        payload = bytes(range(100))
        self.dev.emu.write_target(payload)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "read.bin"
            args = SimpleNamespace(serial=None, addr=TARGET, length=100, output=str(out))
            with self._patch_device():
                with redirect_stdout(io.StringIO()):
                    client.cmd_read(args)
            self.assertEqual(out.read_bytes(), payload)
        read_calls = [call for call in self.dev.calls if call[1] == 0x0B]
        self.assertEqual(len(read_calls), 2)

    def test_client_write_command_through_emulated_handler(self):
        payload = bytes(range(100))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "write.bin"
            path.write_bytes(payload)
            args = SimpleNamespace(serial=None, addr=TARGET, file=str(path))
            with self._patch_device():
                with redirect_stdout(io.StringIO()):
                    client.cmd_write(args)
        self.assertEqual(self.dev.emu.read_target(100), payload)


if __name__ == "__main__":
    unittest.main()
