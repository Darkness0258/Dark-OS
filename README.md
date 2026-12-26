<p align="center">
  <img src="darkos-icon.png" alt="Dark-OS logo" width="180">
</p>

<h1 align="center">Dark-OS</h1>

<p align="center"><strong>Control Everything.</strong><br>
An experimental Arch Linux-based desktop OS with a custom Hyprland/GTK shell, Calamares installer, and ArchISO build pipeline.</p>

<p align="center">
  <a href="https://github.com/Darkness0258/Dark-OS/actions/workflows/build-iso.yml"><img src="https://github.com/Darkness0258/Dark-OS/actions/workflows/build-iso.yml/badge.svg" alt="Build ISO workflow"></a>
  <a href="https://github.com/Darkness0258/Dark-OS/releases/latest"><img src="https://img.shields.io/github/v/release/Darkness0258/Dark-OS?label=latest%20build" alt="Latest release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/platform-x86__64-informational" alt="x86_64 platform">
  <a href="CONTRIBUTING.md"><img src="https://img.shields.io/badge/PRs-welcome-brightgreen.svg" alt="PRs welcome"></a>
</p>

---

## Introduction

**Dark-OS** is an independent, experimental Arch Linux respin built as a reproducible `archiso` profile. It pairs a rolling Arch Linux base and the **Hyprland** Wayland compositor with a custom **GTK3 + `gtk-layer-shell`** desktop shell ("Calm Dark"), a suite of native desktop utilities, a **Calamares** graphical installer, and an automated GitHub Actions ISO build and verification pipeline.

> **Project status — Experimental / Pre-alpha:** Dark-OS is under active development and has **not** completed boot, install, or real-hardware verification on current `main` (see [Current implementation status](#current-implementation-status)). Do **not** use it as your primary operating system or on critical machines. Always test in a virtual machine first and keep backups.

## Purpose and vision

Dark-OS explores a focused desktop-Linux design goal: an Arch-based environment with a calm, consistent UI, transparent security controls, opt-in software management, and an openly inspectable build pipeline. The long-term plan ([docs/MASTER-PLAN.md](docs/MASTER-PLAN.md)) prioritizes reliable installation, safe updates with rollback, hardware compatibility, keyboard-first accessibility, and honest status reporting over decorative chrome or unverified feature claims.

*Note:* The earlier AI assistant was removed on 2026-10-17 (and remaining leftovers were removed on 2026-10-19). `ci/test-polish.py` (`RemovalTests`) actively prevents those files and references from returning.

## Current features

The table below distinguishes what is **implemented in the repository and covered by automated CI checks** from what **still requires boot or real-hardware verification**.

| Area | Implemented in source | Boot / hardware verified on `HEAD`? |
| --- | --- | --- |
| **Base & repositories** | Arch Linux (`x86_64`) via `archiso` with zstd-compressed squashfs; `[multilib]`, `[chaotic-aur]`, and pinned `[blackarch]` HTTPS endpoints in `pacman.conf` | Built & payload-verified in CI; not boot-tested on `HEAD` |
| **Compositor & session** | Hyprland **0.57+** native Lua config (`hyprland.lua` + centralized `darkos_shell/hypr.py`), `start-hyprland` auto-seeding, `greetd` + `ReGreet` (under `cage`) for installed login, `hyprlock` + `hypridle` locking (Lua DPMS syntax), Plymouth boot splash, Waybar status bar, `mako` notifications | Automated-test verified; not boot-tested on `feat/darkos-complete-platform` |
| **Calm Dark shell** | Single GTK3 + `gtk-layer-shell` process (`darkos-shell.py`): floating frosted dock (`Apps` launcher, divider, pinned apps) and solid top-right Command Center (toggles for Wi-Fi, Bluetooth, Night Light, Focus, Airplane; volume/brightness sliders; notifications from `makoctl`; media when active; CPU/memory/disk/GPU rows; calendar) | Headless sway + Xvfb tested; not tested on Hyprland |
| **Design token system** | OKLCH tonal palette (`darkos_shell/palette.py`), contrast validation, `tokens.py`, `css.py`, and `tools/gen-theme.py` (with CI drift check `--check`) | Tested in CI (`test-design-tokens.py`) |
| **Native apps & launchers** | 34 `darkos-*.py` scripts and 25 `.desktop` launchers in `airootfs/usr/share/applications/` (including Files, The Void terminal v2, Settings, Store, Task Manager, Welcome, Security Center, Network Center, Backup, Dashboard, DevHub, Downloads, Gallery, Gaming Hub, Mail, Mission, Notes, Reader, Calculator, Calendar, Clipboard, Clock, Emoji Picker, BlackArch Tool Installer, Install DarkOS) | Constructed/smoked under Xvfb; unverified on booted Dark-OS |
| **The Void v2 terminal** | `darkos-terminal.py` + `darkos_void/` package: split panes, scrollback search, engagement workspace (`~/engagements/<name>`), session logging, save scrollback, BlackArch tool launcher, clickable URL/IP/hash/CVE matching, command palette | Tested with real shells under Xvfb; live mouse click-to-context-menu unverified |
| **Opt-in Store** | `darkos-store.py` + `store_catalog.py`/`store_actions.py`/`store_browse.py`/`pack_picker.py`: Browse & Packs tabs, 38 curated apps (31 Arch, 7 Flathub) across 6 starter packs, Shield-gated pacman/AUR install scripts, Flathub labelled `Unscanned`, keep-or-delete app data prompt, "Pick your extras" Welcome page | Tested with fake binaries + live pacman DB lookup in CI; unverified end-to-end against real installs |
| **Settings** | Unified app including Themes, Wallpaper picker (9 shipped wallpapers + custom image via `swaybg`), Performance (Lite/Full + renderer auto/software/hardware), Dock, Display (read-back check against `hyprctl`), Power & sleep (AC/battery `hypridle.conf`), Accessibility (High Contrast, Orca toggle, magnifier), Updates (checkupdates + `darkos-mirrors.py` mirror ranking), About | Tested against mocked backends in CI; unverified on real Hyprland/hardware |
| **Installer** | Calamares (`3.4.2`, pinned in `ci/build-calamares.sh`) via `darkos-installer` live-session wrapper, Btrfs default with `luks1` option, guarded `darkos-grub-install.sh` (`--removable --no-nvram`, `flock`, atomic `grub.cfg`), live-cleanup job, first-boot repair unit (`ConditionPathExists=!/run/archiso`) | Config validated & packaged in CI; install flow not re-run on `HEAD` |
| **Security baseline** | Inbound default-deny `nftables.conf` (no unconditional TCP/22 on installed systems; live-ISO SSH isolated to `darkos-live-ssh-fw.service`), ClamAV on-demand & Watch (`darkos-protect.py` / `shield.py`), quarantine, AIDE/rkhunter (`darkos-integrity-check.py`), Vault/Encrypt (`PBKDF2-HMAC-SHA256` + Fernet), hourly read-only Btrfs snapshots (`darkos-snapshot.py`), truthful Security Center Status tab, hardened `darkos-sandbox-launch.py` (unwired pending Wayland verification), opt-in BlackArch tool groups, `TrustAll` rejected by `ci/verify-iso.sh` | Unit/static tested; real-hardware firewall, Btrfs, AIDE/rkhunter unverified |
| **Base safety nets, packaging & updates** | `linux-lts`, `zram-generator`, `fwupd`, `cups`, `xdg-desktop-portal-gtk`, `gnome-keyring`, `snapper`/`snap-pac`/`grub-btrfs`, `pciutils`, `smartmontools` in `packages.x86_64`; opt-in gaming/compat apps moved to Store starter packs; 8 modular PKGBUILDs under `packaging/`; Update Center (`darkos-update-center.py`) with pre-update safety sequence & snapshot listing; CSV perf logger (`darkos-perf-bench.py`); Settings > Hardware (`hardware.py`); Web App launcher helper (`webapps.py`); Urdu RTL / Japanese IME helper (`i18n.py`) | Pure-Python tested; Arch ISO build, repo signing, Snapper rollback, and hardware tests pending |

Optional Windows compatibility tooling (`wine`, `wine-gecko`, `wine-mono`, `winetricks`, `steam`, `lutris`) and Android tooling (`waydroid`) are currently included in `packages.x86_64` while the planned base-image diet (Phase P4) is pending. Results vary by application and hardware; Dark-OS does **not** run macOS applications.

*Not yet implemented:* Dark-OS native package repo/PKGBUILDs (Phase P5), snapshot-before-update Update Center with bootable GRUB rollback (Phase P6), Hyprland Lua config & shared `hypr.py` adapter (Phase P2), active per-app bubblewrap sandboxing (`darkos-sandbox-launch.py` exists but is currently unwired), and `linux-lts` / `zram-generator` / `fwupd` / `cups` integration.

## Architecture overview

Dark-OS separates build-time ISO assembly from runtime desktop components:

```mermaid
flowchart TD
    A["packages.x86_64 + pacman.conf + profiledef.sh"] --> B["build-iso.sh"]
    C["airootfs/ (shell, apps, Calamares, systemd, XDG configs)"] --> B
    D["ci/build-calamares.sh (pinned Calamares 3.4.2)"] --> B
    B --> E["4-stage checks: source, staged profile, SquashFS, final ISO"]
    E --> F["ci/verify-iso.sh"]
    F --> G["out/darkos-YYYY.MM.DD-x86_64.iso"]
    G --> H["Live ISO (/run/archiso exists): autologin + Hyprland + Calamares"]
    H --> I["Installed system (no /run/archiso): greetd/ReGreet + GRUB + Hyprland"]
```

- **Build pipeline:** `build-iso.sh` stages a clean ArchISO `releng` profile, enforces `0755` modes, LF line endings, and `#!` shebangs, injects a `[darkos-local]` repo containing the pinned Calamares package, writes `/etc/darkos-build-sha`, builds the ISO, verifies byte-identical scripts inside the SquashFS, and runs `ci/verify-iso.sh`.
- **Live vs. installed discriminator:** `/run/archiso` controls live-only behaviors (`darkos-tty1-login`, `darkos-installer`, `darkos-welcome.py`, `darkos-firstboot-tools`, and `ConditionPathExists=!/run/archiso` systemd units).
- **Shell process:** `darkos-shell.py` owns a single `Gtk.Application` exposing two layer-shell surfaces (`darkos-dock` and `darkos-center`), plus Waybar as the top bar. Blocking work is dispatched to worker threads and fed back via `GLib.idle_add`; hidden panel timers pause on unmap.
- **Installer pipeline:** `darkos-installer` suspends shell overlays (`--installer-mode on`), launches Calamares with preserved Wayland/D-Bus env vars, runs `removeuser` and `shellprocess@live-cleanup` before `users` and `packages`, installs GRUB via `shellprocess@bootloader-install` (`darkos-grub-install.sh`), and initializes the persistent pacman keyring.

## Desktop preview

<p align="center">
  <img src="preview.webp" alt="Early Dark-OS concept mockup (historical design, not current Calm Dark build)" width="760">
</p>

*This image is an **early concept mockup** (identical to `design/reference.webp`), not a live screenshot of the current build. It depicts elements that have since been removed (the AI assistant card, left icon rail, weather widget, circular ring gauges, and dock center orb) and placeholder hardware specs (such as "RTX 4080") that do not represent Dark-OS benchmarks or requirements. Real compositor screenshots from the current Calm Dark desktop are still needed — see [CONTRIBUTING.md](CONTRIBUTING.md) and [docs/STATUS.md](docs/STATUS.md).*

## Current implementation status

- **Latest verified CI release on `main` (`639056d`):** Release [`v204`](https://github.com/Darkness0258/Dark-OS/releases/tag/v204) (workflow run [`51942477473`](https://github.com/Darkness0258/Dark-OS/actions/runs/51942477473), **success**, 2026-12-26; built with Hyprland `0.57.2-5` and Linux `7.3.11.arch1-2`). Note: `v204` shipped legacy `hyprland.conf`, causing Hyprland 0.57.2's autogenerated `hyprland.lua` banner in VMware **[R]**.
- **Branch `feat/darkos-complete-platform`:** Migrates to `hyprland.lua` + `darkos_shell/hypr.py`, resolves issues #3–#8 (and hardens #10), moves heavy optional apps to Store packs, adds `linux-lts`/`zram-generator`/`fwupd`/`cups`/portals/keyring/Snapper packages, modular PKGBUILDs (`packaging/`), Update Center, Hardware diagnostics, CSV perf logger, Security Status tab, web apps & i18n helpers, and release manifest/SBOM generation. **Not yet CI-built or VM/hardware-verified.**
- **Unverified:** No ISO built since the 2026-10-17 AI removal has been reported booted, installed, or hardware-tested on a VM or physical machine. Do **not** assume green CI equals verified boot or desktop performance.
- Detailed status and known gaps: [docs/STATUS.md](docs/STATUS.md), [docs/APP-AUDIT.md](docs/APP-AUDIT.md), and [progress-tracker.md](progress-tracker.md).

## Hardware and system requirements

Only requirements evidenced by repository configuration and testing documentation are listed below:

- **Architecture:** `x86_64` only (`profiledef.sh`).
- **Firmware:** **UEFI only** (live image boots with `uefi.systemd-boot`; installed system uses UEFI GRUB `--removable --no-nvram`). Legacy BIOS is not supported.
- **ISO download size:** ~3.2 GB for Release `v203` (split into `darkos-iso-part-aa` and `darkos-iso-part-ab`).
- **VM reference configuration** (from [TESTING-MANUAL.md](TESTING-MANUAL.md), VMware Workstation):
  - Firmware: UEFI
  - RAM: 4 GB minimum (6 GB recommended)
  - CPUs: 2 minimum (4 recommended)
  - Graphics: 3D acceleration enabled with 256 MB+ graphics memory (software rendering fallback also exists)
  - Disk: 40 GB+
- **Physical hardware:** No formal minimum hardware specification, battery-life measurement, or GPU compatibility matrix has been verified yet.

## Installation and ISO building

### Option 1: Download the latest CI-built ISO

CI splits built ISOs into 1,900 MB parts for GitHub Releases (latest: [`v203`](https://github.com/Darkness0258/Dark-OS/releases/tag/v203)). Download every `darkos-iso-part-*` asset into the same directory, then reassemble:

**Linux / macOS:**

```bash
cat darkos-iso-part-* > darkos.iso
```

**Windows (`cmd.exe`):**

```cmd
copy /b darkos-iso-part-aa + darkos-iso-part-ab darkos.iso
```

Boot the ISO in UEFI mode (QEMU example below, or VMware Workstation using the reference settings above), connect to the network, and click **Install DarkOS** (runs `darkos-installer` / Calamares).

### Option 2: Build natively on Arch Linux

```bash
sudo pacman -S --needed archiso mkinitcpio git

git clone https://github.com/Darkness0258/Dark-OS.git
cd Dark-OS
sudo bash build-iso.sh
```

The build writes `out/darkos-YYYY.MM.DD-x86_64.iso` and refreshes `out/darkos.iso` to point to the latest verified image. Set `DARKOS_KEEP_WORK=1` to keep temporary build directories when debugging.

### Option 3: Build with Docker (Windows and non-Arch hosts)

Dark-OS includes a privileged Arch Linux builder container (`Dockerfile`, `compose.yaml`, `ci/docker-build-iso.sh`). On **Windows**, install **Docker Desktop** with **Linux containers** enabled (WSL 2 / Hyper-V backend), clone the repository, and run from the repository root in PowerShell:

```powershell
docker compose run --rm --build darkos
```

For a debug build that retains temporary `/tmp` build directories inside a Docker volume:

```powershell
docker compose -f compose.yaml -f compose.debug.yaml run --rm --build darkos
```

The container stages the Windows checkout onto a Linux filesystem before enforcing executable modes, caches downloaded pacman packages in the `darkos-iso-pacman-cache` volume, verifies the generated ISO, and writes artifacts to `out/`.

### Boot a built ISO in QEMU (UEFI)

```bash
cp /usr/share/edk2/x64/OVMF_VARS.4m.fd /tmp/darkos-vars.fd
qemu-system-x86_64 \
  -m 4096 \
  -enable-kvm \
  -cdrom out/darkos.iso \
  -drive if=pflash,format=raw,readonly=on,file=/usr/share/edk2/x64/OVMF_CODE.4m.fd \
  -drive if=pflash,format=raw,file=/tmp/darkos-vars.fd
```

## Testing and verification

### Post-build ISO verification

```bash
bash ci/verify-iso.sh out/darkos.iso
```

This extracts the ISO's SquashFS and initramfs and verifies payload files, `0755` executable modes, script syntax, Waybar/Hyprland/greetd/Plymouth configs, systemd symlinks, package list entries, byte-identical scripts, and absence of `TrustAll` in the packaged runtime `pacman.conf`.

### Static checks and automated tests

```bash
# Conflict markers
python3 ci/test-no-conflict-markers.py

# Shell syntax
for script in build-iso.sh profiledef.sh ci/*.sh; do bash -n "$script"; done

# Python syntax
python3 -m py_compile airootfs/usr/local/bin/darkos-shell.py

# Theme token sync
python3 tools/gen-theme.py --check

# Pure-Python unit tests (example)
python3 ci/test-app-kit.py
python3 ci/test-registration.py
python3 ci/test-ci-coverage.py

# GTK tests (require Xvfb + D-Bus)
xvfb-run -a dbus-run-session -- python3 ci/test-design-tokens.py
xvfb-run -a dbus-run-session -- python3 ci/test-command-center.py

# Real shell on a headless sway compositor (not Hyprland)
bash ci/headless/run-all.sh
```

See `.github/workflows/build-iso.yml` for the complete list of CI test commands (`ci/test-ci-coverage.py` fails if any `ci/test-*` file is omitted) and [TESTING-MANUAL.md](TESTING-MANUAL.md) for manual VM and hardware checks.

## Repository structure

```text
.
├── .github/
│   ├── ISSUE_TEMPLATE/       # Bug report & feature request forms
│   ├── PULL_REQUEST_TEMPLATE.md
│   └── workflows/build-iso.yml  # CI validation, regression tests, ISO build & release
├── airootfs/
│   ├── etc/                  # Calamares, greetd/ReGreet, Hyprland, Waybar, mako, nftables, pacman, systemd
│   ├── home/darkos/          # Live-session profile overrides
│   ├── root/                 # ArchISO automated script hook
│   ├── usr/local/bin/        # darkos-*.py apps, darkos_shell/, darkos_void/, shell wrappers
│   └── usr/share/            # .desktop launchers, wallpapers, Calamares branding, Plymouth theme, icons
├── ci/                       # Build helpers, ISO verifier, regression tests, headless sway harness
├── design/                   # Historical UI reference mockup (reference.webp)
├── docs/                     # MASTER-PLAN.md, STATUS.md, APP-AUDIT.md
├── tools/                    # gen-theme.py (renders static theme configs from palette.py)
├── build-iso.sh              # Native ArchISO build entry point & 4-stage enforcer
├── Dockerfile                # Containerized Arch ISO builder
├── compose.yaml              # Docker Compose build service
├── compose.debug.yaml        # Debug override retaining temp build directories
├── packages.x86_64           # Package list installed into the live/target image
├── pacman.conf               # Build-time pacman configuration
├── profiledef.sh             # ArchISO metadata and file_permissions map
├── AGENTS.md                 # Repository guidelines & conventions
├── CLAUDE.md                 # Architecture reference & engineering invariants
├── CONTRIBUTING.md           # Contribution guide
├── CODE_OF_CONDUCT.md        # Contributor Covenant v2.1
├── SECURITY.md               # Vulnerability disclosure policy
├── THIRD_PARTY_NOTICES.md    # SPDX, asset provenance & upstream attribution inventory
├── TESTING-MANUAL.md         # Manual VM and laptop verification checklist
├── LICENSE                   # MIT License (original Dark-OS material only)
└── progress-tracker.md       # Running engineering log
```

## Development setup

- **Arch Linux (full ISO builds + tests):** install the dependencies listed in `.github/workflows/build-iso.yml` (`archiso`, `base-devel`, `curl`, `desktop-file-utils`, `git`, `mkinitcpio`, `pacman-contrib`, `python`, `python-yaml`, `clamav`, `gtk3`, `gtk-layer-shell`, `python-cairo`, `python-gobject`, `python-cryptography`, `python-pillow`, `vte3`, `poppler-glib`, `xorg-server-xvfb`, `xorg-xauth`).
- **Ubuntu 24.04 (running tests & headless sway without ISO builds):** see the `apt-get install` block in [CLAUDE.md](CLAUDE.md#running-the-tests-in-an-ubuntu-2404-sandbox).
- **Windows hosts:** keep LF line endings (`\n`) on all shell scripts and text configs (`.gitattributes` enforces `eol=lf`). CRLF bytes cause `exit code 126` failures at runtime and are rejected by `build-iso.sh`.
- **Fast iteration inside a VM:** edit `darkos-shell.py`, `airootfs/etc/xdg/waybar/`, or `airootfs/etc/xdg/hypr/hyprland.conf` directly and reload (`pkill -f darkos-shell.py`, `killall waybar && waybar &`, or `hyprctl reload`) before running a full ISO rebuild.

## Contributing

Contributions are welcome — especially boot/VM test logs, hardware compatibility reports, installer reliability, accessibility, security hardening, and test coverage.

1. Read [CONTRIBUTING.md](CONTRIBUTING.md), [AGENTS.md](AGENTS.md), and [docs/STATUS.md](docs/STATUS.md).
2. Follow our [Code of Conduct](CODE_OF_CONDUCT.md).
3. Browse open [issues](https://github.com/Darkness0258/Dark-OS/issues) labeled [`good first issue`](https://github.com/Darkness0258/Dark-OS/labels/good%20first%20issue) or [`help wanted`](https://github.com/Darkness0258/Dark-OS/labels/help%20wanted).
4. Submit focused pull requests with exact test commands run and honest notes on anything left unverified.

## Security and responsible use

Dark-OS includes security tooling (`nftables`, ClamAV, AIDE, `rkhunter`, Vault encryption, and opt-in BlackArch tool groups), but it is **not** security-certified, penetration-testing authorization, or a guarantee of protection. Use security tools only on systems and networks where you have explicit permission.

Do **not** report security vulnerabilities in public GitHub issues. See [SECURITY.md](SECURITY.md) for reporting guidance, supported status, and known security boundaries.

## Licensing and third-party attribution

Original Dark-OS source code, scripts, and documentation are licensed under the **[MIT License](LICENSE)** (`Copyright (c) 2026 Darkness0258`), **except** where a file or asset declares a different license or originates from a third party.

**Important:** The MIT License does **not** relicense third-party software, SPDX-tagged configuration files, fonts, icons, or images. In particular:

- Thirteen Calamares module configs under `airootfs/etc/calamares/modules/` carry `# SPDX-License-Identifier: GPL-3.0-or-later`; `mount.conf` and `airootfs/usr/share/calamares/branding/darkos/branding.desc` carry `# SPDX-License-Identifier: CC0-1.0`.
- `darkos-icon.png` (and identical copies in `airootfs/`) contains C2PA metadata indicating generation with OpenAI `gpt-image 2.0`.
- The nine bundled wallpapers (`airootfs/usr/share/backgrounds/darkos/*.jpg`) and `preview.webp`/`design/reference.webp` do not contain embedded author/license metadata; their provenance is not yet verified in the repository. (Blank `screen.png` was removed.)

See **[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)** for the full inventory and ISO redistribution considerations.

## Upstream projects

Dark-OS builds directly on open-source software from across the Linux ecosystem, including:

- [Arch Linux](https://archlinux.org/) & [ArchISO](https://gitlab.archlinux.org/archlinux/archiso)
- [BlackArch Linux](https://blackarch.org/) & [Chaotic-AUR](https://aur.chaotic.cx/)
- [Hyprland](https://hypr.land/) (`hyprlock`, `hypridle`, `hyprsunset`)
- [Calamares](https://calamares.io/)
- [Waybar](https://github.com/Alexays/Waybar), [mako](https://github.com/emersion/mako), [swaybg](https://github.com/swaywm/swaybg), [greetd / ReGreet](https://github.com/rharish101/ReGreet), [Cage](https://github.com/Hjdskes/cage)
- [GTK](https://www.gtk.org/), [gtk-layer-shell](https://github.com/wmww/gtk-layer-shell), [VTE](https://gitlab.gnome.org/GNOME/vte)
- [ClamAV](https://www.clamav.net/), [AIDE](https://aide.github.io/), [rkhunter](https://rkhunter.sourceforge.net/), [nftables](https://netfilter.org/projects/nftables/)
- [PipeWire](https://pipewire.org/), [WirePlumber](https://pipewire.pages.freedesktop.org/wireplumber/), [KDE Connect](https://kdeconnect.kde.org/)

Dark-OS is an independent community project and is **not** an official Arch Linux, BlackArch, Chaotic-AUR, Hyprland, Calamares, Waybar, or GTK product, nor is it endorsed by any of those projects.

## Roadmap

Tracked in detail in [docs/MASTER-PLAN.md](docs/MASTER-PLAN.md) (phases P0–P12):

- **P0 — Repo truth** *(mostly complete; continuous maintenance)*: AI removal guarded, all tests run in CI, docs aligned.
- **P1 — Boot truth** *(next priority)*: Boot `v203`/current `main` in VMware & QEMU, complete Calamares UEFI install, save `/boot/grub/install.log` and `hyprctl configerrors`.
- **P2 — Pin, Hyprland Lua & `hypr.py`**: Pin Arch Linux Archive date snapshot, centralize `hyprctl` calls, migrate legacy `hyprland.conf` to `hyprland.lua`.
- **P3 — Performance & lag diagnosis**: Measure idle CPU/RSS on both VM and bare metal (`docs/MASTER-PLAN.md` §9).
- **P4 — Base diet & safety nets**: Move optional gaming/media apps to Store starter packs; evaluate `linux-lts`, `zram-generator`, `fwupd`, `cups`, `xdg-desktop-portal-gtk`, and `gnome-keyring`.
- **P5 — Native packaging**: PKGBUILDs and a signed package repository so installed systems update Dark-OS components without reinstalling.
- **P6 — Safe updates & rollback**: Snapshot-before-update Update Center with bootable rollback.
- **P7–P12 — Accessibility, Store polish, real hardware & signed releases**: Keyboard-complete UI, Urdu/Japanese input, multi-machine hardware matrix, signed ISOs, and checksum manifests.

## Links

- [Issues](https://github.com/Darkness0258/Dark-OS/issues) · [Pull Requests](https://github.com/Darkness0258/Dark-OS/pulls) · [Releases](https://github.com/Darkness0258/Dark-OS/releases) · [Actions](https://github.com/Darkness0258/Dark-OS/actions)
- [ARCHITECTURE.md](docs/ARCHITECTURE.md) · [DEVELOPER-SETUP.md](docs/DEVELOPER-SETUP.md) · [RECOVERY.md](docs/RECOVERY.md) · [TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) · [RELEASE.md](docs/RELEASE.md) · [HARDWARE-MATRIX.md](docs/HARDWARE-MATRIX.md)
- [CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md) · [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) · [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)
- [AGENTS.md](AGENTS.md) · [CLAUDE.md](CLAUDE.md) · [TESTING-MANUAL.md](TESTING-MANUAL.md) · [docs/STATUS.md](docs/STATUS.md) · [docs/MASTER-PLAN.md](docs/MASTER-PLAN.md)

---

<p align="center">Maintained by <a href="https://github.com/Darkness0258">Darkness0258</a>.</p>
