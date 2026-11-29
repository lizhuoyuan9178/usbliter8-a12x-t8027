# Phase 2 offline: iPad8,5 / 17.7 iBoot patch

This record is for the offline boot-payload build only. Nothing was sent to
an iPad, and no patched Apple binary is committed.

## Inputs

```
product:          iPad8,5
target:           iPadOS 17.7, build 21H16
source iBSS:      Firmware/dfu/iBSS.j320.RELEASE.im4p
source size:      1,535,370 bytes
key file:         keys/iPad8,5.txt, ibss-17.7
```

The iBSS was fetched by range request:

```sh
python3 tools/ipsw_manifest.py extract-entry \
  --source 'https://updates.cdn-apple.com/2024FallFCS/fullrestores/062-79132/085EBCE2-A518-4CF1-A7D1-2B4A5BAD8E80/iPad_Pro_A12X_A12Z_17.7_21H16_Restore.ipsw' \
  --entry 'Firmware/dfu/iBSS.j320.RELEASE.im4p' \
  --output /tmp/iBSS.j320.17.7.im4p
```

`img4` and `pyimg4` both decrypt it to the same raw image:

```
raw iBSS: 2,315,496 bytes
sha256:   a853cde8a90a4db781ed5e83532412b846042ccaf1888714f4f23a3073a05858
head:     0000009000000091c1170058a9eb0094
```

The key is verified by the fact that the decrypted payload is a valid LZFSE
stream, not by any device test.

## Tools

The patch tools are external; they are not bundled or committed.

| Tool | Source | Version |
| --- | --- | --- |
| `img4` | `Orangera1n/spironolactone`, `Darwin/img4` | local binary |
| `iBoot64Patcher_cryptic` | `Orangera1n/spironolactone`, `Darwin/iBoot64Patcher_cryptic` | `8edd532c...-33` |
| `iBootpatch2` | `pwnerblu/iBootpatch2`, branch `ipad6`, built with `make` | `a2e3e67a...-1` |

The old `edwin170/downr1n` `iBoot64Patcher` binary **does not support iOS 17**;
it reports `Unknown iOS versioned iBoot detected!`. The cryptic binary does
detect iOS 17 and patches it.

## Reproducible build

`tools/build_ibss_payload.sh` runs the complete offline chain:

```sh
tools/build_ibss_payload.sh \
  --ibss /tmp/iBSS.j320.17.7.im4p \
  --key-file keys/iPad8,5.txt \
  --version 17.7 \
  --work-dir /tmp/t8027-boot \
  --img4 /tmp/spironolactone/Darwin/img4 \
  --patcher /tmp/spironolactone/Darwin/iBoot64Patcher_cryptic \
  --bootpatcher /tmp/iBootpatch2/iBootpatch2
```

It performs:

1. `img4 -i iBSS -o iBSS.raw -k <ibss-17.7 key>`
2. `iBoot64Patcher_cryptic iBSS.raw iBSS.patch`
3. `iBoot64Patcher_cryptic iBSS.raw iBSS.patchboot -b "-v"`
4. `iBootpatch2 iBSS.patchboot iBSS.boot`
5. `img4 -i iBSS.patch -o iBEC.im4p -A -T ibec`

## Results

```
iBSS.raw       2,315,496  sha256 a853cde8...a05858
iBSS.patch     2,315,496  sha256 04e711b6...ad38e13
iBSS.patchboot 2,315,496  sha256 e7b88a79...404f46
iBSS.boot      2,315,496  sha256 39d62f0b...03273
iBEC.im4p      2,315,527  sha256 f371e9fc...261d6e
```

`iBEC.im4p` begins with an IM4P `ibec` wrapper and contains the patched payload;
it is the file intended for the base IPSW's `iBEC` slot.

### Patcher output

`iBoot64Patcher_cryptic` detected iOS 17 and applied:

- signature-check patch at `0x19c0651b0`
- debug-enabled patch at `0x19c064a04`
- with `-b "-v"`: boot-arg patch at `0x19c068090`, the `-v` string patch at
`0x19c068138`, and a boot-arg string patch at `0x19c14a647`

`iBootpatch2` found:

```
iboot_base    0x19c034000
kc_str        0x19c14a986
bootmode      0x19c06ad1c
dtre          0x19c14a988
avef          0x19c2626f2
```

and set `bootmode=0 (LOCAL_BOOT)`.

## What this proves / does not prove

Proves:

- the iPad8,5 17.7 iBSS key is correct;
- an iOS 17-aware iBoot patcher can patch this exact image;
- the patched iBSS can be wrapped as an IM4P `ibec` payload;
- the dry-run plan can now validate a real `iBSS.patch` + `iBEC.im4p` set.

Does not prove:

- the payload reaches Recovery on a T8027;
- the custom IPSW restores;
- SEP/activation works;
- the boot chain is stable or tethered-bootable on hardware.

No device was connected or written during this build.

