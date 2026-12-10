# usbliter8-a12x-t8027

[![verify](https://github.com/lizhuoyuan9178/usbliter8-a12x-t8027/actions/workflows/verify.yml/badge.svg)](https://github.com/lizhuoyuan9178/usbliter8-a12x-t8027/actions/workflows/verify.yml)

Experimental A12X/T8027 (iPad Pro 2018) port work based on
[prdgmshift/usbliter8](https://github.com/prdgmshift/usbliter8).

**Status: hardware-unverified.** The public usbliter8 project supports A12,
A13, S4/S5. A12X/A12Z is described there as theoretically possible but not
implemented. This repository only contains a T8027/A12X-specific experiment;
it does not claim a working A12X jailbreak.

## What is here

- `usb_req_handler/`: T8027 handler target, including the 174-byte RW-only
  variant (`CUSTOM_TEST` / `CUSTOM_READ` / `CUSTOM_WRITE`)
- `build_t8027_rw.sh`: builds the RP2350 firmware with
  `-DT8027_RW_ONLY=ON`
- `tools/usbliter8rw.py`: small pyusb client for the RW-only handler
- `tools/handler_emulator.py`: host-side Unicorn harness that executes the
  committed 174-byte handler without hardware
- `tools/ipsw_manifest.py`: stdlib-only BuildManifest reader with remote
  ZIP64 byte-range extraction
- `tools/t8027_port.py`: iPad8,x device table, target/base manifest resolver,
  fail-closed plan validator, and dry-run/apply hybrid-IPSW builder
- `tools/ibss_decrypt.py`: optional pyimg4-based target iBSS decrypt/decompress
  helper for Phase 2 key verification
- `tools/build_ibss_payload.sh`: reproducible external-tool chain for
  `iBSS.raw` -> `iBSS.patch` -> `iBSS.boot` -> `iBEC.im4p`
- `hybrid --rewrite-manifest`: selected-identity manifest rewrite that uses
  target paths, replaces target trustcache/root-hash companions, and
  recomputes the generated iBEC digest
- `firmware/usbliter8-t8027-rw-only.uf2`: 174B-handler build for Pico 2, 50,688 bytes
- `docs/T8027-Windows-Test-Guide.md`: Windows + Waveshare RP2350 USB-A test
  checklist (Zadig / libirecovery / pyusb, USB-C cabling, LED states)
- `docs/`: T8027 offsets, handler port notes, and virtual-DFU verification

## Not included

No Apple SecureROM dumps, IPSW extracts, iBSS/iBEC/kernelcache, SHSH2 blobs,
ECID/serial numbers, or Apple signing material are included.

## Build

Prebuilt UF2s are published on the
[releases page](https://github.com/lizhuoyuan9178/usbliter8-a12x-t8027/releases);
the tag workflow rebuilds all four boards and attaches the raw `.uf2` files.

To build locally, `build_t8027_rw.sh` needs `PICO_SDK_PATH` and
`arm-none-eabi-gcc`:

```sh
PICO_SDK_PATH=/path/to/pico-sdk PICO_BOARD=pico2 ./build_t8027_rw.sh
```

Supported `PICO_BOARD` values and their builds:

| `PICO_BOARD` | Board | UF2 size |
|---|---|---|
| `pico2` | Raspberry Pi Pico 2 | 50,688 B |
| `waveshare_rp2350_usb_a` | Waveshare RP2350 USB-A | 51,712 B |
| `waveshare_rp2350_zero` | Waveshare RP2350 Zero | 51,712 B |
| `pimoroni_tiny2350` | Pimoroni TINY2350 | 50,688 B |
| `pico` / `adafruit_feather_rp2040` | RP2040 boards | compiles, but RP2040 reliability is poor — use RP2350 |

Boards without a matching `boards/*.cmake` fall back to `unknown.cmake`
(GP12/GP13, no LED). Pin the USB pins and LED there before flashing.

The handler-only build scripts are under `usb_req_handler/`.

## Software verification

Run the artifact check and the host-side tests:

```sh
python3 tools/verify_artifacts.py
python3 -m unittest discover -s tests -v
```

The suite has 46 tests and covers the client protocol, committed handler hashes,
an AArch64 Unicorn emulation of the handler, a client-to-handler end-to-end path
for `CUSTOM_TEST` / `CUSTOM_READ` / `CUSTOM_WRITE`, regeneration of the
committed UF2 from the committed ELF, the iPad8,x manifest/plan resolver, key
checks, a synthetic hybrid-IPSW builder, and the real iPad8,5 iBSS key file.
The ELF-to-UF2 converter uses only the Python standard library.
A clean Ubuntu 22.04 rebuild with Pico SDK 2.2.0 and GCC 10.3.1 produces a
byte-identical UF2 with SHA-256
`925bbc125e5b35c446628afa9249b759baa557aee9dc1667f89b81b1322db0df`.
See `docs/BUILD_VERIFICATION.md` for the full record.

## Hardware test plan

For a Windows host with a Waveshare RP2350 USB-A and an iPad8,x, follow
[`docs/T8027-Windows-Test-Guide.md`](docs/T8027-Windows-Test-Guide.md). The
older [`docs/HARDWARE_TEST_PLAN.md`](docs/HARDWARE_TEST_PLAN.md) was written for
a bare Pico 2 and a device with a broken Volume Up button; use it only in that
configuration.

If you only want the PWND step — prove the exploit lands, nothing else — use
[`docs/PWND_ONLY.md`](docs/PWND_ONLY.md). It is the short runbook: power
sequencing, LED table, one-attempt retry rule, and how to confirm `PWND:[...]`
without Zadig.

## A12/A12X downgrade porting

The A12 reference downgrade chain, the A12X/T8027 gap table, and the
fail-closed port plan are documented in
[`docs/SURREALRA1N_T8027_PORT_PLAN.md`](docs/SURREALRA1N_T8027_PORT_PLAN.md).
It is an analysis and test plan, not a claim that iPadOS 17 is bootable on
A12X today. The offline Phase 0 resolver, validator and exact iPad8,5
17.7-to-26.7.3 component map are in
[`docs/PHASE0_TOOLING.md`](docs/PHASE0_TOOLING.md). The offline iOS 17
iBoot patch result is documented in
[`docs/PHASE2_IBOOT_PATCH.md`](docs/PHASE2_IBOOT_PATCH.md). The
manifest-safe hybrid option is documented in
[`docs/PHASE3_HYBRID_MANIFEST.md`](docs/PHASE3_HYBRID_MANIFEST.md).

## Host compatibility

This repository's host path has been exercised on macOS 13.7.8 (x86_64); it has
no macOS 14-only API dependency. The official tutorial's "macOS 14 or higher"
line is a host/tutorial requirement, mainly relevant to its Homebrew /
`irecovery` setup. See
[`docs/HOST_COMPATIBILITY.md`](docs/HOST_COMPATIBILITY.md) for the step-by-step
split and the recommended macOS 13 path.

## Verification boundary

The included UF2 was built and run against a packet-level RP2350 virtual DFU
model: 961 ACKs, `pwned=true`. That model does not emulate the T8027 target CPU,
so `CUSTOM_TEST` / `CUSTOM_READ` / `CUSTOM_WRITE` have not executed on real
hardware. Real PWND, DART bypass, and descriptor validation remain unverified.

## Attribution and license

This is a derivative of usbliter8 by Paradigm Shift:
https://github.com/prdgmshift/usbliter8

The upstream source shipped here has no LICENSE file. No new license is
asserted by this repository; all upstream rights remain with their authors.
Use only on devices you own and in compliance with applicable law.

## Warning

This is security research / boot-chain tooling. It can brick a device. No
warranty. Do not use it on a device you cannot afford to lose.
