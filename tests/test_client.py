import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import usbliter8rw as client  # noqa: E402

PWND_SERIAL = "PWND:[usbliter8]"


class FakeDevice:
    def __init__(self, test_reply=b"usbliter8"):
        self.test_reply = test_reply
        self.calls = []
        self.memory = {}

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
            return self.test_reply
        if bRequest == 0x0B:
            size = data_or_wLength if isinstance(data_or_wLength, int) else len(data_or_wLength)
            return b"\xAA" * size
        if bRequest == 0x0C:
            if isinstance(data_or_wLength, (bytes, bytearray)):
                addr = 0x100000000 | (wValue << 16) | wIndex
                for offset, byte in enumerate(data_or_wLength):
                    self.memory[addr + offset] = byte
            return None
        raise AssertionError(f"unexpected request 0x{bRequest:02x}")


class ClientTests(unittest.TestCase):
    def test_split_addr_uses_only_the_low_32_bits(self):
        self.assertEqual(client.split_addr(0x100000000), (0x0000, 0x0000))
        self.assertEqual(client.split_addr(0x19C02D600), (0x9C02, 0xD600))

    def test_parse_addr_accepts_t8027_sram(self):
        self.assertEqual(client.parse_addr("0x19C02D600"), 0x19C02D600)

    def test_parse_addr_rejects_out_of_range(self):
        for value in ("0xFFFFFFFF", "0x200000000", "0x0"):
            with self.subTest(value=value), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    client.parse_addr(value)

    def test_custom_test(self):
        dev = FakeDevice()
        with mock.patch.object(client, "find_pwnd_device", return_value=(dev, PWND_SERIAL)):
            with redirect_stdout(io.StringIO()):
                client.cmd_test(SimpleNamespace(serial=None))

    def test_custom_test_rejects_wrong_reply(self):
        dev = FakeDevice(test_reply=b"not-usbliter8")
        with mock.patch.object(client, "find_pwnd_device", return_value=(dev, PWND_SERIAL)):
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    client.cmd_test(SimpleNamespace(serial=None))

    def test_read_chunks_addresses_and_writes_output(self):
        dev = FakeDevice()
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "read.bin"
            args = SimpleNamespace(
                serial=None,
                addr="0x19C02D600",
                length=100,
                output=str(output),
            )
            with mock.patch.object(client, "find_pwnd_device", return_value=(dev, PWND_SERIAL)):
                with redirect_stdout(io.StringIO()):
                    client.cmd_read(args)
            self.assertEqual(output.read_bytes(), b"\xAA" * 100)

        read_calls = [call for call in dev.calls if call[1] == 0x0B]
        self.assertEqual(len(read_calls), 2)
        self.assertEqual(read_calls[0][2:5], (0x9C02, 0xD600, 64))
        self.assertEqual(read_calls[1][2:5], (0x9C02, 0xD640, 36))

    def test_write_sends_legacy_setter_then_chunks(self):
        dev = FakeDevice()
        payload = bytes(range(100))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "write.bin"
            path.write_bytes(payload)
            args = SimpleNamespace(serial=None, addr="0x19C02D600", file=str(path))
            with mock.patch.object(client, "find_pwnd_device", return_value=(dev, PWND_SERIAL)):
                with redirect_stdout(io.StringIO()):
                    client.cmd_write(args)

        self.assertEqual(dev.calls[0][:5], (0x21, 0x0C, 0xFFFF, 0xFFFF, None))
        write_calls = [call for call in dev.calls if call[1] == 0x0C][1:]
        self.assertEqual(len(write_calls), 2)
        self.assertEqual(write_calls[0][2:5], (0x9C02, 0xD600, payload[:64]))
        self.assertEqual(write_calls[1][2:5], (0x9C02, 0xD640, payload[64:]))
        expected = {0x100000000 | (0x19C02D600 + offset): byte for offset, byte in enumerate(payload)}
        for offset, byte in expected.items():
            self.assertEqual(dev.memory[offset], byte)

    def test_write_rejects_empty_file(self):
        dev = FakeDevice()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "empty.bin"
            path.write_bytes(b"")
            args = SimpleNamespace(serial=None, addr="0x19C02D600", file=str(path))
            with mock.patch.object(client, "find_pwnd_device", return_value=(dev, PWND_SERIAL)):
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit):
                        client.cmd_write(args)


if __name__ == "__main__":
    unittest.main()
