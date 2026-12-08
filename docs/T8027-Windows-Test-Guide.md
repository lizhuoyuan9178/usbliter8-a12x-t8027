# T8027 Windows + Waveshare RP2350-USB-A test guide

Target: iPad8,1 (A1980, 11-inch iPad Pro 2018), iPadOS 26.7.3, CPID 0x8027.
Board: Waveshare RP2350-USB-A (RP2350A0A4, A4 stepping).
Firmware: `usbliter8-t8027-rw-only-waveshare_rp2350_usb_a.uf2`
Size: 51,712 bytes
SHA-256: `396a46f7b6b35fcaf3071715f209b827aeafe68bef3f620eb83ba213e735e16a`

This session is **PWND + RW smoke test only**. It does not downgrade, does not
boot a ramdisk, and does not write target memory.

## 0. Before touching anything

- Back up the iPad. A failed tethered exploit normally just leaves it in DFU,
  but a restore is the fallback and erases the device.
- Confirm iPadOS 26.7.3 is still signed. Checked on 2026-12-07: `26.7.3 / 23H131`
  was still signed on ipsw.me, so a restore fallback exists. Re-check before
  starting: <https://api.ipsw.me/v4/device/iPad8,1?type=ipsw>.
- Do not flash the 16.3 hybrid IPSW from this repo. It is built for iPad8,5
  (12.9-inch) and will not work on iPad8,1.
- Do not remove R13 yet. It is an optional upstream suggestion; test the board
  as shipped first.
- This iPad is **USB-C**, not Lightning. Use a **USB-C male to USB-A male data
  cable**. Do not use a charge-only cable.
- Any **USB 2.0 data cable with two male plugs** (USB-C male on the iPad end,
  USB-A male on the board end) works, including one that shipped with a USB
  sound card or headset, as long as it really carries data. Quick test: if the
  sound card is recognised on a PC through that cable, the cable has D+/D-.
  The definitive test is step 2 below — if `irecovery -q` sees the iPad in DFU
  through that cable, it is good enough for the exploit too (both are USB 2.0).
- A cable with a **female** USB-A end (the OTG style used to plug a USB-A device
  into a phone) will not fit: the board's host port is also female.
- Why not USB-C to USB-C: the board has two ports. The **USB-A** port is the
  PIO USB host, hard-wired to GP12/GP13 — that is the one the exploit drives.
  The **Type-C** port goes to the RP2350's native USB and exists for BOOTSEL
  flashing (and optionally a serial console). It is not connected to GP12/GP13,
  so a C-to-C cable into it will never enumerate the iPad for the exploit.
- The upstream README says "do not use USB-C cables", but that warning is about
  cutting a cable and soldering it to GP12/GP13. You are using the board's
  finished USB-A host port, so a premade USB-C to USB-A data cable is the
  correct cable here. Do not cut it.

## 1. Flash the RP2350

1. Hold **BOOTSEL** on the board.
2. Connect the board's **USB-C** port to the PC. A `RP2350` mass-storage volume
   appears.
3. Copy `usbliter8-t8027-rw-only-waveshare_rp2350_usb_a.uf2` to that volume.
4. The board reboots automatically.

Expected LED (WS2812 on GP16):

| State | LED |
|---|---|
| booting | amber, 200 ms blink |
| idle (after ~2 s) | amber, solid |
| exploit running | blue, solid |
| success | green, solid |
| failure | red, solid |

If the LED never leaves boot, the UF2/board path is wrong. Re-flash once and
report the full chip marking (`RP2350A0A4`) and UF2 SHA-256.

## 2. Put the iPad in DFU and capture the "before" state

Buttons work on this unit, so use the standard DFU sequence:

1. Connect the iPad to the PC with a USB-C data cable (USB-C to USB-A, or
   USB-C to USB-C if the PC has a USB-C port).
2. Press and release **Volume Up**.
3. Press and release **Volume Down**.
4. Hold **Power** until the screen goes black.
5. While still holding **Power**, also hold **Volume Down** for 5 seconds. Then
   release **Power** but keep holding **Volume Down** for about 10 seconds.

The screen stays black. If you see the Apple logo, or the "connect to computer"
screen, you are in the wrong mode; start the sequence over.

If `irecovery -q` already shows `PWND:[...]`, the device is carrying state from
an earlier attempt. Force-restart it (Volume Up, Volume Down, hold Power until
the Apple logo appears), then re-enter DFU to get a clean baseline.

Confirm the PC sees the Apple DFU device:

```powershell
irecovery -q
```

Expected before the exploit:

```text
CPID: 8027
...
```

There must be **no** `PWND:[...]` line. Save this output:

```powershell
irecovery -q | Tee-Object .\before.txt
Get-PnpDevice -PresentOnly |
  Where-Object { $_.InstanceId -like '*VID_05AC&PID_1227*' } |
  Format-List InstanceId,Status,Class,FriendlyName |
  Out-String |
  Tee-Object .\dfu-device.txt
```

If `irecovery` cannot open the device, bind the DFU interface to WinUSB with
Zadig (Options -> List All Devices -> `Apple Mobile Device (DFU Mode)` ->
WinUSB -> Replace Driver). This replaces Apple's driver for that interface;
restore it later by uninstalling the device in Device Manager and rescanning.

## 3. Run the exploit

1. Keep the board powered through its **USB-C** port (PC or a 5 V charger) while
   the iPad is connected to the USB-A port.
2. Unplug the iPad from the PC.
3. Connect the iPad to the board's **USB-A host port** with the USB-C to USB-A
   cable. Do not connect the iPad to the board's USB-C port; that is the
   device/flashing port.
4. The board supplies VBUS itself through the UF4528 load switch. Do not inject
   5 V and do not rewire GP12/GP13; the USB-A port is already wired to them.
5. Wait 2-3 seconds. The LED should go blue, then green (success) or red
   (failure). The exploit itself takes about 0.7-1.2 seconds.

If the LED goes red, unplug the iPad, put it back into DFU, and retry once with
the board on a 5 V charger rather than PC power. Timing and cable quality matter.

If the board's USB-A host port never sees the iPad at all, R13 removal is the
upstream fallback for this board. Do not do it before the first run.

## 4. Read the "after" state

1. Unplug the iPad from the board.
2. Plug it back into the PC.
3. Run:

```powershell
irecovery -q | Tee-Object .\after.txt
```

Expected:

```text
CPID: 8027
...
PWND:[usbliter8]
```

If the driver binding was lost after re-enumeration, bind the DFU interface to
WinUSB again with Zadig and rerun `irecovery -q`.

At this point the iPad is in PWND DFU. It will not boot until it is force
restarted.

## 5. RW smoke test

Run these from a repo checkout (the Release zip only contains the UF2s,
`SHA256SUMS.txt` and `BUILD-REPORT.md`; `tools/usbliter8rw.py` comes from the
repo). Install PyUSB on the PC:

```powershell
py -3 -m pip install pyusb
```

PyUSB needs a `libusb-1.0.dll` that matches your Python architecture (64-bit
Python -> 64-bit DLL). Put it in `PATH` or next to `python.exe`. Zadig's WinUSB
driver is the backend it talks through.

With the iPad still in PWND DFU and connected to the PC:

```powershell
py -3 tools\usbliter8rw.py info
py -3 tools\usbliter8rw.py test
```

Expected:

```text
test:   b'usbliter8' (9 bytes)
```

One read-only check, only after `info` and `test` both pass:

```powershell
py -3 tools\usbliter8rw.py read 0x19C010000 16
```

If the read returns a short count or the device resets, stop and report it; do
not try a different address.

Do **not** run `write` in this session. A write is only meaningful after
`CUSTOM_READ` and `CUSTOM_TEST` both work, and only to a scratch address you
have read back first.

## 6. Capture for the report

Please send back:

- UF2 filename and SHA-256.
- Board model and full chip marking.
- `before.txt` and `after.txt` (`irecovery -q` output).
- `dfu-device.txt` (Windows device/driver state).
- LED sequence observed (amber blink -> amber solid -> blue -> green/red).
- Exact output of `usbliter8rw.py test`.
- If it fails: the exact line/string where it stops, whether the LED was red,
  and whether `CUSTOM_TEST` still answers `b'usbliter8'` afterwards.
- A PowerShell transcript of the session:

```powershell
Start-Transcript -Path .\t8027-session.txt
# run the commands above
Stop-Transcript
```

## 7. Failure branches

| Symptom | First check |
|---|---|
| LED off / never leaves boot | check USB-C power, then wrong UF2/board, re-flash |
| LED stays blue | exploit hung or USB timing; capture and retry once |
| LED red | DFU state, cable, retry once, capture UF2 SHA and LED |
| LED green but no PWND on PC | confirm iPad still in DFU; then WinUSB binding, rebind with Zadig |
| PWND present, `CUSTOM_TEST` fails | handler/jump issue, capture exact error, do not write |
| iPad reboots to normal | exploit did not hold, capture the last serial string |

## 8. Rollback

- Force-restart the iPad: Volume Up, Volume Down, hold Power until the Apple
  logo appears. It should boot normally.
- If it stays in DFU, restore with Apple Devices/iTunes. That erases the device.
- To restore the Apple DFU driver on Windows: Device Manager -> uninstall
  `Apple Mobile Device (DFU Mode)` -> scan for hardware changes, or reinstall
  Apple Devices.

## 9. Notes

- iPadOS version does not affect the PWND step: the exploit dispatches on
  CPID 0x8027 in DFU/SecureROM. No ramdisk is needed for this test.
- The current release is exploit-only. It does not embed iBSS and cannot boot
  the iPad by itself.
- The 16.3 hybrid package is iPad8,5-only. Do not flash it on iPad8,1.
- `RP2350A0A4` is the A4 stepping. Raspberry Pi's PCN says A4 is supported by
  Pico SDK 2.1 and later, so SDK 2.2.0 is fine, and A4 is a drop-in for A2. This
  specific board has not been tested yet.
- Upstream's "do not use USB-C cables" note is for soldering a cable directly to
  GP12/GP13. With the finished USB-A host port, a premade USB-C to USB-A data
  cable is correct. A USB-C to USB-C cable is not: the board's Type-C port is
  the native-USB flashing port, not the PIO host. Do not chain a C-to-C cable
  through a passive C-female-to-A-male adapter either; use a straight C-to-A
  cable.
