# DarkOS Progress Tracker

Recreated 2026-09-29 — this file (along with architecture.md, build-plan.md,
project-overview.md, ui-rules.md, ui-tokens.md, ui-registry.md) was deleted
in commits 683bea4 and 75ebfa4. Their old content is still in git history
(`git show 683bea4~1:architecture.md`, etc.) if anyone wants to dig it back
out; it wasn't restored here since it would already be stale against this
session's changes below, and speculatively rewriting it would have cost more
time than it saved. This file only carries forward from here.

## Current status

- **AI assistant (Iras):** removed 2026-10-17; the leftovers (including a
  re-add in `a08bc81`) were removed 2026-10-19. `ci/test-polish.py`
  `RemovalTests` fails if any of it returns.
- **Sandboxing (bubblewrap):** `darkos-sandbox-launch.py` exists and is
  hardened (binds `/etc`, gives a private tmpfs scratch `$HOME`) but is
  **not currently wired to any `.desktop` file** — Calculator/Reader/
  Gallery/Clock/Emoji all launch their real binaries directly. Re-enable
  per app by pointing that app's `Exec=`/`TryExec=` back through the
  launcher once it's actually been watched open on a real Wayland session.
- **Window chrome:** every app window now gets a real titlebar (minimize/
  maximize/close) via `app_kit.py`'s `build_titlebar()`, wired into
  `run_app()` for the 19 apps that use it and by hand into
  `darkos-files.py`/`darkos-terminal.py` (the two that predate `run_app`).
- **Performance:** `start-hyprland` now detects VM/no-3D-accel at every
  session start and regenerates `~/.config/hypr/conf.d/perf-auto.conf`
  (sourced from the end of `hyprland.conf`) — disables blur/shadow/
  animations on a detected VM, no-ops on bare metal. Regenerated fresh
  every login, never hand-edited.
- **Window effects:** `darkos-window-fx.py` now owns Alt+Tab (GTK cards +
  grim thumbnails, wofi fallback), Super+E universal search (apps/files/
  settings + system actions such as lock/log out/screenshot/zoom/power
  profile/connect phone), Super+Tab workspace overview, snap layouts (halves, quadrants,
  maximize, Super+Ctrl+Down picker), and Hyprland cursor-zoom magnifier.
  Titlebar maximize hover opens a snap-layout popover. High-contrast lives
  in Settings → Accessibility and `css.py`. Not VM-verified this session.
- **Dock:** center slot is a live clock (the AI orb went away with the
  assistant). Running-app indicator dots added under dock icons
  (`hyprctl clients -j`, matched against each app's real `WM_CLASS`).
  Position (bottom/top/left/right) and size (compact/default/large) are
  settings (Settings → Designer) applied live: the shell watches
  `settings.json`. The default is pixel-identical to before: a full-screen
  diff against the previous commit on the headless compositor, clock text
  masked, found no differing pixel.
- **Verifying without a VM:** `bash ci/headless/run-all.sh` runs the real shell
  on a headless wlroots compositor (sway) and checks the dock matrix, main-
  loop stalls and screenshots. See `ci/headless/README.md` for what that
  does and does not prove (it is not Hyprland).

## 2026-10-12 — Verifying for real without a VM: a shell-wide freeze, the dock, search actions

Environment: a Linux container with GTK3, gtk-layer-shell, a headless wlroots
compositor (sway) and grim. **Not** Hyprland, no real GPU, no `mkarchiso`/
`pacman`. So "verified" below means verified there, and each item says which.

**Tests that had never run, now run.** `test-native-apps-linux.py` starts all
21 native apps under real GTK3 (21/21); `test-continuous-protection.py` and
`test-security-ui.py` pass. The last one had a real test bug (one
`Gtk.Application` per test collides on a session bus: only the first can
register); fixed with a single shared app. Whole suite: 19 files run; all pass.

**Found and fixed: the shell froze itself.** `ActivityDetector._poll` ran on
the GTK main thread every 3 s and shelled out synchronously: `hyprctl`, then
`hyprctl clients`, then (on an empty desktop, i.e. right after boot) a fresh
Python interpreter walking AT-SPI. Measured with a 20 ms main-loop heartbeat
on an emulated empty Hyprland desktop: **45% of the run blocked, 3 s stalls,
before; 0% after.** Fix: detection on a worker thread (result applied on the
main loop) and no AT-SPI helper when `hyprctl` actually answered.
Caveat: the 3 s is this container's number (no accessibility bus, so the
helper hits its timeout); on the VM expect shorter but still periodic freezes.
It is a real defect and a plausible cause of the reported lag, but **not yet
confirmed against the lag on the VM.** `ci/test-activity-detector.py` fails on
the old code (7 of 15 tests) and passes on the new.

**Dock position + size (new).** `dock_position` / `dock_size` in
`settings.json` (validated; bad values fall back), Settings → Designer radio
buttons, applied live by a debounced file watcher; `save_settings` is now
atomic so the watcher never reads a torn file. Compact really shrinks (the
GTK theme's 24 px button min-height needed a CSS override); a vertical dock
stacks the clock hours-over-minutes to stay slim. Verified on headless sway:
all 4 positions x 3 sizes, exact exclusive-zone reservation as seen by a tiled
window, invalid-value fallback, Settings-click -> shell moves
(`ci/headless/dock_matrix.py`, 32/32). **Not verified on Hyprland**, which
should treat layer-shell exclusive zones the same way but is untested.

**Search that does things + screenshots.** Finished the uncommitted draft,
with changes: dropped `pip` (never implemented) and the Open Terminal/Files/
Settings entries (duplicates of the apps), actions only appear once something
is typed (else they sort ahead of every app), and the catalog test now fails
if an action points at a flag `main()` doesn't accept. New `--snip` (region,
`slurp`) / `--snip-screen` (`grim`): saved to `~/Pictures/Screenshots`,
copied with `wl-copy`, notification. Super+Shift+S and Print. `slurp` and
`wl-clipboard` added to `packages.x86_64` (both confirmed in Arch `extra`).
Verified against real `grim`/`wl-copy` with the interactive picker shimmed:
files, clipboard bytes, pixel-exact region crop, Esc cancel, hostile selector
output rejected, delay timing. The image ships Hyprland animations
(`windowsOut 6`, `fade 7`, up to ~0.7 s), which would put a closing overlay
in the shot, so key binds capture at once, the search box passes `--delay 1`,
and a region capture waits 0.5 s after the pick for slurp's overlay to fade.
Those times come from the config, **not measured on Hyprland.** Also **not
verified:** real `slurp`, the `mako` notification, the two key binds.

**CI.** Now runs `test-window-fx.py` (it was never wired in),
`test-activity-detector.py` and `test-dock-layout.py`. `test-performance.py`
needed its `user_settings` stub taught about `CHOICES`. Deliberately not
wired: `test-security-ui.py` / `test-continuous-protection.py` (the CI
container installs `clamav`, so the latter's scan test would not skip there
and I cannot verify it). New CI lines are untested on Arch.

Not done / still open:
- Phase A for real: boot the ISO and Hyprland in the VM (the `nvidia-open-dkms`
  removal is still un-retested), Calamares bootloader step, the 5 sandboxed
  apps, Iras flag, security layers on hardware. Nothing here substitutes.
- Drag-to-edge snap, picture-in-picture, screenshot annotation
  (`swappy`/`satty` aren't packaged), speech/captions/sticky-keys backends.
- `DarkOSDockWindow._refresh_running_indicators` still runs `hyprctl clients
  -j` synchronously every 2 s. Short with a healthy Hyprland, same bug class.
- `continuous_watch.py`, `darkos_cloud.py`, `quarantine.py` are not in the
  `build-iso.sh` / `verify-iso.sh` module lists, so no syntax/byte-identity gate.
- `ci/test-build-bootstrap.sh` needs Arch's `vercmp`; not run here.

## 2026-10-09 — Phase B window chrome + accessibility, Phase C snap/overview

Roadmap file was 2026-09-30; the tree was already past that snapshot (Alt+Tab
wofi list, half-screen snap, Settings a11y flags with no backend). Phase A
(VM boot/lag) cannot run on this Windows host. Implemented what could be
proven with pure-function tests:

- Visual Alt+Tab (`--switcher`): GTK card strip, Windows-style focusHistory
  rotate, grim thumbnails when the window is on the active workspace, wofi
  fallback. Bound to Alt+Tab.
- Universal search (`--search`): `.desktop` apps, recently-used + shallow
  home files, Settings tabs. Super+E. `DARKOS_SETTINGS_TAB` deep-links
  Settings.
- Magnifier: real `hyprctl keyword cursor:zoom_factor` (misc fallback).
  Super+= / Super+- / Super+0. Settings toggle + `--a11y-apply` on login.
- High contrast: `high_contrast` in settings.json, extra CSS in `apply_css()`.
  Speech/captions/sticky keys/eye control still preference-only.
- Snap layouts: quadrants + maximize + Super+Ctrl+Down picker. Maximize
  button hover popover in `app_kit.py`. Super+Tab workspace overview.
- `grim` added to `packages.x86_64`. Tests: `python ci/test-window-fx.py`.

Not done: drag-to-edge snap daemon, speech/captions/sticky-keys compositor
backends, VM boot of this ISO.

## 2026-09-29 — Lag, no close button, 5 apps not opening: found root causes for all three, fixed what's fixable without a real session

**Context:** Hamza booted the ISO from the previous session (blur passes
3→2 patch) and reported it back plainly: heavy lag, "PC unusable," several
apps not opening, no way to close a window with the mouse, UI "boring,"
missing features vs. Windows 10/11. Asked for a fix pass with no more
back-and-forth testing rounds. No GUI/Wayland compositor is available in
this environment (confirmed again: PyGObject is installed here but the
actual GTK3/GtkLayerShell typelibs are not — `gi.require_version("Gtk",
"3.0")` raises `ValueError: Namespace Gtk not available`), so everything
below is static analysis + the existing automated test suite, not a real
boot.

**Lag — three permanent ~30fps Cairo redraw loops, plus no VM-aware
compositor fallback.** Traced every `GLib.timeout_add` in the shell:
`AIOrbCanvas` (dock, 33ms, *always visible*, not gated by Command Center),
`_HUDCanvas` (AI HUD, 33ms), `WaveformCanvas` (AI chat card, 40ms) — all
three purely AI-assistant chrome, all three running from boot forever
regardless of whether anything is happening. Separately: `start-hyprland`
already detects VMware/VirtualBox/QEMU-without-3D-accel and sets
`LIBGL_ALWAYS_SOFTWARE=1` etc., but that only fixes *whether* Hyprland can
render — it does nothing about *how much* it tries to render. Full blur +
shadow + animations on `llvmpipe` (software rasterizer) is a plausible,
maybe the single most likely, explanation for "unusable": a VM without
"Accelerate 3D graphics" enabled would crawl on blur alone, independent of
anything the shell's own Python does. Didn't get an answer on VM-vs-bare-
metal from Hamza this round (he'd moved on to just describing symptoms),
so fixed both paths rather than asking again: pulled the three Cairo loops
out via the AI flag, and made `start-hyprland` regenerate a real
performance override every session based on its own existing VM detection,
rather than a static blur-passes value that's wrong for one of the two
cases no matter what it's set to.

**No close button — root cause confirmed, not guessed.** Grepped every
app window (`grep -rn "class.*Gtk.ApplicationWindow" `): none of the ~20
call `set_decorated(False)`, but none call `set_titlebar()` either.
Hyprland draws no server-side decorations (wlroots compositors generally
don't), and GTK3 draws no automatic fallback titlebar without an explicit
`Gtk.HeaderBar`/custom titlebar widget set. So every app window was
genuinely chrome-less — `SUPER+C` was the only way to close anything,
confirmed by reading `hyprland.conf`'s own keybind list. Fixed with one
shared `build_titlebar()` in `app_kit.py` (custom `Gtk.Box`, not
`Gtk.HeaderBar`, since header-bar button layout depends on a
`gtk-decoration-layout` desktop setting nothing in this session provides)
wired into `run_app()`, covering 19 of the ~20 app files in one change;
`darkos-files.py`/`darkos-terminal.py` needed one line each since they
predate `run_app` and bootstrap by hand.

**5 apps not opening — root cause confirmed by reading bwrap's own
argument list, not by trial and error (couldn't trial-and-error here
anyway — no Wayland session).** Calculator/Reader/Gallery/Clock/Emoji all
route through `darkos-sandbox-launch.py`, whose own docstring already
admitted it was unverified on a real compositor. Its `build_bwrap_args()`
bound `/etc/fonts` but not `/etc` itself — meaning `/etc/passwd` doesn't
exist inside the sandbox, and GLib's user-config-dir lookup (hit at
*import time* by every app, via `tokens.py` → `user_settings.load_settings()`
→ `GLib.get_user_config_dir()`) needs it. This is consistent with these
five specifically failing to open at all, rather than opening broken.
Hardened the bwrap args (bind `/etc`, private tmpfs scratch `$HOME` for
`home_access: none` apps so fontconfig/GLib always have *some* writable
cache) — but since this fix is itself unverified on a real session, chose
not to trust it blind: pointed all five `.desktop` files back at their
real binaries directly (matching how the other ~15 apps already work,
known-good) rather than shipping one unverified fix on top of another and
risking a second round of "still doesn't open."

**Also added**, scoped deliberately narrow rather than attempting a long
shallow list against "more Windows 10/11 features": a live clock in the
dock (replaces the orb when the AI flag is off), running-app indicator
dots under dock icons (`hyprctl clients -j`, matched against each app's
real `WM_CLASS` — confirmed exact class strings from each app's own
`WM_CLASS` constant, not guessed), an Alt+Tab switcher, and Snap-to-half
(`$mainMod CTRL, left/right`). Did **not** attempt: a hyprctl-based
maximize/restore snap direction (Hyprland's exact `fullscreen`/`maximize`
dispatcher argument semantics have changed across versions and
couldn't be confirmed here — GTK's own `win.maximize()`, already wired to
every window's new titlebar button, covers that need through the
protocol-guaranteed path instead); drag-to-edge auto-snap (needs a
persistent window-move-event hook, meaningfully more complex to get right
blind); a Widgets board or Action Center rebuild (the existing right panel
already covers notifications/connectivity, out of scope to redo this
pass).

**Verification, stated at the same honest ceiling as every past entry in
this file:** every touched Python file passes `python3 -m py_compile`;
`start-hyprland` passes `bash -n`. Ran the *entire* existing `ci/test-*.py`
suite before and after (via `git stash`) to isolate real regressions from
pre-existing environment gaps: `test-continuous-protection.py` and
`test-security-ui.py` fail identically on a clean, untouched checkout
(same `Namespace Gtk not available`) — confirmed pre-existing, not caused
here. `test-app-kit.py` *did* catch a real bug this session introduced —
`build_titlebar`'s module-level `Gdk` import broke that test's minimal
`gi.repository` mock, which doesn't define `Gdk` — fixed by moving the
`Gdk` import to be lazy (inside `build_titlebar` itself); reran and
confirmed passing. That's the only piece of this session that got real
automated verification; none of the actual UI/lag/close-button/sandbox
fixes have been run against a real Wayland session, because none is
available in any environment this has run in yet. Treat all of it the way
`darkos-sandbox-launch.py`'s own docstring already treats bwrap: correct
by reading and reasoning carefully, not confirmed by watching it happen.

## 2026-09-29 (later same day) — VM boot hang, before any of the above ever got exercised

Booted the ISO from the previous entry's commits for real (driven directly
against the VM: screenshots, injected input, TTY-switch attempts, ping/SSH,
VMware Tools check). Result: hangs completely at the "CONTROL EVERYTHING"
splash. Not just Hyprland stuck -- TTY switching unresponsive too, no
network ever comes up. First boot: minutes. After a hard reset: same hang
in ~20s.

This is upstream of literally everything in the previous entry -- it never
reaches getty/.bash_profile/start-hyprland, so none of the AI-flag,
titlebar, sandbox, or perf-profile work has been exercised by a real boot
yet, positive or negative.

Found `nvidia-open-dkms` unconditionally in `packages.x86_64`, no real
NVIDIA GPU in the test VM, no mkinitcpio/cmdline config forcing early load
-- DKMS-builds-against-running-kernel-at-first-boot is the leading
hypothesis (fits the minutes-then-seconds pattern), not a confirmed cause.
Removed it (commit `0d8b5f9`). If the next boot still hangs, next real step
is a boot log that doesn't need the hung VM to cooperate (host-side mount
or serial console), not more input injection into an already-stuck guest.

## 2026-10-17 -- Wallpaper + AI removal, lag work, new features

**Removed:** wallpaper (image, generator, swaybg, regreet background, hyprlock
screenshot blur, Settings tab); the whole AI system (Iras brain, voice trigger,
action layer, activity detector, HUD overlay, dock orb, chat card, waveform,
cloud-tier stub, `darkos-ai-snapshot` + sudoers, Calamares API-keys module and
its build step, `espeak-ng` kept for the screen reader). Desktop is a solid
`rgb(0d0f12)` via `misc:background_color`.

**Lag work (unmeasured on the VM -- see TESTING-MANUAL.md section 4):**
dock `hyprctl` poll moved off the GTK main thread and to 3 s; hidden panels no
longer poll; dock clock 1 s -> 20 s; staggered autostart; `darkos-perf-apply`
writes a Lite/Full profile (Lite also removes opacity + rounding; default
"auto" = Lite in a VM); renderer override in Settings; squashfs -> zstd;
netwatch/integrity units run at idle priority; snapshot/integrity timers skip
the live ISO.

**Added:** Settings Performance (effects + renderer), Updates tab
(`checkupdates`/`pkexec pacman -Syu`), Night Light (hyprsunset), Focus (mako DND
mode + `/etc/xdg/mako/config`), PiP (`SUPER+SHIFT+P`), annotated screenshots via
swappy (`SUPER+SHIFT+A`), Orca screen reader toggle, media/brightness keys,
fullscreen, move-to-workspace, mouse move/resize binds. New packages: hyprsunset,
swappy, orca, speech-dispatcher, pacman-contrib (all confirmed in Arch repos
except orca/speech-dispatcher/pacman-contrib, which are standard `extra` but
were not looked up).

**Tests:** 18/18 CI files pass in a GTK/headless sandbox (new: `ci/test-polish.py`).
Deleted tests for removed code. **Not done:** ISO build/boot, Hyprland config
parse of the new lines, any real-device check. Stale VMware harness files listed
in TESTING-MANUAL.md section 10.

## 2026-10-18 -- Wallpapers restored (nine images), plan v2 added

**Restored:** wallpapers, now the nine images supplied by the user (default
`01-midnight-silk.jpg`; thumbnails in `thumbs/`). `darkos_shell/wallpapers.py` owns the
catalogue and starts `swaybg` (new one first, then stops the old, so switching never
flashes); `darkos-window-fx.py --wallpaper-apply` runs at login; Settings > Wallpaper is a
3x3 picker plus "Choose image..." and "Use default"; greeter and lock screen use the
default. The old Settings chooser called `hyprctl hyprpaper` although the ISO used
`swaybg`, so it never changed anything and was never applied at login; that is fixed.
`swaybg` is back in `packages.x86_64`. The AI assistant stays removed.

**Fixed while testing in a headless compositor:** the first wallpaper-grid layout clipped
rows 2-5 (nested fixed-height scroller); dropdowns (`Gtk.ComboBoxText`) had no CSS and
showed light text on a light background, including the existing power-profile dropdown;
disabled buttons looked enabled. Added CSS for combobox, menu, disabled `.action-button`
and `textview`.

**Verified here:** 18/18 CI test files (32 in `ci/test-polish.py`); real `swaybg` under
headless sway applies the default, switches wallpapers and falls back for bad paths;
screenshots of the Wallpaper, Performance and Updates tabs. **Not verified:** ISO build,
boot, Hyprland parsing of the new config lines, lag on the VM or laptop.

**Plan:** `darkos-update-plan.md` (v2, supplied by the user) is now the working plan; a status
section was appended to it. Companion files `darkos-reference-projects.md` and
`darkos-stitch-prompts.md` were not supplied.

## 2026-10-19 — P0 "repo truth" pass (plan: `docs/MASTER-PLAN.md`)

**Done:** reverted `a08bc81` (it re-added 13 removed AI files; 12 byte-identical, the
snapshot script had lost its exec bit); removed the leftovers it exposed (env loader in
`start-hyprland`, AI-era VMware scripts, `.ai-entry`/`.orb-button` CSS, `kitty`); the
workflow now runs every test and `ci/test-ci-coverage.py` fails if one is left out;
fixed dangling doc references in README, CLAUDE.md, AGENTS.md; added `docs/STATUS.md`;
replaced `darkos-update-plan.md` (v2) with `docs/MASTER-PLAN.md` (v5).

**Verified here:** all `ci/test-*` files pass under xvfb in an Ubuntu 24.04 sandbox;
actionlint clean; `start-hyprland` run against a stub Hyprland (old script exported
`LD_PRELOAD` from the user env file, new one does not). **Not verified:** ISO build of
this tree, boot, Hyprland config parsing, lag, install.

## 2026-11-02 — The Void v2 + app audit (plan: CLAUDE.md "Where we left off")

**Done:** The Void v2 — split panes (`Ctrl+Shift+E`/`O`, merge-up on close), scrollback
search (`Ctrl+F`), an engagement workspace (`~/engagements/<name>/{scans,loot,notes,logs}`
+ `engagement.json`, `TARGET`/`ENGAGEMENT_DIR` exported to new panes), session logging
(`exec script -qfe` fed into a running pane) and save-scrollback-as-text, a BlackArch tool
launcher (9 groups, 23 tools, `$TARGET`-expanded commands inserted unexecuted), clickable
URLs/IPv4/CIDR/hashes/CVE ids with a context menu, and a command palette. Logic split into
a new GTK-free `darkos_void/` package (`engagement.py`, `catalogue.py`, `linkify.py`,
`commands.py`, `session_log.py`); `darkos-terminal.py` grew from 273 to ~1,020 lines.
Registered in `build-iso.sh`/`profiledef.sh`/`ci/verify-iso.sh` the same way
`darkos_shell/*.py` is. App audit — every `.desktop`'s `Exec`/`Icon`/`Categories`, every
`darkos-*.py`'s imports/external commands against `packages.x86_64`, every `darkos-*.py`
started on headless sway with stderr read, `pacman.conf`'s `[multilib]`/`[blackarch]` —
written up in `docs/APP-AUDIT.md`. Found and fixed one real bug it turned up:
`darkos-integrity-check.py` crashed outright (unhandled `FileNotFoundError`, not a graceful
message) when `aide`/`rkhunter` aren't on PATH; now matches the `try/except` pattern already
used elsewhere in the same file. New, kept: `ci/headless/app_launch_check.sh` (the `launch`
check in `ci/headless/run-all.sh`) is what found it.

**Fixed while testing:** a `child-exited` signal firing after a pane's widget was already
unparented mid window-destroy (GTK's destroy cascade can reach a leaf before VTE's own
child-exit notification does) — found by `ci/test-native-apps-linux.py`'s generic smoke
test, which destroys the window shortly after creating it; two other small GTK-API misses
(`self.window = ...` colliding with `Gtk.Dialog`'s own read-only `window` field;
`Gtk.ListBox.append()`, which is GTK4, not GTK3's `.add()`) — both only surfaced by actually
running the new dialogs, not by reading the code.

**Verified here:** `ci/test-void.py` 7 -> 55 tests (pure-Python package tests need no
display; GTK tests drive real spawned `/bin/bash` children and real VTE under xvfb) — all
pass, plus every pre-existing `ci/test-*.py` re-run clean afterward, plus the full
`ci/headless/run-all.sh` (`dock`+`stall`+`snip`+new `launch`). Two things were checked
empirically rather than assumed because getting them wrong would have broken something
real: `Vte.Terminal.spawn_async`'s `envv` *adds* to the inherited environment rather than
replacing it (confirmed against a real spawned shell before relying on it for
`TARGET`/`ENGAGEMENT_DIR`, since a replace instead of an add would have broken every pane's
PATH); and `Vte.Regex`'s PCRE2 flag values (`0x400`/`0x8`), read from
`/usr/include/pcre2.h` rather than typed from memory, since `Vte.Regex` exposes no named
constants for them through the GI binding. **Not verified:** the live button-click ->
context-menu hop on a real pointer device (the regex-matching and action-dispatch either
side of it are both covered; only that one interaction is a manual spot-check item, in
`TESTING-MANUAL.md`); whether real Arch's `adwaita-icon-theme` has the same symbolic-only
icon gaps found here on Ubuntu's; ISO build, boot, real BlackArch tool availability.

## 2026-11-07 - Backlog pass: icons, Welcome, Task Manager, Display, Power & sleep, mirror ranking

Asked for: fix the icons first, then work `docs/STATUS.md`'s backlog in order, as much as could be made solid and
tested, implement it, run the tests, return a zip and update the testing manual. Tests 429 -> 607, all green;
headless sway suite green. Nine commits on `calm-dark`.

- **Icons.** The audit's `has_icon` check misled it twice: `utilities-system-monitor` and `image-viewer` have no
  `-symbolic` form. Found only by `lookup_icon` with the SVG loader installed and Adwaita set explicitly (the sandbox
  default theme is Yaru). `LauncherIconTests` fails on the old files, passes now.
- **Welcome, Task Manager, Display, Power & sleep, mirrors**: each has a GTK-free logic module plus a UI, tests against
  fakes, and a mutation check (break the behaviour, watch a test fail, restore). Design choices worth knowing:
  Display saves only after the user presses Keep and reads `hyprctl` back instead of trusting its exit code;
  Power offers lock and suspend only (verify-iso forbids screen-off); `darkos-mirrors.py` runs as root so it takes
  no file paths.
- **Bugs the tests caught while writing them:** the Welcome live page re-showed hidden buttons (`run_app` calls
  `show_all`); `display_name` mistook `shotwell photo.jpg` for a shell script (prefix match on "sh"); GTK 3.24
  segfaults when rows are inserted into an UNSORTED `TreeModelSort`; the Task Manager's quick-sample timer survived
  hide/pause; the Display Keep banner never appeared (`show_all` on a `no_show_all` widget) and the re-read
  overwrote the Saved/Reverted message.
- **Bugs the tests missed and screenshots found:** plain buttons light grey with white text everywhere; wallpaper
  tiles grey; focus starting on "Skip tour"; a white Task Manager table; the Power page's two cards empty (same
  `no_show_all` trap, and my test checked the card, not what was inside it); an empty bar on the live page.
  Rule added to CLAUDE.md: screenshot new windows.
- **A test I wrote broke the next day** (a fixed "ranked today" date). Caught when the sandbox clock rolled past
  midnight; now uses the real clock.
- **Registration.** `ci/test-registration.py` found seven older files in none of build-iso.sh, profiledef.sh or
  verify-iso.sh. Grandfathered by name rather than silently registered.
- **Not done:** opt-in Store, packaging, Update Center, base diet (the last three need an ISO build to verify).
- **Not verified:** nothing ran on Hyprland or real hardware. See `TESTING-MANUAL.md` 0e.

## 2026-11-24 - CI crash fix and the opt-in Store

Asked for: read CI for `7bb3a98`, then build the opt-in Store (plan P8) with starter packs and a "pick your extras"
page. Implement it, run the tests, say what was and was not verified, hand back a patch on top of `origin/main`.
Tests 607 -> 691, all green on Ubuntu 24.04 (the CI step's 32 commands replayed one by one).

- **CI was red.** The run page is readable without a login but its logs are not, so only the step and the exit code
  were visible: run 199, "Run Linux backend and native app regressions", exit 139. Runs 196-197 had failed in the same
  step with exit 1, 198 earlier. The Nov 7 tests had never run on Arch before 199, so nothing says which one crashed.
- **Finding the crash by fuzzing the Task Manager** (the table most exposed to GTK's model code): random typing,
  selecting, sorting and re-sampling on the real window aborted in `_gtk_rbtree_*` in 5 of 6 seeds. My first
  explanation (the filter-then-sort chain itself) was wrong: a standalone harness showed the chain survives, because
  I had called `refilter()` on the wrong model and counted a Python error as a crash. Corrected, the trigger was the
  search box's delayed `search-changed` against a visible function reading live text. Comparing four designs over 24
  seeds x 1500 steps: current chain 5 crashes; committed query string, manual filtering with a sort model, and manual
  filtering with a self-sorting store, none. Chose the last (fewest GTK layers). Fixed app: 0 of 8 seeds.
  `ModelStressTests` runs the same load in a child process so a crash is a failing test, not a dead runner.
- **Not confirmed:** that this is what run 199 hit. The step now has `PYTHONFAULTHANDLER=1` and `set -x`.
- **Store.** GTK-free `store_catalog` (38 apps, six packs, static `recommend`) and `store_actions` (install/remove
  terminal scripts with positional arguments, safe app-data deletion, parsers); GTK `store_browse` and `pack_picker`.
  The scripts are tested by running them for real against fake `sudo`/`flatpak`; deletion only inside a temp HOME.
  Four deliberate bugs (pre-tick an app, skip the blocked-source check, always delete data, drop "Unscanned") were each
  caught by a test. Screenshots found four layout defects the tests could not (search row left on the detail page, no
  padding, stretched permission chips, a stale "Installed" caption).
- **Mistakes worth keeping:** a mutation of an untracked file was "restored" with `git checkout`, which does nothing
  for a file git has never seen (found by grepping, fixed by hand); a `pkill -f` matched its own shell; `-P 6` on a
  one-core sandbox made a 4 minute job time out.
- **Found and fixed on the way:** the Store's Search-tab notice said AUR and Flatpak installs "stay disabled" while the
  code enables both.
- **Not done:** packaging, Update Center, base diet, Remove on the Installed/Updates tabs, README, orphans.
- **Not verified:** nothing ran against real pacman, flatpak, sudo, the terminal or Hyprland. See `TESTING-MANUAL.md` 0f.

## 2026-11-26 - CI icon fix

Asked for: fix the red CI for the 2026-11-24 patch first (the failing log was pasted); packaging, the Update Center and
the base diet come after the ISO build has run on this. Tests 691 -> 692.

- **CI was red in `ci/test-ui-consistency.py`.** `emblem-ok-symbolic`, used by the DevHub and Gaming status rows, is not
  in the runner's Adwaita: Adwaita 48 deleted the symbolic emblems and 50's legacy set did not bring this one back.
  The ISO takes the same Adwaita, so both rows drew the generic placeholder there too.
- **Why the sandbox could not see it.** Ubuntu 24.04 ships Adwaita 46, which still has the icon. Reproduced by making
  upstream Adwaita 51.0 plus AdwaitaLegacy 46.2 the only `Adwaita` (a fake `XDG_DATA_DIRS`): the test then failed with
  the CI's exact message and passed after the fix.
- **Fix.** `object-select-symbolic` in both apps (it is in Adwaita 46 and 51, and `lookup_icon` plus a real load worked
  at 16 and 24 px in both). `RemovedIconTests` pins the nine emblem names Adwaita removed; it needs no icon theme and
  fails on the old code in the stock sandbox.
- **The other commands in the step.** CI stops at the first failure, so the 17 after this one had not run to the end on
  Arch. All 32 commands pass here with Adwaita 51 as the icon theme (Ubuntu's GTK 3.24 and Python 3.12).
- **Not verified:** a real Arch run (Python 3.14, Arch's GTK), `ci/test-store-catalogue-live.py` (needs `pacman`, skips
  here), the ISO build, and anything on Hyprland.
- **Not done:** packaging, Update Center, base diet, the Remove prompt on the Store's Installed and Updates tabs.

## 2026-11-26 - Command Center test crash

Asked for: nothing new; the CI run on the pushed icon fix came back red in a different place. Tests 692 -> 693.

- **What failed.** `ci/test-command-center.py` segfaulted (exit 139) in Pango, one command before the icon test, so CI
  has not confirmed the icon fix yet. Two threads were inside `_fit_height` at once: the main thread and a
  `_fetch_notifications` worker.
- **Cause.** The test's `GLib.idle_add` stand-in ran callbacks inline, so in the test that lets real background
  refreshes run, their results were applied on the worker thread while the main thread laid the panel out. The app
  uses the real `idle_add` and is not affected.
- **Fix.** The stand-in runs a callback at once only on the main thread and gives a worker's to the real `idle_add`; a
  cleanup joins the workers a test started and applies their results first. New
  `test_worker_results_are_applied_on_the_main_thread`: red on the old stand-in (the callbacks ran on the `_fetch_*`
  threads, 3 of 3 runs), green now.
- **Not reproduced.** 0 of 60 runs of the old file crashed here, so the crash itself is not shown, only the thread
  affinity. Run 199's exit 139 was probably this crash, not (or not only) the Task Manager; unverified.
- **Noted, left alone.** The `Gtk-CRITICAL` in the same log is the tiny-screen test on a small virtual screen (cap
  patched to 400 after the scroller's maximum was set to 320): GTK refuses the call and the assertion proves nothing
  there.
- **Verified here:** all 32 commands pass on Ubuntu 24.04 with Adwaita 46 and with Adwaita 51 (693 tests).
  **Not verified:** a real Arch run, the catalogue check, the ISO build, Hyprland.

## 2027-01-01 - FREEBUFF.md Phase 0

- **0.1 Landed on `calm-dark`.** Fast-forwarded `calm-dark` from `543b881` through `origin/main`
  (`639056d`) to `origin/feat/darkos-complete-platform` (`032652a`) and pushed.
- **0.2 Docs.** `AGENTS.md` now says "Read `CLAUDE.md` before changing anything." Fixed the six
  stale `hyprland.conf` / `perf-auto.conf` mentions in `CLAUDE.md` to match `hyprland.lua` and
  `perf-auto.lua` (commit `1623030`).
- **0.3 Tests from Windows/WSL Kali.** 39 of 42 workflow commands pass in `~/darkos-test`.
  Failures: `ci/test-build-bootstrap.sh` (no `vercmp`, expected), `ci/test-continuous-protection.py`
  (needs write access to `/run/media`, passes as root), `ci/test-welcome.py` focus test (fails on
  Kali's GTK 3.24.52 / Python 3.14; not seen on Ubuntu 24.04). Arch CI decides.
- **0.4 PR.** Opened PR #13 (`calm-dark` -> `main`). Not merged.
- **Not verified:** Arch CI result, ISO build, Hyprland boot. Next: task 1.1.

## 2027-01-01 - FREEBUFF.md 1.1 Hyprland parser check

- Added `ci/verify-hyprland-config.sh` (mode 755) and ran it in both workflows after `luac -p`;
  added `hyprland` to both `pacman` lines.
- The script makes temp HOME/XDG_CONFIG_HOME/XDG_RUNTIME_DIR, generates `perf-auto.lua` from
  `darkos-perf-apply --no-reload` and `monitors.lua` from `display.format_lua_monitor`, runs
  `luac -p` on both, runs `Hyprland --verify-config -c ...`, and proves the check fails on
  `bogus_field = 1` (output must name it). As root (the CI container) it chowns the temp dir to
  `nobody` and runs Hyprland through `runuser -u nobody -- env ...`; it does not pass
  `--i-am-really-stupid` and refuses to run as root without `runuser`/`nobody`.
- Verified: `bash -n`; drop-in generation and Lua loading in WSL Kali. Not verified locally:
  Hyprland's parser (not installed in WSL). Arch CI is the proof.

- **1.1 follow-up:** the first Arch CI run segfaulted in `Hyprland --verify-config` as root. Hyprland 0.57 bug
  (empty instance path binds `/.socket2.sock`; verified in the CI log and hyprwm discussions / fedora-hypr PR
  #17). The script now runs Hyprland through `runuser -u nobody -- env HOME=... XDG_CONFIG_HOME=...
  XDG_RUNTIME_DIR=...` (temp dirs chowned to nobody) and drops `--i-am-really-stupid` (root only).
  The next Arch CI run passed.

## 2027-01-01 - FREEBUFF.md 1.2 Fallback terminal

- `foot` added to `packages.x86_64`, `packaging/darkos-config/PKGBUILD` depends, and `usr/bin/foot` to both
  `payload` and `required_files` in `ci/verify-iso.sh`.
- `airootfs/etc/xdg/hypr/hyprland.lua` binds `mainMod + SHIFT + Return` to `hl.dsp.exec_cmd("foot")`.
  `ci/test-hypr.py` asserts the bind and the package entry; 15 tests pass, old config had no bind.
- `docs/RECOVERY.md` §3 now says the live ISO locks `root` and `darkos`, so `Ctrl+Alt+F3` only works on an
  installed system. Not verified: ISO build with foot, booted session.

## 2027-01-01 - FREEBUFF.md 1.3 hypridle DPMS guard

- Added `ci/check-hypridle.sh` (mode 755): fails on any non-comment `dpms` line that is not `dpms on` or
  `action = "enable"/"on"`.
- `ci/verify-iso.sh` now calls it instead of grepping for the old string.
- `ci/test-power.py` runs the script against the shipped `hypridle.conf`, `power.render_hypridle(5, 30,
  "ac")`, and three bad configs (`dpms off`, `action = "disable"`, `hl.dsp.dpms()`). 38 tests pass in WSL
  Kali xvfb; `bash -n` ok. Not verified: inside a built ISO (Arch CI).

## 2027-01-01 - FREEBUFF.md 1.4 Stop copying Hyprland config into HOME

- `start-hyprland` deletes the copy logic; keeps `mkdir -p conf.d`; renames an autogenerated
  `~/.config/hypr/hyprland.lua` to `hyprland.lua.autogenerated.bak`; leaves custom files alone.
  Hyprland 0.57 reads `/etc/xdg/hypr/hyprland.lua` when the user has none, so updates reach users.
- Updated `hyprland.lua` header comment, `docs/RECOVERY.md` §4, `docs/ARCHITECTURE.md`,
  `docs/DEVELOPER-SETUP.md`, `docs/TROUBLESHOOTING.md`, `README.md`.
- `ci/test-hypr.py`: three wrapper tests (no user file: none created, `conf.d` exists; autogenerated:
  renamed; custom: untouched). 18 pass in WSL Kali; old script had the two `install ... $system_lua`
  copies, so they fail without the change. `bash -n` ok.

## 2027-01-01 - FREEBUFF.md 1.5 Branding

- `build-iso.sh` rewrites `title Arch Linux install medium` to `title DarkOS` in the staged live
  loader entries and fails the build if the `^title[[:space:]]+DarkOS` assertion finds nothing.
- New files: `airootfs/etc/hostname` (`darkos`), `airootfs/etc/motd`,
  `airootfs/usr/share/darkos/os-release`, `airootfs/usr/share/darkos/issue`,
  `airootfs/etc/pacman.d/hooks/darkos-branding.hook` (filesystem PostTransaction copies branding
  into `/etc/os-release` and `/etc/issue`).
- `ci/verify-iso.sh` adds `etc/os-release`, `etc/hostname`, `etc/pacman.d/hooks/darkos-branding.hook`
  to `payload` and `required_files`, then asserts `NAME="DarkOS"` and hostname `darkos`.
- Verified: `bash -n` on both scripts; files have LF/ASCII. Not verified locally: hook execution and
  the built ISO (Arch CI is the proof).

## 2027-01-01 - FREEBUFF.md 1.6 Version probe cache + drop-in notification

- `darkos_shell/hypr.py` caches `detect_version()` only when the probe succeeds and `run is default_run`;
  failed probes and fake runners bypass/fill nothing. Repeated `dispatch()` no longer runs `hyprctl
  version -j` each time in production.
- `hyprland.lua` `load_optional` failure branch calls `pcall(hl.notification.create, { text = "DarkOS:
  could not load " .. path, duration = 10000 })` in addition to stderr.
- `ci/test-hypr.py` adds cache hit / fake-runner non-cache / failed-probe non-cache / notification tests;
  20 tests pass in WSL Kali; `py_compile` and `luac -p` pass. Not verified: live Hyprland notification.

## 2027-01-01 - Arch CI green and FREEBUFF ticks

- PR #13 (`calm-dark` -> `main`) run 53213079592 on `40877eb`: **success**. It ran validation
  (including `ci/verify-hyprland-config.sh` as `nobody`, which passed), all regression commands,
  the full `build-iso.sh` (with the branding hook and loader title rewrite), and `ci/verify-iso.sh`
  (os-release/hostname/foot/hypridle checks). The WSL Kali replay at `40877eb`: 39/42 pass, same
  three environment failures (vercmp, /run/media as non-root, GTK 3.24.52 focus test).
- FREEBUFF.md ticks: 0.1-0.4 and 1.1-1.6. Phase 2 (2.1-2.4) needs Hamza to boot the ISO.

## 2027-01-02 - FREEBUFF.md 1.7 merge and release

- Corrected the 1.1 note in `docs/STATUS.md` and the 1.1 section above to match
  `ci/verify-hyprland-config.sh`: as root it runs Hyprland via `runuser -u nobody` with exported
  temp `HOME`/`XDG_CONFIG_HOME`/`XDG_RUNTIME_DIR` and does not pass `--i-am-really-stupid`.
- Hamza approved 1.7. `calm-dark` merged into `main` with `--no-ff` (`a96bc7f`) and pushed.
- `Build ISO` on `main`, run 53274141331: **success**. It published release **v206**
  (`https://github.com/Darkness0258/Dark-OS/releases/tag/v206`) with `darkos-iso-part-aa`,
  `darkos-iso-part-ab`, `darkos-manifest.json`, `darkos-sbom.json` and `SHA256SUMS`.
- This docs commit is on `calm-dark` only, so it does not start another release. Next: task 2.1
  (Hamza downloads v206 and boots it in VMware UEFI).
