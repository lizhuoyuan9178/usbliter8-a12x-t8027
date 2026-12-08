# T8027 hardware test plan

> **Outdated for the Waveshare RP2350-USB-A + iPad8,1 test.** This plan was
> written for a bare Pico 2 and the author's iPad, whose Volume Up button is
> broken. For the Windows + Waveshare test, use
> [`T8027-Windows-Test-Guide.md`](T8027-Windows-Test-Guide.md). That guide uses
> the board's USB-A host port, a USB-C to USB-A cable, and the standard
> Volume Up / Volume Down / Power DFU sequence.

This plan is for the first real-device run after the iPad Pro 2018 and the
RP2350 board are available. It is deliberately ordered so that a failure is
diagnosed before any RW command is sent.

## 0. Before connecting anything

- Confirm the iPad has a current backup. A failed tethered exploit can leave
  the device in DFU and may require a restore.
- Confirm the RP2350 board is the one the UF2 was built for. The default build
  is `PICO_BOARD=pico2`; a Waveshare/USB-A board needs its own board define and
  a rebuilt UF2.
- Confirm the Pico's USB host pins are wired to the iPad: D+ / D- to GPIO12 /
  GPIO13, plus GND. Do not connect VBUS to the iPad.
- Keep the iPad's volume-up button out of the DFU sequence: it is broken on
  this device. Use the power + volume-down sequence described by
  theapplewiki for iPad Pro 2018.

## 1. Flash and boot the RP2350

1. Hold BOOTSEL while plugging the Pico into the computer.
2. Copy `firmware/usbliter8-t8027-rw-only.uf2` to the `RP2350` mass-storage
   volume.
3. The board reboots. Expected LED sequence: slow blink (boot), breathing
   (idle), fast blink (exploit running).
4. Do not connect the iPad yet.

If the LED never leaves slow blink, the UF2/bootrom path is wrong; stop and
capture the board model and UF2 hash.

## 2. Put the iPad in DFU

Use the power + volume-down sequence. Confirm the host computer sees an Apple
DFU device before moving the cable. Then unplug the iPad from the computer and
plug it into the RP2350 USB-A host port.

## 3. First observable milestone: PWND

Expected on the host computer after the exploit:

```text
PWND:[usbliter8]
```

in the USB serial-number string, with the LED going solid.

If PWND does not appear:

1. Re-check D+/D- polarity and that the iPad is really in DFU.
2. Re-flash and retry once; the exploit is timing-sensitive.
3. If it still fails, capture:
   - RP2350 board model and UF2 SHA-256
   - iPad model / iPadOS version
   - exact DFU entry sequence
   - LED pattern and host USB descriptor output
4. The first software suspect is the descriptor restore block. This build
   retargets four heap-list pointers to `0x19c011728`; the rest of the block is
   still the A12 template. A post-descriptor-restore crash points here.
5. The second suspect is `JUMP_STATE` / `MAIN_TASK_STACK_LR`, which remain
   inferred values.

## 4. Only after PWND: RW protocol smoke test

Connect the iPad back to the host computer while it is still in the PWND state,
then run:

```sh
python3 tools/usbliter8rw.py info
python3 tools/usbliter8rw.py test
```

Expected: `CUSTOM_TEST` returns the `usbliter8` string. Do not write to an
arbitrary address until `CUSTOM_READ` and `CUSTOM_TEST` both succeed.

For a first write test, use a scratch address that was read back first; never
write to a boot-critical region. Keep the address and value in the test log.

## 5. What counts as success

- PWND observed on real hardware.
- `CUSTOM_TEST` returns the expected string.
- One read and one write to a harmless scratch address complete without a
  device reset.
- The device can still boot after a power cycle.

PWND alone is not a jailbreak and does not prove the RW handler is safe. If any
step resets the device, stop and preserve the log rather than retrying writes.

## 6. Rollback

The exploit is tethered: power-cycle the iPad and it returns to normal boot.
If the device is stuck in DFU, restore it with Finder/iTunes. A restore erases
the device; that is why the backup in step 0 is mandatory.
