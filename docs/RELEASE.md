# Dark-OS Release Engineering

## Release gates

Never promote a build past a gate until every item below has real evidence:

| Gate | Requirement |
| --- | --- |
| **Alpha 0 — Installable** | Clean ISO build, `ci/verify-iso.sh` passes, live ISO boots UEFI, Hyprland loads `hyprland.lua` with empty `hyprctl configerrors`, Calamares installs to disposable UEFI disk, installed system boots, logs archived. |
| **Alpha 1 — Usable** | All core apps open & close cleanly, Settings controls verified, `darkos-perf-bench.py` CSV baseline recorded (VM + laptop), networking/audio/lock screen verified, default-deny firewall scanned from another host, accessibility baseline tested. |
| **Beta — Maintainable** | Modular PKGBUILDs built & GPG-signed, in-place `pacman -Syu` upgrade proven in disposable VM, Update Center pre-update snapshot + GRUB rollback tested by recovering a deliberately broken update, Store tested against real `pacman`/`flatpak`, 2+ physical machines recorded. |
| **RC — Daily-drivable** | 30 days of documented daily use, zero critical unresolved bugs, signed ISO + checksums + manifest + SBOM, complete docs, security review, hardware support matrix. |

## Artifacts produced per CI build

- `darkos-iso-part-*` (1900 MB split ISO parts)
- `darkos-manifest.json` (version, commit SHA, build date, ArchISO/Hyprland/kernel versions, package count, SHA-256)
- `darkos-sbom.json` (SPDX-2.3-style package inventory generated from `/arch/pkglist.x86_64.txt`)
- `SHA256SUMS` (checksums for full ISO and split parts)
- Optional detached signature (`*.sig`) when `DARKOS_GPG_PRIVATE_KEY` is configured as a repository secret.

## Reproducibility notice

Dark-OS does **not** claim reproducible builds until outputs from two
independent build environments produce matching SHA-256 checksums.

## Support policy

Dark-OS is currently **experimental / pre-alpha** software (`x86_64`, UEFI only).
Only test on VMs or machines with full backups. Report security issues privately
per [SECURITY.md](../SECURITY.md).
