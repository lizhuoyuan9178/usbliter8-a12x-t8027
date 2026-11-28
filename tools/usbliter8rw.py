#!/usr/bin/env python3
"""usbliter8rw.py - talk to the 174-byte T8027 RW-only handler.

The handler implements three vendor requests on EP0:

  CUSTOM_TEST  (0xC1, 0x0A) : returns the 9-byte string "usbliter8"
  CUSTOM_READ  (0xC1, 0x0B) : wValue=addr[31:16], wIndex=addr[15:0]
  CUSTOM_WRITE (0x21, 0x0C) : same address encoding, data in the OUT stage

This tool is intentionally small and does not depend on usbliter8ctl.
It is untested against a real T8027; use CUSTOM_READ first, and only
write to SRAM addresses you can afford to lose.
"""

import argparse
import sys

VID = 0x05AC
PID = 0x1227
TIMEOUT_MS = 1000
MAX_CHUNK = 0x40
ADDR_MIN = 0x100000000
ADDR_MAX = 0x1FFFFFFFF


def _usb():
    try:
        import usb.core
        import usb.util
    except ImportError as exc:
        raise SystemExit(
            "pyusb is required: python3 -m pip install pyusb"
        ) from exc
    return usb.core, usb.util


def find_pwnd_device(serial_filter=None):
    usb_core, _ = _usb()
    devices = list(usb_core.find(find_all=True, idVendor=VID, idProduct=PID) or [])
    if not devices:
        raise SystemExit("no Apple DFU device (VID 05ac, PID 1227) found")

    for dev in devices:
        try:
            serial = dev.serial_number or ""
        except Exception:
            continue
        if "PWND:[" not in serial:
            continue
        if serial_filter and serial_filter not in serial:
            continue
        return dev, serial

    raise SystemExit("device found, but none has PWND:[...] in its serial")


def parse_addr(value):
    addr = int(value, 0)
    if not (ADDR_MIN <= addr <= ADDR_MAX):
        raise SystemExit(
            f"address 0x{addr:x} is outside 0x{ADDR_MIN:x}..0x{ADDR_MAX:x}"
        )
    return addr


def split_addr(addr):
    return (addr >> 16) & 0xFFFF, addr & 0xFFFF


def cmd_info(args):
    dev, serial = find_pwnd_device(args.serial)
    print(f"device: {dev.idVendor:04x}:{dev.idProduct:04x}")
    print(f"serial: {serial}")


def cmd_test(args):
    dev, serial = find_pwnd_device(args.serial)
    data = dev.ctrl_transfer(0xC1, 0x0A, 0, 0, 9, timeout=TIMEOUT_MS)
    raw = bytes(data)
    print(f"serial: {serial}")
    print(f"test:   {raw!r} ({len(raw)} bytes)")
    if raw != b"usbliter8":
        raise SystemExit("CUSTOM_TEST did not return 'usbliter8'")


def cmd_read(args):
    dev, serial = find_pwnd_device(args.serial)
    addr = parse_addr(args.addr)
    left = args.length
    out = bytearray()

    while left:
        chunk = min(MAX_CHUNK, left)
        high, low = split_addr(addr)
        data = bytes(dev.ctrl_transfer(0xC1, 0x0B, high, low, chunk, timeout=TIMEOUT_MS))
        if len(data) != chunk:
            print(f"short read at 0x{addr:x}: got {len(data)}, wanted {chunk}", file=sys.stderr)
        out.extend(data)
        addr += len(data)
        left -= len(data)
        if not data:
            break

    if args.output:
        with open(args.output, "wb") as f:
            f.write(out)
        print(f"read {len(out)} bytes -> {args.output}")
    else:
        print(f"serial: {serial}")
        print(f"read:   {len(out)} bytes")
        print(out.hex(" "))


def cmd_write(args):
    dev, serial = find_pwnd_device(args.serial)
    addr = parse_addr(args.addr)
    with open(args.file, "rb") as f:
        payload = f.read()

    if not payload:
        raise SystemExit("input file is empty")

    print(f"serial: {serial}")
    print(f"write:  0x{addr:x}..0x{addr + len(payload) - 1:x} ({len(payload)} bytes)")
    print("warning: this writes target memory; make sure the range is safe")

    # Optional legacy high-half setter; the RW-only handler accepts and ignores it.
    dev.ctrl_transfer(0x21, 0x0C, 0xFFFF, 0xFFFF, None, timeout=TIMEOUT_MS)

    offset = 0
    while offset < len(payload):
        chunk = payload[offset:offset + MAX_CHUNK]
        high, low = split_addr(addr + offset)
        dev.ctrl_transfer(0x21, 0x0C, high, low, chunk, timeout=TIMEOUT_MS)
        offset += len(chunk)
        print(f"\rwritten 0x{offset:x}/{len(payload):x}", end="", flush=True)
    print()


def main():
    parser = argparse.ArgumentParser(description="T8027 RW-only handler client")
    parser.add_argument("--serial", help="substring filter for the PWND serial")
    sub = parser.add_subparsers(dest="command", required=True)

    p_info = sub.add_parser("info", help="show the PWND device")
    p_info.set_defaults(func=cmd_info)

    p_test = sub.add_parser("test", help="send CUSTOM_TEST and expect 'usbliter8'")
    p_test.set_defaults(func=cmd_test)

    p_read = sub.add_parser("read", help="read target memory")
    p_read.add_argument("addr", help="address, e.g. 0x100000000")
    p_read.add_argument("length", type=lambda x: int(x, 0), help="byte count")
    p_read.add_argument("-o", "--output", help="write raw bytes to this file")
    p_read.set_defaults(func=cmd_read)

    p_write = sub.add_parser("write", help="write target memory")
    p_write.add_argument("addr", help="address, e.g. 0x19C02D600")
    p_write.add_argument("file", help="raw bytes to write")
    p_write.set_defaults(func=cmd_write)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
