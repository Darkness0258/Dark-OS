# Contributing to Dark-OS

Thank you for your interest in Dark-OS. Dark-OS is an experimental Arch Linux-based desktop OS built as an `archiso` profile, and contributions of all sizes are welcome — from fixing documentation and triaging boot logs to hardening security defaults, improving installer reliability, and expanding test coverage.

Before participating, please read our [Code of Conduct](CODE_OF_CONDUCT.md) and review [docs/STATUS.md](docs/STATUS.md) so you know what is implemented, what is tested only in sandboxes/CI, and what remains unverified on booted hardware.

---

## Reporting bugs

Use the [Bug Report issue template](.github/ISSUE_TEMPLATE/bug_report.yml) and include:

- The Dark-OS commit SHA or ISO build version (`cat /etc/darkos-build-sha` inside a running system, or the GitHub Release tag such as `v203`).
- Environment details: VM (QEMU/VMware, firmware mode, RAM/CPUs, 3D acceleration on/off) or physical hardware (CPU, GPU/driver, RAM).
- `hyprctl version` and `hyprctl configerrors` when reporting desktop or compositor bugs.
- Clear reproduction steps, expected behavior, and actual behavior.
- Relevant logs with personal information, credentials, hostnames, and IP addresses stripped.

> **Security bugs:** Do **not** open public issues for security vulnerabilities or exploit details. Follow [SECURITY.md](SECURITY.md).

## Suggesting features

Use the [Feature Request issue template](.github/ISSUE_TEMPLATE/feature_request.yml). Before writing a large feature, open an issue to discuss scope and fit with the project boundaries in [CLAUDE.md](CLAUDE.md) and [docs/MASTER-PLAN.md](docs/MASTER-PLAN.md):

- Optional applications belong in the **Store** (`airootfs/usr/local/bin/darkos_shell/store_catalog.py`), not force-installed in the base ISO.
- BlackArch tools are opt-in tool groups, not preinstalled globally.
- System control goes through standard interfaces (D-Bus, `hyprctl`, AT-SPI, CLI tools), never raw synthetic input injection.
- Never block the GTK main thread with subprocess, network, or AT-SPI calls; perform slow work in a thread and deliver results via `GLib.idle_add`.

---

## Development environment setup

### Required dependencies

**Arch Linux (full ISO builds and complete test suite)** — same packages installed by `.github/workflows/build-iso.yml`:

```bash
sudo pacman -S --needed archiso base-devel curl desktop-file-utils git \
  mkinitcpio pacman-contrib python python-yaml clamav gtk3 gtk-layer-shell \
  python-cairo python-gobject python-cryptography python-pillow vte3 \
  poppler-glib xorg-server-xvfb xorg-xauth
```

**Ubuntu 24.04 (unit tests, GTK tests, and headless sway without ISO builds):**

```bash
sudo apt-get install -y --no-install-recommends python3-gi python3-gi-cairo \
  gir1.2-gtk-3.0 gir1.2-vte-2.91 gir1.2-gtklayershell-0.1 gir1.2-poppler-0.18 \
  xvfb dbus-x11 fonts-inter fonts-jetbrains-mono adwaita-icon-theme sway grim \
  mako-notifier libnotify-bin waybar wl-clipboard librsvg2-common \
  desktop-file-utils zip
```

**Windows developers:**

- You can edit files directly on Windows, but **all scripts and configs must keep LF (`\n`) line endings** (`.gitattributes` sets `* text=auto eol=lf`).
- To build ISOs from Windows, use Docker Desktop with Linux containers enabled (`docker compose run --rm --build darkos`). See [README.md](README.md#option-3-build-with-docker-windows-and-non-arch-hosts).

### Repository architecture

- `airootfs/usr/local/bin/` — native desktop apps (`darkos-*.py`), wrappers (`darkos-installer`, `darkos-grub-install.sh`, `start-hyprland`, etc.), and shared packages `darkos_shell/` and `darkos_void/`.
- `airootfs/usr/share/applications/` — `.desktop` launchers (must resolve to real executables and valid Adwaita `-symbolic` icon names).
- `airootfs/etc/xdg/` — Hyprland, `hypridle`, `hyprlock`, Waybar, and `mako` configurations.
- `airootfs/etc/calamares/` — Calamares installer sequence and module configs.
- `airootfs/etc/systemd/system/` — custom systemd units, timers, and enablement symlinks.
- `tools/gen-theme.py` — generates static theme files (Waybar, `mako`, ReGreet, colour lines in Hyprland/`hyprlock`/Calamares) from `darkos_shell/palette.py`.
- `ci/` — build helpers, `verify-iso.sh`, headless sway checks (`ci/headless/`), and regression tests (`ci/test-*.py`, `ci/test-*.sh`).
- `build-iso.sh`, `packages.x86_64`, `pacman.conf`, `profiledef.sh` — ArchISO build inputs.

---

## Building Dark-OS

**On Arch Linux:**

```bash
sudo bash build-iso.sh
```

**With Docker (Windows / non-Arch hosts):**

```powershell
docker compose run --rm --build darkos
```

**Verify the built ISO:**

```bash
bash ci/verify-iso.sh out/darkos.iso
```

**Boot in QEMU (UEFI):**

```bash
cp /usr/share/edk2/x64/OVMF_VARS.4m.fd /tmp/darkos-vars.fd
qemu-system-x86_64 -m 4096 -enable-kvm -cdrom out/darkos.iso \
  -drive if=pflash,format=raw,readonly=on,file=/usr/share/edk2/x64/OVMF_CODE.4m.fd \
  -drive if=pflash,format=raw,file=/tmp/darkos-vars.fd
```

Note: Do **not** skip full ISO builds when modifying `packages.x86_64`, `pacman.conf`, `profiledef.sh`, `build-iso.sh`, `airootfs/etc/calamares/`, systemd units, or file permissions.

---

## Running tests

Before opening a pull request, run every check relevant to your change:

```bash
# Check for committed merge-conflict markers
python3 ci/test-no-conflict-markers.py

# Syntax-check shell scripts
for script in build-iso.sh profiledef.sh ci/*.sh; do bash -n "$script"; done
bash -n airootfs/usr/local/bin/darkos-grub-install.sh

# Syntax-check Python scripts
python3 -m py_compile airootfs/usr/local/bin/darkos-shell.py

# Check generated theme files match darkos_shell/palette.py
python3 tools/gen-theme.py --check

# Run pure-Python tests
python3 ci/test-app-kit.py
python3 ci/test-registration.py
python3 ci/test-ci-coverage.py

# Run GTK tests (under Xvfb + D-Bus)
xvfb-run -a dbus-run-session -- python3 ci/test-design-tokens.py
xvfb-run -a dbus-run-session -- python3 ci/test-command-center.py
xvfb-run -a dbus-run-session -- python3 ci/test-ui-consistency.py

# Run the shell on headless sway (does not replace Hyprland testing)
bash ci/headless/run-all.sh
```

See `.github/workflows/build-iso.yml` for the full list of tests run in CI. Note that `ci/test-store-catalogue-live.py` queries real `pacman` databases and runs on Arch environments only.

If you add a new test file (`ci/test-*.py` or `ci/test-*.sh`), you **must** add it to `.github/workflows/build-iso.yml`, otherwise `ci/test-ci-coverage.py` fails. Prove every new test can fail (for example, by running it against the unpatched behavior).

---

## Coding and naming conventions

- **Naming:** Use lowercase `darkos-*` names for project scripts, `.desktop` launchers, and systemd units.
- **Bash scripts:** Start with a `#!` shebang, use `set -Eeuo pipefail` for build and verification scripts, pass `bash -n`, keep LF line endings, and track executable files with git mode `100755`.
- **Python scripts:** Keep executable entry points shebang-led, LF-only, and `100755`; library modules under `darkos_shell/` and `darkos_void/` use mode `0644`. Avoid blocking calls on the GTK main thread.
- **New apps or modules:** Register every new script/module in **all three** places: `build-iso.sh`, `profiledef.sh` (`file_permissions`), and `ci/verify-iso.sh`. `ci/test-registration.py` enforces this.
- **Do not use `declare -A` in `profiledef.sh`:** `mkarchiso` sources `profiledef.sh` inside a function, so `declare -A` makes `file_permissions` function-local and silently resets permissions to `0644`.
- **UI & icons:** Give every `Gtk.Button` a design-system class (`action-button`, `.primary`, `.destructive`, `toggle-button`) and every `Gtk.TreeView` `darkos-list`. Check icon names with `Gtk.IconTheme.lookup_icon` against Adwaita (avoid removed symbolic emblems tracked in `ci/test-ui-consistency.py`).
- **Palette & static themes:** Run `python3 tools/gen-theme.py` after editing `darkos_shell/palette.py`; CI fails on drift.
- **No invented metadata:** Do not hardcode fake sizes, permissions, benchmarks, or test results.

## Security expectations

- Never weaken package signature verification (`ci/verify-iso.sh` rejects `TrustAll` in the packaged runtime `pacman.conf`).
- Preserve restrictive modes on `/etc/shadow` (`0600`), `/etc/gshadow` (`0600`), `/root/.gnupg` (`0700`), and `/etc/sudoers.d` (`0750` / `0440`).
- Programs executed via `pkexec` or `sudo` on a user's behalf must not accept arbitrary file paths (for example, `darkos-mirrors.py` only touches `/etc/pacman.d/mirrorlist` and its backup).
- Treat changes to BlackArch and Chaotic-AUR mirrorlists/keyrings as security-sensitive.
- Never commit secrets, tokens, SSH private keys, or personal data.

---

## Commit messages and pull request process

### Commit messages

Use clear, imperative commit subjects explaining the intent, for example:

- `Fix ISO runtime script permissions`
- `Move ps sampling off GTK main thread in Dashboard`
- `Register darkos-netwatch.py in build and verify registries`

Keep commits focused and avoid mixing unrelated formatting changes with functional fixes.

### Pull request workflow

1. Fork the repository and create a branch from `main` (e.g. `fix/dashboard-gtk-thread` or `docs/update-hardware-notes`).
2. Make focused changes following the conventions above.
3. Run relevant syntax checks, unit/GTK tests, and (when changing packaging, installer, permissions, or boot payload) a full ISO build and verification.
4. Update documentation (`README.md`, `docs/STATUS.md`, `TESTING-MANUAL.md`) whenever user-visible behavior, CLI flags, or verification status changes.
5. Open a PR using the [Pull Request template](.github/PULL_REQUEST_TEMPLATE.md).
6. In the PR description, clearly state:
   - What changed and why.
   - Exact commands executed and their real pass/fail output.
   - Whether changes were tested on **headless sway / Xvfb**, **VM (QEMU/VMware)**, or **physical hardware** — and attach screenshots when UI or installer visuals changed.
   - Anything left unverified (never claim hardware testing that did not happen).

## Good first issues

If this is your first contribution to Dark-OS, check issues labeled [`good first issue`](https://github.com/Darkness0258/Dark-OS/labels/good%20first%20issue). Documentation fixes, stale reference cleanups, registration updates, and reproducible VM test logs from [TESTING-MANUAL.md](TESTING-MANUAL.md) are especially helpful starting points.
