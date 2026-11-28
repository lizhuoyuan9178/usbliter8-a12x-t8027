# Build verification (software-only)

Date: 2026-11-28

This record covers the no-hardware checks that can be reproduced on a Linux
host. It is not a real-device test.

## Environment

- Ubuntu 22.04.5 LTS
- `gcc-arm-none-eabi` 10.3.1 (`15:10.3-2021.07-4`)
- `libnewlib-arm-none-eabi` 3.3.0
- Pico SDK `2.2.0` (`a1438df`)
- Python 3.12, `unicorn` 2.1.4

## Firmware rebuild

Command, from a clean clone of this repository:

```sh
PICO_SDK_PATH=/path/to/pico-sdk PICO_BOARD=pico2 ./build_t8027_rw.sh build-ci
```

Result:

- output: `build-ci/usbliter8-t8027-rw-only.uf2`
- size: 50,688 bytes
- blocks: 99
- SHA-256: `6ec46df40c69a97bf15f2b4d807cec1ce429e493a2ac397906cb8ecee2111df7`

The SHA-256 is byte-identical to `firmware/usbliter8-t8027-rw-only.uf2`
already in the repository.

The checked-in `firmware/usbliter8-rw-only.elf` is a reference ELF built with
the earlier macOS toolchain. Its bytes are not expected to be identical across
toolchains; the UF2 is the canonical flashing artifact.

## Handler checks

`python3 tools/verify_artifacts.py` confirms:

- `resources/handler_t8027_rw.h` is 174 bytes with SHA-256
  `a1ecdebff8ca99137a49460deaf6ea894683864f00bae2772e693bf665c571a9`
- `resources/handler_t8027.h` is the 116-byte legacy handler
- the UF2 matches the hash above and embeds the 174-byte handler exactly once

## Handler emulation

`python3 -m unittest discover -s tests -v` runs the AArch64 handler in
Unicorn and checks:

- `CUSTOM_TEST` returns the 9-byte `usbliter8` string
- `CUSTOM_READ` returns a `0x1_9C02D600`-style T8027 pointer
- `CUSTOM_WRITE` copies bytes to the target address
- the `wValue=0xffff/wIndex=0xffff` legacy setter is ignored
- zero-length writes return without copying
- unknown requests tail-branch to `HANDLE_USB_REQ`
- the `usbliter8rw.py` client drives the emulated handler end-to-end for
  `CUSTOM_TEST`, `CUSTOM_READ`, and `CUSTOM_WRITE`

This emulates the handler's instruction-level behavior. It does not emulate
the USB stack, the T8027 target CPU, or DART. Those remain hardware tests.

## What this does not prove

- The T8027 `descriptors_t8027.h` table is still byte-identical to the A12
  `descriptors_t8020.h` template. `tools/verify_artifacts.py` reports this as a
  warning; real PWND has not been observed.
- `JUMP_STATE` / `MAIN_TASK_STACK_LR`-style offsets are not validated by the
  emulator.
- No real USB timing, DFU state transition, or DART bypass is exercised.
- The UF2 has not been flashed to an RP2350 or connected to an iPad.
