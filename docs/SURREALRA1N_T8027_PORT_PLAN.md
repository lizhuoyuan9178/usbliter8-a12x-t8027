# Surrealra1n A12 chain vs T8027/A12X

Last updated: 2026-11-29

This document is a **porting analysis**, not a promise that an iPad Pro 2018
(iPad8,x / T8027) can be downgraded today. The A12 path below is what
Surrealra1n actually implements; the A12X column lists what is missing in this
repository and in the public tooling.

Reference source: `pwnerblu/surrealra1n` `surrealra1n.sh`, snapshot 2026-11-18.
The upstream script is explicitly experimental for iOS 17.

## Short answer

- Surrealra1n does **not** jailbreak by itself. It performs a **tethered
  downgrade**. After the downgrade, a separate jailbreak (Dopamine/TrollStore)
  is installed.
- Its current A12 map covers `iPhone11,x`, `iPhone12,x` and `iPad11,1..4`
  (iPad mini 5 / iPad Air 3). It does **not** cover `iPad8,x` (iPad Pro 2018,
  A12X/T8027), and the iPad 8 (iPad11,6) is not in the current map either.
- Even the A12 iOS 17 path is marked "really experimental": activation can fail
  and baseband can break. The jailbreak chain may be mature; the downgrade
  chain is not.
- For T8027, the missing work is not one patch. It spans five layers: pwn
  handler, boot chain, device/keys mapping, hybrid restore + SEP/activation,
  and only then the jailbreak install.

## The A12 reference chain (T8020 / T8030)

The script's entry point is `do_tethered_restore_a12_a13`. The actual stages:

### Stage 0 - identify and prepare

- Device must be A12/A13 (`iPhone11*`, `iPhone12*`, `iPad11*`).
- Select a **target IPSW** (iOS 14/15/16/17) and a **latest signed base IPSW**.
- The script downloads the target and latest base, then builds
  `restorefiles/<identifier>/<version>/custom.ipsw`.
- Device is put into DFU. The RP2350/Pico running usbliter8 is connected and
  the device is pwned manually. `pwn_device` only verifies `PWND` in
  `irecovery -q`; it does not pwn A12 itself with gaster.

### Stage 1 - decrypt and patch the target iBSS

From the target IPSW:

```text
Firmware/dfu/iBSS.<board>.RELEASE.im4p
```

The key is read from `keys/<identifier>.txt` as `ibss-<version>: ...`, then:

```text
img4 -i iBSS... -o iBSS.raw -k <ibss-key>
```

The patch tool depends on the target version:

| Target | iBSS patcher | Notes |
|---|---|---|
| iOS 14.0 special / 14.x | `iBoot64Patcher2` | iOS 14.0 has an extra 18A373 iBSS workaround |
| iOS 15 | `iBootPatch` | raw iBSS patch |
| iOS 16 / 17 | `iBootPatch` | same entry point as 15 |
| Any of the above | `iBootpatch2` | makes the raw boot payload `iBSS.boot` |

Outputs:

- `boot/<identifier>/iBSS.patch` - patched iBSS used to enter Recovery.
- `boot/<identifier>/<version>/iBSS.boot` - raw payload used after restore for
  tethered boot.
- The same `iBSS.patch` is inserted into the custom IPSW as **iBEC**:
  `img4 -i iBSS.patch -o custom/Firmware/dfu/iBEC... -A -T ibec`.
  This is why a patched iBSS is enough to bypass the normal iBEC signature
  check during restore.

`usbliter8ctl boot boot/<identifier>/iBSS.patch` sends the patched iBSS through
the PWND DFU device; the device should appear as Recovery (`irecovery -q`
shows `MODE: Recovery`).

### Stage 2 - build the hybrid custom IPSW

The script starts from the **latest signed base** (`tmp2`) and replaces the
target-version pieces (`tmp1`). The important replacements are:

- root filesystem DMG (`fs_dmg`) and its `.root_hash` / `.mtree`;
- Cryptex1 OS and app DMGs, their trustcaches and root hashes;
- restore ramdisk DMG and its trustcache;
- target `DeviceTree.<board>.im4p` (and, for iOS 17, a patched DeviceTree);
- target `kernelcache.release.*` (patched with `Kernel64Patcher3`);
- target AOP, GFX, ANE, ISP, AVE, IOFW, MTFW (and iPhone-only Callan,
  WirelessPower, haptic assets where applicable).

The BuildManifest's `KernelCache` path is rewritten to the latest-base
`KERNEL2` name; for iOS 17 the `RestoreDeviceTree` path is rewritten to
`Firmware/all_flash/DeviceTree.im4p`. A per-device `IDENTITY` index selects the
correct `BuildIdentities` entry.

Kernel / DeviceTree / ramdisk patches:

- `Kernel64Patcher3`:
  - iOS 16: `-we -d` (Cryptex1 validation patch)
  - iOS 17: `-we -i -ue -d`
  - iOS 14/15: `-b` / `-we` variants
- iOS 17 DeviceTree: `dtpatch.py` (patch_dt2.py) then `img4 -T dtre`; the
  original DeviceTree is also re-packed as `rdtr` after replacing
  `content-protect` with `content-protecV`.
- Restore ramdisk:
  - `asr64_patcher` on `/usr/sbin/asr`;
  - `libimg4_patcher` (or `Kernel64Patcher3 -li`) on `libimg4.dylib`;
  - `restoredpatcher` on `restored_external` (Cryptex1 install validation);
  - append patched binaries to the ramdisk trustcache.
- Pack with `zip -0` to avoid compressing already-compressed DMGs.

This is the core trick: **latest signed base hardware/SEP components + target
rootfs/cryptex/kernel/DeviceTree + patched restore binaries**.

### Stage 3 - restore

For iOS 16/17:

```text
idevicerestore -ey restorefiles/<identifier>/<version>/custom.ipsw
```

The A12 script does **not** fetch SHSH for this branch. The latest base is still
signed; the custom rootfs/cryptex are protected by the patched restore
ramdisk and trustcache.

For iOS 14/15:

```text
tsschecker -d <identifier> -s -e <ECID> -i <latest-version> \
  --save-path shsh --apnonce <APNonce> -b
futurerestore -t shsh/<...>.shsh2 \
  --latest-sep --latest-baseband \
  restorefiles/<identifier>/<version>/custom.ipsw
```

Wi-Fi-only iPads use `--no-baseband`; cellular models use
`--latest-baseband`.

### Stage 4 - first boot / tethered boot

After restore:

```text
usbliter8ctl boot boot/<identifier>/<version>/iBSS.boot
```

This is a **tethered** boot. The device must be re-pwned through the RP2350 on
every cold boot; it cannot boot the downgraded system on its own.

### Stage 5 - jailbreak

Surrealra1n ends at a booted downgraded system. It does not install a
jailbreak. The user then installs TrollStore (if the target version supports
it) and Dopamine. Dopamine is the mature rootless jailbreak for the relevant
iOS/iPadOS versions.

For iOS 17 the upstream script warns:

- "iOS 17.x support is really experimental";
- the device may be unable to activate;
- baseband may be broken on some devices;
- it is for research, not average users.

So "A12 has a mature jailbreak chain" is true for Dopamine, but "A12 has a
mature iOS 17 downgrade chain" is not.

## A12X / T8027: what is different

`iPad8,x` is iPad Pro 2018 (A12X, T8027), not "iPad 8" (iPad11,6, A12).
It is also not the supported `iPad11,1..4` (iPad mini 5 / iPad Air 3).

### Device identity

| Model | Board | SoC | Notes |
|---|---|---|---|
| iPad8,1 / iPad8,2 | J317AP | T8027 | 11-inch Wi-Fi, 1TB variant |
| iPad8,3 / iPad8,4 | J318AP | T8027 | 11-inch Cellular, 1TB variant |
| iPad8,5 / iPad8,6 | J320AP | T8027 | 12.9-inch Wi-Fi, 1TB variant |
| iPad8,7 / iPad8,8 | J321AP | T8027 | 12.9-inch Cellular, 1TB variant |

CPID = `0x8027` (32807), BDID = 8. Each variant has a different
`BuildIdentities` index and possibly different firmware component names.

### Gap table

| Layer | A12 status | A12X/T8027 gap |
|---|---|---|
| Pwn / PWND | usbliter8 supports A12; manual Pico pwn works | Public usbliter8 does not implement A12X; this repo's T8027 handler is not hardware-verified |
| Handler | `CUSTOM_DEMOTE` + `CUSTOM_BOOT` in minimal handler | Default 116-byte T8027 handler has demote/boot only; RW-only 174-byte handler lacks both; 266-byte full handler may not fit the 0xCE tail; compact assembly not integrated |
| ROM offsets | Known for T8020/T8030 | `PLATFORM_DEMOTE`, `PLATFORM_SET_REMOTE_BOOT`, `JUMP_AWAY`, `MAIN_TASK_STACK_LR` are inferred, not all confirmed on T8027 |
| Descriptor heap | T8020 template | Only the four heap pointers were retargeted; the other 504 bytes are still the A12 template, not a T8027 dump |
| Device map | iPhone11/12, iPad11 | No `iPad8,x` entries in Surrealra1n; no `REFER`, `BOARDID`, `KERNEL2`, `AOP`, `GFX`, `ANE`, `ISP`, `AVE`, `IOFW`, `MTFW` mapping |
| Firmware keys | `keys/<identifier>.txt` | No `keys/iPad8,x.txt`; no target iBSS/iBEC/DeviceTree/kernel keys |
| iBSS / iBEC names | `iBSS.<board>.RELEASE.im4p` | Need iPad8 board-specific names (`iBSS.j317...` etc.) resolved from BuildManifest |
| iBoot patch | `iBootPatch` / `iBoot64Patcher2` | Must validate patch patterns against T8027 iBSS; A12X may need a new patch table |
| Hybrid IPSW | BuildManifest identity 0-3 | Need `iPad8,x` identity mapping; `KERNEL2` and component names differ |
| Kernel patch | `Kernel64Patcher3` | Must verify arm64e kernel patches on T8027; A12X kernelcache is different |
| DeviceTree | `dtpatch.py` | Must verify on iPad8 DeviceTree; iOS 17 DT patch is device/SoC-specific |
| Restore ramdisk | `asr`, `libimg4`, `restored_external` | Generic-ish, but iPad8 target DMG names/sizes and trustcache differ |
| SEP | Latest signed SEP + target patches | No T8027 SEP compatibility data; iPadOS 26.x SEP with iPadOS 17 is the largest unknown |
| Baseband | `--latest-baseband` for cellular | No `iPad8,2/4/7/8` handling; cellular models may lose baseband |
| Activation | iOS 17 A12 already cannot activate | A12X likely same or worse; no activation record path yet |
| Jailbreak | Dopamine/TrollStore | Dopamine supports iPadOS 17 on A12X per public tables, but only after boot and activation; current 26.5 is outside Dopamine's 26.0-26.0.1 window |

### The most important missing piece

The first real blocker is **not** the IPSW builder. It is:

1. a confirmed T8027 PWND;
2. a confirmed `CUSTOM_BOOT` that can load a decrypted, patched T8027 iBSS;
3. a confirmed T8027 iBSS that reaches Recovery.

Without those three, building a custom iPadOS 17 IPSW produces a file but no
bootable device. The second real blocker is SEP/activation: even if the
boot chain works, iOS 17 on A12 is already activation-broken upstream, and
T8027 has no validated SEP story.

## Port plan

### Phase 0 - offline, no device writes (can do now)

Status: implemented for the offline scope; see `docs/PHASE0_TOOLING.md`.

1. `[x]` Add a device table for `iPad8,1..8` with board IDs and
   Wi-Fi/cellular flags (`tools/t8027_port.py`). No component names hardcoded
   in the device table.
2. `[x]` Add a **BuildManifest resolver**: read target and latest IPSW
   `BuildManifest.plist`, match the device identity, and emit a JSON map of
   iBSS, iBEC, DeviceTree, kernel, AOP, GFX, ANE, ISP, AVE, IOFW, MTFW,
   rootfs, cryptex, ramdisk, SEP and baseband (`tools/ipsw_manifest.py` +
   `tools/t8027_port.py`). The real iPad8,5 17.7 and 26.7.3 manifests
   have been resolved successfully.
3. `[x]` Add a **fail-closed validator**: every required component/key must
   exist before any IPSW is built. Missing `keys/iPad8,x.txt` or missing
   `ibss-<version>` aborts with a clear message when `--keys-dir` is supplied.
4. `[x]` Add a dry-run hybrid IPSW builder that only copies files and rewrites
   `BuildManifest.plist`, then validates the ZIP and manifest without
   restoring a device. `t8027_port.py hybrid` supports `--dry-run` and
   byte-level substitution; `--rewrite-manifest` additionally updates the
   selected identity's target paths/digests. It does not patch or sign anything.
5. `[x]` Add tests for all 8 iPad8 variants, board IDs, identity indices,
   Wi-Fi/cellular flags, board mismatch, missing components and keys.

### Phase 1 - hardware bring-up (needs a spare iPad8 and RP2350)

1. Enter DFU with power + volume-down (volume-up is broken on this unit).
2. Confirm `PWND:[usbliter8]`; run `CUSTOM_TEST` first, then `CUSTOM_READ` at
   known ROM addresses.
3. Dump SecureROM, SRAM and the descriptor heap; verify:
   - `PLATFORM_DEMOTE`;
   - `PLATFORM_SET_REMOTE_BOOT`;
   - `JUMP_AWAY`;
   - `MAIN_TASK_STACK_LR`;
   - the 4 heap pointers and the rest of the 512-byte descriptor.
4. Test `CUSTOM_DEMOTE`; then test `CUSTOM_BOOT` with a known T8027 iBSS.
5. Only after `CUSTOM_BOOT` reaches Recovery, move to the restore phase.

### Phase 2 - boot chain

1. `[x]` Add `keys/iPad8,5.txt` for target 17.7. Other iPad8 variants remain
   to be added when targeted.
2. `[x]` Decrypt `iBSS.j320.RELEASE.im4p` for iPad8,5/17.7 and verify the
   key by LZFSE decompression; the payload is 2,315,496 bytes. Other board
   variants still need their own keys.
3. `[x]` Run the iOS 17-aware `iBoot64Patcher_cryptic` and `iBootpatch2`;
   both found the expected offsets and produced `iBSS.patch`, `iBSS.boot` and
   `iBEC.im4p`. See `docs/PHASE2_IBOOT_PATCH.md`. No device test yet.
4. Send `iBSS.patch` with `usbliter8ctl boot`; require `MODE: Recovery`.
5. Generate `iBSS.boot`; test a tethered boot only after a successful restore.

### Phase 3 - hybrid restore

1. Build the iPadOS 17 custom IPSW from target + latest 26.x base with
   `hybrid --rewrite-manifest`; see `docs/PHASE3_HYBRID_MANIFEST.md`.
2. Validate every BuildManifest path; validate rootfs/cryptex/ramdisk
   trustcaches.
3. Try `idevicerestore -ey` on a spare iPad8; collect the first failing
   stage, not just "restore failed".
4. Iterate in this order: iBEC -> kernel -> DeviceTree -> rootfs -> cryptex ->
   ramdisk -> activation.
5. Do not attempt cellular baseband until Wi-Fi-only restore is stable.

### Phase 4 - SEP / activation / jailbreak

1. Test `--latest-sep` and `--no-rsep` variants; record SEP boot loops.
2. If iOS 17 cannot activate, treat it as a research build, not a daily driver.
3. Install TrollStore/Dopamine only after activation and a stable boot.
4. Keep the current signed iPadOS 26.x IPSW available for DFU recovery.

## Safety rules for this port

- Never write to an address that has not been read back and verified.
- Never test `CUSTOM_BOOT` with an untrusted payload on the main iPad.
- Expect data loss on every restore; back up before Phase 1.
- A DFU restore to the current signed iPadOS is the recovery path, not a
  downgrade rollback.
- The A12X port should be considered research until a second device can boot
  the same build reproducibly.

## What "complete" would mean

A complete T8027 port would need all of the following, in order:

1. reproducible PWND on iPad8,x;
2. `CUSTOM_BOOT` loading a T8027 iBSS into Recovery;
3. a target iPadOS 17 hybrid IPSW that restores without a signature error;
4. a tethered boot that reaches SpringBoard;
5. activation working (or an explicitly documented activation workaround);
6. Dopamine/TrollStore working on that boot;
7. a tested DFU rollback to the current signed iPadOS.

Until step 1 and 2 are proven, "downgrade to iPadOS 17" is a plan, not a
result.
