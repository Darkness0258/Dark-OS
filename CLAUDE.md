# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Quick Commands

- `sudo bash build-iso.sh` — full ISO build: stages a clean archiso releng profile, repairs permissions/symlinks, builds the pinned Calamares package into a local pacman repo, runs `mkarchiso`, extracts the built SquashFS and verifies executables match source byte-for-byte, then runs `ci/verify-iso.sh`. Publishes a versioned ISO (`out/darkos-YYYY.MM.DD-x86_64.iso`) and atomically updates the `out/darkos.iso` symlink. Set `DARKOS_KEEP_WORK=1` to preserve temp directories for debugging.
- `bash ci/verify-iso.sh out/darkos-*.iso` — standalone post-build artifact verification: extracts the ISO squashfs and initramfs, checks critical payload files, permissions, executable modes, script syntax, Waybar module set, greetd/ReGreet config, Hyprland/hypridle/hyprlock settings, Plymouth theme, pacman.conf signature checks, systemd symlinks, package list entries, and byte-identical payload scripts.
- `bash ci/build-calamares.sh /tmp/repo` — builds the pinned Calamares AUR package (commit `167151beb`, version 3.4.2) and publishes a local pacman repo. Accepts `DARKOS_CALAMARES_PACKAGE` + `DARKOS_CALAMARES_PACKAGE_SHA256` to reuse a verified cache.
- `bash -n <script>` — syntax-check shell scripts. CI checks all `airootfs/usr/local/bin/*.sh` plus `build-iso.sh`, `ci/build-calamares.sh`, `ci/verify-iso.sh`, and `profiledef.sh`.
- `python -m py_compile <file>` — syntax-check Python scripts.
- `git ls-files -s <file>` — verify a file's git mode is `100755` (executable tracked in git).
- `git show HEAD:<path> | od -c | head -3` — inspect committed bytes to confirm LF-only line endings.
- Boot in QEMU (UEFI only): copy `OVMF_VARS.4m.fd` to `/tmp/darkos-vars.fd` first, then `qemu-system-x86_64 -m 4096 -enable-kvm -cdrom out/darkos.iso -drive if=pflash,format=raw,readonly=on,file=/usr/share/edk2/x64/OVMF_CODE.4m.fd -drive if=pflash,format=raw,file=/tmp/darkos-vars.fd`.

## Developing Without a Full Rebuild

Many changes (GTK CSS, shell surface code, Waybar config, Hyprland config) can be iterated on directly inside a running VM:

- **Shell CSS or panel layout:** edit `airootfs/usr/local/bin/darkos-shell.py` in the source checkout, then restart the shell inside the VM with `pkill -f darkos-shell.py` and then `python /usr/local/bin/darkos-shell.py &` (or log out/in). The build's byte-identical check will catch any unintended edits when you eventually run `build-iso.sh`.
- **Waybar config/CSS:** edit files under `airootfs/etc/xdg/waybar/`, then `killall waybar && waybar &`.
- **Hyprland config:** edit `airootfs/etc/xdg/hypr/hyprland.lua`, then `hyprctl reload` (or restart the session; Lua config is loaded at startup).

Run the full build only when you need to verify packaging, permissions, symlinks, and the Calamares build all still pass.

### Live-testing helpers

No VM helper scripts are kept in the repository. `out/` is build output; any scripts found there are local to one developer machine and unverified.

## Validation

Correctness is enforced through:

- `ci/test-*.py` -- unit and integration tests. CI's "Run Linux backend and
  native app regressions" step lists the ones it runs; GTK ones need
  `xvfb-run -a dbus-run-session -- python ci/test-<name>.py`. Add a test with
  every change, and prove it can fail (run it against the old code).
- `bash -n` for shell scripts, `python -m py_compile` for Python.
- `bash ci/headless/run-all.sh` -- the real shell on a headless sway compositor
  (dock layout, main-loop stalls, screenshots). Needs sway; see its README.
  It is not Hyprland, so it does not replace the checks below.
- Full `sudo bash build-iso.sh` for packaging, permission, symlink, and Calamares changes.
- `bash ci/verify-iso.sh` for post-build artifact checks.
- QEMU boot for installer, bootloader, login, and shell-surface changes.

When in doubt, run the full build and boot the ISO in QEMU.

### Rules learned the hard way

- **Never block the GTK main thread.** No `subprocess.run`, network, or AT-SPI
  call inside a GLib timeout/idle callback: do the work in a thread and hand
  the result back with `GLib.idle_add`. `ActivityDetector` once froze the whole
  shell for seconds at a time this way. `ci/headless/stall_check.py` measures it.
- **One `Gtk.Application` registered per process in tests.** On a session bus
  only the first can become primary; later ones fail with a GLib-GIO CRITICAL.
  Share one across tests.
- **Settings are read once at import**, except `dock_position`/`dock_size`,
  which the running shell applies live by watching `settings.json`.
  `save_settings` writes atomically (temp file + rename) because of that
  watcher; keep it that way. A new value with a fixed set of choices goes in
  `user_settings.CHOICES` so bad values fall back instead of reaching GTK.
- **Only claim what was verified.** Say where it was verified (headless
  sway, xvfb, unit test, VM) and what was not.
- **Screenshot every new window before calling it done.** Behaviour tests passed while six
  defects were visible on screen (unstyled buttons, a white table, empty cards, a focus
  trap). Harness: build the window on fake data, `apply_css()`, `show_all()`, pump the main
  loop, `Gdk.pixbuf_get_from_window()`, all under `xvfb-run`. Navigate *after* `show_all()`
  (a never-shown `Gtk.Stack` page cannot be selected). Park the pointer, or a tooltip draws a
  black box over the capture. The title bar is light there for every app: that is the
  no-compositor case, not a bug.
- **Every `Gtk.Button` needs a design-system class** (`action-button`, `.primary`,
  `.destructive`, `toggle-button`): a plain one is light grey with white text. A
  `Gtk.TreeView` needs `darkos-list`. `ButtonStyleTests` checks the new apps.
- **`set_no_show_all(True)` also stops `show_all()` from showing everything *inside* that
  widget**, and `run_app()` calls `show_all()` after `build_window()`. Reveal such a widget
  deliberately (lift the flag, `show_all()`, restore it) and test `child.is_visible()`, not
  `parent.get_visible()`.
- **GTK 3.24 segfaults if rows are inserted while a `Gtk.TreeModelSort` is set to
  `UNSORTED_SORT_COLUMN_ID`** (a `fill_sort_data` assertion, then a crash). Update rows in place.
- **Do not put a `Gtk.TreeModelFilter` in front of a view when its visible function reads live
  state.** The search box fires `search-changed` ~150 ms after the text changes; a row update in that
  gap leaves the filter's cached state stale and corrupts the view's row tree (`_gtk_rbtree_*`
  assertions abort, exit 134; a build without asserts, like Arch's, segfaults, exit 139). The Task
  Manager filters by hand into one self-sorting `ListStore`. `darkos-files.py` still has the old chain;
  it clears the store before every refill, so it has no stale rows, and it was left alone.
- **Test a possible GTK crash in a child process.** An abort takes the whole runner with it and says
  nothing; the child's exit code (134 abort, 139 segfault) and stderr are what the test reports
  (`ModelStressTests` in `ci/test-taskmgr.py`).
- **Mutation-check a new test, and back up any untracked file first.** `git checkout` cannot restore a
  file git has never seen; one mutation of `store_catalog.py` stayed in place until it was noticed.
- **The Store shows no invented metadata.** Sizes, permissions and "starts at login" are read from
  pacman/Flatpak or shown as Unknown; a catalogue entry only holds names, source and package ids
  (`ci/test-store-catalog.py` pins the fields). Scripts that run in the terminal take names as
  positional arguments, never inside the script text.
- **Do not trust `hyprctl keyword`'s exit code** (MASTER-PLAN H1). Apply, then read
  `hyprctl -j monitors` back, as Settings > Display does.
- **A program root runs on a user's behalf takes no file paths.** `darkos-mirrors.py`
  (run by `pkexec`) only ever touches `/etc/pacman.d/mirrorlist` and its one backup, and
  countries come from a fixed table; `ci/test-mirrors.py` fails if the CLI grows a path
  option. Library functions do take paths so tests can use temp dirs. The Ubuntu sandbox
  runs as root, so a test that forgets to inject paths would touch the real `/etc`.
- **Check icon names with `Gtk.IconTheme.lookup_icon`**, the SVG loader installed
  (`librsvg2-common`) and the theme set to Adwaita explicitly. `has_icon` only says a name
  is in the index, and this sandbox's default theme is Yaru. Two guesses in APP-AUDIT were
  wrong because nobody looked them up.
- **This sandbox's Adwaita (46) is older than the ISO's.** Adwaita 48 deleted the symbolic
  emblems and 50's legacy set restored only `emblem-important` and `emblem-system`, so
  `emblem-ok-symbolic` passed the icon test here, failed on the Arch runner and drew a
  placeholder on the ISO. A theme lookup only sees the host's theme: `RemovedIconTests` in
  `ci/test-ui-consistency.py` pins the nine names that are gone. To see what the runner sees,
  put GNOME's `adwaita-icon-theme` tag 51.0 and `adwaita-icon-theme-legacy` tag 46.2 (GitHub
  mirrors) in a fake `XDG_DATA_DIRS` share directory that symlinks everything in `/usr/share`
  except `icons/Adwaita`, and run the tests with it.
- **A test double for `GLib.idle_add` must keep worker results on the main thread.** GTK is not thread-safe. The
  Command Center test ran them inline on the worker, two threads laid the panel out at once, and the Arch runner
  segfaulted in Pango (exit 139, only some runs). `make()` in `ci/test-command-center.py` now runs a callback at
  once on the main thread and hands a worker's to the real `idle_add`, and
  `test_worker_results_are_applied_on_the_main_thread` fails on the old stand-in without needing the crash.
- **Never put today's date in a test's expectations.** A "ranked today" check against a fixed
  stamp passed on the day it was written and failed on the next.
- **New apps and modules must be registered** in `build-iso.sh`, `profiledef.sh` and
  `ci/verify-iso.sh`. `ci/test-registration.py` enforces it (seven older files are
  grandfathered by name in that test, and the list can only shrink).

## Windows Developer Host

This repo is developed on a Windows host with `core.autocrlf=true`. All shell scripts **must** maintain Unix LF (`\n`) line endings — CRLF causes `exit code 126` shebang failures at runtime. Executable scripts must have matching `100755` git mode and `eol=lf` in `.gitattributes`. The build rejects CRLF bytes and missing execute bits at four stages.

## CI Releng Copy Warning

At build time, mkarchiso copies releng profile defaults into `airootfs/`. Do **not** commit conflicting base files (e.g. `airootfs/etc/passwd` from releng) that would break releng seeding — keep only the project's additions and overrides in `airootfs/`.

## Changing build inputs

For any change touching `build-iso.sh`, `ci/verify-iso.sh`, `ci/build-calamares.sh`, `profiledef.sh`, `packages.x86_64`, `pacman.conf`, or any file under `airootfs/`, follow the enforcement-point rules in this file (the `darkos-build` skill that used to document them is not in the repository) and run every test the workflow runs before pushing.

## Project Structure

DarkOS is an ArchISO profile for an Arch Linux respin (the AI assistant was removed 2026-10-17). The live ISO payload lives under `airootfs/`. Build inputs are `packages.x86_64`, `pacman.conf`, `profiledef.sh`, and `build-iso.sh`. CI helpers live in `ci/`. Generated ISOs go to `out/`.

Runtime scripts are in `airootfs/usr/local/bin/`, three `.desktop` launchers in `airootfs/usr/share/applications/` (`darkos-installer`, `the-void`, `darkos-tool-groups`), Hyprland/Waybar config in `airootfs/etc/xdg/`, Calamares modules in `airootfs/etc/calamares/`, and systemd enablement in `airootfs/etc/systemd/system/`.

## Stack and Boundaries

- **Base:** Arch Linux respun with `archiso` — inherits pacman + AUR.
- **Security tools:** BlackArch repository layered onto the Arch base via `pacman.conf`.
- **Compositor/shell:** Hyprland (Wayland). Its `hyprctl` IPC socket is used by the dock, window-fx and settings helpers.
- **Installer:** Calamares (graphical).
- **Login / lock / boot:** greetd + ReGreet under Cage for installed login; `hyprlock` + `hypridle` for session locking; Plymouth for early-boot splash.
- **Shell UI:** GTK3 + gtk-layer-shell Python process creating Wayland layer-shell surfaces.
- **Windows compatibility:** Wine 11 / Bottles / Proton / QEMU/KVM — integration, not custom code.

**Non-negotiable boundaries:**

- System control goes through D-Bus / `hyprctl` / AT-SPI / standard CLI tools — never raw input injection. Wayland's security model blocks synthetic input.
- The shell never runs a blocking subprocess on the GTK main thread (the dock polls `hyprctl` on a worker thread) and does not poll while its panels are hidden.
- BlackArch tools are opt-in tool *groups* at install/setup time, not force-installed as one 2,900-package blob.
- Hosted apps are never modified or forked. Visual consistency comes from Hyprland's compositor-level decorations, not app-level changes.
- "Settings" is one app with many tabs, not 20 separate apps.

## Architecture

### Shell surface (Calm Dark)

The shell is a single GTK3 + gtk-layer-shell Python process (`darkos-shell.py`) owned by a single `Gtk.Application` instance. A fresh instance is created on the first `activate()` call; subsequent calls return immediately, which is why command-line flags like `--toggle-command-center` work on an already-running process. The application owns shared toggle state (`wifi`, `bluetooth`, `night_light`, `focus`, `airplane`; every one has a real backend) and propagates it to registered listeners via `register_state_listener` / `notify_state_listeners`.

Two layer-shell windows, plus Waybar as the status bar:

- `darkos-dock` (`DarkOSDockWindow`): floating dock on any edge. An **Apps** button (runs `darkos-window-fx.py --search`, the same overlay as `Super+E`), a divider, then Files, Terminal, Browser, Notes, Store, Settings. No clock (it is in Waybar). Exclusive zone is computed from the measured dock thickness (`tokens.dock_exclusive_zone`). The only surface that is frosted (blurred by the compositor).
- `darkos-center` (`DarkOSCommandCenter`): one solid panel at the top right, closed at start. Five toggles, volume and brightness sliders (read from `pamixer` / `brightnessctl`; a slider with no backend is hidden), notifications (parsed from `makoctl list` + `makoctl history` JSON; "Clear all" remembers the newest id because mako cannot clear history), a media section that exists only while a player does, compact `ResourceRow`s for CPU / memory / disk / GPU (GPU hidden when unavailable) and a calendar. Timers start on map and stop on unmap. `--toggle-side-panels`, `--toggle-command-center` and `--toggle-control` all toggle it.
- Waybar (`etc/xdg/waybar/`): the slim top bar. Its `style.css` is generated, see below.

Gotchas that already cost time: a layer-shell window is sized to its *minimum* request, so the panel pins its scroller's `min_content_height` to the content (`_fit_height`); `show_all()` does nothing on a `no_show_all` widget, so use `reveal()`; a `Gtk.Stack` only switches to a child that is itself visible.

`set_installer_mode(on)` hides both surfaces and records their visibility; `set_installer_mode(off)` restores them. This is the mechanism `darkos-installer` uses to suspend the shell while Calamares runs.

### Installer flow

`darkos-installer` is a session-aware wrapper. It preserves `XDG_RUNTIME_DIR`, `DBUS_SESSION_BUS_ADDRESS`, and display variables through `sudo --preserve-env`, sends `--installer-mode on` to the shell process to hide all overlays, runs `calamares`, then restores the shell on exit via a trap. It requires `/run/archiso` to exist (live ISO only), enforced at the wrapper level.

### Bootloader repair

Calamares' bootloader job invokes `darkos-grub-install.sh` (not the built-in `bootloader` module directly). The script validates the ESP is a physical FAT partition with the EFI System Partition type, runs `grub-install --removable --no-nvram`, generates `grub.cfg` to a temp file and atomically moves it only after validation, writes a completion marker to `/var/lib/darkos-grub-repair.done`, and logs everything to `/boot/grub/install.log`. It uses `flock` on `/run/lock/darkos-grub-repair.lock` to prevent concurrent runs.

The `darkos-grub-repair.service` retries on first installed boot only when the completion marker is absent. `ConditionPathExists=!/run/archiso` prevents it from running on the live ISO.

### First-boot BlackArch tool flow

`darkos-firstboot-tools` runs via Hyprland `exec-once` on every session start but acts only once: it skips on the live ISO (`/run/archiso`), skips if a completion or decline marker exists in `~/.config/darkos/`, otherwise shows a wofi dialog. If the user accepts, it launches `darkos-tool-groups` in a terminal for interactive sudo-authenticated group selection.


**Since 2026-11-07** the Hyprland `exec-once` is `darkos-welcome.py --first-run`, not `darkos-firstboot-tools`.
The Welcome app (`darkos_shell/welcome.py` holds its decisions) shows once on the installed system, offers the
same performance-profile and tool-group choices as pages, and reads and writes the same `firstboot-*.done` /
`.declined` markers, so anyone who answered the old wofi prompts is not asked again (those pages are dropped).
On the live ISO it is one page with an Install button. `darkos-firstboot-tools` is still shipped but no longer started.

### Boot and login

Live ISO: `autologin.conf` overrides `getty@tty1.service` to run `darkos-tty1-login`, which autologins as `darkos` only on the live ISO and falls back to a looping getty otherwise. The installed system uses `greetd` + `ReGreet` under `cage` with `GDK_DISABLE=dmabuf,vulkan` and `GSK_RENDERER=cairo` for VMware-safe software rendering.

`start-hyprland` sets `XDG_CURRENT_DESKTOP=Hyprland`, `XDG_SESSION_TYPE=wayland`, `XDG_SESSION_DESKTOP=Hyprland`, and `PYTHONWARNINGS=ignore::SyntaxWarning`, then delegates to the upstream `/usr/bin/start-hyprland` if present, falling back to `/usr/bin/Hyprland`. This wrapper is called from `.bash_profile` via `dbus-run-session -- start-hyprland`.

### Lock and idle

`hypridle` handles idle timeout (locks via `darkos-lock`) and before-sleep. `darkos-lock` is a thin wrapper that selects `LIBGL_ALWAYS_SOFTWARE=1` on VMware automatically (via `/sys/module/vmwgfx` or DMI check) to avoid `wl_surface` invalidation, then delegates to `hyprlock`. It accepts `DARKOS_HYPRLOCK_RENDERER=auto|software|hardware` to override the detection. `hyprlock` uses `screencopy_mode = 1` for CPU-based screencopy on the same VMware path. `hypridle` must not dispatch `dpms off` while `hyprlock` owns the session lock.

Hyprlock's config parser treats `#` as a comment delimiter. Any literal `#` inside a string value must be escaped as `##` (e.g. `<span foreground="##9aa4ad">`). This is required for Pango markup color values in `input-field` `placeholder_text` and `fail_text`, and is the same convention catppuccin and other production hyprlock themes use.


**AC/battery timings (2026-11-07).** Settings > Power & sleep stores `idle_{ac,battery}_{lock,suspend}` (minutes, 0 = never)
in `settings.json`. `darkos_shell/power.py` writes the active source's timings to `~/.config/hypr/hypridle.conf`
(hypridle prefers it over `/etc/xdg/hypr/hypridle.conf`) and restarts `hypridle -c <file>` only when the text changed.
`darkos-power-watch.py` (exec-once, `flock` single instance, GTK-free, polls `/sys/class/power_supply` every 10 s)
re-applies when the source changes. Lock and suspend only: **no screen-off**, because `ci/verify-iso.sh` forbids
`hyprctl dispatch dpms off` (it left VMware guests black under hyprlock) and the generated file keeps that rule.
AC defaults reproduce the shipped 5 / 30 minutes (test-enforced); battery defaults are 3 / 15.

### Calamares modules

Custom modules in `airootfs/etc/calamares/modules/` handle the install pipeline: `welcome.conf` (connectivity check), `partition.conf` (LUKS1, small swap), `users.conf`, `removeuser.conf` (removes live `darkos` user), `services-systemd.conf` (enables greetd in installed system), `packages.conf`, `unpackfs.conf`, `shellprocess@bootloader-install.conf` (the guarded wrapper), `shellprocess@pacman-keyring.conf` (stops GnuPG agent before keyring init), and `shellprocess@live-cleanup.conf`.

The `settings.conf` `exec:` sequence runs `removeuser` before `users` so the live account is cleaned up before the real one is created; `shellprocess@live-cleanup` removes live-only sudoers and autologin; `grubcfg` writes GRUB defaults (not the actual install); the bootloader runs via `shellprocess@bootloader-install` (not the built-in `bootloader` module) to avoid exit-126 permission failures. `users` must run before `packages` and `shellprocess@pacman-keyring` — running it last in the exec sequence caused the password hash write to `/etc/shadow` to silently fail in the degraded post-packages chroot. `disable-cancel-during-exec` and `hide-back-and-next-during-exec` are both true.

## Build Pipeline

The build enforces correctness at **four stages**: source checkout, staged profile, built SquashFS, and final ISO payload. Every shipped script must be byte-identical across all four.

The `[darkos-local]` pacman repo is built by `ci/build-calamares.sh` and injected at the top of `pacman.conf` during staging, so the pinned Calamares package always resolves before network repos.

`build-iso.sh` derives a build SHA from the git checkout (or `DARKOS_BUILD_SHA` / `GITHUB_SHA`). The first 8 hex chars are written into `etc/darkos-build-sha` in the staged profile. Build environment issues almost always trace to a missing command or a checkout outside a git repository.

`profiledef.sh` declares `file_permissions` as a plain associative array (not `declare -A`), because mkarchiso sources it from inside a function — `declare -A` would make the map function-local and silently reset every permission to 0644. It also derives `iso_version` from `date +%Y.%m.%d`, so each build gets a date-stamped version.

## Build Invariants

Every script in the `runtime_scripts` list must be:

- Mode `755` in the source checkout, staged profile, built squashfs, **and** final ISO payload — asserted by `assert_runtime_scripts` at four stages.
- Have a `#!` shebang on the first line.
- Free of CRLF bytes (CRLF causes exit code 126 at runtime).
- Byte-identical between `airootfs/` source and the packaged squashfs (`cmp -s`).
- Listed in `bash_scripts` if it's a shell script (passes `bash -n`), or `python_scripts` if it's Python (passes `python -m py_compile`).

When adding a new runtime script, you must update **all four** enforcement points: the source file itself, `profiledef.sh` `file_permissions`, `build-iso.sh` `runtime_scripts` + `bash_scripts`/`python_scripts`, and `ci/verify-iso.sh` `payload` + `scripts` arrays.

## Live ISO vs Installed System

Several scripts behave differently depending on whether `/run/archiso` exists (present on the live ISO, absent on an installed system). This is the canonical discriminator used throughout the codebase:

- `darkos-tty1-login` — autologins as `darkos` only when `/run/archiso` exists.
- `darkos-firstboot-tools` — skips entirely on the live ISO.
- `darkos-installer` — refuses to run without `/run/archiso`.
- `darkos-grub-repair.service` — `ConditionPathExists=!/run/archiso` prevents first-boot repair on the live ISO.

When changing any of these scripts, verify both paths (live and installed).

## VMware Compatibility

The target test environment is VMware Workstation. Several components have explicit software-rendering paths for VMware's SVGA adapter:

- `the-void.sh` — forces `LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe` when `systemd-detect-virt --vm` succeeds.
- `darkos-lock` — same detection for `hyprlock` + `LIBGL_ALWAYS_SOFTWARE`. Override with `DARKOS_HYPRLOCK_RENDERER=software|hardware` (default `auto`).
- `start-hyprland` and greetd/ReGreet — `GDK_DISABLE=dmabuf,vulkan` and `GSK_RENDERER=cairo` for software rendering.
- `hyprland.lua` — `hl.env("AQ_NO_HARDWARE_CURSORS", "1")` to avoid cursor issues with llvmpipe.
- `darkos-installer` — `QT_QUICK_BACKEND=software` for Calamares inside a VM.

Changes that work on bare metal may fail silently in VMware. Test inside the QEMU/VM path before assuming correctness.

## Shell CSS and Design Tokens

`darkos_shell/palette.py` (pure Python, no GTK) generates the colours: three tonal surfaces (base, raised, overlay), text, one accent and semantic colours, from the accent seed (default `#00E5FF`), and validates them (`validate()`: 4.5:1 text, 3:1 control borders, surface steps of at least 1.15:1, any accent). `tokens.py` reads settings once at import and exposes the palette, the type scale (12/14/16/20/28), spacing (4/8/16/32/48), radii (8/16/24) and motion targets; the old `COLOR_*` / `CAIRO_*` names are kept as aliases (one accent: blue and purple are gone). `css.py` renders the stylesheet from a `string.Template` (no doubled braces); it may only use scale font sizes and palette colours, no transitions, and a glow ring only on `:focus` (all enforced by `ci/test-design-tokens.py`).

Static files cannot read tokens, so `tools/gen-theme.py` renders them from the same palette: `waybar/style.css`, `mako/config` and `regreet.css` whole, and only the colour lines of `hyprlock.conf`, `hyprland.lua`, Calamares `branding.desc`/`show.qml` and `wallpapers.FALLBACK_COLOR`. Run `python3 tools/gen-theme.py` after changing the palette; CI runs `--check`. Known limit: they use the default accent, so a custom accent recolours the shell and apps (after a shell restart) but not these. Appearance settings say "Applies after restart" unless they really apply live.

## CI

GitHub Actions (`.github/workflows/build-iso.yml`) runs on every push to `main` and on manual dispatch. It builds inside an `archlinux` container with `--privileged` on `ubuntu-latest`. Steps:

1. Install build deps (`archiso`, `base-devel`, `desktop-file-utils`, `python-yaml`, etc.).
2. **Validate profile sources** — `bash -n` on all shell scripts (`build-iso.sh`, `ci/*.sh`, `profiledef.sh`, and every `airootfs/usr/local/bin/*.sh`); `compile()` on `darkos-shell.py`; `yaml.safe_load` on every Calamares `.conf` plus `airootfs/usr/share/calamares/branding/darkos/branding.desc`; `desktop-file-validate` on every `.desktop` launcher.
3. Seed Chaotic-AUR and BlackArch keyrings/mirrorlists, verifying the BlackArch sync DB is non-empty before proceeding.
4. Run `bash build-iso.sh` (no `sudo` — the privileged container runs as root).
5. Split the ISO into 1900M parts and publish as a GitHub Release tagged `v<run_number>`.

## Security

`ci/verify-iso.sh` rejects `TrustAll` in the packaged runtime `pacman.conf`. Preserve secure modes for `/etc/shadow` (0600), `/etc/gshadow` (0600), `/root/.gnupg` (0700), and sudoers files (0440/0750). BlackArch and Chaotic-AUR mirror/keyring changes are security-sensitive — the pinned BlackArch HTTPS endpoint and the verified Chaotic-AUR keyring flow are intentional.

## Design System Reference

Colours come from `darkos_shell/palette.py`, exposed through `darkos_shell/tokens.py` (the source of truth for the shell and apps); `css.py` and `tools/gen-theme.py` derive from them. Design direction and rules are in `docs/MASTER-PLAN.md` section 5.

## Multi-Agent Instructions

`AGENTS.md` (root) contains workspace-level multi-agent session rules. Comments in source files that cite `architecture.md`, `build-plan.md`, `ui-rules.md`, `ui-tokens.md` or `ui-registry.md` refer to documents deleted in commits 683bea4 and 75ebfa4; read them with `git show 683bea4~1:<name>` (they predate the 2026-10 changes). Read them when spawning subagents or interpreting agent-framework directives in this repo.

## Phased Roadmap

The AI assistant was removed on 2026-10-17 (and its leftovers on 2026-10-19). Earlier phase claims are historical records; what is currently verified is tracked in `docs/STATUS.md`, and the current phases (P0-P12) are in `docs/MASTER-PLAN.md`. Nothing has been boot-verified since the removal.

## Wallpapers and desktop effects (added 2026-10-17)

- **Wallpapers.** Nine JPEGs plus 320x180 thumbnails live in `airootfs/usr/share/backgrounds/darkos/`; `darkos_shell/wallpapers.py` is the catalogue (`CATALOG`, `DEFAULT_FILE`) and the only code that starts `swaybg`. `darkos-window-fx.py --wallpaper-apply` runs from `hyprland.lua` at login and from Settings > Wallpaper. The greeter (`regreet.toml`) and lock screen (`hyprlock.conf`) use the default image. To add a wallpaper: add the JPEG and a thumbnail, add a `CATALOG` row, and add both paths to `wallpaper_assets` in `ci/verify-iso.sh` (`ci/test-polish.py` fails if a shipped JPEG is missing from the catalogue).
- **Fallback colour.** `wallpapers.FALLBACK_COLOR` must equal `misc.background_color` in `hyprland.lua` (a test checks this).
- **Effects profile.** `darkos-perf-apply` writes `~/.config/hypr/conf.d/perf-auto.lua` (Lite or Full); `hyprland.lua` loads it as its LAST line so Lite's overrides win. Settings > Performance writes `effects` and `renderer` to `settings.json`.
- **Nothing blocks the GTK main thread.** The dock polls `hyprctl` on a worker thread, and hidden panels do not poll. Keep it that way; new periodic work needs the same.
- **Adding a file** still means registering it in `build-iso.sh`, `profiledef.sh` and `ci/verify-iso.sh`.

## Running the tests in an Ubuntu 24.04 sandbox

```
apt-get install -y --no-install-recommends python3-gi python3-gi-cairo gir1.2-gtk-3.0 \
  gir1.2-vte-2.91 gir1.2-gtklayershell-0.1 gir1.2-poppler-0.18 xvfb dbus-x11 \
  fonts-inter fonts-jetbrains-mono adwaita-icon-theme sway grim mako-notifier \
  libnotify-bin waybar wl-clipboard librsvg2-common desktop-file-utils zip
export PYTHONDONTWRITEBYTECODE=1
python3 ci/test-app-kit.py        # plain ones
xvfb-run -a dbus-run-session -- python3 ci/test-design-tokens.py   # GTK ones
bash ci/headless/run-all.sh       # real shell on headless sway
python3 tools/gen-theme.py --check
```

Screenshots on headless sway (no blur, no Hyprland) are a layout check, not a look check. `__pycache__` must not end up in the repo or a zip handed to the user.

## Where we left off (2026-11-24)

**2027-01-01 update (FREEBUFF.md Phase 0).** `calm-dark` was fast-forwarded to `032652a` (main + `feat/darkos-complete-platform`) and pushed; `AGENTS.md` now requires reading this file and the `hyprland.conf` references above are updated to `hyprland.lua` (`1623030`). PR #13 targets `main` (not merged). WSL Kali replay of the workflow commands: 39/42 pass; `test-build-bootstrap.sh` needs `vercmp`, `test-continuous-protection.py` needs root, and `test-welcome.py`'s focus test fails on Kali GTK 3.24.52/Python 3.14 (Arch CI decides). Task 1.1 added `ci/verify-hyprland-config.sh` (Hyprland `--verify-config` over the shipped config and generated drop-ins, with a negative control), run in both workflows (`hyprland` added to their pacman lines); verified by `bash -n` and WSL drop-in generation; the first CI run segfaulted as root (known Hyprland 0.57 bug), so the script now runs Hyprland as `nobody` via `runuser` when EUID is 0; Arch CI is the proof. Task 1.2 added `foot` (package, darkos-config dependency, verify-iso payload/required lists), bound `SUPER + SHIFT + Return` to `foot` in `hyprland.lua` with a `ci/test-hypr.py` assertion, and fixed `docs/RECOVERY.md` §3 (live ISO accounts locked). Task 1.3 added `ci/check-hypridle.sh`, wired into `ci/verify-iso.sh`, and replaced `ci/test-power.py`'s old-string check with a run of the script (rejects `dpms off`, `action = "disable"`, `hl.dsp.dpms()`; accepts shipped and generated configs). Task 1.4 stopped `start-hyprland` copying `/etc/xdg/hypr/hyprland.lua` into `~/.config/hypr`; it keeps `conf.d` and renames an autogenerated user file to `hyprland.lua.autogenerated.bak` (`ci/test-hypr.py`, 18 tests; docs updated). Task 1.5 added DarkOS branding: `build-iso.sh` rewrites live loader titles and fails without a `DarkOS` title; new `airootfs/etc/hostname`, `motd`, `usr/share/darkos/{os-release,issue}` and `etc/pacman.d/hooks/darkos-branding.hook`; `ci/verify-iso.sh` extracts and checks os-release `NAME="DarkOS"` and hostname `darkos`. Task 1.6 caches `hypr.detect_version()` only for successful `default_run` probes and makes a failed drop-in show a Hyprland notification. `ci/test-hypr.py`: 20 tests. **Arch CI on `40877eb` is green** (run 53213079592: validation, all regression tests, full ISO build + `verify-iso.sh` including branding hook and Hyprland parser check). PR #13 is green but not merged. **2027-01-02: Hamza approved task 1.7.** `docs/STATUS.md` and `progress-tracker.md` were corrected so the 1.1 note matches the script (`runuser -u nobody`, no `--i-am-really-stupid`). `calm-dark` was merged into `main` with `--no-ff` (`a96bc7f`) and pushed; the `Build ISO` workflow (run 53274141331) passed and published release **v206** (`https://github.com/Darkness0258/Dark-OS/releases/tag/v206`, assets `darkos-iso-part-aa`, `darkos-iso-part-ab`, manifest, SBOM, SHA256SUMS). Next: Phase 2 boot testing (tasks 2.1-2.4) needs Hamza to download v206 and boot it in VMware UEFI.

**2026-11-26 update.** CI for the 2026-11-24 patch was red in `ci/test-ui-consistency.py`: `emblem-ok-symbolic`
(named by `darkos-gaming.py` and `darkos-devhub.py`) is not in current Adwaita, so those two status rows drew the
generic placeholder on the ISO as well. Fixed with `object-select-symbolic`; `RemovedIconTests` guards it where the
sandbox can see it (suite 691 -> 692). The step stops at the first failure, so the tests after that one, including
everything added on Nov 7 and Nov 24, had still never run to the end on Arch. Replayed here with Adwaita 51 as the
icon theme all 32 commands pass, which is not a CI result. Runs 196-197 probably died on this same test (their logs
were unreadable, so unverified). The next run, on the pushed icon fix, died earlier: `ci/test-command-center.py`
segfaulted (exit 139) in Pango, one command before the icon test, so CI has not confirmed the icon fix yet. Its
`GLib.idle_add` stand-in applied worker results on the worker thread while the main thread laid the panel out; fixed
in the test (suite 692 -> 693). The crash did not reproduce here (0 of 60 runs), so the proof is
`test_worker_results_are_applied_on_the_main_thread`. Run 199's exit 139 was probably this crash, not (or not only)
the Task Manager (unverified). Everything below still applies.

Branch `calm-dark` was at `7bb3a98`, which also fixed a merge that had committed conflict markers into eight files
(CI failed on `build-iso.sh`), removed 17 AI-era files that `ci/test-polish.py` `RemovalTests` says must stay gone
(including a `sudoers.d` rule) and added `ci/test-no-conflict-markers.py`, which runs first in CI. The 2026-11-07
section below predates that fix; where they differ, this one wins.

**Working on DarkOS from a sandbox.** Clone the public repo and commit on top of `origin/main`; never hand back a zip
with its own history (that is what caused the merge conflicts). Hand back
`git format-patch --binary origin/main..HEAD --stdout > fix.mbox` plus the PowerShell commands (`git am`, push), after
checking the patch applies to a fresh clone and gives the same tree. The user's flow: develop on `calm-dark`,
`git merge origin/main` into it first, push, then on `main` `git pull --ff-only`, `git merge --no-ff calm-dark`, push both.

**Done this session** (suite 607 -> 691 tests, all green on Ubuntu 24.04; details in `docs/STATUS.md`):
1. CI run 199 was red (exit 139 in the regression step). Found and fixed a real Task Manager crash, a GTK filter model
   going stale behind the search box; added `PYTHONFAULTHANDLER` and `set -x` to that step so the next failure names itself.
2. The opt-in Store: Browse and Packs tabs, a curated catalogue of 38 apps, six starter packs, the data-keep-or-delete
   dialog, and a "Pick your extras" page in Welcome. New modules `store_catalog`, `store_actions`, `store_browse`,
   `pack_picker` (registered everywhere `ci/test-registration.py` demands), tests `ci/test-store-catalog.py`,
   `ci/test-store-browse.py`, `ci/test-store-catalogue-live.py` (runs on the Arch runner only).

**Not done:** packaging, Update Center, base diet (they need an ISO build), the Installed/Updates tabs' Remove, the stale
README, the two orphan files. **Unverified:** everything that needs real `pacman`/`flatpak`/Hyprland; see
`TESTING-MANUAL.md` 0f (and 0e, still not run).

**Next:** read CI for the commit after this one. If it is green, run 0e and 0f on the real machine. If it is red, the
last `+ python ci/test-...` line and the Python stack in that step say which test and where.

## Earlier handoff: 2026-11-07 (backlog pass)

Branch `calm-dark`: nine commits on top of `0df2946`. The full suite is green at **607 tests** (429 at the start) and
the headless-sway suite passes (34 scripts launched, 0 tracebacks). The ask was: fix the icons, then work the
`docs/STATUS.md` backlog in order, as far as it could be made solid and tested.

**Done**, one commit each (narrative in `progress-tracker.md`, steps for you in `TESTING-MANUAL.md` 0e):
1. App icons, per `docs/APP-AUDIT.md` part 1 (two of its guesses were wrong and are corrected there).
2. Welcome app. 3. Task Manager (`Ctrl+Shift+Esc`). 4. Settings > Display. 5. Settings > Power & sleep.
6. Mirror ranking (Settings > Updates card, `darkos-mirrors.py`).
7. A screenshot pass that fixed six defects the tests could not see, and `ci/test-registration.py`.

**Not done**, in STATUS.md's order: opt-in Store, packaging, Update Center, base diet. Packaging, Update Center
and the base diet can only be verified by building and booting an ISO, which the sandbox cannot do, so they were
left alone rather than done blind. The base diet should follow the Store: the starter packs are where Steam, Wine,
Mail and the rest move to, and its exit test is idle RAM and ISO size before/after.

**Decisions you may want to revisit**
- No screen-off timeout (see "Lock and idle"). Battery defaults are lock 3 / suspend 15; AC keeps 5 / 30.
- Welcome replaces the wofi first-boot prompts; `darkos-firstboot-tools` stays shipped but is not started.
- The Dashboard still runs `ps` on the GTK thread every 2 s while open (an old violation of the first rule above).
  The Task Manager reads `/proc` on a worker thread. The Dashboard was not touched.
- Notes and Reader share one icon glyph; it was not on the audit's list.
- Seven older files are in no ISO registry (`darkos-protect.py`, `darkos-netwatch.py`, `darkos-snapshot.py`,
  `darkos-integrity-check.py`, and the `continuous_watch`, `palette`, `quarantine` modules). They are grandfathered in
  `ci/test-registration.py`; registering them is a small separate job.

**Unverified, needs your machine:** all of `TESTING-MANUAL.md` 0e on a real Hyprland session. Most likely to fail:
`hyprctl keyword monitor` being a silent no-op (the Display card says so if it is), `reflector` + `pkexec` end to
end, `hypridle -c` picking up the generated file, and Arch's Adwaita having every icon name (0e.3 checks it).
The new windows were screenshotted without a compositor, so blur and rounding were not seen.

**Next:** run 0e and send back anything that fails; then the Store (starter packs, plus a "pick your extras" page
in Welcome), then packaging, the Update Center, and the base diet.

## Earlier handoff: 2026-11-02 (Void v2 + app audit)

Branch `calm-dark` holds the Calm Dark pass (see `docs/STATUS.md`). The user's order of work is: redesign the UI/UX (shell, tokens, CSS and Settings are done; the other apps pick the design up through the shared stylesheet and are unchecked), then **The Void** (the terminal, `darkos-terminal.py`) made more powerful than a normal terminal with BlackArch abilities, then make every app and package work, then the backlog. The user asked for implementation, not coaching, for this work.

**The Void v2, done [C, Ubuntu 24.04 sandbox under xvfb, not booted DarkOS].** `darkos-terminal.py` is now ~1,020 lines (GTK/VTE chrome only); the engagement workspace, tool catalogue, link classification, command palette and session-log wrapper live in the GTK-free `darkos_void/` package (`engagement.py`, `catalogue.py`, `linkify.py`, `commands.py`, `session_log.py`), registered in `build-iso.sh` (`python_scripts`+`cmp_scripts`), `profiledef.sh` (mode 644) and `ci/verify-iso.sh` (`payload`+`library_modules`) the same way `darkos_shell/*.py` is. Both pre-existing test contracts still hold — `TerminalWindow(app)` with no other args, and `ci/test-native-apps-linux.py`'s `--cwd DIR`/`-e CMD ARGS` — confirmed by running that suite, not just by reading the new code.

All seven features from the previous plan are in and exercised by real spawned `/bin/bash` children + real VTE under xvfb (not mocked): split panes (`Ctrl+Shift+E`/`O`, nested `Gtk.Paned`, close-merges-sibling-up, closing the last pane closes the tab — a real bug here, a VTE `child-exited` signal firing after a widget was already unparented mid window-destroy, was only found by running `ci/test-native-apps-linux.py`'s generic smoke test, not by reading the code); scrollback search (`Ctrl+F`, `Vte.Regex`+`search_find_next/previous`); the engagement workspace (`~/engagements/<name>/{scans,loot,notes,logs}`+`engagement.json`, `TARGET`/`ENGAGEMENT_DIR` exported into new panes via VTE `spawn_async`'s `envv`, confirmed empirically that `envv` *adds* to the inherited environment rather than replacing it — PATH/HOME survive — before relying on it); session logging (an existing pane's shell is replaced in place via `feed_child("exec script -qfe <path>\n")`, confirmed against a real `bash` child that this runs immediately and the log file gets real output) and "save scrollback as text" (`Vte.Terminal.write_contents_sync`); the tool launcher (sidebar of BlackArch groups, searchable tool list, `$TARGET`-expanded command `feed_child`'d with no trailing newline — confirmed against a real shell that this sits unexecuted on the input line until Enter — "Install Group" opens a new tab running `sudo darkos-tool-groups install blackarch-<group>`, matching the existing `the-void.desktop` convention); clickable URLs/IPv4/CIDR/hashes/CVE ids (`match_add_regex`, PCRE2 flags `0x400`/`0x8` confirmed against `/usr/include/pcre2.h` rather than assumed, since `Vte.Regex` takes raw PCRE2 ints with no symbolic constants exposed through the GI binding) with a context menu (open/copy/set-as-target); and a command palette (`Ctrl+Shift+P`). One thing is a real test gap, not swept under the rug: the pixel-accurate button-press → `match_check_event` hop for the context menu itself needs manual spot-checking (a hand-built `Gdk.Event` under Xvfb came back with no match even positioned over live-rendered text — almost certainly an Xvfb/synthetic-event limitation, since `match_check(col, row)`, which shares the same underlying match/tag logic, finds the exact same matches from the exact same code path on the same content) — called out in `TESTING-MANUAL.md`, not silently assumed to work.

55 tests in `ci/test-void.py` now (was 7): pure-Python tests for the whole `darkos_void` package run with no display at all, GTK tests for the above run under xvfb. No new `ci/test-*.py` file, so nothing needed registering in the workflow or `ci/test-ci-coverage.py`. Full re-run after every change, not just the new tests: `ci/test-native-apps-linux.py`, `ci/test-void.py`, and the rest of the non-GTK + GTK suites all still pass.

**App audit, done — see `docs/APP-AUDIT.md`.** All 23 `.desktop` files' `Exec=` resolve and `Categories=` are registered tokens; no `darkos-*` window id is used as an `Icon=` anywhere (the specific failure mode flagged below did not occur), but most `Icon=` values are legacy non-symbolic names that the real installed `adwaita-icon-theme` (46.0-1) only ships `-symbolic` forms of — 15 of 21 distinct values need a rename, not done here (reported, not a `darkos-*.py` bug to fix in this pass). Imports and external commands in all 30 `darkos-*.py` map cleanly to `packages.x86_64` (`proton`/`hyprctl`/`kdeconnect-app`/etc. all traced to a real listed package or the Arch `base` group, not assumed). `pacman.conf` has both `[multilib]` and `[blackarch]`, properly configured, not just stub headers. New, kept: `ci/headless/app_launch_check.sh` (the `launch` check in `ci/headless/run-all.sh`) starts every `darkos-*.py` bare on headless sway and checks stderr for a traceback — found `darkos-integrity-check.py` crashing outright (unhandled `FileNotFoundError`) when `aide`/`rkhunter` aren't on PATH, now fixed to match the `try/except` pattern already used two functions above it in the same file, verified by re-running it bare (now logs and continues instead of crashing) and re-running the full headless suite.
