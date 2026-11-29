# Phase 0 tooling: iPad8,5 / T8027

This is the offline, no-device-write part of the A12X/T8027 port. It does not
flash, restore, or modify an iPad. It resolves real Apple `BuildManifest.plist`
files and emits an explicit, fail-closed copy plan.

## Locked target

```
Product:   iPad8,5
Marketing: iPad Pro 12.9-inch (2018), Wi-Fi
User unit: 12.9-inch, 256GB, Wi-Fi
Board:     J320AP
SoC:       T8027 / A12X
CPID:      0x8027
BDID:      0x08
```

The other seven iPad8 identities are in `tools/t8027_port.py`; board IDs are
from the real manifests, not guessed from the marketing name.

## Real manifests exercised

Both were fetched by byte-range extraction from Apple's CDN, not downloaded
as full IPSWs:

| Role | Version | Build | Identity |
| --- | --- | --- | --- |
| target | iPadOS 17.7 | 21H16 | index 4, `Customer Erase Install (IPSW)` |
| base | iPadOS 26.7.3 | 23H131 | index 4, `Customer Erase Install (IPSW)` |

Target URL:

```
https://updates.cdn-apple.com/2024FallFCS/fullrestores/062-79132/
085EBCE2-A518-4CF1-A7D1-2B4A5BAD8E80/
iPad_Pro_A12X_A12Z_17.7_21H16_Restore.ipsw
```

Base URL:

```
https://updates.cdn-apple.com/2026FallFCS/27690fbe-2dd2-460f-a083-7c910d6e6360/
iPad_Pro_A12X_26.7.3_23H131_Restore.ipsw
```

The real 17.7 iPad8,5 paths include:

```
iBSS:                 Firmware/dfu/iBSS.j320.RELEASE.im4p
iBEC:                 Firmware/dfu/iBEC.j320.RELEASE.im4p
DeviceTree:           Firmware/all_flash/DeviceTree.j320ap.im4p
KernelCache:          kernelcache.release.ipad8
RestoreRamDisk:       044-18235-018.dmg
OS (root filesystem): 044-18018-018.dmg
Cryptex1,AppOS:       044-18038-018.dmg
Cryptex1,SystemOS:    044-17683-018.dmg
SEP:                  Firmware/all_flash/sep-firmware.j320.RELEASE.im4p
AOP:                  Firmware/AOP/aopfw-ipad8aop.RELEASE.im4p
GFX:                  Firmware/agx/armfw_g11g.im4p
ANE:                  Firmware/ane/h11_ane_fw_pontus.im4p
ISP:                  Firmware/isp_bni/adc-petra-j3x.im4p
AVE:                  Firmware/ave/AppleAVE2FW_H11G.im4p
SIO:                  Firmware/SmartIOFirmware_ASCv2.im4p
Multitouch:           Firmware/J320_Multitouch.im4p
```

The 26.7.3 base has the same component keys but newer filenames for rootfs,
cryptex and ramdisk, e.g. `141-96216-017.dmg.aea`,
`141-72804-030.dmg`, `141-96200-017.dmg.aea`, and
`141-71962-030.dmg`.

## Commands

```sh
# Print the device table.
python3 tools/t8027_port.py devices

# Resolve the real target + base manifests. No full IPSW is downloaded.
python3 tools/t8027_port.py resolve \
  --product iPad8,5 \
  --target 'https://updates.cdn-apple.com/2024FallFCS/fullrestores/062-79132/085EBCE2-A518-4CF1-A7D1-2B4A5BAD8E80/iPad_Pro_A12X_A12Z_17.7_21H16_Restore.ipsw' \
  --base 'https://updates.cdn-apple.com/2026FallFCS/27690fbe-2dd2-460f-a083-7c910d6e6360/iPad_Pro_A12X_26.7.3_23H131_Restore.ipsw' \
  --keys-dir keys \
  --out /tmp/ipad8_5_17.7_to_26.7.3.plan.json

# Validate the plan. Without local IPSWs this checks internal consistency.
python3 tools/t8027_port.py validate \
  --plan /tmp/ipad8_5_17.7_to_26.7.3.plan.json

# With local IPSWs, also verify every source and destination ZIP entry exists.
python3 tools/t8027_port.py validate \
  --plan /tmp/ipad8_5_17.7_to_26.7.3.plan.json \
  --target-ipsw /path/to/iPad_Pro_A12X_A12Z_17.7_21H16_Restore.ipsw \
  --base-ipsw /path/to/iPad_Pro_A12X_26.7.3_23H131_Restore.ipsw
```

## iBSS key verification

`keys/iPad8,5.txt` contains the public Apple Wiki iBSS key for build 21H16
(iPadOS 17.7), line format `<32-hex IV><64-hex key>`:

```
ibss-17.7: 6be5...e8b26
```

The target iBSS was extracted from the 17.7 IPSW by range request
(`Firmware/dfu/iBSS.j320.RELEASE.im4p`, 1,535,370 bytes):

```sh
python3 tools/ipsw_manifest.py extract-entry \
  --source 'https://updates.cdn-apple.com/2024FallFCS/fullrestores/062-79132/085EBCE2-A518-4CF1-A7D1-2B4A5BAD8E80/iPad_Pro_A12X_A12Z_17.7_21H16_Restore.ipsw' \
  --entry 'Firmware/dfu/iBSS.j320.RELEASE.im4p' \
  --output /tmp/iBSS.j320.17.7.im4p
```

Then it was decrypted with `pyimg4` and decompressed from LZFSE:

- decrypted payload: 2,315,496 bytes
- head: `0000009000000091c1170058a9eb0094`
- SHA-256: `a853cde8a90a4db781ed5e83532412b846042ccaf1888714f4f23a3073a05858`

This verifies that the key is the correct 17.7 production iBSS key. It does
**not** mean the iBSS was patched or boot-tested. The optional helper is:

```sh
python3 -m venv /tmp/pyimg4-venv
/tmp/pyimg4-venv/bin/pip install pyimg4
/tmp/pyimg4-venv/bin/python tools/ibss_decrypt.py \
  --im4p /tmp/iBSS.j320.17.7.im4p \
  --key-file keys/iPad8,5.txt \
  --version 17.7 \
  --output /tmp/iBSS.j320.17.7.macho
```

The helper is not part of the stdlib-only CI suite; `tools/ipsw_manifest.py`
and `tools/t8027_port.py` are.

The hybrid builder defaults to byte-level substitution. `--rewrite-manifest`
makes it manifest-aware for the selected identity; it is still not a signer or
a device restore:

```sh
# Dry run: print every copy operation; writes nothing.
python3 tools/t8027_port.py hybrid \
  --plan /tmp/ipad8_5_17.7_to_26.7.3.plan.json \
  --target-ipsw /path/to/17.7.ipsw \
  --base-ipsw /path/to/26.7.3.ipsw \
  --out /tmp/hybrid.ipsw \
  --ibec /path/to/boot-payload/iBEC.im4p \
  --rewrite-manifest \
  --dry-run

# Apply after the boot payload exists; this can write a large IPSW.
python3 tools/t8027_port.py hybrid ... --out /tmp/hybrid.ipsw \
  --ibec /path/to/boot-payload/iBEC.im4p --rewrite-manifest
```

`tools/ipsw_manifest.py` is the stdlib-only BuildManifest reader behind this.
It supports remote ZIP64 range reads, local `.ipsw`/`.zip`, and raw
`.plist` files.

## What the plan contains

- target iBSS -> external decrypt/patch payload (`iBSS.patch`, `iBSS.boot`);
- patched target iBSS -> base iBEC slot;
- target DeviceTree, kernel, rootfs, both cryptex volumes, ramdisk, AOP, GFX,
  ANE, ISP, AVE, SIO and Multitouch -> target paths when
  `--rewrite-manifest` is used (base paths in the default mode);
- target trustcaches and volume hashes (`StaticTrustCache`,
  `RestoreTrustCache`, `Ap,SystemVolumeCanonicalMetadata`, `SystemVolume`,
  each Cryptex trustcache/root hash) are replaced with the target versions;
- base SEP / RestoreSEP / LLB / iBoot kept, never replaced by target files;
- cellular models also keep base baseband firmware, but iPad8,5 is Wi-Fi only;
- all rootfs/ramdisk/cryptex companion hashes are target-owned and checked as
  required components before a plan is emitted;
- a key check for `keys/iPad8,5.txt` and `ibss-17.7`.

The plan does **not** claim that this hybrid will boot. It only proves that
the copy set is explicit and that missing data fails before a device is touched.

## Known blockers after Phase 0

1. **Patching is now done offline.** The 17.7 key decrypts, an iOS 17-aware
   patcher produced `iBSS.patch`/`iBSS.boot`/`iBEC.im4p`; see
   `docs/PHASE2_IBOOT_PATCH.md`. Nothing has been sent to a T8027, so Recovery
   is still unverified.
2. **SEP mismatch is unresolved.** The current plan keeps the latest 26.7.3
   SEP while restoring a 17.7 rootfs. `--latest-sep` compatibility has to be
   tested; a SEP boot loop is a likely failure.
3. **Rootfs container mismatch is now handled at the manifest layer.**
   `--rewrite-manifest` writes 17.7's plain `.dmg` at its target path and
   replaces the selected identity's `Info.Path`/`Digest`; it does not write
   target bytes into an `.aea` slot. This still needs a full local IPSW test.
4. **Hybrid writer is not signature-aware.** `--rewrite-manifest` rewrites
   the selected identity's component entries and the generated iBEC digest;
   it does not patch kernels, decrypt rootfs, sign, or personalize an IM4M.
5. **No hardware validation.** PWND, `CUSTOM_BOOT`, iBSS -> Recovery, DART,
   USB timing and the 512-byte descriptor are still unverified on T8027.

## Test coverage

`tests/test_t8027_port.py` covers the eight-model table, unique board IDs,
iPad8,5 selection, Erase-vs-Upgrade identity selection, local zip manifest
reading, board/chip/target mismatch rejection, missing-component rejection,
key lookup, and plan validation.

Current suite: `python3 -m unittest discover -s tests -v` -> 46 tests passing.
