#!/usr/bin/env python3
"""Phase-0 T8027 / iPad8,x port resolver.

This tool does not flash, restore, or write to a device. It reads two
BuildManifest files (target iOS/iPadOS and latest signed base), matches the
BuildIdentities entry for an iPad8,x model, and emits a fail-closed copy plan
for a Surrealra1n-style hybrid IPSW.

The plan is intentionally explicit about what comes from the target, what
stays from the base, and what must be generated locally.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import plistlib
import re
import shutil
import sys
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ipsw_manifest import (  # noqa: E402
    DEFAULT_VARIANT,
    Identity,
    ManifestError,
    find_identity,
    load_manifest,
)

SUPPORTED_PRODUCTS = tuple(f"iPad8,{i}" for i in range(1, 9))

# The exact board IDs are from the real 26.7.3 iPad8,5 BuildManifest. They
# are stable identifiers, not inferred from the marketing name.
DEVICES: Dict[str, Dict[str, Any]] = {
    "iPad8,1": {
        "marketing": 'iPad Pro 11-inch (2018), Wi-Fi',
        "board": "J317AP",
        "target_type": "j317",
        "device_class": "j317ap",
        "ap_board_id": 0x0C,
        "cellular": False,
        "one_tb": False,
        "soc": "T8027",
        "cpid": 0x8027,
    },
    "iPad8,2": {
        "marketing": 'iPad Pro 11-inch (2018), Wi-Fi, 1TB',
        "board": "J317AP",
        "target_type": "j317",
        "device_class": "j317ap",
        "ap_board_id": 0x1C,
        "cellular": False,
        "one_tb": True,
        "soc": "T8027",
        "cpid": 0x8027,
    },
    "iPad8,3": {
        "marketing": 'iPad Pro 11-inch (2018), Cellular',
        "board": "J318AP",
        "target_type": "j318",
        "device_class": "j318ap",
        "ap_board_id": 0x0E,
        "cellular": True,
        "one_tb": False,
        "soc": "T8027",
        "cpid": 0x8027,
    },
    "iPad8,4": {
        "marketing": 'iPad Pro 11-inch (2018), Cellular, 1TB',
        "board": "J318AP",
        "target_type": "j318",
        "device_class": "j318ap",
        "ap_board_id": 0x1E,
        "cellular": True,
        "one_tb": True,
        "soc": "T8027",
        "cpid": 0x8027,
    },
    "iPad8,5": {
        "marketing": 'iPad Pro 12.9-inch (2018), Wi-Fi',
        "board": "J320AP",
        "target_type": "j320",
        "device_class": "j320ap",
        "ap_board_id": 0x08,
        "cellular": False,
        "one_tb": False,
        "soc": "T8027",
        "cpid": 0x8027,
        "user_model": "12.9-inch, 256GB, Wi-Fi",
    },
    "iPad8,6": {
        "marketing": 'iPad Pro 12.9-inch (2018), Wi-Fi, 1TB',
        "board": "J320AP",
        "target_type": "j320",
        "device_class": "j320ap",
        "ap_board_id": 0x18,
        "cellular": False,
        "one_tb": True,
        "soc": "T8027",
        "cpid": 0x8027,
    },
    "iPad8,7": {
        "marketing": 'iPad Pro 12.9-inch (2018), Cellular',
        "board": "J321AP",
        "target_type": "j321",
        "device_class": "j321ap",
        "ap_board_id": 0x0A,
        "cellular": True,
        "one_tb": False,
        "soc": "T8027",
        "cpid": 0x8027,
    },
    "iPad8,8": {
        "marketing": 'iPad Pro 12.9-inch (2018), Cellular, 1TB',
        "board": "J321AP",
        "target_type": "j321",
        "device_class": "j321ap",
        "ap_board_id": 0x1A,
        "cellular": True,
        "one_tb": True,
        "soc": "T8027",
        "cpid": 0x8027,
    },
}

# Components that must exist in both the target and the base manifest before
# a hybrid IPSW can even be planned. Missing one is a hard failure.
REQUIRED_COMPONENTS = (
    "iBSS",
    "iBEC",
    "DeviceTree",
    "RestoreDeviceTree",
    "KernelCache",
    "RestoreKernelCache",
    "RestoreRamDisk",
    "RestoreTrustCache",
    "RestoreSEP",
    "SEP",
    "OS",
    "StaticTrustCache",
    "Ap,SystemVolumeCanonicalMetadata",
    "SystemVolume",
    "Cryptex1,AppOS",
    "Cryptex1,AppTrustCache",
    "Cryptex1,AppVolume",
    "Cryptex1,SystemOS",
    "Cryptex1,SystemTrustCache",
    "Cryptex1,SystemVolume",
    "AOP",
    "GFX",
    "ANE",
    "ISP",
    "AVE",
    "SIO",
    "Multitouch",
)

# Components whose target-version copy becomes the base manifest's file.
TARGET_REPLACE_COMPONENTS = (
    "DeviceTree",
    "RestoreDeviceTree",
    "KernelCache",
    "RestoreKernelCache",
    "RestoreRamDisk",
    "RestoreTrustCache",
    "OS",
    "StaticTrustCache",
    "Ap,SystemVolumeCanonicalMetadata",
    "SystemVolume",
    "Cryptex1,AppOS",
    "Cryptex1,AppTrustCache",
    "Cryptex1,AppVolume",
    "Cryptex1,SystemOS",
    "Cryptex1,SystemTrustCache",
    "Cryptex1,SystemVolume",
    "AOP",
    "GFX",
    "ANE",
    "ISP",
    "AVE",
    "SIO",
    "Multitouch",
)

# Components that stay from the latest signed base.
BASE_KEEP_COMPONENTS = (
    "SEP",
    "RestoreSEP",
    "LLB",
    "iBoot",
)

TRANSFORMS = {
    "DeviceTree": "copy-patch-devicetree",
    "RestoreDeviceTree": "copy-patch-devicetree",
    "KernelCache": "copy-patch-kernel",
    "RestoreKernelCache": "copy-patch-kernel",
    "RestoreRamDisk": "copy-patch-ramdisk",
    "OS": "copy",
    "Cryptex1,AppOS": "copy",
    "Cryptex1,SystemOS": "copy",
    "AOP": "copy",
    "GFX": "copy",
    "ANE": "copy",
    "ISP": "copy",
    "AVE": "copy",
    "SIO": "copy",
    "Multitouch": "copy",
}


@dataclass(frozen=True)
class PlanEntry:
    key: str
    source: str
    source_path: Optional[str]
    destination_path: Optional[str]
    transform: str
    note: str
    target_path: Optional[str] = None


def version_tuple(value: str) -> tuple[int, ...]:
    parts = re.findall(r"\d+", str(value))
    if not parts:
        raise ValueError(f"not a version: {value!r}")
    return tuple(int(part) for part in parts)


def _check_identity(model: Dict[str, Any], identity: Identity, label: str) -> None:
    expected_board = f"0x{model['ap_board_id']:02X}"
    if identity.product_type not in SUPPORTED_PRODUCTS:
        raise ManifestError(f"{label}: unexpected product type {identity.product_type}")
    if identity.board_id.upper() != expected_board.upper():
        raise ManifestError(
            f"{label}: board mismatch: manifest={identity.board_id}, "
            f"expected={expected_board}"
        )
    if identity.chip_id.upper() != f"0x{model['cpid']:04X}".upper():
        raise ManifestError(
            f"{label}: chip mismatch: manifest={identity.chip_id}, "
            f"expected=0x{model['cpid']:04X}"
        )
    expected_target = model["board"]
    if identity.target.upper() != expected_target.upper():
        raise ManifestError(
            f"{label}: Ap,Target mismatch: manifest={identity.target}, "
            f"expected={expected_target}"
        )
    expected_type = model["target_type"]
    if identity.target_type.lower() != expected_type.lower():
        raise ManifestError(
            f"{label}: Ap,TargetType mismatch: manifest={identity.target_type}, "
            f"expected={expected_type}"
        )


def _check_required(identity: Identity, label: str) -> None:
    missing = [key for key in REQUIRED_COMPONENTS if key not in identity.paths]
    if missing:
        raise ManifestError(
            f"{label}: missing component(s): {', '.join(missing)}"
        )


def _key_requirement(product: str, target_version: str,
                     keys_dir: Optional[Path]) -> Dict[str, Any]:
    if keys_dir is None:
        return {
            "path": None,
            "required": f"ibss-{target_version}",
            "present": None,
            "warning": "no --keys-dir supplied; key check was not performed",
        }
    path = Path(keys_dir) / f"{product}.txt"
    result: Dict[str, Any] = {
        "path": str(path),
        "required": f"ibss-{target_version}",
        "present": False,
    }
    if not path.is_file():
        result["error"] = f"missing key file: {path}"
        return result
    text = path.read_text(errors="replace")
    pattern = re.compile(rf"^\s*ibss-{re.escape(target_version)}\s*:\s*([0-9a-fA-F]{{64,256}})\s*$", re.M)
    match = pattern.search(text)
    if not match:
        result["error"] = f"missing ibss-{target_version} in {path}"
        return result
    result["present"] = True
    result["key_length"] = len(match.group(1))
    return result


def build_plan(
    product: str,
    target_manifest: Dict[str, Any],
    base_manifest: Dict[str, Any],
    keys_dir: Optional[Path] = None,
    allow_missing_keys: bool = False,
    variant: str = DEFAULT_VARIANT,
) -> Dict[str, Any]:
    if product not in DEVICES:
        raise ManifestError(f"unsupported product {product}; known={', '.join(SUPPORTED_PRODUCTS)}")
    model = DEVICES[product]

    target_identity = find_identity(target_manifest, product, variant=variant)
    base_identity = find_identity(base_manifest, product, variant=variant)

    _check_identity(model, target_identity, "target")
    _check_identity(model, base_identity, "base")
    _check_required(target_identity, "target")
    _check_required(base_identity, "base")

    target_version = str(target_manifest.get("ProductVersion", ""))
    base_version = str(base_manifest.get("ProductVersion", ""))
    if not target_version or not base_version:
        raise ManifestError("manifest is missing ProductVersion")
    if version_tuple(target_version) >= version_tuple(base_version):
        raise ManifestError(
            f"target {target_version} must be older than base {base_version}"
        )

    if model["cellular"]:
        baseband_keys = [
            key for key in ("BasebandFirmware", "RestoreBasebandFirmware")
            if key in base_identity.paths
        ]
        if not baseband_keys:
            raise ManifestError(
                "cellular model: base manifest has no BasebandFirmware/"
                "RestoreBasebandFirmware"
            )
    else:
        baseband_keys = []

    key_status = _key_requirement(product, target_version, keys_dir)
    if key_status.get("present") is False and not allow_missing_keys:
        raise ManifestError(
            key_status.get("error", "missing iBSS key") +
            "; use --allow-missing-keys only for offline planning"
        )

    entries: list[PlanEntry] = []

    # The target iBSS is the source for the external boot payload and for the
    # patched iBEC that goes into the custom IPSW. It is not copied as-is.
    entries.append(
        PlanEntry(
            key="iBSS",
            source="target",
            source_path=target_identity.paths["iBSS"],
            destination_path=None,
            transform="decrypt-patch-external-boot",
            note="decrypt with ibss key, patch, then use iBSS.patch / iBSS.boot",
            target_path=target_identity.paths["iBSS"],
        )
    )
    entries.append(
        PlanEntry(
            key="iBEC",
            source="generated",
            source_path=target_identity.paths["iBSS"],
            destination_path=base_identity.paths["iBEC"],
            transform="generate-patched-ibec",
            note="patched target iBSS is wrapped as IM4P and written into the base iBEC slot",
            target_path=target_identity.paths["iBEC"],
        )
    )

    for key in TARGET_REPLACE_COMPONENTS:
        entries.append(
            PlanEntry(
                key=key,
                source="target",
                source_path=target_identity.paths[key],
                destination_path=base_identity.paths[key],
                transform=TRANSFORMS.get(key, "copy"),
                note="replace base file with target-version file",
                target_path=target_identity.paths[key],
            )
        )

    for key in BASE_KEEP_COMPONENTS:
        if key not in base_identity.paths:
            continue
        entries.append(
            PlanEntry(
                key=key,
                source="base",
                source_path=base_identity.paths[key],
                destination_path=base_identity.paths[key],
                transform="keep",
                note="latest signed base component",
            )
        )

    for key in baseband_keys:
        entries.append(
            PlanEntry(
                key=key,
                source="base",
                source_path=base_identity.paths[key],
                destination_path=base_identity.paths[key],
                transform="keep",
                note="latest signed baseband; cellular models only",
            )
        )

    by_destination: Dict[str, PlanEntry] = {}
    for entry in entries:
        destination = entry.destination_path
        if not destination:
            continue
        previous = by_destination.get(destination)
        if previous is None:
            by_destination[destination] = entry
            continue
        # Some manifest keys are aliases for the same file (DeviceTree /
        # RestoreDeviceTree, KernelCache / RestoreKernelCache, SEP /
        # RestoreSEP). That is allowed only when source and transform agree.
        same_file = (
            previous.source == entry.source
            and previous.source_path == entry.source_path
            and previous.transform == entry.transform
        )
        if not same_file:
            raise ManifestError(
                f"conflicting destination {destination}: "
                f"{previous.key} vs {entry.key}"
            )

    return {
        "schema": "t8027-port-plan/v1",
        "product": product,
        "model": model,
        "target": {
            "version": target_version,
            "build": target_manifest.get("ProductBuildVersion"),
            "identity": asdict(target_identity),
        },
        "base": {
            "version": base_version,
            "build": base_manifest.get("ProductBuildVersion"),
            "identity": asdict(base_identity),
        },
        "key": key_status,
        "entries": [asdict(entry) for entry in entries],
        "checks": {
            "target_older_than_base": True,
            "board_matches": True,
            "chip_matches": True,
            "required_components_present": True,
            "cellular_baseband": bool(model["cellular"]),
            "missing_keys_allowed": bool(allow_missing_keys),
        },
        "notes": [
            "This plan is offline analysis only; it does not flash a device.",
            "SEP/baseband compatibility with iPadOS 17 is still unverified.",
            "The T8027 CUSTOM_BOOT + iBSS Recovery milestone must pass first.",
        ],
    }


def _zip_names(path: Path) -> set[str]:
    try:
        with zipfile.ZipFile(path) as zf:
            return set(zf.namelist())
    except (OSError, zipfile.BadZipFile) as exc:
        raise ManifestError(f"{path}: not a readable IPSW/ZIP: {exc}") from exc


def validate_plan(
    plan: Dict[str, Any],
    target_ipsw: Optional[Path] = None,
    base_ipsw: Optional[Path] = None,
    boot_dir: Optional[Path] = None,
    require_base_destinations: bool = True,
) -> Dict[str, Any]:
    if plan.get("schema") != "t8027-port-plan/v1":
        raise ManifestError("unsupported plan schema")
    entries = plan.get("entries")
    if not isinstance(entries, list) or not entries:
        raise ManifestError("plan has no entries")

    target_names = _zip_names(target_ipsw) if target_ipsw else None
    base_names = _zip_names(base_ipsw) if base_ipsw else None
    missing: list[str] = []

    for entry in entries:
        source = entry.get("source")
        source_path = entry.get("source_path")
        destination = entry.get("destination_path")
        target_path = entry.get("target_path")
        if source not in {"target", "base", "generated"}:
            raise ManifestError(f"bad source {source!r} for {entry.get('key')}")
        if source == "target" and target_names is not None and source_path not in target_names:
            missing.append(f"target:{source_path}")
        if source == "base" and base_names is not None and source_path not in base_names:
            missing.append(f"base:{source_path}")
        if require_base_destinations and destination and base_names is not None and destination not in base_names:
            missing.append(f"base-destination:{destination}")
        if (
            not require_base_destinations
            and source == "target"
            and target_names is not None
            and target_path not in target_names
        ):
            missing.append(f"target-destination:{target_path}")

    if boot_dir:
        if not (boot_dir / "iBSS.patch").is_file():
            missing.append(f"boot-dir:{boot_dir / 'iBSS.patch'}")
        if not any((boot_dir / name).is_file() for name in ("iBEC.im4p", "iBEC")):
            missing.append(f"boot-dir:{boot_dir / 'iBEC.im4p'}")

    return {
        "ok": not missing,
        "missing": missing,
        "target_zip_checked": bool(target_ipsw),
        "base_zip_checked": bool(base_ipsw),
        "boot_dir_checked": bool(boot_dir),
        "target_destinations_checked": not require_base_destinations,
    }


def _replacement_map(
    plan: Dict[str, Any],
    boot_dir: Optional[Path],
    ibec: Optional[Path],
    require_generated: bool,
    use_target_paths: bool = False,
) -> Dict[str, Dict[str, Any]]:
    replacements: Dict[str, Dict[str, Any]] = {}
    for entry in plan.get("entries", []):
        base_destination = entry.get("destination_path")
        if not base_destination:
            continue
        source = entry.get("source")
        destination = base_destination
        if use_target_paths and source == "target":
            destination = entry.get("target_path") or entry["source_path"]
        elif use_target_paths and source == "generated":
            destination = entry.get("target_path") or base_destination
        if source == "target":
            replacements[destination] = {
                "source": "target",
                "source_path": entry["source_path"],
                "transform": entry["transform"],
                "base_destination": base_destination,
            }
        elif source == "generated":
            generated = ibec
            if generated is None and boot_dir is not None:
                for candidate in ("iBEC.im4p", "iBEC"):
                    if (Path(boot_dir) / candidate).is_file():
                        generated = Path(boot_dir) / candidate
                        break
            if generated is None or not Path(generated).is_file():
                if require_generated:
                    raise ManifestError(
                        f"generated iBEC payload missing: {generated or 'pass --ibec or --boot-dir'}"
                    )
                replacements[destination] = {
                    "source": "generated",
                    "source_path": str(generated) if generated else None,
                    "transform": entry["transform"],
                    "base_destination": base_destination,
                }
            else:
                replacements[destination] = {
                    "source": "generated",
                    "source_path": str(generated),
                    "transform": entry["transform"],
                    "base_destination": base_destination,
                }
    return replacements


def _manifest_identity_index(
    manifest: Dict[str, Any],
    product: str,
    template: Optional[Dict[str, Any]] = None,
) -> int:
    identities = manifest.get("BuildIdentities")
    if not isinstance(identities, list):
        raise ManifestError("manifest has no BuildIdentities")
    candidates = []
    for index, ident in enumerate(identities):
        if ident.get("Ap,ProductType") == product:
            candidates.append(index)
    if len(candidates) == 1:
        return candidates[0]
    if template:
        wanted = (
            str(template.get("ApBoardID") or template.get("board_id", "")).upper(),
            str(template.get("ApChipID") or template.get("chip_id", "")).upper(),
            str(template.get("Ap,Target") or template.get("target", "")).upper(),
            str(template.get("Ap,TargetType") or template.get("target_type", "")).lower(),
        )
        wanted_variant = template.get("variant")
        if not wanted_variant:
            wanted_variant = template.get("Info", {}).get("Variant")
        for index, ident in enumerate(identities):
            actual = (
                str(ident.get("ApBoardID", "")).upper(),
                str(ident.get("ApChipID", "")).upper(),
                str(ident.get("Ap,Target", "")).upper(),
                str(ident.get("Ap,TargetType", "")).lower(),
            )
            if actual != wanted:
                continue
            if wanted_variant and ident.get("Info", {}).get("Variant") != wanted_variant:
                continue
            return index
    raise ManifestError(f"cannot identify {product} identity in manifest")


def _rewrite_manifest(
    base_manifest: Dict[str, Any],
    target_manifest: Dict[str, Any],
    plan: Dict[str, Any],
    generated_ibec: Optional[Path],
) -> bytes:
    """Update the selected base identity to target component entries.

    Only entries that are actually replaced are changed. The base-targeted
    files for other identities remain in the ZIP, so a single-device custom
    IPSW does not invalidate the other manifest identities.
    """
    product = plan["product"]
    target_identity = target_manifest["BuildIdentities"][
        _manifest_identity_index(target_manifest, product, plan["target"]["identity"])
    ]
    base_index = _manifest_identity_index(
        base_manifest, product, plan["base"]["identity"]
    )
    base_identity = base_manifest["BuildIdentities"][base_index]
    target_entries = target_identity.get("Manifest", {})
    base_entries = base_identity.setdefault("Manifest", {})

    for entry in plan.get("entries", []):
        if entry.get("source") not in {"target", "generated"}:
            continue
        key = entry.get("key")
        if key == "iBSS":
            # The base iBSS file stays in the IPSW; the custom iBSS is sent
            # externally over USB and is not this manifest entry.
            continue
        if key not in target_entries:
            raise ManifestError(f"target manifest missing {key}")
        target_entry = target_entries[key]
        if entry["source"] == "generated":
            if key != "iBEC":
                raise ManifestError(f"generated entry {key} is not supported")
            if generated_ibec is None or not generated_ibec.is_file():
                raise ManifestError("generated iBEC missing for manifest rewrite")
            digest = hashlib.sha384(generated_ibec.read_bytes()).digest()
            copied = copy.deepcopy(target_entry)
            copied["Digest"] = digest
            base_entries[key] = copied
        else:
            base_entries[key] = copy.deepcopy(target_entry)

    return plistlib.dumps(base_manifest, fmt=plistlib.FMT_XML, sort_keys=False)


def build_hybrid_ipsw(
    plan: Dict[str, Any],
    target_ipsw: Path,
    base_ipsw: Path,
    out_ipsw: Path,
    boot_dir: Optional[Path] = None,
    ibec: Optional[Path] = None,
    apply: bool = False,
    force: bool = False,
    rewrite_manifest: bool = False,
) -> Dict[str, Any]:
    """Create (or dry-run) a base IPSW with target components substituted.

    Without rewrite_manifest this is a byte-level substitution. With it, the
    selected base identity is updated to the target component entries and the
    generated iBEC digest is recomputed; files are written at the target paths
    so the base ``.aea`` names never hold a raw target DMG.
    """
    result = validate_plan(
        plan,
        target_ipsw=target_ipsw,
        base_ipsw=base_ipsw,
        boot_dir=boot_dir,
        require_base_destinations=not rewrite_manifest,
    )
    if not result["ok"]:
        raise ManifestError(f"plan validation failed: {result['missing']}")

    replacements = _replacement_map(
        plan,
        boot_dir=boot_dir,
        ibec=ibec,
        require_generated=apply,
        use_target_paths=rewrite_manifest,
    )
    out_path = Path(out_ipsw)
    if out_path.exists() and not force:
        raise ManifestError(f"refusing to overwrite {out_path}; pass --force")

    operations: list[Dict[str, Any]] = []
    with zipfile.ZipFile(base_ipsw) as base_zip:
        base_names = set(base_zip.namelist())
        if not rewrite_manifest:
            for destination in replacements:
                if destination not in base_names:
                    raise ManifestError(f"destination missing from base IPSW: {destination}")
        if not apply:
            for destination, replacement in replacements.items():
                operations.append({"destination": destination, **replacement})
            return {
                "written": False,
                "output": str(out_path),
                "replacements": operations,
                "base_entries": len(base_names),
                "rewrite_manifest": bool(rewrite_manifest),
                "manifest_rewritten": bool(rewrite_manifest),
            }

        target_manifest = base_manifest = None
        manifest_bytes = None
        generated_ibec = None
        if rewrite_manifest:
            with zipfile.ZipFile(target_ipsw) as target_zip:
                target_manifest = plistlib.loads(
                    target_zip.read("BuildManifest.plist")
                )
            base_manifest = plistlib.loads(base_zip.read("BuildManifest.plist"))
            for entry in plan.get("entries", []):
                if entry.get("key") == "iBEC" and entry.get("source") == "generated":
                    dest = entry.get("target_path") or entry["destination_path"]
                    replacement = replacements.get(dest)
                    if replacement and replacement.get("source_path"):
                        generated_ibec = Path(replacement["source_path"])
                    break
            manifest_bytes = _rewrite_manifest(
                base_manifest, target_manifest, plan, generated_ibec
            )

        # Write to a sibling temporary file, then atomically move it into place.
        temp_path = out_path.with_name(out_path.name + ".tmp")
        if temp_path.exists():
            temp_path.unlink()
        written: set[str] = set()
        with zipfile.ZipFile(temp_path, "w", allowZip64=True) as out_zip, \
                zipfile.ZipFile(target_ipsw) as target_zip:
            target_names = set(target_zip.namelist())
            for destination, replacement in replacements.items():
                if replacement["source"] == "target":
                    source_path = replacement["source_path"]
                    if source_path not in target_names:
                        raise ManifestError(f"target source missing: {source_path}")

            for info in base_zip.infolist():
                if info.is_dir():
                    continue
                destination = info.filename
                if destination == "BuildManifest.plist" and manifest_bytes is not None:
                    out_info = zipfile.ZipInfo(destination, info.date_time)
                    out_info.compress_type = zipfile.ZIP_STORED
                    out_info.external_attr = info.external_attr
                    out_zip.writestr(out_info, manifest_bytes)
                    written.add(destination)
                    continue
                replacement = replacements.get(destination)
                if replacement is None:
                    out_info = zipfile.ZipInfo(destination, info.date_time)
                    out_info.compress_type = zipfile.ZIP_STORED
                    out_info.external_attr = info.external_attr
                    with base_zip.open(info, "r") as src, \
                            out_zip.open(out_info, "w") as dst:
                        shutil.copyfileobj(src, dst, length=1024 * 1024)
                    written.add(destination)
                    operations.append({"destination": destination, "source": "base"})
                    continue

                out_info = zipfile.ZipInfo(destination, info.date_time)
                out_info.compress_type = zipfile.ZIP_STORED
                out_info.external_attr = info.external_attr
                if replacement["source"] == "target":
                    with target_zip.open(replacement["source_path"], "r") as src, \
                            out_zip.open(out_info, "w") as dst:
                        shutil.copyfileobj(src, dst, length=1024 * 1024)
                else:
                    source_file = Path(replacement["source_path"])
                    if not source_file.is_file():
                        raise ManifestError(f"generated iBEC missing: {source_file}")
                    with source_file.open("rb") as src, \
                            out_zip.open(out_info, "w") as dst:
                        shutil.copyfileobj(src, dst, length=1024 * 1024)
                written.add(destination)
                operations.append({"destination": destination, **replacement})

            # Rewrite mode uses the target path names. Add any that the base
            # ZIP did not already contain; base names remain for other identities.
            for destination, replacement in replacements.items():
                if destination in written:
                    continue
                out_info = zipfile.ZipInfo(destination, (1980, 1, 1, 0, 0, 0))
                out_info.compress_type = zipfile.ZIP_STORED
                if replacement["source"] == "target":
                    if replacement["source_path"] not in target_names:
                        raise ManifestError(
                            f"target source missing: {replacement['source_path']}"
                        )
                    with target_zip.open(replacement["source_path"], "r") as src, \
                            out_zip.open(out_info, "w") as dst:
                        shutil.copyfileobj(src, dst, length=1024 * 1024)
                else:
                    source_file = Path(replacement["source_path"])
                    if not source_file.is_file():
                        raise ManifestError(f"generated iBEC missing: {source_file}")
                    with source_file.open("rb") as src, \
                            out_zip.open(out_info, "w") as dst:
                        shutil.copyfileobj(src, dst, length=1024 * 1024)
                written.add(destination)
                operations.append({"destination": destination, **replacement})

        temp_path.replace(out_path)

    return {
        "written": True,
        "output": str(out_path),
        "replacements": operations,
        "base_entries": len(base_names),
        "rewrite_manifest": bool(rewrite_manifest),
        "manifest_rewritten": bool(rewrite_manifest),
    }

def _load_json(path: Path) -> Dict[str, Any]:
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        raise ManifestError(f"{path}: {exc}") from exc


def _cmd_devices(args: argparse.Namespace) -> int:
    print(json.dumps(DEVICES, indent=2, ensure_ascii=False))
    return 0


def _cmd_resolve(args: argparse.Namespace) -> int:
    target = load_manifest(args.target)
    base = load_manifest(args.base)
    plan = build_plan(
        product=args.product,
        target_manifest=target,
        base_manifest=base,
        keys_dir=Path(args.keys_dir) if args.keys_dir else None,
        allow_missing_keys=args.allow_missing_keys,
        variant=args.variant,
    )
    if args.out:
        Path(args.out).write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n")
        print(f"wrote {args.out}")
    else:
        print(json.dumps(plan, indent=2, ensure_ascii=False))
    return 0


def _cmd_hybrid(args: argparse.Namespace) -> int:
    plan = _load_json(Path(args.plan))
    result = build_hybrid_ipsw(
        plan,
        target_ipsw=Path(args.target_ipsw),
        base_ipsw=Path(args.base_ipsw),
        out_ipsw=Path(args.out),
        boot_dir=Path(args.boot_dir) if args.boot_dir else None,
        ibec=Path(args.ibec) if args.ibec else None,
        apply=not args.dry_run,
        force=args.force,
        rewrite_manifest=args.rewrite_manifest,
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    plan = _load_json(Path(args.plan))
    result = validate_plan(
        plan,
        target_ipsw=Path(args.target_ipsw) if args.target_ipsw else None,
        base_ipsw=Path(args.base_ipsw) if args.base_ipsw else None,
        boot_dir=Path(args.boot_dir) if args.boot_dir else None,
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    devices = sub.add_parser("devices", help="print the iPad8,x device table")
    devices.set_defaults(func=_cmd_devices)

    resolve = sub.add_parser("resolve", help="build a hybrid-IPSW copy plan")
    resolve.add_argument("--product", default="iPad8,5", choices=SUPPORTED_PRODUCTS)
    resolve.add_argument("--target", required=True, help="target BuildManifest/IPSW path or URL")
    resolve.add_argument("--base", required=True, help="latest signed BuildManifest/IPSW path or URL")
    resolve.add_argument("--keys-dir", help="directory containing <product>.txt")
    resolve.add_argument("--allow-missing-keys", action="store_true")
    resolve.add_argument("--variant", default=DEFAULT_VARIANT)
    resolve.add_argument("--out", help="write plan JSON to this path")
    resolve.set_defaults(func=_cmd_resolve)

    validate = sub.add_parser("validate", help="fail-closed plan validation")
    validate.add_argument("--plan", required=True, help="plan JSON")
    validate.add_argument("--target-ipsw", help="local target IPSW to check entry names")
    validate.add_argument("--base-ipsw", help="local base IPSW to check entry names")
    validate.add_argument("--boot-dir", help="directory with iBSS.patch and iBEC.im4p/iBEC")
    validate.set_defaults(func=_cmd_validate)

    hybrid = sub.add_parser("hybrid", help="dry-run or build a base-with-target IPSW")
    hybrid.add_argument("--plan", required=True)
    hybrid.add_argument("--target-ipsw", required=True)
    hybrid.add_argument("--base-ipsw", required=True)
    hybrid.add_argument("--out", required=True)
    hybrid.add_argument("--boot-dir", help="directory with iBSS.patch and iBEC.im4p/iBEC")
    hybrid.add_argument("--ibec", help="explicit wrapped patched iBEC IM4P (not raw iBSS.patch)")
    hybrid.add_argument("--rewrite-manifest", action="store_true", help="rewrite selected base identity to target paths/digests")
    hybrid.add_argument("--dry-run", action="store_true", help="print copy operations only")
    hybrid.add_argument("--force", action="store_true")
    hybrid.set_defaults(func=_cmd_hybrid)

    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        return args.func(args)
    except ManifestError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
