<p align="center">
  <img src="darkos-icon.png" alt="Dark-OS logo" width="180">
</p>

<h1 align="center">Dark-OS</h1>

<p align="center"><strong>Control Everything.</strong><br>
An experimental Arch Linux-based desktop operating-system project.</p>

<p align="center">
  <a href="https://github.com/Darkness0258/Dark-OS/actions/workflows/build-iso.yml"><img src="https://github.com/Darkness0258/Dark-OS/actions/workflows/build-iso.yml/badge.svg" alt="Build ISO workflow"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/platform-x86__64-informational" alt="x86_64 platform">
</p>

---

## Overview

Dark-OS is a custom Linux desktop project built as an ArchISO profile. It combines an Arch Linux base, the Hyprland Wayland compositor, a custom GTK desktop shell, a curated application environment, and a graphical Calamares installer.

The project focuses on a cohesive desktop experience: a consistent visual system, practical system controls, native desktop utilities, configurable software, and a build process that can be tested and improved openly.

> **Project status:** Dark-OS is experimental and under active development. Features, installation behavior, hardware support, and security configuration can change. Do not use it as your only operating system or on critical systems. Test it in a virtual machine first, keep backups, and review the current verification notes before installing it.

## What it includes

- **Arch Linux base:** a rolling-release foundation with pacman and access to the Arch ecosystem.
- **Hyprland desktop:** a Wayland compositor with tiling and floating window management.
- **Custom desktop shell:** GTK-based dock and Command Center, with Waybar providing the status bar.
- **Native desktop utilities:** project-built applications and controls for settings, files, terminal, task management, system information, and other desktop workflows.
- **Graphical installer:** a Calamares-based installation flow.
- **Optional security tooling:** security-related packages and opt-in BlackArch tool groups. These tools are not enabled or appropriate for every user and do not make the system security-certified.
- **Compatibility options:** selected Windows applications and games may run through Wine, Proton, or related tools, subject to application and hardware compatibility.
- **Virtual-machine performance profile:** a reduced-effects profile is used for detected virtual-machine environments to avoid unnecessary rendering overhead.

The exact implementation and verification state of individual features are documented in [docs/STATUS.md](docs/STATUS.md). The planned architecture and outstanding work are tracked in [docs/MASTER-PLAN.md](docs/MASTER-PLAN.md).

## Desktop preview

<p align="center">
  <img src="preview.webp" alt="Dark-OS desktop preview" width="760">
</p>

*This image represents an earlier desktop design. Consult the current status document for the latest shell layout and known differences.*

## Build Dark-OS

### Option 1: Build on Arch Linux

Use an Arch Linux build environment with the ArchISO tooling installed:

```bash
sudo pacman -S --needed archiso mkinitcpio git

git clone https://github.com/Darkness0258/Dark-OS.git
cd Dark-OS
sudo bash build-iso.sh
```

### Option 2: Build with Docker

The repository includes a Docker-based Arch build environment. On Windows, use Docker Desktop with Linux containers enabled. From the repository root, run:

```powershell
docker compose run --rm --build darkos
```

For a debug build that retains temporary build directories:

```powershell
docker compose -f compose.yaml -f compose.debug.yaml run --rm --build darkos
```

The build writes ISO artifacts to `out/`. A verified build also refreshes `out/darkos.iso` as a stable path to the latest verified image.

### Verify a build

After building an ISO, run the repository's verification script:

```bash
bash ci/verify-iso.sh out/darkos.iso
```

For shell syntax checks:

```bash
bash -n build-iso.sh
```

The project also has automated tests under `ci/` and a GitHub Actions workflow. See [AGENTS.md](AGENTS.md) for the repository's test commands, environment requirements, and contribution conventions. Check the [Actions history](https://github.com/Darkness0258/Dark-OS/actions) for the latest CI result; a historical successful run is not proof that the current commit has passed.

## Repository layout

```text
.
├── airootfs/                 # Files and configuration included in the live system
├── ci/                       # Build helpers, verification scripts, and tests
├── docs/                     # Project plan, status, and application audit
├── .github/workflows/        # GitHub Actions build workflow
├── build-iso.sh              # Native ISO build entry point
├── Dockerfile                # Containerized Arch build environment
├── compose.yaml              # Docker Compose build configuration
├── packages.x86_64           # Packages selected for the ISO
├── pacman.conf               # Package repository configuration
├── profiledef.sh              # ArchISO profile metadata
├── TESTING-MANUAL.md          # Manual test procedures
├── AGENTS.md                 # Contributor and repository guidelines
└── CLAUDE.md                 # Detailed project architecture and build invariants
```

## Development and contribution

Contributions are welcome. Useful areas include reproducible bug reports, installer and boot reliability, hardware compatibility, accessibility, desktop usability, test coverage, documentation, and build-system improvements.

Before opening a pull request:

1. Read [AGENTS.md](AGENTS.md), [docs/STATUS.md](docs/STATUS.md), and the relevant sections of [docs/MASTER-PLAN.md](docs/MASTER-PLAN.md).
2. Open an issue for substantial changes so the proposed behavior and scope can be discussed.
3. Keep pull requests focused. Explain the problem, the implementation, and any user-visible impact.
4. Include the tests and commands you ran. For desktop, installer, or boot changes, state whether they were tested in a VM or on physical hardware.
5. Clearly identify anything that remains unverified. Do not describe a feature as tested on hardware unless it actually was.

Bug reports should include the Dark-OS commit or ISO version, hardware or VM configuration, reproduction steps, expected behavior, and relevant logs with personal information removed.

## Security and responsible use

Dark-OS includes security-related tools and configuration, but it is not a security certification, penetration-testing authorization, or guarantee of system protection. Review the configuration before use, keep the base system and packages updated, and use security tools only on systems and networks for which you have permission.

## License and third-party software

The original Dark-OS project-authored source code, scripts, configuration files, and documentation are licensed under the [MIT License](LICENSE), except where a file or asset identifies a different license or third-party origin.

**The MIT License does not relicense third-party software or assets.** Arch Linux, BlackArch, Hyprland, Calamares, GTK, Waybar, package contents, fonts, icons, wallpapers, and other upstream components remain under their respective licenses and copyright notices. When using or redistributing those components or a built ISO, review and comply with each upstream license and applicable attribution or source-distribution requirements. The root `LICENSE` applies only to original project material for which the project maintainer has the right to grant that license.

## Upstream projects

Dark-OS builds on work from the broader Linux ecosystem, including:

- [Arch Linux](https://archlinux.org/)
- [BlackArch Linux](https://blackarch.org/)
- [Hyprland](https://hypr.land/)
- [Calamares](https://calamares.io/)
- [Waybar](https://github.com/Alexays/Waybar)
- [GTK](https://www.gtk.org/)

Dark-OS is an independent community project and is not an official Arch Linux, BlackArch, Hyprland, or Calamares release, nor is it endorsed by those projects.

---

<p align="center">Built with care by <a href="https://github.com/Darkness0258">Darkness0258</a>.</p>
