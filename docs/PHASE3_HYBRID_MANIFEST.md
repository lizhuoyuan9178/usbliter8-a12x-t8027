# Phase 3 offline: manifest-safe hybrid IPSW

The byte-level hybrid builder had a real correctness gap: the 26.7.3 base
stores `OS` and `Cryptex1,SystemOS` under `.dmg.aea` names, while the 17.7
target uses plain `.dmg` names. Copying target bytes *into the base name*
leaves a base manifest entry whose `Info.Path` and `Digest` describe a
different file. `--rewrite-manifest` fixes the selected identity.

## What changes

For the selected `iPad8,5` Erase identity (index 4 in both real manifests):

- target-owned components are copied at their **target paths**:
  `DeviceTree`, `RestoreDeviceTree`, `KernelCache`, `RestoreKernelCache`,
  `RestoreRamDisk`, `RestoreTrustCache`, `OS`, `StaticTrustCache`,
  `Ap,SystemVolumeCanonicalMetadata`, `SystemVolume`,
  `Cryptex1,AppOS`, `Cryptex1,AppTrustCache`, `Cryptex1,AppVolume`,
  `Cryptex1,SystemOS`, `Cryptex1,SystemTrustCache`, `Cryptex1,SystemVolume`,
  `AOP`, `GFX`, `ANE`, `ISP`, `AVE`, `SIO`, `Multitouch`;
- the base identity's `Manifest[key]` is replaced with the target entry,
  including the target `Info.Path`, `HashMethod` and `Digest`;
- the generated iBEC is written at the target iBEC path and its `Digest` is
  recomputed as SHA-384 of the wrapped IM4P;
- `iBSS` stays the **base** entry. The custom iBSS is sent over USB, not
  consumed from this IPSW slot;
- `SEP`, `RestoreSEP`, `LLB` and `iBoot` stay base entries and base bytes;
- the old base paths remain in the ZIP for the other 15 manifest identities.
  This makes the file larger but does not invalidate those identities.

No target path is written into an `.aea` slot. The selected identity points
to `044-18018-018.dmg` and `044-17683-018.dmg`, matching the target files.

## Real-manifest check

Using the actual 17.7 21H16 and 26.7.3 23H131 manifests:

```
selected identity:      4
variant:                Customer Erase Install (IPSW)
iBSS:                   base digest 5efb879a... (preserved)
iBEC:                   digest sha384(generated iBEC)
OS:                     044-18018-018.dmg, target digest be2df0a7...
RestoreRamDisk:         044-18235-018.dmg, target digest ac2c0095...
DeviceTree:             target path, target digest 70a899e8...
RestoreDeviceTree:      target digest a7f058fe... (preserved)
SEP:                    base path, base digest 4b773a76... (preserved)
```

The target `RestoreDeviceTree` and `RestoreKernelCache` digests are not
SHA-384 of the corresponding `.im4p` files. They are preserved verbatim from
the target manifest instead of being replaced with a computed file hash.

## Invocation

```sh
python3 tools/t8027_port.py hybrid \
  --plan /tmp/ipad8_5.plan.json \
  --target-ipsw /path/to/17.7.ipsw \
  --base-ipsw /path/to/26.7.3.ipsw \
  --out /tmp/hybrid.ipsw \
  --ibec /tmp/t8027-boot/iBEC.im4p \
  --rewrite-manifest
```

Dry run first with `--dry-run`; it prints the target-path replacements and
does not write the output.

## What is still unproven

- `idevicerestore` has not consumed this custom IPSW.
- Apple `IM4M`/TSS personalization, `--latest-sep` compatibility and
  activation are not represented in this offline manifest operation.
- The base ZIP gets larger because old base paths remain for other identities.
- The target `RestoreDeviceTree`/`RestoreKernelCache` digest semantics are
  preserved but not independently validated on hardware.
- No device was connected or written.

