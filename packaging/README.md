# Dark-OS Native Packaging Architecture (P5)

Dark-OS separates its own runtime files into eight modular Arch packages so
installed systems can receive updates via `pacman -Syu` without reinstalling
the entire ISO.

## Packages

| Package | Responsibility |
| --- | --- |
| `darkos-shell` | Core Calm Dark shell (`darkos-shell.py`), `darkos_shell/` core modules, `start-hyprland`, `darkos-lock`, `darkos-perf-apply`, `darkos-power-watch.py`, `darkos-window-fx.py`. |
| `darkos-apps` | Native desktop apps, The Void v2 (`darkos_void/`), `.desktop` launchers, `darkos-perf-bench.py`. |
| `darkos-config` | Hyprland Lua config, `hypridle.conf`, `hyprlock.conf`, Waybar, mako, greetd/ReGreet, Plymouth config, `zram-generator.conf`, wallpapers. |
| `darkos-settings` | Settings app, Update Center, mirror ranking, display/power/hardware UI pages. |
| `darkos-security` | Security Center, nftables baseline, AIDE config, Protect/Netwatch/Integrity/Snapshot daemons, bubblewrap launcher, systemd units. |
| `darkos-store` | Curated opt-in Store, starter packs, Shield-gated pacman/AUR install scripts. |
| `darkos-installer` | Live-ISO Calamares configs, branding, `darkos-installer`, `darkos-grub-install.sh`, `darkos-diagnose.sh`. |
| `darkos-meta` | Metapackage pulling the standard installed desktop (`darkos-shell`, `darkos-apps`, `darkos-config`, `darkos-settings`, `darkos-security`, `darkos-store`). |

## Status

- **Implemented:** PKGBUILDs, repo builder (`build-repo.sh`), non-overlapping file ownership test (`ci/test-packaging.py`), opt-in repo config template (`pacman-darkos.conf.template`).
- **Needs Arch build & GPG key (blocked in Windows host):** Running `build-repo.sh` on Arch with `makepkg`, generating/trusting the maintainer GPG signing key, publishing the signed repo to GitHub Pages/Releases, and verifying an in-place upgrade in a disposable VM.

## Building & Signing (on Arch Linux)

```bash
# 1. Generate a dedicated release signing key (keep the private key offline!)
gpg --full-generate-key
export DARKOS_GPG_KEY="<key-fingerprint>"

# 2. Build and sign all 8 packages + darkos.db.tar.gz
bash packaging/build-repo.sh out/darkos-repo

# 3. Export public key for users
gpg --armor --export "${DARKOS_GPG_KEY}" > out/darkos-repo/darkos-release.asc
```

## Hosting (zero recurring cost)

Preferred free options:

1. **GitHub Pages:** publish `out/darkos-repo/x86_64/` under `repo/x86_64/` on the `gh-pages` branch with `SigLevel = Required DatabaseRequired`.
2. **GitHub Releases:** attach `darkos-*.pkg.tar.zst`, `.sig`, `darkos.db.tar.gz`, `.sig`, and `SHA256SUMS` to versioned releases.

## Upgrading & Rollback Compatibility

- Bump `pkgver` (or `pkgrel`) per changed package, rebuild, sign, and publish.
- Keep previous package versions in an archive folder so users can downgrade a single regressed package with `sudo pacman -U /path/to/old.pkg.tar.zst` or boot a Btrfs snapshot from GRUB.
- Config files owned by `darkos-config` and `darkos-security` are declared in `backup=(...)` so pacman writes `.pacnew` files instead of silently overwriting local edits.

## Repository Recovery

If `darkos.db.tar.gz` becomes stale or corrupted, regenerate metadata from the verified `.pkg.tar.zst` archives:

```bash
cd repo/x86_64
repo-add --verify --sign --key "${DARKOS_GPG_KEY}" darkos.db.tar.gz darkos-*.pkg.tar.zst
```
