# Third-Party Notices & Asset Provenance

The root [`LICENSE`](LICENSE) (MIT License, `Copyright (c) 2026 Darkness0258`) applies **only** to original Dark-OS project-authored source code, scripts, configuration files, and documentation for which the project maintainer holds the right to grant that license.

**It does not relicense third-party software, SPDX-tagged files from upstream projects, fonts, icons, or images.**

This document records the licensing status and provenance findings verified in the repository as of `2026-12-26`.

---

## 1. Files inside this repository carrying their own SPDX licenses

The following Calamares configuration and branding files contain explicit upstream SPDX license headers. Those headers are preserved unchanged, and those files remain governed by their declared licenses — **not** MIT:

### `GPL-3.0-or-later` (13 files)

- `airootfs/etc/calamares/modules/bootloader.conf`
- `airootfs/etc/calamares/modules/grubcfg.conf`
- `airootfs/etc/calamares/modules/packages.conf`
- `airootfs/etc/calamares/modules/partition.conf`
- `airootfs/etc/calamares/modules/removeuser.conf`
- `airootfs/etc/calamares/modules/services-systemd.conf`
- `airootfs/etc/calamares/modules/shellprocess@bootloader-install.conf`
- `airootfs/etc/calamares/modules/shellprocess@fix-greeter-groups.conf`
- `airootfs/etc/calamares/modules/shellprocess@live-cleanup.conf`
- `airootfs/etc/calamares/modules/shellprocess@pacman-keyring.conf`
- `airootfs/etc/calamares/modules/unpackfs.conf`
- `airootfs/etc/calamares/modules/users.conf`
- `airootfs/etc/calamares/modules/welcome.conf`

### `CC0-1.0` (2 files)

- `airootfs/etc/calamares/modules/mount.conf`
- `airootfs/usr/share/calamares/branding/darkos/branding.desc` (`# SPDX-FileCopyrightText: no`)

Note: `airootfs/etc/calamares/settings.conf`, `show.qml`, and `stylesheet.qss` do not currently contain SPDX headers. Upstream Calamares itself is licensed under `GPL-3.0-or-later` (with some modules under permissive or CC0 licenses); verify compatibility before copying upstream Calamares files.

---

## 2. Image & media asset provenance audit

| Asset path(s) | SHA-256 (prefix) / format | Metadata / provenance finding | Licensing status |
| --- | --- | --- | --- |
| `darkos-icon.png`<br>`airootfs/usr/share/icons/darkos/darkos.png`<br>`airootfs/usr/share/calamares/branding/darkos/icons/darkos.png` | `5E9932FB...`<br>1254×1254 PNG (all 3 byte-identical) | Embedded C2PA Content Credentials chunk (`caBX`, 24,910 bytes): `claim_generator_info: OpenAI Media Service API`, `softwareAgent: gpt-image 2.0`, `digitalSourceType: trainedAlgorithmicMedia`, created `2026-07-29`. | AI-generated artwork; **not** claimed as original human-authored MIT source code. Review OpenAI terms and applicable copyright rules before trademark or commercial reuse. |
| `airootfs/usr/share/backgrounds/darkos/01-midnight-silk.jpg` – `09-crimson-flow.jpg` (+ `thumbs/`) | 9 JPEGs, 2576×1438 each + 320×180 thumbnails | Files contain only `JFIF` and `ICC_PROFILE` markers; commit `1dcb8b1` records no source URL, photographer, generator, or license. | **Provenance unverified.** Do not assume these images are MIT-licensed or freely redistributable until source and license terms are documented (tracked as an open documentation item). |
| `preview.webp`<br>`design/reference.webp` | `B91E884A...`<br>93,966 B WebP (both byte-identical) | Early concept mockup depicting removed AI-era UI; no embedded author/license metadata or source URL in git history (`f5d1d18`, `7fd55f7`). | **Provenance unverified.** Historical reference mockup only; not claimed as MIT-licensed artwork. |
| `screen.png` | `F46B5AE0...`<br>1920×1080 PNG (8,167 B) | Blank solid-black capture with only a `pHYs` chunk (`6aede8c`). | Candidate for removal after maintainer confirmation. |

---

## 3. Upstream packaged software, fonts, and icon themes

Built ISOs install third-party packages listed in `packages.x86_64` and built via `ci/build-calamares.sh`. Each component remains under its own upstream license and copyright:

- **Base & build tooling:** Arch Linux packages (`base`, `base-devel`, `linux`, `linux-firmware`, `mkinitcpio`, `pacman`, `grub`, `systemd`), `archiso` (GPL-2.0-or-later / upstream terms).
- **Third-party repositories:** BlackArch Linux (`[blackarch]`), Chaotic-AUR (`[chaotic-aur]`).
- **Compositor & desktop stack:** Hyprland, `hyprlock`, `hypridle`, `hyprsunset`, `xdg-desktop-portal-hyprland`, Waybar, `mako`, `wofi`, `swaybg`, `grim`, `slurp`, `swappy`, `wl-clipboard`, `greetd`, `greetd-regreet`, `cage`, Plymouth.
- **Installer:** Calamares (pinned AUR commit `167151beb`, version `3.4.2`).
- **UI & runtime libraries:** GTK3, `gtk-layer-shell`, `vte3`, `poppler-glib`, Python, PyGObject, PyCairo, Pillow, `cryptography`, Qt5/Qt6 Wayland.
- **Security & networking:** ClamAV, AIDE, `rkhunter`, `nftables`, `bubblewrap`, NetworkManager, BlueZ, KDE Connect, PipeWire, WirePlumber, `openssh`, `dhcpcd`.
- **Optional compatibility apps in `packages.x86_64`:** Firefox, mpv, Geary, Kooha, Steam, Lutris, Wine (`wine-gecko`, `wine-mono`, `winetricks`), Waydroid, Flatpak. *(Steam and some GPU/firmware packages include proprietary or non-OSI components — review upstream redistribution terms before publicly mirroring built ISOs.)*
- **Fonts & icons:** `adwaita-icon-theme`, `inter-font`, `ttf-jetbrains-mono-nerd`, `noto-fonts`, `noto-fonts-emoji`, `otf-font-awesome`.

---

## 4. Obligations when redistributing built ISOs

If you redistribute a built Dark-OS ISO image (rather than only this source repository), you are responsible for complying with the licenses of every package included in that image — including copyleft source-offer obligations (e.g. GPL-2.0/GPL-3.0/LGPL components), attribution notices (e.g. OFL fonts, CC/MIT/BSD packages), and trademark or proprietary-software restrictions (such as Steam, firmware blobs, or third-party artwork).
