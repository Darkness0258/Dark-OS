#!/usr/bin/env python3
"""DarkOS sandbox launcher -- wraps a GUI app in bubblewrap before exec.

Usage (from a .desktop file's Exec= line):
    darkos-sandbox-launch.py <profile-name> -- <real-binary> [args...]

STATUS (2026-09-29): not currently wired to any .desktop file. The five
apps this was piloted on (Calculator, Reader, Gallery, Clock, Emoji) came
back from real testing not opening at all, and tracing it against what
bwrap actually does explains why: the original args bound /etc/fonts but
not /etc itself, so /etc/passwd didn't exist inside the sandbox -- and
GLib's user-config-dir lookup (called at import time by every app via
tokens.py's user_settings.load_settings()) needs that file. Binding /etc
broadly below fixes the mechanism, but it's still unconfirmed on a real
Wayland session (see VERIFICATION note further down, unchanged from the
original pilot) -- so the .desktop files launch these five directly for
now rather than trusting an unverified fix on top of an already-unverified
one. Re-enable per app by pointing that app's Exec=/TryExec= back through
this launcher once it's been watched open for real.

Reused mechanism, not a new one: bubblewrap is the same sandboxing tool
Flatpak already uses for every Flatpak-installed app in this project's
Store. This just applies it to DarkOS's own native apps too, via a
small per-app profile instead of hand-writing a bwrap invocation into
every .desktop file.

PILOT SCOPE: this session built the wrapper for real and applied it to
five apps so far -- Calculator (no file/network needs at all), Reader
and Gallery (real file-chooser, read-only $HOME), and Clock and Emoji
(write real data, but only ever to their own $XDG_DATA_HOME/darkos --
checked from their actual data_file()/_recent_path() source, not
guessed). Three distinct profile shapes now proven: no access, read-only
browse-anywhere, and a narrow read-write data directory. Deliberately
NOT touched yet: Terminal, Settings, File Explorer, Store -- these need
broad, sometimes unpredictable filesystem access by their actual
purpose, and getting a sandbox profile wrong for one of them is a much
more disruptive mistake than for a calculator or a clock. They wait
until something in this mechanism has actually been confirmed working
on real hardware, not just in this sandbox. The other 13 apps are still
unsandboxed; extending PROFILES to the remaining low-risk ones is
mechanical, each still checked against its own real source first.

VERIFICATION, both what's real and what isn't: bubblewrap's actual
isolation was verified for real in this sandbox -- a sandboxed process
genuinely cannot see paths that weren't explicitly bound in (checked
directly, not assumed from bwrap's docs). What ISN'T verified: whether
a real GTK3 app still renders correctly under actual Hyprland/Wayland
once sandboxed this way. This sandbox has no Wayland compositor at
all -- weaker than even the Xvfb tier the UI work earlier got, because
bwrap's Wayland-socket-sharing behavior is exactly the kind of thing
that only shows real problems on a real compositor. Treat every app
run through this as unverified-for-rendering until it's been watched
open on real hardware, the same way the BTRFS layer needed watching.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

APPLICATIONS_DIR = Path("/usr/share/applications")

DARKOS_SHELL_PKG = Path("/usr/local/bin/darkos_shell")


def _xdg_data_dir() -> str:
    home = os.environ.get("HOME", str(Path.home()))
    return os.environ.get("XDG_DATA_HOME", os.path.join(home, ".local", "share"))


# Each profile describes what one app genuinely needs, not a blanket
# policy. allow_network defaults to False -- an app has to earn it, not
# start with it. home_access is "none" (default), "read", or "rw":
# "read" exists specifically for viewer apps whose own Gtk.FileChooser
# lets the user browse anywhere in $HOME by design (see Reader's "Open
# PDF" button, Gallery's folder picker, both checked directly in the
# real source before assuming) -- narrowing them to one file/folder
# would silently break that real feature. Read-only still means a
# compromised viewer can't modify or delete anything it can see, which
# is most of the point. extra_rw_binds is for apps that write real
# data but only ever to their own known directory, not $HOME broadly --
# checked from real source (data_file()/_recent_path(), both resolving
# to $XDG_DATA_HOME/darkos), not guessed at from what a clock or emoji
# picker probably persists.
PROFILES = {
    "calculator": {
        "app_path": Path("/usr/local/bin/darkos-calculator.py"),
        "allow_network": False,  # pure arithmetic, no reason to ever reach out
        "home_access": "none",   # no file open/save, no history persisted
    },
    "clock": {
        "app_path": Path("/usr/local/bin/darkos-clock.py"),
        "allow_network": False,  # alarms/timers are all local, nothing to fetch
        "home_access": "none",
        "extra_rw_binds": [_xdg_data_dir() + "/darkos"],  # alarm/timer state only
    },
    "emoji": {
        "app_path": Path("/usr/local/bin/darkos-emoji.py"),
        "allow_network": False,  # a static emoji picker, nothing to fetch
        "home_access": "none",
        "extra_rw_binds": [_xdg_data_dir() + "/darkos"],  # recent-emoji list only
    },
    "reader": {
        "app_path": Path("/usr/local/bin/darkos-reader.py"),
        "allow_network": False,  # renders PDFs it's given, never fetches anything
        "home_access": "read",   # has a real "Open PDF" file chooser -- see above
    },
    "gallery": {
        "app_path": Path("/usr/local/bin/darkos-gallery.py"),
        "allow_network": False,  # views local images, never fetches anything
        "home_access": "read",   # has a real folder-picker -- see above
    },
}


def build_bwrap_args(profile: dict) -> list[str]:
    runtime_dir = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    args = [
        "bwrap",
        "--ro-bind", "/usr", "/usr",
        "--ro-bind", "/lib", "/lib",
        "--symlink", "usr/lib64", "/lib64",
        # Full /etc, not just /etc/fonts -- this was the actual bug. GLib's
        # user-config-dir lookup (hit at import time by every app, via
        # tokens.py -> user_settings.load_settings()) and GTK's file-chooser
        # sidebar both need /etc/passwd to resolve the current user; binding
        # only /etc/fonts left /etc/passwd (and /etc/machine-id, nsswitch.conf,
        # etc.) simply absent inside the sandbox, which is consistent with
        # these five apps not opening at all rather than opening broken.
        "--ro-bind", "/etc", "/etc",
        # Own binary + the shared app_kit/css/tokens helpers every DarkOS
        # app imports (see darkos-network.py, darkos-calculator.py, etc.
        # all doing `from darkos_shell.app_kit import ...`) -- without
        # this the app fails at import time, before anything sandboxing-
        # related even matters.
        "--ro-bind", str(profile["app_path"]), str(profile["app_path"]),
        "--ro-bind", str(DARKOS_SHELL_PKG), str(DARKOS_SHELL_PKG),
        "--proc", "/proc",
        "--dev", "/dev",
        # GPU access for accelerated Cairo/GL rendering -- binding this
        # is standard for a sandboxed GUI app, but whether DarkOS's 940MX
        # actually needs/uses it under Hyprland is a real-hardware
        # question, not one this sandbox can answer.
        "--dev-bind-try", "/dev/dri", "/dev/dri",
        # Wayland socket + D-Bus session bus + other runtime IPC live
        # here -- a GUI app can't function at all without it. Read-write
        # because some GTK apps write small state/lock files into their
        # own subdirectory of this at runtime.
        "--bind", runtime_dir, runtime_dir,
        "--setenv", "XDG_RUNTIME_DIR", runtime_dir,
        "--unshare-pid",
        "--unshare-ipc",
        "--unshare-uts",
        "--die-with-parent",
        "--new-session",
    ]
    if not profile.get("allow_network", False):
        args.append("--unshare-net")
    home_access = profile.get("home_access", "none")
    if home_access in ("read", "rw"):
        home = os.environ.get("HOME", str(Path.home()))
        bind_flag = "--bind" if home_access == "rw" else "--ro-bind"
        args += [bind_flag, home, home]
    else:
        # home_access == "none": the real $HOME is never bound -- the
        # sandboxed app genuinely can't see it. But GLib/fontconfig still
        # want *some* writable $HOME for their own cache/config (fontconfig
        # in particular can fail hard with no writable cache dir anywhere),
        # so give them a private, empty tmpfs standing in for it instead of
        # leaving $HOME dangling on a path that doesn't exist in this
        # mount namespace. Nothing written here ever reaches the real disk.
        scratch_home = os.path.join(tempfile.gettempdir(), f"darkos-sandbox-home-{os.getpid()}")
        args += [
            "--tmpfs", scratch_home,
            "--setenv", "HOME", scratch_home,
            "--setenv", "XDG_CACHE_HOME", scratch_home + "/.cache",
            "--setenv", "XDG_CONFIG_HOME", scratch_home + "/.config",
            "--setenv", "XDG_DATA_HOME", scratch_home + "/.local/share",
        ]
    for extra_path in profile.get("extra_rw_binds", []):
        Path(extra_path).mkdir(parents=True, exist_ok=True)  # bwrap needs it to exist first
        args += ["--bind", extra_path, extra_path]
    return args


def coverage_report(applications_dir: Path = APPLICATIONS_DIR) -> dict:
    """Return truthful sandbox coverage by inspecting actual .desktop Exec= lines."""
    wired = []
    unwired = []
    for name, profile in sorted(PROFILES.items()):
        desktop_file = applications_dir / f"darkos-{name}.desktop"
        is_wired = False
        if desktop_file.is_file():
            try:
                for line in desktop_file.read_text(encoding="utf-8", errors="replace").splitlines():
                    if line.startswith("Exec=") and "darkos-sandbox-launch.py" in line:
                        is_wired = True
                        break
            except OSError:
                is_wired = False
        entry = {
            "profile": name,
            "app": str(profile["app_path"]),
            "allow_network": bool(profile.get("allow_network", False)),
            "home_access": profile.get("home_access", "none"),
            "wired": is_wired,
        }
        (wired if is_wired else unwired).append(entry)
    return {
        "bwrap_available": shutil.which("bwrap") is not None,
        "wired": wired,
        "unwired": unwired,
        "wired_count": len(wired),
        "profile_count": len(PROFILES),
    }


def main() -> int:
    if len(sys.argv) == 2 and sys.argv[1] == "--status":
        import json
        print(json.dumps(coverage_report(), indent=2))
        return 0
    if len(sys.argv) < 3 or sys.argv[2] != "--":
        print(f"usage: {sys.argv[0]} <profile-name> -- <real-binary> [args...]", file=sys.stderr)
        return 2

    profile_name = sys.argv[1]
    real_cmd = sys.argv[3:]
    profile = PROFILES.get(profile_name)
    if profile is None:
        print(f"darkos-sandbox-launch: no profile named {profile_name!r}", file=sys.stderr)
        return 2
    if not real_cmd:
        print("darkos-sandbox-launch: no command given after --", file=sys.stderr)
        return 2
    if shutil.which("bwrap") is None:
        print(
            "darkos-sandbox-launch: bubblewrap (bwrap) is not installed; "
            "cannot launch inside sandbox.",
            file=sys.stderr,
        )
        return 127

    bwrap_args = build_bwrap_args(profile)
    full_cmd = bwrap_args + real_cmd
    try:
        os.execvp("bwrap", full_cmd)  # replaces this process; never returns on success
    except OSError as exc:
        print(f"darkos-sandbox-launch: failed to start bwrap: {exc}", file=sys.stderr)
        return 127


if __name__ == "__main__":
    sys.exit(main())
