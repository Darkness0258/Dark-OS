#!/usr/bin/env python3
"""Generate Dark-OS release metadata: manifest JSON, SPDX-style SBOM JSON,
and SHA256SUMS for built ISO artifacts. Stdlib only.

Usage:
    python3 ci/generate-release-metadata.py \
        --iso out/darkos-2026.12.26-x86_64.iso \
        --pkglist /path/to/pkglist.x86_64.txt \
        --version v205 \
        --commit 639056d1 \
        --out-dir out
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_pkglist(text: str) -> list[dict[str, str]]:
    packages: list[dict[str, str]] = []
    for raw in (text or "").splitlines():
        parts = raw.strip().split()
        if len(parts) >= 2:
            packages.append({"name": parts[0], "version": parts[1]})
        elif len(parts) == 1:
            packages.append({"name": parts[0], "version": "unknown"})
    return packages


def find_pkg_version(packages: list[dict[str, str]], pkg_name: str) -> str:
    for item in packages:
        if item["name"] == pkg_name:
            return item["version"]
    return "unknown"


def build_manifest(
    *,
    iso_path: Path,
    version: str,
    commit: str,
    packages: list[dict[str, str]],
    build_date: str | None = None,
) -> dict:
    return {
        "product": "Dark-OS",
        "version": version,
        "commit": commit,
        "build_date": build_date or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "architecture": "x86_64",
        "firmware": "UEFI-only",
        "iso_file": iso_path.name,
        "iso_size_bytes": iso_path.stat().st_size,
        "iso_sha256": sha256_file(iso_path),
        "hyprland_version": find_pkg_version(packages, "hyprland"),
        "kernel_version": find_pkg_version(packages, "linux"),
        "kernel_lts_version": find_pkg_version(packages, "linux-lts"),
        "calamares_version": find_pkg_version(packages, "calamares"),
        "package_count": len(packages),
        "reproducible_build_verified": False,
        "verification": {
            "iso_payload_check": "ci/verify-iso.sh",
            "vm_boot_verified": False,
            "physical_hardware_verified": False,
        },
    }


def build_sbom(
    *,
    version: str,
    commit: str,
    packages: list[dict[str, str]],
    build_date: str | None = None,
) -> dict:
    created = build_date or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    return {
        "spdxVersion": "SPDX-2.3",
        "dataLicense": "CC0-1.0",
        "SPDXID": "SPDXRef-DOCUMENT",
        "name": f"Dark-OS-{version}",
        "documentNamespace": f"https://github.com/Darkness0258/Dark-OS/releases/tag/{version}",
        "creationInfo": {
            "created": created,
            "creators": [f"Tool: darkos-release-metadata ({commit})"],
        },
        "packages": [
            {
                "SPDXID": f"SPDXRef-Pkg-{idx}",
                "name": item["name"],
                "versionInfo": item["version"],
                "downloadLocation": "NOASSERTION",
                "licenseConcluded": "NOASSERTION",
                "supplier": "Organization: Arch Linux / upstream",
            }
            for idx, item in enumerate(packages, start=1)
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--iso", required=True, type=Path)
    parser.add_argument("--pkglist", required=True, type=Path)
    parser.add_argument("--version", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--out-dir", required=True, type=Path)
    args = parser.parse_args(argv)

    if not args.iso.is_file():
        print(f"ISO file not found: {args.iso}", file=sys.stderr)
        return 1
    if not args.pkglist.is_file():
        print(f"pkglist file not found: {args.pkglist}", file=sys.stderr)
        return 1

    args.out_dir.mkdir(parents=True, exist_ok=True)
    packages = parse_pkglist(args.pkglist.read_text(encoding="utf-8", errors="replace"))
    build_date = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    manifest = build_manifest(
        iso_path=args.iso,
        version=args.version,
        commit=args.commit,
        packages=packages,
        build_date=build_date,
    )
    sbom = build_sbom(version=args.version, commit=args.commit, packages=packages, build_date=build_date)

    manifest_path = args.out_dir / "darkos-manifest.json"
    sbom_path = args.out_dir / "darkos-sbom.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    sbom_path.write_text(json.dumps(sbom, indent=2) + "\n", encoding="utf-8")

    targets = [args.iso] + sorted(args.out_dir.glob("darkos-iso-part-*")) + [manifest_path, sbom_path]
    lines = [f"{sha256_file(path)}  {path.name}" for path in targets if path.is_file()]
    (args.out_dir / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote manifest, SBOM ({len(packages)} packages), and SHA256SUMS to {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
