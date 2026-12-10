# PWND-only run — iPad8,1 (A1980) + Waveshare RP2350-USB-A

Scope of this document: get the iPad into **PWND DFU** with the released firmware, and confirm it. No writes, no ramdisk work, nothing beyond SecureROM.

- Device: A1980 / iPad8,1 / CPID `0x8027` / iPadOS 26.7.3
- Board: Waveshare RP2350-USB-A, chip marking `RP2350A0A4`
- Firmware: `usbliter8-t8027-rw-only-waveshare_rp2350_usb_a.uf2`
- Size: 51,712 bytes
- SHA-256: `396a46f7b6b35fcaf3071715f209b827aeafe68bef3f620eb83ba213e735e16a`

Verify the file before flashing:

```powershell
Get-FileHash -Algorithm SHA256 .\usbliter8-t8027-rw-only-waveshare_rp2350_usb_a.uf2
```

## 0. Why iPad8,1 takes the same path as iPad8,5

The firmware reads the `CPID:` field out of the DFU serial string and dispatches on it:

```c
ctx->cpid = decode_usb_sn_cpid(serial);   // "CPID:8027" -> 0x8027
switch (cpid) { case 0x8027: config = &t8027_config; }
```

A1980 and the 12.9-inch both report `CPID 0x8027`, so both run the same `t8027_config` payload. The offsets it uses (`ov_start 0x19C02D60C`, `shc_base 0x19C018000`) are SecureROM SRAM addresses, and both models share the same T8027 bootrom. **iPadOS version and screen size are irrelevant to this step** — 26.7.3 is fine.

## 1. Flash the board

1. Hold **BOOTSEL**.
2. Connect the board's **USB-C** port to the PC. A `RP2350` mass-storage volume appears.
3. Copy the UF2 to that volume.
4. The board reboots by itself.

LED: amber with a 200 ms blink while booting, solid amber about 2 s after boot. Solid amber means **the board is ready and waiting** — it blocks there until a device shows up. It is not stuck.

## 2. Power sequencing

1. Power the board from its own **USB-C** port (PC or a 5 V charger). Leave the iPad unplugged.
2. Wait for solid amber (≈2 s after power-up).
3. Put the iPad into DFU **first**, with the iPad still unplugged (buttons work on this unit, so use the normal sequence: Volume Up → Volume Down → hold Power until the screen goes black → with Power still held, also hold Volume Down for 5 s → release Power, keep Volume Down for ~10 s).
4. Only then connect the iPad to the board's **USB-A** port with the USB-C to USB-A data cable.

Do not connect the iPad to the board's **USB-C** port — that one goes to the RP2350's native USB and is only for BOOTSEL flashing and power. It is not wired to GP12/GP13, so the exploit can never see the iPad through it.

Connecting a **booted** (non-DFU) iPad by mistake is not dangerous, but it wastes a power cycle: the serial has no `CPID:` field, the firmware fails immediately, and the LED goes red.

## 3. What the LED tells you

| Sequence | Meaning |
|---|---|
| amber blink, then solid amber | powered, waiting for a device |
| solid amber → **blue** | device found, serial read, `CPID` decoded, exploit running |
| blue → **green** | PWND succeeded |
| blue → **red** | descriptor read worked, exploit ran, but the device did not come back PWNED |
| solid amber forever with iPad connected | the host never saw a device at all |
| **red** right after plugging in, no blue | the serial had no usable `CPID` (iPad not in DFU, or the cable is not carrying data) |

The run itself takes roughly 0.7–1.2 s after the LED turns blue.

This firmware has **no serial console** (`stdio_usb` and `stdio_uart` are both compiled out), so the LED is the only board-side diagnostic you get. Please note the sequence and roughly how long each state lasted.

## 4. Confirm PWND from the PC

1. Unplug the iPad from the board.
2. Plug it into the PC.
3. Run:

```powershell
irecovery -q | Tee-Object .\after.txt
```

Expected:

```text
CPID: 8027
...
PWND:[...]
```

If libirecovery cannot open the device, you do **not** need Zadig just to read the serial. Open Device Manager, find the `Apple Mobile Device (DFU Mode)` entry, and read its **device instance path** — the USB serial is part of the path and it carries the same `CPID:` / `PWND:[` text:

```powershell
Get-PnpDevice -PresentOnly |
  Where-Object { $_.InstanceId -like '*VID_05AC&PID_1227*' } |
  Format-List InstanceId,Status,Class,FriendlyName
```

Zadig (WinUSB binding) is only required for `tools/usbliter8rw.py`, not for the PWND check.

## 5. Failure handling and the retry rule

The firmware runs in auto mode. On failure it sets red and spins there forever — **it will not retry on its own, and one power-up gives you exactly one attempt.**

To retry:

1. Unplug the board's **USB-C** power. This is the only way to reset it.
2. Leave the iPad in DFU (check the screen is still black).
3. Re-power the board, wait for solid amber, plug the iPad into USB-A again.

One retry, then stop and report. Do not power-cycle repeatedly.

If the LED never leaves solid amber while the iPad is connected: that is a cable / VBUS / connector problem, not firmware. In that case the board never enumerated anything.

If the LED goes red and the iPad has left DFU (Apple logo, or the "connect to computer" screen), the attempt disturbed the ROM — force-restart the iPad (Volume Up, Volume Down, hold Power until the logo appears) and re-enter DFU cleanly before the retry.

## 6. Optional read-only smoke test (only after green)

Only if the LED went green and `irecovery -q` shows `PWND:[...]`. This needs a repo checkout, because `tools/usbliter8rw.py` is not in the release zip:

```powershell
py -3 -m pip install pyusb
py -3 tools\usbliter8rw.py info
py -3 tools\usbliter8rw.py test
```

Expected for `test`:

```text
test:   b'usbliter8' (9 bytes)
```

PyUSB needs a `libusb-1.0.dll` matching your Python architecture (64-bit Python → 64-bit DLL), on `PATH` or next to `python.exe`. The WinUSB binding from Zadig is the backend it talks through.

One read-only check, only after `info` and `test` both pass:

```powershell
py -3 tools\usbliter8rw.py read 0x19C010000 16
```

**Do not run `write` in this phase.** A write is only meaningful after `CUSTOM_READ` and `CUSTOM_TEST` both work, and only to a scratch address read back first.

## 7. What to send back

Whatever the result:

- The exact LED sequence with rough timings (boot → amber → blue → green/red, and how long each held).
- `irecovery -q` output before and after (`before.txt`, `after.txt`), plus the device instance path if libirecovery could not open the device.
- Whether the iPad stayed in DFU after a red LED, or rebooted / showed the "connect to computer" screen.
- Whether a second board power-cycle changed anything.
- If it reached green: the exact output of `usbliter8rw.py info` and `test`.

## 8. One known unknown, stated plainly

The descriptor/heap-restore table (`resources/descriptors_t8027.h`) is still derived from the A12 (T8020) template. Its four heap-list pointer words (offsets `0x18` / `0x98` / `0x118` / `0x1d8`) were retargeted to `0x19c011728` by cross-referencing T8027 code, but they have **never been verified against a live T8027 SecureROM heap dump**.

If that table is wrong, the failure looks exactly like "blue, then red, no PWND". That is a known unknown in the port, not a cable problem — which is why the stop point matters more than the final colour.

## 9. Do not, in this phase

- Do not flash the pico2 UF2, and do not touch the 16.3 hybrid package.
- Do not remove R13; leave the board as shipped for the first run.
- Do not connect the iPad to the board's USB-C port.
- Do not run `write` commands.
- Do not build or load a custom ramdisk — that stage needs demote/boot support this release does not contain, and it is not part of this test.
