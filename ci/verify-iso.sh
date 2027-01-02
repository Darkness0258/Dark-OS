#!/usr/bin/env bash
# Fail the build if critical installer/runtime files are missing or lose their
# Unix metadata inside the final squashfs. This checks the artifact users boot,
# not merely the Git index or pre-build staging directory.

set -Eeuo pipefail

if (($# != 1)); then
    printf 'Expected exactly one ISO path; got %d\n' "$#" >&2
    printf 'Usage: %s /path/to/darkos.iso\n' "$0" >&2
    exit 2
fi

iso_path="$1"
if [[ ! -s "$iso_path" ]]; then
    printf 'Usage: %s /path/to/darkos.iso\n' "$0" >&2
    exit 2
fi

for command in awk bash grep lsinitcpio mktemp python readlink stat \
    unsquashfs wc xorriso; do
    if ! command -v "$command" >/dev/null 2>&1; then
        printf 'ISO verification requires %s\n' "$command" >&2
        exit 127
    fi
done

verify_root="$(mktemp -d /tmp/darkos-iso-verify.XXXXXX)"
trap 'rm -rf -- "$verify_root"' EXIT
squashfs="$verify_root/airootfs.sfs"
extracted="$verify_root/root"
initramfs="$verify_root/initramfs-linux.img"
pkglist="$verify_root/pkglist.x86_64.txt"

printf 'Extracting airootfs.sfs from %s...\n' "$iso_path"
xorriso -osirrox on -indev "$iso_path" \
    -extract /arch/x86_64/airootfs.sfs "$squashfs" \
    -extract /arch/boot/x86_64/initramfs-linux.img "$initramfs" \
    -extract /arch/pkglist.x86_64.txt "$pkglist" >/dev/null 2>&1
[[ -s "$squashfs" ]] || { printf 'ISO contains no non-empty airootfs.sfs\n' >&2; exit 1; }

[[ -s "$initramfs" ]] || { printf 'ISO contains no non-empty live initramfs\n' >&2; exit 1; }
initramfs_files="$verify_root/initramfs-files.txt"
lsinitcpio -l "$initramfs" >"$initramfs_files"
for relative in usr/bin/ipconfig usr/bin/memdiskfind usr/bin/nbd-client \
    usr/bin/nfsmount usr/bin/pv; do
    grep -Fxq "$relative" "$initramfs_files" || {
        printf 'Required ArchISO hook file is absent from the initramfs: /%s\n' \
            "$relative" >&2
        exit 1
    }
done
for relative in usr/bin/plymouthd \
    usr/share/plymouth/themes/darkos/darkos.png \
    usr/share/plymouth/themes/darkos/darkos.plymouth \
    usr/share/plymouth/themes/darkos/darkos.script; do
    grep -Fxq "$relative" "$initramfs_files" || {
        printf 'DarkOS boot-animation file is absent from the initramfs: /%s\n' \
            "$relative" >&2
        exit 1
    }
done

readonly wallpaper_assets=(
    usr/share/backgrounds/darkos/01-midnight-silk.jpg
    usr/share/backgrounds/darkos/02-alpine-arc.jpg
    usr/share/backgrounds/darkos/03-green-glass.jpg
    usr/share/backgrounds/darkos/04-earth-horizon.jpg
    usr/share/backgrounds/darkos/05-amber-flow.jpg
    usr/share/backgrounds/darkos/06-dusk-lake.jpg
    usr/share/backgrounds/darkos/07-glass-orbits.jpg
    usr/share/backgrounds/darkos/08-misty-valley.jpg
    usr/share/backgrounds/darkos/09-crimson-flow.jpg
    usr/share/backgrounds/darkos/thumbs/01-midnight-silk.jpg
    usr/share/backgrounds/darkos/thumbs/02-alpine-arc.jpg
    usr/share/backgrounds/darkos/thumbs/03-green-glass.jpg
    usr/share/backgrounds/darkos/thumbs/04-earth-horizon.jpg
    usr/share/backgrounds/darkos/thumbs/05-amber-flow.jpg
    usr/share/backgrounds/darkos/thumbs/06-dusk-lake.jpg
    usr/share/backgrounds/darkos/thumbs/07-glass-orbits.jpg
    usr/share/backgrounds/darkos/thumbs/08-misty-valley.jpg
    usr/share/backgrounds/darkos/thumbs/09-crimson-flow.jpg
)

readonly native_app_scripts=(
    usr/local/bin/darkos-backup.py
    usr/local/bin/darkos-calculator.py
    usr/local/bin/darkos-calendar.py
    usr/local/bin/darkos-clipboard.py
    usr/local/bin/darkos-clock.py
    usr/local/bin/darkos-dashboard.py
    usr/local/bin/darkos-mirrors.py
    usr/local/bin/darkos-power-watch.py
    usr/local/bin/darkos-taskmgr.py
    usr/local/bin/darkos-welcome.py
    usr/local/bin/darkos-devhub.py
    usr/local/bin/darkos-downloads.py
    usr/local/bin/darkos-emoji.py
    usr/local/bin/darkos-files.py
    usr/local/bin/darkos-gallery.py
    usr/local/bin/darkos-gaming.py
    usr/local/bin/darkos-mail.py
    usr/local/bin/darkos-mission.py
    usr/local/bin/darkos-network.py
    usr/local/bin/darkos-notes.py
    usr/local/bin/darkos-reader.py
    usr/local/bin/darkos-security.py
    usr/local/bin/darkos-settings.py
    usr/local/bin/darkos-store.py
    usr/local/bin/darkos-terminal.py
    usr/local/bin/darkos-update-center.py
)
readonly native_desktop_entries=(
    usr/share/applications/darkos-backup.desktop
    usr/share/applications/darkos-calculator.desktop
    usr/share/applications/darkos-calendar.desktop
    usr/share/applications/darkos-clipboard.desktop
    usr/share/applications/darkos-clock.desktop
    usr/share/applications/darkos-dashboard.desktop
    usr/share/applications/darkos-taskmgr.desktop
    usr/share/applications/darkos-welcome.desktop
    usr/share/applications/darkos-devhub.desktop
    usr/share/applications/darkos-downloads.desktop
    usr/share/applications/darkos-emoji.desktop
    usr/share/applications/darkos-files.desktop
    usr/share/applications/darkos-gallery.desktop
    usr/share/applications/darkos-gaming.desktop
    usr/share/applications/darkos-installer.desktop
    usr/share/applications/darkos-mail.desktop
    usr/share/applications/darkos-mission.desktop
    usr/share/applications/darkos-network.desktop
    usr/share/applications/darkos-notes.desktop
    usr/share/applications/darkos-reader.desktop
    usr/share/applications/darkos-security.desktop
    usr/share/applications/darkos-settings.desktop
    usr/share/applications/darkos-store.desktop
    usr/share/applications/darkos-tool-groups.desktop
    usr/share/applications/darkos-update-center.desktop
    usr/share/applications/the-void.desktop
)
readonly phase7_executables=(
    usr/bin/snapshot
    usr/bin/firefox
    usr/bin/mpv
    usr/bin/fwupdmgr
    usr/bin/lspci
    usr/bin/smartctl
    usr/bin/snapper
    usr/bin/cupsd
)
readonly phase5_executables=(
    usr/bin/clamscan
    usr/bin/freshclam
    usr/bin/kdeconnect-app
    usr/bin/kdeconnect-cli
    usr/bin/kdeconnectd
    usr/bin/powerprofilesctl
)
readonly phase5_activation_files=(
    usr/lib/systemd/system/power-profiles-daemon.service
    usr/share/dbus-1/system-services/org.freedesktop.UPower.PowerProfiles.service
    usr/share/polkit-1/actions/power-profiles-daemon.policy
)

payload=(
    etc/calamares/settings.conf
    etc/darkos-build-sha
    etc/calamares/modules/mount.conf
    etc/calamares/modules/partition.conf
    etc/calamares/modules/services-systemd.conf
    etc/calamares/modules/shellprocess@bootloader-install.conf
    etc/calamares/modules/shellprocess@fix-greeter-groups.conf
    etc/calamares/modules/shellprocess@pacman-keyring.conf
    etc/calamares/modules/welcome.conf
    etc/group
    etc/gshadow
    etc/hostname
    etc/os-release
    etc/pacman.d/hooks/darkos-branding.hook
    etc/greetd/config.toml
    etc/greetd/regreet.css
    etc/greetd/regreet.toml
    etc/pacman.conf
    etc/pacman.d/blackarch-mirrorlist
    etc/pacman.d/chaotic-mirrorlist
    etc/passwd
    etc/shadow
    etc/plymouth/plymouthd.conf
    etc/xdg/hypr/hypridle.conf
    etc/xdg/hypr/hyprland.lua
    etc/xdg/hypr/hyprlock.conf
    etc/xdg/waybar/config
    etc/xdg/waybar/style.css
    etc/mpv/scripts/mpris.so
    usr/lib/mpv-mpris/mpris.so
    etc/systemd/system/multi-user.target.wants/NetworkManager.service
    etc/systemd/system/multi-user.target.wants/bluetooth.service
    etc/systemd/system/multi-user.target.wants/darkos-grub-repair.service
    etc/systemd/system/multi-user.target.wants/ensure-network.service
    etc/systemd/system/multi-user.target.wants/pacman-init.service
    etc/systemd/system/multi-user.target.wants/seatd.service
    etc/systemd/system/multi-user.target.wants/vmtoolsd.service
    etc/systemd/system/darkos-live-ssh-fw.service
    etc/ssh/sshd_config.d/20-darkos-live.conf
    etc/systemd/system/ensure-network.service
    etc/systemd/zram-generator.conf
    etc/nftables.conf
    etc/systemd/system/pacman-init.service
    root/.automated_script.sh
    root/.gnupg
    usr/bin/calamares
    usr/bin/cage
    usr/bin/ckbcomp
    usr/bin/foot
    usr/bin/hypridle
    usr/bin/hyprlock
    usr/bin/plymouth-set-default-theme
    usr/bin/regreet
    usr/bin/unsquashfs
    usr/bin/arecord
    usr/bin/aplay
    usr/bin/brightnessctl
    usr/bin/btrfs
    usr/bin/espeak-ng
    usr/bin/pamixer
    usr/bin/swaybg
    usr/bin/hyprsunset
    usr/bin/swappy
    usr/bin/orca
    usr/bin/checkupdates
    usr/bin/playerctl
    usr/bin/vmtoolsd
    "${phase5_executables[@]}"
    "${phase5_activation_files[@]}"
    "${phase7_executables[@]}"
    usr/local/bin/Installation_guide
    usr/local/bin/choose-mirror
    usr/local/bin/darkos-diagnose.sh
    usr/local/bin/darkos-firstboot-tools
    usr/local/bin/darkos-perf-apply
    usr/local/bin/darkos-grub-install.sh
    usr/local/bin/darkos-installer
    usr/local/bin/darkos-lock
    usr/local/bin/darkos-shell.py
    usr/local/bin/darkos_shell/__init__.py
    usr/local/bin/darkos_shell/app_kit.py
    usr/local/bin/darkos_shell/canvases.py
    usr/local/bin/darkos_shell/continuous_watch.py
    usr/local/bin/darkos_shell/css.py
    usr/local/bin/darkos_shell/hardware.py
    usr/local/bin/darkos_shell/hardware_page.py
    usr/local/bin/darkos_shell/hypr.py
    usr/local/bin/darkos_shell/i18n.py
    usr/local/bin/darkos_shell/palette.py
    usr/local/bin/darkos_shell/quarantine.py
    usr/local/bin/darkos_shell/shield.py
    usr/local/bin/darkos_shell/system_sampler.py
    usr/local/bin/darkos_shell/surfaces.py
    usr/local/bin/darkos_shell/tokens.py
    usr/local/bin/darkos_shell/updates.py
    usr/local/bin/darkos_shell/user_settings.py
    usr/local/bin/darkos_shell/wallpapers.py
    usr/local/bin/darkos_shell/webapps.py
    usr/local/bin/darkos_shell/mirror_card.py
    usr/local/bin/darkos_shell/mirrors.py
    usr/local/bin/darkos_shell/store_catalog.py
    usr/local/bin/darkos_shell/store_actions.py
    usr/local/bin/darkos_shell/pack_picker.py
    usr/local/bin/darkos_shell/store_browse.py
    usr/local/bin/darkos_shell/power_page.py
    usr/local/bin/darkos_shell/power.py
    usr/local/bin/darkos_shell/display_page.py
    usr/local/bin/darkos_shell/display.py
    usr/local/bin/darkos_shell/procinfo.py
    usr/local/bin/darkos_shell/welcome.py
    usr/local/bin/darkos_void/__init__.py
    usr/local/bin/darkos_void/catalogue.py
    usr/local/bin/darkos_void/commands.py
    usr/local/bin/darkos_void/engagement.py
    usr/local/bin/darkos_void/linkify.py
    usr/local/bin/darkos_void/session_log.py
    usr/local/bin/darkos-tool-groups
    usr/local/bin/darkos-tty1-login
    usr/local/bin/ensure-network
    usr/local/bin/start-hyprland
    usr/local/bin/the-void.sh
    usr/local/bin/livecd-sound
    usr/local/bin/darkos-store-gated-install.py
    usr/local/bin/darkos-store-gated-aur-install.py
    usr/local/bin/darkos-sandbox-launch.py
    usr/local/bin/darkos-window-fx.py
    usr/local/bin/darkos-perf-bench.py
    usr/local/bin/darkos-integrity-check.py
    usr/local/bin/darkos-netwatch.py
    usr/local/bin/darkos-protect.py
    usr/local/bin/darkos-snapshot.py
    "${native_app_scripts[@]}"
    "${native_desktop_entries[@]}"
    etc/xdg/mimeapps.list
    "${wallpaper_assets[@]}"
    usr/share/icons/darkos/darkos.png
    usr/share/calamares/branding/darkos/icons/darkos.png
    usr/share/calamares/branding/darkos/stylesheet.qss
    usr/share/plymouth/themes/darkos/darkos.png
    usr/share/plymouth/themes/darkos/darkos.plymouth
    usr/share/plymouth/themes/darkos/darkos.script
    usr/share/wayland-sessions/darkos.desktop
    var/lib/AccountsService/users/greeter
    usr/share/pacman/keyrings/blackarch.gpg
    usr/share/pacman/keyrings/chaotic.gpg
)
unsquashfs -no-progress -d "$extracted" "$squashfs" "${payload[@]}" >/dev/null

required_files=(
    etc/calamares/settings.conf
    etc/darkos-build-sha
    etc/calamares/modules/mount.conf
    etc/calamares/modules/partition.conf
    etc/calamares/modules/services-systemd.conf
    etc/calamares/modules/shellprocess@bootloader-install.conf
    etc/calamares/modules/shellprocess@fix-greeter-groups.conf
    etc/calamares/modules/shellprocess@pacman-keyring.conf
    etc/calamares/modules/welcome.conf
    etc/group
    etc/gshadow
    etc/hostname
    etc/os-release
    etc/pacman.d/hooks/darkos-branding.hook
    etc/greetd/config.toml
    etc/greetd/regreet.css
    etc/greetd/regreet.toml
    etc/pacman.conf
    etc/pacman.d/blackarch-mirrorlist
    etc/pacman.d/chaotic-mirrorlist
    etc/passwd
    etc/shadow
    etc/plymouth/plymouthd.conf
    etc/xdg/hypr/hypridle.conf
    etc/xdg/hypr/hyprland.lua
    etc/xdg/hypr/hyprlock.conf
    etc/xdg/waybar/config
    etc/xdg/waybar/style.css
    usr/lib/mpv-mpris/mpris.so
    etc/systemd/system/ensure-network.service
    etc/systemd/system/pacman-init.service
    etc/ssh/sshd_config.d/20-darkos-live.conf
    usr/bin/calamares
    usr/bin/cage
    usr/bin/ckbcomp
    usr/bin/foot
    usr/bin/hypridle
    usr/bin/hyprlock
    usr/bin/plymouth-set-default-theme
    usr/bin/regreet
    usr/bin/unsquashfs
    usr/bin/arecord
    usr/bin/brightnessctl
    usr/bin/btrfs
    usr/bin/espeak-ng
    usr/bin/pamixer
    usr/bin/playerctl
    usr/bin/vmtoolsd
    "${phase5_executables[@]}"
    "${phase5_activation_files[@]}"
    "${native_app_scripts[@]}"
    usr/local/bin/darkos_shell/app_kit.py
    usr/local/bin/darkos_shell/shield.py
    usr/local/bin/darkos_shell/user_settings.py
    usr/local/bin/darkos_shell/wallpapers.py
    usr/local/bin/darkos_shell/webapps.py
    usr/local/bin/darkos_shell/mirror_card.py
    usr/local/bin/darkos_shell/mirrors.py
    usr/local/bin/darkos_shell/store_catalog.py
    usr/local/bin/darkos_shell/store_actions.py
    usr/local/bin/darkos_shell/pack_picker.py
    usr/local/bin/darkos_shell/store_browse.py
    usr/local/bin/darkos_shell/power_page.py
    usr/local/bin/darkos_shell/power.py
    usr/local/bin/darkos_shell/display_page.py
    usr/local/bin/darkos_shell/display.py
    usr/local/bin/darkos_shell/procinfo.py
    usr/local/bin/darkos_shell/welcome.py
    "${native_desktop_entries[@]}"
    etc/xdg/mimeapps.list
    "${wallpaper_assets[@]}"
    usr/share/icons/darkos/darkos.png
    usr/share/calamares/branding/darkos/icons/darkos.png
    usr/share/calamares/branding/darkos/stylesheet.qss
    usr/share/plymouth/themes/darkos/darkos.png
    usr/share/plymouth/themes/darkos/darkos.plymouth
    usr/share/plymouth/themes/darkos/darkos.script
    usr/share/wayland-sessions/darkos.desktop
    var/lib/AccountsService/users/greeter
    usr/share/pacman/keyrings/blackarch.gpg
    usr/share/pacman/keyrings/chaotic.gpg
)
for relative in "${required_files[@]}"; do
    if [[ ! -s "$extracted/$relative" ]]; then
        printf 'Required ISO file is missing or empty: /%s\n' "$relative" >&2
        exit 1
    fi
done

grep -Fxq 'NAME="DarkOS"' "$extracted/etc/os-release" || {
    printf 'ISO /etc/os-release is not branded DarkOS\n' >&2
    exit 1
}
if [[ "$(tr -d '\r\n' < "$extracted/etc/hostname")" != darkos ]]; then
    printf 'ISO /etc/hostname is not darkos\n' >&2
    exit 1
fi

# The Arch package installs an absolute link. Following it with test -s (or
# readlink -f) outside a chroot would inspect the build host's /usr/lib instead
# of the ISO. Verify its literal target and the extracted regular library.
mpv_mpris_link="$extracted/etc/mpv/scripts/mpris.so"
mpv_mpris_library="$extracted/usr/lib/mpv-mpris/mpris.so"
if [[ ! -L "$mpv_mpris_link" \
    || "$(readlink "$mpv_mpris_link")" != /usr/lib/mpv-mpris/mpris.so \
    || -L "$mpv_mpris_library" || ! -f "$mpv_mpris_library" \
    || ! -s "$mpv_mpris_library" ]]; then
    printf 'mpv MPRIS autoload link or extracted library is invalid\n' >&2
    exit 1
fi

build_sha_file="$extracted/etc/darkos-build-sha"
if [[ "$(wc -l < "$build_sha_file")" -ne 1 ]]; then
    printf 'ISO build identity must contain exactly one line\n' >&2
    exit 1
fi
IFS= read -r build_sha < "$build_sha_file" || {
    printf 'Could not read ISO build identity\n' >&2
    exit 1
}
if [[ ! "$build_sha" =~ ^[0-9a-f]{8}$ ]]; then
    printf 'ISO build identity is missing or invalid: %s\n' "$build_sha" >&2
    exit 1
fi
[[ "$(stat -c '%a' "$build_sha_file")" == 644 ]] || {
    printf 'ISO build identity does not have mode 0644\n' >&2
    exit 1
}
grub_repair="$extracted/usr/local/bin/darkos-grub-install.sh"
for build_identity_wiring in \
    'BUILD_SHA_FILE=/etc/darkos-build-sha' \
    'IFS= read -r BUILD_SHA < "$BUILD_SHA_FILE"' \
    "printf 'built_from=%s\\n' \"\$BUILD_SHA\""; do
    grep -Fq "$build_identity_wiring" "$grub_repair" || {
        printf 'Bootloader repair build identity is not wired: %s\n' \
            "$build_identity_wiring" >&2
        exit 1
    }
done

for relative in usr/bin/arecord usr/bin/brightnessctl usr/bin/btrfs \
    usr/bin/calamares usr/bin/cage usr/bin/ckbcomp usr/bin/espeak-ng \
    usr/bin/hypridle usr/bin/hyprlock usr/bin/pamixer usr/bin/playerctl \
    usr/bin/plymouth-set-default-theme usr/bin/regreet usr/bin/unsquashfs \
    usr/bin/vmtoolsd "${phase5_executables[@]}" "${phase7_executables[@]}"; do
    path="$extracted/$relative"
    if [[ -L "$path" ]]; then
        # Some upstreams (Waydroid's own Makefile, confirmed against its real
        # source) install their /usr/bin entry as a symlink into /usr/lib or
        # /usr/share. unsquashfs here only extracts the exact paths listed
        # above, not a symlink's target directory, so -x on the extracted
        # link is checking a target this selective extraction never pulled
        # in - not evidence the real ISO is broken. A present, non-empty
        # link is the verification bar a partial extraction can actually
        # support; regular files below still require a real, checkable -x.
        target="$(readlink -- "$path")"
        if [[ -z "$target" ]]; then
            printf 'Required ISO executable symlink has no target: /%s\n' "$relative" >&2
            exit 1
        fi
        continue
    fi
    if [[ ! -x "$path" ]]; then
        printf 'Required ISO executable is not executable: /%s\n' "$relative" >&2
        exit 1
    fi
done

python - "$extracted" <<'PY'
import json
from pathlib import Path
import sys
import tomllib

root = Path(sys.argv[1])
waybar = json.loads((root / "etc/xdg/waybar/config").read_text(encoding="utf-8"))
required_modules = {
    "tray",
    "custom/bluetooth",
    "network",
    "pulseaudio",
    "battery",
    "custom/control",
    "custom/power",
}
missing_modules = required_modules.difference(waybar["modules-right"])
if missing_modules:
    raise SystemExit(f"Waybar is missing required top-bar modules: {sorted(missing_modules)}")
# Calm Dark status bar: no placeholder modules (a brightness icon with no
# click action, an avatar that said "future Settings app", a text logo).
all_modules = waybar["modules-left"] + waybar["modules-center"] + waybar["modules-right"]
stubs = {"backlight", "custom/avatar", "custom/logo"}.intersection(all_modules)
if stubs:
    raise SystemExit(f"Waybar still lists placeholder modules: {sorted(stubs)}")
if "timeout 2 bluetoothctl show" not in waybar["custom/bluetooth"].get("exec", ""):
    raise SystemExit("Waybar Bluetooth status query is not time-bounded")

greetd = tomllib.loads((root / "etc/greetd/config.toml").read_text(encoding="utf-8"))
if "initial_session" in greetd:
    raise SystemExit("greetd must not define initial_session (removed live darkos user breaks installed logins)")
command = greetd["default_session"]["command"]
if "cage" not in command or "regreet" not in command:
    raise SystemExit("greetd does not launch ReGreet under Cage")
if "GDK_DISABLE=dmabuf,vulkan" not in command or "GSK_RENDERER=cairo" not in command:
    raise SystemExit("greetd is missing the verified VMware-safe ReGreet renderer settings")
if greetd["default_session"].get("user") != "greeter":
    raise SystemExit("greetd does not run ReGreet as the greeter account")

regreet = tomllib.loads((root / "etc/greetd/regreet.toml").read_text(encoding="utf-8"))
if regreet.get("background", {}).get("path") != "/usr/share/backgrounds/darkos/01-midnight-silk.jpg":
    raise SystemExit("ReGreet does not use the default DarkOS wallpaper")

greeter_avatar = (root / "var/lib/AccountsService/users/greeter").read_text(encoding="utf-8")
if "Icon=/usr/share/icons/darkos/darkos.png" not in greeter_avatar:
    raise SystemExit("ReGreet greeter account does not use the DarkOS app icon as avatar")
PY

cmp -s \
    "$extracted/usr/share/calamares/branding/darkos/icons/darkos.png" \
    "$extracted/usr/share/plymouth/themes/darkos/darkos.png" || {
    printf 'Plymouth does not contain the canonical DarkOS logo\n' >&2
    exit 1
}

hyprland_config="$extracted/etc/xdg/hypr/hyprland.lua"
# Check Hyprland 0.57+ Lua config essentials.
for setting in 'hl.on("hyprland.start"' 'hypridle' 'nm-applet --indicator' \
    'blueman-applet' 'loginctl lock-session' \
    'namespace = "^(darkos-dock)$"' \
    'blur = true' 'ignore_alpha = 0.08' \
    'conf_dir .. "/monitors.lua"' 'conf_dir .. "/perf-auto.lua"'; do
    grep -Fq "$setting" "$hyprland_config" || {
        printf 'Hyprland Lua configuration is missing: %s\n' "$setting" >&2
        exit 1
    }
done
if grep -qE 'autogenerated[[:space:]]*=[[:space:]]*(true|1)' "$hyprland_config"; then
    printf 'Hyprland Lua configuration must not set autogenerated\n' >&2
    exit 1
fi
if grep -qE 'hl\.exec_cmd\("(pipewire|pipewire-pulse|wireplumber)"\)' "$hyprland_config"; then
    printf 'Hyprland must not race systemd user activation for the PipeWire stack\n' >&2
    exit 1
fi
if command -v luac >/dev/null 2>&1; then
    luac -p "$hyprland_config" || {
        printf 'Hyprland Lua configuration has a syntax error\n' >&2
        exit 1
    }
fi

hypridle_config="$extracted/etc/xdg/hypr/hypridle.conf"
for setting in 'lock_cmd = pidof hyprlock || /usr/local/bin/darkos-lock' \
    'before_sleep_cmd = loginctl lock-session' \
    'on-timeout = loginctl lock-session'; do
    grep -Fq "$setting" "$hypridle_config" || {
        printf 'hypridle configuration is missing: %s\n' "$setting" >&2
        exit 1
    }
done
lock_launcher="$extracted/usr/local/bin/darkos-lock"
for setting in '/run/archiso' 'id -un' '/sys/module/vmwgfx' 'LIBGL_ALWAYS_SOFTWARE=1' \
    'exec /usr/bin/hyprlock "$@"'; do
    grep -Fq "$setting" "$lock_launcher" || {
        printf 'DarkOS lock launcher is missing: %s\n' "$setting" >&2
        exit 1
    }
done
grep -Fq 'screencopy_mode = 1' "$extracted/etc/xdg/hypr/hyprlock.conf" || {
    printf 'hyprlock does not use the VMware-safe CPU screencopy mode\n' >&2
    exit 1
}
bash "$(dirname "${BASH_SOURCE[0]}")/check-hypridle.sh" "$hypridle_config"

grep -Fq 'Theme=darkos' "$extracted/etc/plymouth/plymouthd.conf" || {
    printf 'Plymouth does not select the DarkOS theme\n' >&2
    exit 1
}
grep -Fq 'Exec=dbus-run-session -- /usr/local/bin/start-hyprland' \
    "$extracted/usr/share/wayland-sessions/darkos.desktop" || {
    printf 'DarkOS Wayland session does not launch the supported wrapper\n' >&2
    exit 1
}
grep -Fq 'exec /usr/bin/start-hyprland "$@"' \
    "$extracted/usr/local/bin/start-hyprland" || {
    printf 'DarkOS session wrapper does not delegate to the upstream launcher\n' >&2
    exit 1
}

[[ "$(stat -c '%a' "$extracted/etc/shadow")" == 600 ]] || {
    printf 'Live /etc/shadow does not have mode 0600\n' >&2
    exit 1
}
[[ "$(stat -c '%a' "$extracted/etc/gshadow")" == 600 ]] || {
    printf 'Live /etc/gshadow does not have mode 0600\n' >&2
    exit 1
}
# The live account databases are layered into the image before package
# installation. Verify package-created system identities were merged and that
# every passwd/group entry still has its corresponding shadow record.
awk -F: '
    NR == FNR { groups[$3] = $1; next }
    !($4 in groups) {
        printf "passwd user %s references missing primary GID %s\n", $1, $4 > "/dev/stderr"
        bad = 1
    }
    END { exit bad }
' "$extracted/etc/group" "$extracted/etc/passwd"

awk -F: '
    NR == FNR { shadow[$1] = 1; next }
    !($1 in shadow) {
        printf "passwd user %s has no shadow entry\n", $1 > "/dev/stderr"
        bad = 1
    }
    END { exit bad }
' "$extracted/etc/shadow" "$extracted/etc/passwd"

awk -F: '
    NR == FNR { gshadow[$1] = 1; next }
    !($1 in gshadow) {
        printf "group %s has no gshadow entry\n", $1 > "/dev/stderr"
        bad = 1
    }
    END { exit bad }
' "$extracted/etc/gshadow" "$extracted/etc/group"

awk -F: '$1 == "darkos" && $3 == 1000 && $4 == 1000 { found = 1 } END { exit !found }' \
    "$extracted/etc/passwd" || {
    printf 'Live darkos account does not use UID:GID 1000:1000\n' >&2
    exit 1
}
awk -F: '$1 == "darkos" && $3 == 1000 { found = 1 } END { exit !found }' \
    "$extracted/etc/group" || {
    printf 'Live darkos primary group is missing or does not use GID 1000\n' >&2
    exit 1
}
awk -F: '
    $1 == "root" || $1 == "darkos" {
        seen[$1] = 1
        if ($2 == "") {
            printf "Live /etc/shadow has empty password field for %s\n", $1 > "/dev/stderr"
            bad = 1
        } else if ($2 !~ /^[!*]/) {
            printf "Live /etc/shadow password for %s must be locked (not a static hash)\n", $1 > "/dev/stderr"
            bad = 1
        }
    }
    END {
        if (!seen["root"] || !seen["darkos"]) {
            printf "Live /etc/shadow is missing root or darkos entry\n" > "/dev/stderr"
            exit 1
        }
        exit bad
    }
' "$extracted/etc/shadow"

scripts=(
    root/.automated_script.sh
    usr/local/bin/Installation_guide
    usr/local/bin/choose-mirror
    usr/local/bin/darkos-diagnose.sh
    usr/local/bin/darkos-firstboot-tools
    usr/local/bin/darkos-perf-apply
    usr/local/bin/darkos-grub-install.sh
    usr/local/bin/darkos-installer
    usr/local/bin/darkos-lock
    usr/local/bin/darkos-shell.py
    usr/local/bin/darkos-tool-groups
    usr/local/bin/darkos-tty1-login
    usr/local/bin/ensure-network
    usr/local/bin/start-hyprland
    usr/local/bin/the-void.sh
    usr/local/bin/livecd-sound
    usr/local/bin/darkos-store-gated-install.py
    usr/local/bin/darkos-store-gated-aur-install.py
    usr/local/bin/darkos-sandbox-launch.py
    usr/local/bin/darkos-window-fx.py
    usr/local/bin/darkos-perf-bench.py
    usr/local/bin/darkos-integrity-check.py
    usr/local/bin/darkos-netwatch.py
    usr/local/bin/darkos-protect.py
    usr/local/bin/darkos-snapshot.py
    "${native_app_scripts[@]}"
)
readonly library_modules=(
    usr/local/bin/darkos_shell/__init__.py
    usr/local/bin/darkos_shell/app_kit.py
    usr/local/bin/darkos_shell/canvases.py
    usr/local/bin/darkos_shell/continuous_watch.py
    usr/local/bin/darkos_shell/css.py
    usr/local/bin/darkos_shell/hardware.py
    usr/local/bin/darkos_shell/hardware_page.py
    usr/local/bin/darkos_shell/hypr.py
    usr/local/bin/darkos_shell/i18n.py
    usr/local/bin/darkos_shell/palette.py
    usr/local/bin/darkos_shell/quarantine.py
    usr/local/bin/darkos_shell/shield.py
    usr/local/bin/darkos_shell/system_sampler.py
    usr/local/bin/darkos_shell/surfaces.py
    usr/local/bin/darkos_shell/tokens.py
    usr/local/bin/darkos_shell/updates.py
    usr/local/bin/darkos_shell/user_settings.py
    usr/local/bin/darkos_shell/wallpapers.py
    usr/local/bin/darkos_shell/webapps.py
    usr/local/bin/darkos_shell/mirror_card.py
    usr/local/bin/darkos_shell/mirrors.py
    usr/local/bin/darkos_shell/store_catalog.py
    usr/local/bin/darkos_shell/store_actions.py
    usr/local/bin/darkos_shell/pack_picker.py
    usr/local/bin/darkos_shell/store_browse.py
    usr/local/bin/darkos_shell/power_page.py
    usr/local/bin/darkos_shell/power.py
    usr/local/bin/darkos_shell/display_page.py
    usr/local/bin/darkos_shell/display.py
    usr/local/bin/darkos_shell/procinfo.py
    usr/local/bin/darkos_shell/welcome.py
    usr/local/bin/darkos_void/__init__.py
    usr/local/bin/darkos_void/catalogue.py
    usr/local/bin/darkos_void/commands.py
    usr/local/bin/darkos_void/engagement.py
    usr/local/bin/darkos_void/linkify.py
    usr/local/bin/darkos_void/session_log.py
)
for relative in "${scripts[@]}"; do
    path="$extracted/$relative"
    if [[ ! -f "$path" || ! -x "$path" ]]; then
        mode="$(stat -c '%A (%a)' "$path" 2>/dev/null || printf missing)"
        printf 'ISO script is not executable: /%s [%s]\n' "$relative" "$mode" >&2
        exit 1
    fi
    if grep -q $'\r' "$path"; then
        printf 'ISO script contains CRLF data: /%s\n' "$relative" >&2
        exit 1
    fi
done

# A desktop entry with TryExec quietly disappears from application menus when
# its target is not executable. Verify the direct app entries against the
# extracted artifact, not merely the source tree.
for relative in "${native_desktop_entries[@]}"; do
    desktop="$extracted/$relative"
    try_exec="$(awk -F= '/^TryExec=/{sub(/^[^=]*=/, ""); print; exit}' "$desktop")"
    exec_line="$(awk -F= '/^Exec=/{sub(/^[^=]*=/, ""); print; exit}' "$desktop")"
    try_target="${try_exec%% *}"
    exec_target="${exec_line%% *}"
    if [[ -z "$try_target" || -z "$exec_target" || "$try_target" != "$exec_target" ]]; then
        printf 'Desktop entry has inconsistent Exec/TryExec: /%s\n' "$relative" >&2
        exit 1
    fi
    if [[ "$try_target" != /usr/local/bin/* || ! -x "$extracted$try_target" ]]; then
        printf 'Desktop entry target is not executable in the ISO: /%s -> %s\n' \
            "$relative" "$try_target" >&2
        exit 1
    fi
done

[[ "$(stat -c '%a' "$extracted/root/.gnupg")" == 700 ]] || {
    printf 'Live root GnuPG directory does not have mode 0700\n' >&2
    exit 1
}

for relative in "${scripts[@]}"; do
    case "$relative" in
        *.py) python -m py_compile "$extracted/$relative" ;;
        *) bash -n "$extracted/$relative" ;;
    esac
done
for relative in "${library_modules[@]}"; do
    path="$extracted/$relative"
    if [[ ! -f "$path" ]]; then
        printf 'ISO library module is missing: /%s\n' "$relative" >&2
        exit 1
    fi
    if grep -q $'\r' "$path"; then
        printf 'ISO library module contains CRLF data: /%s\n' "$relative" >&2
        exit 1
    fi
    python -m py_compile "$path"
done

declare -A service_targets=(
    [NetworkManager]="/usr/lib/systemd/system/NetworkManager.service"
    [bluetooth]="/usr/lib/systemd/system/bluetooth.service"
    [darkos-grub-repair]="../darkos-grub-repair.service"
    [ensure-network]="../ensure-network.service"
    [pacman-init]="../pacman-init.service"
    [seatd]="/usr/lib/systemd/system/seatd.service"
    [vmtoolsd]="/usr/lib/systemd/system/vmtoolsd.service"
)
for service in "${!service_targets[@]}"; do
    link="$extracted/etc/systemd/system/multi-user.target.wants/${service}.service"
    if [[ ! -L "$link" ]]; then
        printf '%s live-session enablement is not a symlink\n' "$service" >&2
        exit 1
    fi
    if [[ "$(readlink "$link")" != "${service_targets[$service]}" ]]; then
        printf '%s live-session enablement has the wrong target\n' "$service" >&2
        exit 1
    fi
done

ensure_network_unit="$extracted/etc/systemd/system/ensure-network.service"
[[ "$(stat -c '%a' "$ensure_network_unit")" == 644 ]] || {
    printf 'ensure-network.service does not have mode 0644\n' >&2
    exit 1
}
for setting in \
    'After=systemd-udev-settle.service network-pre.target NetworkManager.service' \
    'Before=network.target multi-user.target' \
    'TimeoutStartSec=50s'; do
    grep -Fxq "$setting" "$ensure_network_unit" || {
        printf 'ensure-network.service is missing bounded ordering: %s\n' "$setting" >&2
        exit 1
    }
done
if grep -Fxq 'RemainAfterExit=yes' "$ensure_network_unit"; then
    printf 'ensure-network.service cannot be manually re-triggered with systemctl start\n' >&2
    exit 1
fi
ensure_network_script="$extracted/usr/local/bin/ensure-network"
for setting in \
    'systemctl is-active --quiet NetworkManager.service' \
    'timeout --kill-after=5s 35s dhcpcd -4 -B -1 -t 30 "$IFACE"' \
    "printf 'ensure-network: IPv4 connectivity is configured on %s\\n'"; do
    grep -Fq "$setting" "$ensure_network_script" || {
        printf 'ensure-network lacks the bounded IPv4 fallback: %s\n' "$setting" >&2
        exit 1
    }
done

if grep -Eq '^[[:space:]]*tcp[[:space:]]+dport[[:space:]]+22[[:space:]]+accept' "$extracted/etc/nftables.conf"; then
    printf 'Installed-system nftables.conf must not unconditionally allow TCP/22\n' >&2
    exit 1
fi
for forbidden_want in sshd.service darkos-live-ssh-fw.service; do
    if [[ -e "$extracted/etc/systemd/system/multi-user.target.wants/${forbidden_want}" || -L "$extracted/etc/systemd/system/multi-user.target.wants/${forbidden_want}" ]]; then
        printf '%s must not be auto-enabled on live ISO boot\n' "$forbidden_want" >&2
        exit 1
    fi
done
grep -Fq 'ConditionPathExists=/run/archiso' "$extracted/etc/systemd/system/darkos-live-ssh-fw.service" || {
    printf 'darkos-live-ssh-fw.service must be restricted to the live ISO\n' >&2
    exit 1
}
if grep -Eq '^[[:space:]]*(\[Install\]|WantedBy=)' "$extracted/etc/systemd/system/darkos-live-ssh-fw.service"; then
    printf 'darkos-live-ssh-fw.service must not define an [Install]/WantedBy target\n' >&2
    exit 1
fi
live_sshd_dropin="$extracted/etc/ssh/sshd_config.d/20-darkos-live.conf"
[[ "$(stat -c '%a' "$live_sshd_dropin")" == 644 ]] || {
    printf '20-darkos-live.conf does not have mode 0644\n' >&2
    exit 1
}
for directive in \
    'PasswordAuthentication no' \
    'KbdInteractiveAuthentication no' \
    'PermitRootLogin no' \
    'PubkeyAuthentication yes' \
    'AuthenticationMethods publickey'; do
    grep -Fxq "$directive" "$live_sshd_dropin" || {
        printf '20-darkos-live.conf is missing required directive: %s\n' "$directive" >&2
        exit 1
    }
done

pacman_init="$extracted/etc/systemd/system/pacman-init.service"
for command in 'ExecStart=/usr/bin/pacman-key --init' \
    'ExecStart=/usr/bin/pacman-key --populate'; do
    grep -Fxq "$command" "$pacman_init" || {
        printf 'Live pacman-init service is missing command: %s\n' "$command" >&2
        exit 1
    }
done

runtime_pacman="$extracted/etc/pacman.conf"
if grep -Fq 'TrustAll' "$runtime_pacman"; then
    printf 'Runtime pacman.conf disables package-signature trust checks\n' >&2
    exit 1
fi
for repository in chaotic-aur blackarch; do
    grep -Fq "[$repository]" "$runtime_pacman" || {
        printf 'Runtime pacman.conf is missing repository: %s\n' "$repository" >&2
        exit 1
    }
done

chaotic_mirrorlist="$extracted/etc/pacman.d/chaotic-mirrorlist"
# These are literal pacman variables as they appear in the mirrorlist.
# shellcheck disable=SC2016
if grep -Fq 'chaotic.cx/chaotic-aur/$repo' "$chaotic_mirrorlist"; then
    printf 'Chaotic-AUR mirrorlist duplicates the repository path\n' >&2
    exit 1
fi
# shellcheck disable=SC2016
grep -Eq '^Server = https://[^/]+\.chaotic\.cx/\$repo/\$arch$' \
    "$chaotic_mirrorlist" || {
    printf 'Chaotic-AUR mirrorlist has no supported HTTPS endpoint\n' >&2
    exit 1
}

settings="$extracted/etc/calamares/settings.conf"
for instance in live-cleanup bootloader-install pacman-keyring fix-greeter-groups; do
    grep -Fq "id: $instance" "$settings" || {
        printf 'Calamares instance is not registered: %s\n' "$instance" >&2
        exit 1
    }
    grep -Fq "config: shellprocess@$instance.conf" "$settings" || {
        printf 'Calamares instance has no explicit config mapping: %s\n' "$instance" >&2
        exit 1
    }
done
for setting in 'disable-cancel-during-exec: true' \
    'hide-back-and-next-during-exec: true'; do
    grep -Fxq "$setting" "$settings" || {
        printf 'Calamares settings are missing: %s\n' "$setting" >&2
        exit 1
    }
done
grep -Fq -- '- shellprocess@bootloader-install' "$settings" || {
    printf 'Calamares does not run the permission-safe bootloader job\n' >&2
    exit 1
}
if grep -Eq '^[[:space:]]+- bootloader[[:space:]]*$' "$settings"; then
    printf 'Calamares still invokes the exit-126-prone direct bootloader job\n' >&2
    exit 1
fi

keyring_job="$extracted/etc/calamares/modules/shellprocess@pacman-keyring.conf"
grep -Fq '/usr/bin/gpgconf --homedir /etc/pacman.d/gnupg --kill all' \
    "$keyring_job" || {
    printf 'Installed-system keyring job does not stop its GnuPG agent\n' >&2
    exit 1
}

partition_config="$extracted/etc/calamares/modules/partition.conf"
for setting in 'defaultFileSystemType: btrfs' 'luksGeneration: luks1' \
    'initialSwapChoice: small'; do
    grep -Fq "$setting" "$partition_config" || {
        printf 'Calamares partition configuration is missing: %s\n' "$setting" >&2
        exit 1
    }
done

mount_config="$extracted/etc/calamares/modules/mount.conf"
python - "$mount_config" <<'PY'
from pathlib import Path
import sys

import yaml

path = Path(sys.argv[1])
try:
    config = yaml.safe_load(path.read_text(encoding="utf-8"))
except (OSError, UnicodeError, yaml.YAMLError) as exc:
    raise SystemExit(f"Invalid Calamares mount configuration: {exc}") from exc

if not isinstance(config, dict):
    raise SystemExit("Calamares mount configuration must be a YAML mapping")

expected_subvolumes = {
    "/": "/@",
    "/home": "/@home",
    "/var/cache": "/@cache",
    "/var/log": "/@log",
}
subvolumes = config.get("btrfsSubvolumes")
if not isinstance(subvolumes, list):
    raise SystemExit("Calamares mount configuration has no Btrfs subvolume list")
actual_subvolumes = {}
for entry in subvolumes:
    if not isinstance(entry, dict) or set(entry) != {"mountPoint", "subvolume"}:
        raise SystemExit(f"Invalid Calamares Btrfs subvolume entry: {entry!r}")
    mount_point = entry["mountPoint"]
    if mount_point in actual_subvolumes:
        raise SystemExit(f"Duplicate Calamares Btrfs mount point: {mount_point}")
    actual_subvolumes[mount_point] = entry["subvolume"]
if actual_subvolumes != expected_subvolumes:
    raise SystemExit(
        "Calamares Btrfs layout does not mount the installed root from /@: "
        f"{actual_subvolumes!r}"
    )
if config.get("btrfsSwapSubvol") != "/@swap":
    raise SystemExit("Calamares Btrfs swap subvolume is not /@swap")

extra_mounts = config.get("extraMounts")
if not isinstance(extra_mounts, list):
    raise SystemExit("Calamares mount configuration has no extra chroot mounts")
extra_by_mountpoint = {
    entry.get("mountPoint"): entry
    for entry in extra_mounts
    if isinstance(entry, dict) and isinstance(entry.get("mountPoint"), str)
}
expected_extra_mounts = {
    "/proc": ("proc", "proc"),
    "/sys": ("sys", "sysfs"),
    "/dev": ("/dev", None),
    "/run": ("tmpfs", "tmpfs"),
    "/run/udev": ("/run/udev", None),
    "/sys/firmware/efi/efivars": ("efivarfs", "efivarfs"),
}
for mount_point, (device, filesystem) in expected_extra_mounts.items():
    entry = extra_by_mountpoint.get(mount_point)
    if not entry or entry.get("device") != device or entry.get("fs") != filesystem:
        raise SystemExit(f"Calamares essential mount is invalid: {mount_point}")
for mount_point in ("/dev", "/run/udev"):
    if extra_by_mountpoint[mount_point].get("options") != ["bind"]:
        raise SystemExit(f"Calamares essential bind mount is invalid: {mount_point}")
if extra_by_mountpoint["/sys/firmware/efi/efivars"].get("efi") is not True:
    raise SystemExit("Calamares EFI variables mount is not EFI-gated")

mount_options = config.get("mountOptions")
if not isinstance(mount_options, list):
    raise SystemExit("Calamares mount configuration has no filesystem options")
options_by_filesystem = {
    entry.get("filesystem"): entry.get("options")
    for entry in mount_options
    if isinstance(entry, dict)
}
if options_by_filesystem.get("btrfs") != ["defaults", "compress=zstd:1"]:
    raise SystemExit("Calamares Btrfs mount options are missing compression")
if options_by_filesystem.get("efi") != ["defaults", "umask=0077"]:
    raise SystemExit("Calamares EFI mount options do not protect firmware files")
PY

welcome_config="$extracted/etc/calamares/modules/welcome.conf"
grep -Fq 'internetCheckUrl: https://ping.archlinux.org/nm-check.txt' \
    "$welcome_config" || {
    printf 'Calamares welcome configuration has no supported connectivity URL\n' >&2
    exit 1
}

services_config="$extracted/etc/calamares/modules/services-systemd.conf"
grep -Fq '  - name: greetd' "$services_config" || {
    printf 'Calamares does not enable the installed-system login greeter\n' >&2
    exit 1
}

shell_source="$extracted/usr/local/bin/darkos-shell.py"
shell_pkg="$extracted/usr/local/bin/darkos_shell"
# Overlays tuple is defined in darkos_shell/__init__.py (DarkOSApplication)
grep -Fq 'overlays = (self.dock, self.center)' \
    "$shell_pkg/__init__.py" "$shell_source" || {
    printf 'DarkOS shell does not hide every overlay during installation\n' >&2
    exit 1
}
for component in 'class DarkOSDockWindow' 'class DarkOSCommandCenter' \
    'class ResourceRow' 'def generate_palette'; do
    grep -Fq "$component" "$shell_pkg/"*.py "$shell_source" || {
        printf 'DarkOS shell component is missing: %s\n' "$component" >&2
        exit 1
    }
done
# Calm Dark has one dock and one Command Center: none of the old surfaces
# (icon rail, left/right panels, ring gauges, combined side panels) may return.
for legacy in 'class DarkOSIconRail' 'class DarkOSLeftPanels' \
    'class DarkOSRightPanels' 'class RingGauge' 'class DarkOSSidePanels'; do
    if grep -Fq "$legacy" "$shell_pkg/"*.py "$shell_source"; then
        printf 'Legacy DarkOS shell surface still exists: %s\n' "$legacy" >&2
        exit 1
    fi
done
if grep -Fq -- '-gtk-icon-size:' "$shell_pkg/"*.py "$shell_source"; then
    printf 'DarkOS shell uses the invalid GTK3 CSS property -gtk-icon-size\n' >&2
    exit 1
fi
grep -Fq 'self.toggle_state = {' "$shell_pkg/__init__.py" "$shell_source" || {
    printf 'Shell shared toggle state is not owned by DarkOSApplication\n' >&2
    exit 1
}
grep -Fq '"playerctl", "metadata", "--format"' "$shell_pkg/surfaces.py" "$shell_source" || {
    printf 'Media panel does not read live playerctl metadata\n' >&2
    exit 1
}

grep -Fq 'plymouth-set-default-theme darkos' \
    "$extracted/usr/local/bin/darkos-grub-install.sh" || {
    printf 'Installed-system initramfs does not select the DarkOS Plymouth theme\n' >&2
    exit 1
}
grep -Fq "set_grub_option GRUB_CMDLINE_LINUX_DEFAULT" \
    "$extracted/usr/local/bin/darkos-grub-install.sh" || {
    printf 'Installed GRUB configuration does not request the boot splash\n' >&2
    exit 1
}

for package in adwaita-icon-theme alsa-utils blackarch-keyring blackarch-mirrorlist \
    btrfs-progs brightnessctl calamares cage ckbcomp clamav chaotic-keyring \
    chaotic-mirrorlist cups cups-filters snapshot espeak-ng firefox flatpak fwupd \
    gnome-keyring greetd greetd-regreet grub-btrfs gtk3 gtk-layer-shell \
    hypridle hyprlock inotify-tools inter-font kdeconnect linux-lts linux-lts-headers \
    lvm2 mkinitcpio-nfs-utils mpv mpv-mpris nbd neovim open-vm-tools pamixer \
    pciutils pipewire pipewire-pulse playerctl plymouth power-profiles-daemon pv \
    python-cairo python-gobject python-pillow ranger rtkit smartmontools snap-pac \
    snapper squashfs-tools syslinux v4l-utils wireplumber blueman accountsservice \
    xdg-desktop-portal-gtk zram-generator; do
    grep -Eq "^${package}[[:space:]]" "$pkglist" || {
        printf 'Required package is absent from the ISO package list: %s\n' "$package" >&2
        exit 1
    }
done

printf 'ISO verification passed: critical payload files and modes are valid.\n'
