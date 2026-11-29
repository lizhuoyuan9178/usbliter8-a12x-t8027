#!/usr/bin/env python3
"""Read an Apple IPSW BuildManifest without downloading the whole IPSW.

Supports:
  * a local .ipsw / .zip file (uses the ZIP central directory);
  * a local BuildManifest.plist;
  * a remote IPSW URL (HTTP range reads of the ZIP central directory and
    the BuildManifest entry only).

Only the standard library is used, so this works on the macOS host and on
the Linux CI runner.
"""

from __future__ import annotations

import argparse
import json
import plistlib
import struct
import sys
import urllib.request
import zlib
import zipfile
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, Iterable, Optional, Tuple

USER_AGENT = "usbliter8-t8027-port/0.1 (+https://github.com/lizhuoyuan9178/usbliter8-a12x-t8027)"
DEFAULT_VARIANT = "Customer Erase Install (IPSW)"
UPGRADE_VARIANT = "Customer Upgrade Install (IPSW)"


class ManifestError(RuntimeError):
    """A manifest could not be found, parsed, or matched."""


@dataclass(frozen=True)
class ZipEntry:
    name: str
    method: int
    flags: int
    crc32: int
    compressed_size: int
    uncompressed_size: int
    local_header_offset: int


@dataclass(frozen=True)
class Identity:
    index: int
    product_type: str
    variant: str
    board_id: str
    chip_id: str
    target: str
    target_type: str
    device_class: str
    paths: Dict[str, str]

    def require(self, key: str) -> str:
        try:
            return self.paths[key]
        except KeyError as exc:
            raise ManifestError(
                f"identity {self.product_type} ({self.variant}) has no "
                f"Manifest entry {key!r}"
            ) from exc


# ---------------------------------------------------------------------------
# Local IPSW / plist reading
# ---------------------------------------------------------------------------

def read_local_manifest(path: Path) -> bytes:
    path = Path(path)
    if not path.is_file():
        raise ManifestError(f"not a file: {path}")
    if path.suffix.lower() == ".plist":
        return path.read_bytes()
    try:
        with zipfile.ZipFile(path) as zf:
            try:
                return zf.read("BuildManifest.plist")
            except KeyError as exc:
                raise ManifestError(f"{path}: no BuildManifest.plist") from exc
    except zipfile.BadZipFile as exc:
        raise ManifestError(f"{path}: not a valid IPSW/ZIP") from exc


# ---------------------------------------------------------------------------
# Remote IPSW range reading
# ---------------------------------------------------------------------------

def read_local_entry(path: Path, entry_name: str) -> bytes:
    try:
        with zipfile.ZipFile(path) as zf:
            return zf.read(entry_name)
    except KeyError as exc:
        raise ManifestError(f"{path}: entry not found: {entry_name}") from exc
    except (OSError, zipfile.BadZipFile) as exc:
        raise ManifestError(f"{path}: not a readable IPSW/ZIP: {exc}") from exc


def _range_bytes(url: str, start: int, end: int, timeout: int = 60) -> bytes:
    if start < 0 or end < start:
        raise ValueError(f"invalid range {start}-{end}")
    req = urllib.request.Request(
        url,
        headers={
            "Range": f"bytes={start}-{end}",
            "User-Agent": USER_AGENT,
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read()
    # Apple's CDN may return 200 for a range request in some proxies. In that
    # case the response is the whole file, which is not useful here.
    if len(data) > (end - start + 1):
        data = data[: end - start + 1]
    return data


def _remote_size(url: str) -> int:
    req = urllib.request.Request(
        url, headers={"Range": "bytes=0-0", "User-Agent": USER_AGENT}
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        content_range = resp.headers.get("Content-Range", "")
        if "/" in content_range:
            total = content_range.rsplit("/", 1)[-1].strip()
            if total != "*":
                return int(total)
        length = resp.headers.get("Content-Length")
        if length:
            # If the server ignored Range and returned the whole body, this
            # is the total size. If it honoured Range, it is only 1 byte.
            if resp.status == 206 and int(length) == 1:
                raise ManifestError(
                    f"server did not expose total size for {url} "
                    f"(Content-Range={content_range!r})"
                )
            return int(length)
    raise ManifestError(f"could not determine remote size for {url}")


def _parse_zip64_extra(extra: bytes, need_usize: bool, need_csize: bool,
                       need_offset: bool) -> Tuple[Optional[int], Optional[int], Optional[int]]:
    pos = 0
    usize = csize = offset = None
    while pos + 4 <= len(extra):
        item_id, size = struct.unpack_from("<HH", extra, pos)
        body = extra[pos + 4 : pos + 4 + size]
        if item_id == 0x0001:
            p = 0
            if need_usize:
                usize = struct.unpack_from("<Q", body, p)[0]
                p += 8
            if need_csize:
                csize = struct.unpack_from("<Q", body, p)[0]
                p += 8
            if need_offset:
                offset = struct.unpack_from("<Q", body, p)[0]
                p += 8
            return usize, csize, offset
        pos += 4 + size
    return usize, csize, offset


def _parse_central_directory(cd: bytes, count: int) -> list[ZipEntry]:
    entries: list[ZipEntry] = []
    off = 0
    for _ in range(count):
        if cd[off : off + 4] != b"PK\x01\x02":
            raise ManifestError(f"bad central directory signature at {off}")
        (
            _made,
            _need,
            flags,
            method,
            _mtime,
            _mdate,
            crc32,
            csize,
            usize,
            nlen,
            elen,
            clen,
            _disk,
            _iattr,
            _eattr,
            lho,
        ) = struct.unpack_from("<HHHHHHIIIHHHHHII", cd, off + 4)
        name = cd[off + 46 : off + 46 + nlen].decode("utf-8", "replace")
        extra = cd[off + 46 + nlen : off + 46 + nlen + elen]
        if lho == 0xFFFFFFFF or csize == 0xFFFFFFFF or usize == 0xFFFFFFFF:
            z_usize, z_csize, z_lho = _parse_zip64_extra(
                extra,
                usize == 0xFFFFFFFF,
                csize == 0xFFFFFFFF,
                lho == 0xFFFFFFFF,
            )
            if usize == 0xFFFFFFFF:
                usize = z_usize
            if csize == 0xFFFFFFFF:
                csize = z_csize
            if lho == 0xFFFFFFFF:
                lho = z_lho
        if lho is None or csize is None or usize is None:
            raise ManifestError(f"missing ZIP64 extra for {name}")
        entries.append(
            ZipEntry(
                name=name,
                method=method,
                flags=flags,
                crc32=crc32,
                compressed_size=csize,
                uncompressed_size=usize,
                local_header_offset=lho,
            )
        )
        off += 46 + nlen + elen + clen
    return entries


def _read_remote_entry(url: str, entry: ZipEntry) -> bytes:
    # The local header includes the name and extra fields; compressed data
    # follows it. Central-directory sizes are authoritative even when the
    # local header uses a data descriptor.
    header = _range_bytes(url, entry.local_header_offset, entry.local_header_offset + 29)
    if len(header) < 30 or header[:4] != b"PK\x03\x04":
        raise ManifestError(f"bad local header for {entry.name}")
    nlen, elen = struct.unpack_from("<HH", header, 26)
    body_start = entry.local_header_offset + 30 + nlen + elen
    body = _range_bytes(url, body_start, body_start + entry.compressed_size - 1)
    if entry.method == 8:
        raw = zlib.decompress(body, -15)
    elif entry.method == 0:
        raw = body
    else:
        raise ManifestError(
            f"{entry.name}: unsupported ZIP compression method {entry.method}"
        )
    if len(raw) != entry.uncompressed_size:
        raise ManifestError(
            f"{entry.name}: size mismatch "
            f"(got {len(raw)}, expected {entry.uncompressed_size})"
        )
    if zlib.crc32(raw) & 0xFFFFFFFF != entry.crc32:
        raise ManifestError(f"{entry.name}: CRC32 mismatch")
    return raw


def _remote_entries(url: str) -> list[ZipEntry]:
    total = _remote_size(url)
    # The ZIP end record and central directory are at the tail. 4 MiB is
    # enough for this IPSW family; retry with a larger tail if needed.
    tail_len = min(total, 4 * 1024 * 1024)
    tail_start = total - tail_len
    tail = _range_bytes(url, tail_start, total - 1)

    eocd = tail.rfind(b"PK\x05\x06")
    if eocd < 0:
        raise ManifestError(f"{url}: ZIP end-of-central-directory not found")
    (
        _disk,
        _cd_disk,
        _this_disk_entries,
        total_entries,
        cd_size,
        cd_offset,
        _comment_len,
    ) = struct.unpack_from("<HHHHIIH", tail, eocd + 4)

    # ZIP64 end-of-central-directory locator.
    z64_locator = tail.rfind(b"PK\x06\x07")
    if z64_locator >= 0 and (cd_offset == 0xFFFFFFFF or cd_size == 0xFFFFFFFF):
        z64_offset = struct.unpack_from("<Q", tail, z64_locator + 8)[0]
        z64 = _range_bytes(url, z64_offset, z64_offset + 55)
        if z64[:4] != b"PK\x06\x06":
            raise ManifestError(f"{url}: bad ZIP64 end record")
        (
            _sig,
            _size,
            _made,
            _need,
            _diskno,
            _cd_diskno,
            total_entries,
            total_entries2,
            cd_size,
            cd_offset,
        ) = struct.unpack_from("<4sQHHIIQQQQ", z64, 0)
        total_entries = total_entries2

    cd = _range_bytes(url, cd_offset, cd_offset + cd_size - 1)
    return _parse_central_directory(cd, total_entries)


def read_remote_entry(url: str, entry_name: str) -> bytes:
    entries = _remote_entries(url)
    for entry in entries:
        if entry.name == entry_name:
            return _read_remote_entry(url, entry)
    raise ManifestError(f"{url}: entry not found: {entry_name}")


def read_remote_manifest(url: str) -> bytes:
    return read_remote_entry(url, "BuildManifest.plist")


# ---------------------------------------------------------------------------
# Manifest helpers
# ---------------------------------------------------------------------------

def read_manifest_bytes(source: str) -> bytes:
    if source.startswith("http://") or source.startswith("https://"):
        return read_remote_manifest(source)
    return read_local_manifest(Path(source))


def load_manifest(source: str) -> Dict[str, Any]:
    try:
        return plistlib.loads(read_manifest_bytes(source))
    except Exception as exc:
        if isinstance(exc, ManifestError):
            raise
        raise ManifestError(f"could not parse BuildManifest from {source}: {exc}") from exc


def _identity_paths(identity: Dict[str, Any]) -> Dict[str, str]:
    paths: Dict[str, str] = {}
    for key, value in identity.get("Manifest", {}).items():
        if not isinstance(value, dict):
            continue
        info = value.get("Info", {})
        path = info.get("Path")
        if isinstance(path, str) and path:
            paths[key] = path
    return paths


def find_identity(
    manifest: Dict[str, Any],
    product_type: str,
    variant: str = DEFAULT_VARIANT,
    allow_upgrade_fallback: bool = True,
) -> Identity:
    supported = manifest.get("SupportedProductTypes", [])
    if product_type not in supported:
        raise ManifestError(
            f"manifest does not support {product_type}; "
            f"supported={', '.join(supported) or '(none)'}"
        )
    candidates = [
        (index, identity)
        for index, identity in enumerate(manifest.get("BuildIdentities", []))
        if identity.get("Ap,ProductType") == product_type
    ]
    if not candidates:
        raise ManifestError(f"no BuildIdentities entry for {product_type}")

    selected = None
    for index, identity in candidates:
        if identity.get("Info", {}).get("Variant") == variant:
            selected = (index, identity)
            break
    if selected is None and allow_upgrade_fallback:
        for index, identity in candidates:
            if identity.get("Info", {}).get("Variant") == UPGRADE_VARIANT:
                selected = (index, identity)
                break
    if selected is None:
        variants = ", ".join(
            identity.get("Info", {}).get("Variant", "?")
            for _, identity in candidates
        )
        raise ManifestError(
            f"{product_type}: no {variant!r} identity; available variants: {variants}"
        )

    index, identity = selected
    info = identity.get("Info", {})
    return Identity(
        index=index,
        product_type=identity.get("Ap,ProductType", product_type),
        variant=info.get("Variant", ""),
        board_id=identity.get("ApBoardID", ""),
        chip_id=identity.get("ApChipID", ""),
        target=identity.get("Ap,Target", ""),
        target_type=identity.get("Ap,TargetType", ""),
        device_class=info.get("DeviceClass", ""),
        paths=_identity_paths(identity),
    )


def manifest_summary(manifest: Dict[str, Any], product_type: str) -> Dict[str, Any]:
    identity = find_identity(manifest, product_type)
    return {
        "product_version": manifest.get("ProductVersion"),
        "build_version": manifest.get("ProductBuildVersion"),
        "supported_product_types": manifest.get("SupportedProductTypes", []),
        "identity": asdict(identity),
        "components": identity.paths,
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _cmd_inspect(args: argparse.Namespace) -> int:
    manifest = load_manifest(args.source)
    if args.product:
        summary = manifest_summary(manifest, args.product)
    else:
        summary = {
            "product_version": manifest.get("ProductVersion"),
            "build_version": manifest.get("ProductBuildVersion"),
            "supported_product_types": manifest.get("SupportedProductTypes", []),
            "identities": [
                {
                    "index": i,
                    "product_type": b.get("Ap,ProductType"),
                    "variant": b.get("Info", {}).get("Variant"),
                    "board_id": b.get("ApBoardID"),
                    "chip_id": b.get("ApChipID"),
                    "target": b.get("Ap,Target"),
                    "target_type": b.get("Ap,TargetType"),
                }
                for i, b in enumerate(manifest.get("BuildIdentities", []))
            ],
        }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


def _cmd_extract_entry(args: argparse.Namespace) -> int:
    source = args.source
    if source.startswith(("http://", "https://")):
        payload = read_remote_entry(source, args.entry)
    else:
        payload = read_local_entry(Path(source), args.entry)
    Path(args.output).write_bytes(payload)
    print(f"wrote {args.output} ({len(payload)} bytes)")
    return 0


def _cmd_extract(args: argparse.Namespace) -> int:
    payload = read_manifest_bytes(args.source)
    Path(args.output).write_bytes(payload)
    print(f"wrote {args.output} ({len(payload)} bytes)")
    return 0


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    inspect = sub.add_parser("inspect", help="print manifest identity/component map")
    inspect.add_argument("--source", required=True, help="IPSW/ZIP/plist path or URL")
    inspect.add_argument("--product", help="product type, e.g. iPad8,5")
    inspect.set_defaults(func=_cmd_inspect)

    extract = sub.add_parser("extract", help="write BuildManifest.plist to a file")
    extract.add_argument("--source", required=True, help="IPSW/ZIP path or URL")
    extract.add_argument("--output", required=True, help="destination .plist")
    extract.set_defaults(func=_cmd_extract)

    extract_entry = sub.add_parser("extract-entry", help="write one IPSW member")
    extract_entry.add_argument("--source", required=True)
    extract_entry.add_argument("--entry", required=True, help="exact ZIP member path")
    extract_entry.add_argument("--output", required=True)
    extract_entry.set_defaults(func=_cmd_extract_entry)

    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        return args.func(args)
    except ManifestError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
