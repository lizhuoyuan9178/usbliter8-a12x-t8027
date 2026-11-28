# Build verification (software-only)

Date: 2026-11-28

This record covers the no-hardware checks that can be reproduced on a Linux
host. It is not a real-device test.

## Environment

- Ubuntu 22.04.5 LTS
- `gcc-arm-none-eabi` 10.3.1 (`15:10.3-2021.07-4`)
- `libnewlib-arm-none-eabi` 3.3.0
- Pico SDK `2.2.0` (`a1438df`)
- Python 3.12, `unicorn` 2.1.4 (the ELF-to-UF2 converter uses only stdlib)

## Firmware rebuild

Command, from a clean clone of this repository:

```sh
PICO_SDK_PATH=/path/to/pico-sdk PICO_BOARD=pico2 ./build_t8027_rw.sh build-ci
```

Result:

- output: `build-ci/usbliter8-t8027-rw-only.uf2`
- size: 50,688 bytes
- blocks: 99
- SHA-256: `925bbc125e5b35c446628afa9249b759baa557aee9dc1667f89b81b1322db0df`

The SHA-256 is byte-identical to `firmware/usbliter8-t8027-rw-only.uf2`
already in the repository.

The checked-in `firmware/usbliter8-rw-only.elf` is the latest Linux reference
build (692,332 bytes, SHA-256 `f23db004...6d00c0b`). Its bytes are not expected
to be identical across toolchains; the UF2 is the canonical flashing artifact.

## CI result

The GitHub Actions `verify` workflow now passes both jobs on `ubuntu-22.04`:

- `host-tests`: artifact check + 28 host tests
- `firmware-build`: Pico SDK 2.2.0 checkout, ARM GCC build, UF2 size/hash check

The earlier `firmware-build` failure was `ModuleNotFoundError: No module named
'elftools'` in `tools/elf_to_uf2.py`. The converter now has a standard-library
ELF32/ELF64 parser and a regression test that regenerates the committed UF2.

## Handler checks

`python3 tools/verify_artifacts.py` confirms:

- `firmware/usbliter8-rw-only.elf` matches its documented size/hash and contains
  the 174-byte handler exactly once at ELF offset 25,889
- `resources/handler_t8027_rw.h` is 174 bytes with SHA-256
  `a1ecdebff8ca99137a49460deaf6ea894683864f00bae2772e693bf665c571a9`
- `resources/handler_t8027.h` is the 116-byte legacy handler
- the UF2 matches the hash above, carries RP2350 family ID `0xE48BFF59` in
  every block, has a contiguous block address map, and embeds the 174-byte
  handler exactly once at payload offset 21,793
- the four T8027 heap pointer words in the descriptor template are
  `0x19c011728`, and no byte outside those pointer words differs from the
  A12 template

## Virtual DFU smoke test (after descriptor pointer fix)

The rebuilt UF2 was run against the packet-level T8027 virtual DFU model:

```sh
EXPECTED_ACKS=961 npx tsx demo/t8027_virtual_dfu.ts \
  build-ci/usbliter8-t8027-rw-only.uf2 329000000 140000000
```

Result:

- `pwned=true`
- `pwnedAt=356748181` cycles
- `crazyAcks=961`
- `setupRequests=6`
- final PID sequence `a5,a5,a5,a5`

This confirms the four retargeted descriptor pointer words did not break the
packet-level exploit flow in the model. It still does not prove that the
SecureROM heap layout is correct on a real T8027.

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

- The T8027 `descriptors_t8027.h` table is derived from the A12
  `descriptors_t8020.h` template. Four heap-list pointer words are retargeted
  to `0x19c011728` from T8027 code cross-references; the rest of the layout
  remains unverified. `tools/verify_artifacts.py` reports this as a warning;
  real PWND has not been observed.
- `JUMP_STATE` / `MAIN_TASK_STACK_LR`-style offsets are not validated by the
  emulator.
- No real USB timing, DFU state transition, or DART bypass is exercised.
- The UF2 has not been flashed to an RP2350 or connected to an iPad.
