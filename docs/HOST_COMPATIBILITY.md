# Host OS compatibility

Last checked: 2026-11-28 on the actual build Mac.

## This repository's host-side requirements

The repository does **not** call a macOS 14-only API. The host-side pieces are:

- copying a UF2 file to the RP2350 mass-storage volume;
- Python tools (`tools/usbliter8rw.py`, `tools/verify_artifacts.py`,
  `tools/elf_to_uf2.py`, tests);
- optionally rebuilding the USB request handler with Apple `clang` and the
  Xcode command line tools.

The current Mac is:

```text
macOS 13.7.8 (22H730), x86_64
Apple clang 14.0.3
Python 3.14.7
pyusb 1.3.1 (imports successfully)
```

So the repository's test/build path has been exercised on macOS 13, not 14.

## Where the official "macOS 14 or higher" line comes from

The public usbliter8 tutorial lists a "Macbook running macOS 14 or higher" in
its requirements. That is a **host/tutorial requirement**, not something the
RP2350 firmware or the T8027 exploit checks at runtime. In practice the step
that can depend on the host OS version is the tutorial's Homebrew /
`libirecovery` / `libimobiledevice` setup, or a prebuilt tool that only ships a
newer macOS binary.

Useful split:

| Step | Needs macOS 14? | Notes |
|---|---|---|
| Flash UF2 by copying to the RP2350 volume | No | Any macOS that mounts the RP2350 drive |
| Run the exploit on the RP2350 | No | The firmware runs on the board, not macOS |
| `tools/usbliter8rw.py` over pyusb | No | pyusb 1.3.1 imports on macOS 13.7.8; a device is still required |
| Rebuild handler with `clang`/CLT | No | Apple clang 14 on macOS 13 works |
| Build firmware with Pico SDK/ARM GCC | No | Build on the Ubuntu VM if the Mac toolchain is inconvenient |
| Official tutorial's Homebrew + irecovery steps | Possibly | This is the likely source of the macOS 14 recommendation |

## Recommended path on this Mac

1. Build the firmware on the Ubuntu VM (already done and CI-verified).
2. Copy `firmware/usbliter8-t8027-rw-only.uf2` to the RP2350 volume on macOS 13.
3. Do the exploit with the board; macOS is only providing power/flashing.
4. For PWND/RW checks, use `tools/usbliter8rw.py` with pyusb; no macOS 14
   dependency is present in this repository.

If you want to follow the official tutorial literally, use a macOS 14+ machine
or build the Homebrew dependencies from source. Do not upgrade the Mac just for
this tool unless you also want the official tutorial's exact environment.
