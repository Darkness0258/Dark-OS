"""Wallpaper catalogue and PID-file-tracked swaybg launcher (stdlib only).

Nine wallpapers ship in BACKGROUND_DIR with a 320x180 thumbnail each, so the
Settings picker never has to decode a full-size image. settings.json key
"wallpaper_path" is "" (use the default) or an absolute image path (a shipped
wallpaper or the user's own file). `apply()` is the only place that starts
swaybg; darkos-window-fx.py --wallpaper-apply calls it at every login and the
Settings picker calls it when the choice changes.

Only the swaybg process tracked in `$XDG_RUNTIME_DIR/darkos-swaybg.pid` is ever
signaled, and only after verifying the PID still refers to a `swaybg` process.
"""
import os
import shutil
import signal
import subprocess
import tempfile
import time

BACKGROUND_DIR = "/usr/share/backgrounds/darkos"
DEFAULT_FILE = "01-midnight-silk.jpg"
# Shown until swaybg has drawn the image, and if the image is ever missing.
# Must match misc.background_color in hyprland.lua.
FALLBACK_COLOR = "#060a11"
IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp")
PID_FILENAME = "darkos-swaybg.pid"

CATALOG = (
    ("midnight-silk", "Midnight Silk", "01-midnight-silk.jpg"),
    ("alpine-arc", "Alpine Arc", "02-alpine-arc.jpg"),
    ("green-glass", "Green Glass", "03-green-glass.jpg"),
    ("earth-horizon", "Earth Horizon", "04-earth-horizon.jpg"),
    ("amber-flow", "Amber Flow", "05-amber-flow.jpg"),
    ("dusk-lake", "Dusk Lake", "06-dusk-lake.jpg"),
    ("glass-orbits", "Glass Orbits", "07-glass-orbits.jpg"),
    ("misty-valley", "Misty Valley", "08-misty-valley.jpg"),
    ("crimson-flow", "Crimson Flow", "09-crimson-flow.jpg"),
)


def catalog(directory=BACKGROUND_DIR):
    """The shipped wallpapers as dicts: id, name, path, thumb."""
    return [
        {
            "id": wid,
            "name": name,
            "path": os.path.join(directory, filename),
            "thumb": os.path.join(directory, "thumbs", filename),
        }
        for wid, name, filename in CATALOG
    ]


def default_path(directory=BACKGROUND_DIR):
    return os.path.join(directory, DEFAULT_FILE)


def pid_file_path(runtime_dir=None):
    base = runtime_dir or os.environ.get("XDG_RUNTIME_DIR")
    if base and os.path.isdir(base):
        return os.path.join(base, PID_FILENAME)
    uid = os.getuid() if hasattr(os, "getuid") else "user"
    return os.path.join(tempfile.gettempdir(), f"darkos-swaybg-{uid}.pid")


def _read_pid(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            text = fh.read().strip()
        pid = int(text)
        return pid if pid > 1 else None
    except (OSError, ValueError):
        return None


def _write_pid_atomic(path, pid):
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".swaybg-pid.", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(f"{int(pid)}\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def _is_swaybg_pid(pid, proc_root="/proc"):
    """Verify `pid` still belongs to a running `swaybg` process before signaling."""
    if not isinstance(pid, int) or pid <= 1:
        return False
    try:
        with open(os.path.join(proc_root, str(pid), "comm"), "r", encoding="utf-8") as fh:
            if fh.read().strip() == "swaybg":
                return True
    except OSError:
        return False
    try:
        with open(os.path.join(proc_root, str(pid), "cmdline"), "rb") as fh:
            argv0 = fh.read().split(b"\0", 1)[0].decode("utf-8", "replace")
            return os.path.basename(argv0) == "swaybg"
    except OSError:
        return False


def _usable(path):
    return (
        isinstance(path, str)
        and os.path.isabs(path)
        and path.lower().endswith(IMAGE_EXTENSIONS)
        and os.path.isfile(path)
        and os.access(path, os.R_OK)
    )


def resolve(path, directory=BACKGROUND_DIR):
    """Return the image to show: `path` if usable, else the default, else None.

    settings.json is hand-editable, so a stale, relative or non-image path
    falls back instead of ever reaching swaybg.
    """
    for candidate in (path, default_path(directory)):
        if _usable(candidate):
            return candidate
    return None


def swaybg_argv(path):
    if path:
        return ["swaybg", "-i", path, "-m", "fill", "-c", FALLBACK_COLOR]
    return ["swaybg", "-c", FALLBACK_COLOR]


def apply(path, directory=BACKGROUND_DIR, run=None, popen=None, sleep=time.sleep,
          which=None, kill=os.kill, settle=0.4, pid_path=None, is_swaybg=None):
    """(Re)start swaybg with the wallpaper for `path`.

    Returns (started, resolved_path). The new swaybg is started and verified
    alive BEFORE the previous PID (read from `$XDG_RUNTIME_DIR/darkos-swaybg.pid`
    and verified to still be `swaybg`) is stopped, preventing blank flashes and
    avoiding signaling unrelated processes.
    """
    del run  # kept in signature for backwards compatibility with older callers
    popen = popen or subprocess.Popen
    which = which or shutil.which
    is_swaybg = is_swaybg or _is_swaybg_pid
    pid_path = pid_path or pid_file_path()

    if not which("swaybg"):
        return False, None

    resolved = resolve(path, directory)
    old_pid = _read_pid(pid_path)
    proc = popen(
        swaybg_argv(resolved),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    sleep(settle)

    # Confirm the replacement stayed alive before touching the old wallpaper.
    if proc is not None and hasattr(proc, "poll") and proc.poll() is not None:
        return False, resolved

    new_pid = getattr(proc, "pid", None)
    if isinstance(new_pid, int) and new_pid > 1:
        _write_pid_atomic(pid_path, new_pid)

    if old_pid and old_pid != new_pid and is_swaybg(old_pid):
        try:
            kill(old_pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError, OSError):
            pass
    elif old_pid and old_pid != new_pid and new_pid is None:
        # Clean up stale PID file when no new PID was recorded.
        try:
            os.unlink(pid_path)
        except OSError:
            pass
    return True, resolved
