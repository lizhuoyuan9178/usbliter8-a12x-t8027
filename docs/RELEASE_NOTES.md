# T8027 (A12X) RW-only firmware

Exploit-only firmware for the T8027 / A12X port (iPad8,x, CPID 0x8027).
Implements `CUSTOM_TEST` / `CUSTOM_READ` / `CUSTOM_WRITE`; no demote/boot
payload, no iBSS, not a standalone booter.

**Status: hardware-unverified.** Failures at the DFU layer should not brick the
device, but treat this as an experimental test build.

## Boards

| Board | File | Size |
|---|---|---|
| Waveshare RP2350 USB-A | `usbliter8-t8027-rw-only-waveshare_rp2350_usb_a.uf2` | 51,712 B |
| Waveshare RP2350 Zero | `usbliter8-t8027-rw-only-waveshare_rp2350_zero.uf2` | 51,712 B |
| Pimoroni TINY2350 | `usbliter8-t8027-rw-only-pimoroni_tiny2350.uf2` | 50,688 B |
| Raspberry Pi Pico 2 | `usbliter8-t8027-rw-only-pico2.uf2` | 50,688 B |

`SHA256SUMS.txt` has the exact hash of each asset.

## Notes

- The Waveshare RP2350 USB-A USB-A host port is hard-wired to GP12/GP13;
  WS2812 is on GP16. Removing R13 is optional (upstream suggestion for host
  stability) and not needed for the first run.
- iPad8,1 (11-inch, A1980) is **USB-C**: use a USB-C to USB-A data cable into
  the board's USB-A host port. Upstream's "do not use a USB-C cable" note is
  about cutting/soldering a cable, not a premade C-to-A cable.
- Keep the board powered through its own USB-C port while the iPad is on the
  USB-A host port.
- Expected serial after the exploit: `CPID:8027 ... PWND:[usbliter8]`.
- **The 16.3 hybrid IPSW in this repo is for iPad8,5 (12.9-inch) only. Do not
  flash it on iPad8,1 (11-inch) or any other model.**

Flashing and test steps: `docs/T8027-Windows-Test-Guide.md`, and issue #1 for
the Waveshare checklist.
