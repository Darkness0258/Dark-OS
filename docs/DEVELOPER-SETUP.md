# Dark-OS Developer Setup

## 1. Windows host notes

- Keep LF (`\n`) line endings on every shell script, Python file, and config (`.gitattributes` enforces `eol=lf`). CRLF bytes cause `exit code 126` at runtime and are rejected by `build-iso.sh`.
- Full ISO builds run inside Docker Desktop (Linux containers) or GitHub Actions (`ubuntu-latest` + privileged `archlinux` container).

```powershell
# Build ISO locally on Windows via Docker Desktop
docker compose run --rm --build darkos
```

## 2. Arch Linux (full ISO + tests)

Install the dependencies listed in `.github/workflows/build-iso.yml`:

```bash
sudo pacman -Syu --needed archiso base-devel curl desktop-file-utils git lua \
  mkinitcpio pacman-contrib python python-yaml clamav gtk3 gtk-layer-shell \
  python-cairo python-gobject python-cryptography python-pillow vte3 \
  poppler-glib xorg-server-xvfb xorg-xauth
```

Full build & verify:

```bash
sudo bash build-iso.sh
bash ci/verify-iso.sh out/darkos-*.iso
```

## 3. Ubuntu 24.04 / Debian (tests & headless Sway)

```bash
sudo apt-get install -y --no-install-recommends python3-gi python3-gi-cairo \
  gir1.2-gtk-3.0 gir1.2-vte-2.91 gir1.2-gtklayershell-0.1 gir1.2-poppler-0.18 \
  xvfb dbus-x11 fonts-inter fonts-jetbrains-mono adwaita-icon-theme sway grim \
  mako-notifier libnotify-bin waybar wl-clipboard librsvg2-common \
  desktop-file-utils zip lua5.4
```

Run tests with `PYTHONDONTWRITEBYTECODE=1` so `__pycache__` never pollutes the repo.

## 4. Fast iteration inside a running VM

- Shell/app Python edits under `/usr/local/bin/`: restart `darkos-shell.py` (`pkill -f darkos-shell.py; python /usr/local/bin/darkos-shell.py &`).
- Waybar edits under `/etc/xdg/waybar/`: `killall waybar && waybar &`.
- Hyprland Lua edits under `/etc/xdg/hypr/hyprland.lua`: `hyprctl reload; hyprctl configerrors`. Do not keep a copy in `~/.config/hypr/`: it would hide package updates and the system config.
- Theme palette edits (`darkos_shell/palette.py`): run `python3 tools/gen-theme.py` and verify `--check`.

## 5. Mandatory registration checklist

When adding any new script or module under `airootfs/usr/local/bin/`, register it in:
1. `build-iso.sh`
2. `profiledef.sh`
3. `ci/verify-iso.sh`
4. `packaging/<pkg>/PKGBUILD` (matching ownership, no duplicates)

When adding any new test under `ci/test-*.py` or `ci/test-*.sh`, register it in `.github/workflows/build-iso.yml`. Both `ci/test-registration.py` and `ci/test-ci-coverage.py` enforce this.
