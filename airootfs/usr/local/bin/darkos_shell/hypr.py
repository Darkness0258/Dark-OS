"""Centralized Hyprland IPC adapter (standard library only, no GTK).

Hyprland 0.55 introduced Lua configuration (`hyprland.lua`) and Hyprland 0.57
removed legacy `.conf` support. In Lua mode:
  - `hyprctl dispatch` evaluates `hl.dispatch(...)` expressions instead of
    legacy positional strings.
  - `hyprctl keyword` may exit 0 without applying changes; runtime updates use
    `hyprctl eval 'hl.config({...})'` or `hyprctl eval 'hl.monitor({...})'`.

Every Dark-OS tool that queries or controls Hyprland goes through this module
so version detection, timeouts, Lua escaping, error checking, and output-based
verification live in one place. Never trust `hyprctl` exit code 0 alone.
"""
from __future__ import annotations

import json
import math
import re
import subprocess
from typing import Any

DEFAULT_TIMEOUT = 3
LUA_CONFIG_MIN_VERSION = (0, 55)
# Only a successful probe through the real runner is cached; tests pass their
# own `run` callable and must always see their stub called.
_CACHED_VERSION: tuple[bool, str, tuple[int, int, int] | None] | None = None

_VERSION_RE = re.compile(r"(?:^|[^0-9])(\d+)\.(\d+)(?:\.(\d+))?(?![0-9])")
_ERROR_TEXT_RE = re.compile(
    r"(?i)(^|\b)(error|invalid|unknown|expected|failed|no such|cannot|syntax error)(\b|:)"
)
_DIRECTION_MAP = {
    "l": "left",
    "r": "right",
    "u": "up",
    "d": "down",
    "left": "left",
    "right": "right",
    "up": "up",
    "down": "down",
}
_LEGACY_DIRECTION_MAP = {
    "left": "l",
    "right": "r",
    "up": "u",
    "down": "d",
    "l": "l",
    "r": "r",
    "u": "u",
    "d": "d",
}
_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def default_run(argv: list[str], timeout: float = DEFAULT_TIMEOUT) -> tuple[int, str]:
    """Run a command with bounded timeout; returns (returncode, stdout_or_stderr)."""
    try:
        done = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
        )
    except FileNotFoundError:
        return 127, "hyprctl is not installed"
    except subprocess.TimeoutExpired:
        return 124, "hyprctl timed out"
    except OSError as exc:
        return 127, str(exc) or "failed to invoke hyprctl"
    output = (done.stdout or "").strip()
    if done.returncode != 0 and not output:
        output = (done.stderr or "").strip()
    elif done.stderr and _ERROR_TEXT_RE.search(done.stderr):
        output = "\n".join(part for part in (output, done.stderr.strip()) if part)
    return done.returncode, output


def lua_quote(value: str) -> str:
    """Safely encode a Python string as a Lua double-quoted literal."""
    escaped = (
        str(value)
        .replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\r", "\\r")
        .replace("\n", "\\n")
        .replace("\0", "\\0")
    )
    return f'"{escaped}"'


def _lua_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"non-finite float cannot be serialized to Lua: {value!r}")
        return f"{value:g}"
    if isinstance(value, str):
        return lua_quote(value)
    if isinstance(value, dict):
        items = []
        for key, item in value.items():
            if not isinstance(key, str) or not _KEY_RE.match(key):
                raise ValueError(f"unsafe Lua table key: {key!r}")
            items.append(f"{key} = {_lua_value(item)}")
        return "{ " + ", ".join(items) + " }"
    raise TypeError(f"unsupported Lua value type: {type(value).__name__}")


def _output_is_error(code: int, output: str) -> bool:
    if code != 0:
        return True
    text = (output or "").strip()
    if not text:
        return False
    if text.lower() == "ok":
        return False
    return bool(_ERROR_TEXT_RE.search(text))


def detect_version(run=default_run, timeout: float = DEFAULT_TIMEOUT) -> tuple[bool, str, tuple[int, int, int] | None]:
    """Return (ok, raw_version_text, (major, minor, patch) or None)."""
    global _CACHED_VERSION
    use_cache = run is default_run
    if use_cache and _CACHED_VERSION is not None:
        return _CACHED_VERSION
    result: tuple[bool, str, tuple[int, int, int] | None] | None = None
    code, out = run(["hyprctl", "version", "-j"], timeout=timeout)
    if code == 0 and out.strip():
        try:
            data = json.loads(out)
        except ValueError:
            data = None
        if isinstance(data, dict):
            raw = str(data.get("tag") or data.get("version") or data.get("branch") or "").strip()
            if raw:
                m = _VERSION_RE.search(raw)
                ver = (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)) if m else None
                result = (True, raw, ver)
    if result is None:
        code, out = run(["hyprctl", "version"], timeout=timeout)
        if code != 0 or not out.strip():
            result = (False, out or "Hyprland is not running", None)
        else:
            first = out.splitlines()[0].strip()
            m = _VERSION_RE.search(first)
            ver = (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)) if m else None
            result = (True, first, ver)
    if use_cache and result[0]:
        _CACHED_VERSION = result
    return result


def is_lua_mode(run=default_run, timeout: float = DEFAULT_TIMEOUT) -> bool:
    """Detect whether the running Hyprland expects Lua config/dispatchers.

    Hyprland 0.55+ supports Lua config and 0.57+ requires it. When version
    detection cannot talk to Hyprland, default to True because Dark-OS targets
    Hyprland 0.57+.
    """
    ok, _raw, ver = detect_version(run=run, timeout=timeout)
    if not ok or ver is None:
        return True
    return (ver[0], ver[1]) >= LUA_CONFIG_MIN_VERSION


def run_json(subcommand: str, *args: str, run=default_run, timeout: float = DEFAULT_TIMEOUT) -> tuple[bool, Any]:
    """Query `hyprctl -j <subcommand> [*args]` and parse JSON."""
    code, out = run(["hyprctl", "-j", subcommand, *args], timeout=timeout)
    if code != 0:
        return False, out or f"hyprctl exit code {code}"
    if not out.strip():
        return False, "hyprctl returned empty output"
    try:
        return True, json.loads(out)
    except ValueError as exc:
        return False, f"hyprctl returned invalid JSON: {exc}"


def monitors(run=default_run, timeout: float = DEFAULT_TIMEOUT) -> tuple[bool, Any]:
    return run_json("monitors", run=run, timeout=timeout)


def clients(run=default_run, timeout: float = DEFAULT_TIMEOUT) -> tuple[bool, Any]:
    return run_json("clients", run=run, timeout=timeout)


def workspaces(run=default_run, timeout: float = DEFAULT_TIMEOUT) -> tuple[bool, Any]:
    return run_json("workspaces", run=run, timeout=timeout)


def active_window(run=default_run, timeout: float = DEFAULT_TIMEOUT) -> tuple[bool, Any]:
    return run_json("activewindow", run=run, timeout=timeout)


def active_workspace(run=default_run, timeout: float = DEFAULT_TIMEOUT) -> tuple[bool, Any]:
    return run_json("activeworkspace", run=run, timeout=timeout)


def get_option(name: str, run=default_run, timeout: float = DEFAULT_TIMEOUT) -> tuple[bool, Any]:
    return run_json("getoption", name, run=run, timeout=timeout)


def eval_lua(expression: str, run=default_run, timeout: float = DEFAULT_TIMEOUT) -> tuple[bool, str]:
    """Evaluate a Lua snippet via `hyprctl eval` and inspect output text."""
    code, out = run(["hyprctl", "eval", expression], timeout=timeout)
    if _output_is_error(code, out):
        return False, out or f"hyprctl eval failed (exit {code})"
    return True, out


def dispatch(
    lua_expr: str,
    legacy_args: list[str] | tuple[str, ...] | None = None,
    *,
    lua_mode: bool | None = None,
    run=default_run,
    timeout: float = DEFAULT_TIMEOUT,
) -> tuple[bool, str]:
    """Run a Hyprland dispatcher using Lua expression or legacy positional args."""
    use_lua = is_lua_mode(run=run, timeout=timeout) if lua_mode is None else lua_mode
    argv = ["hyprctl", "dispatch", lua_expr] if (use_lua or not legacy_args) else ["hyprctl", "dispatch", *legacy_args]
    code, out = run(argv, timeout=timeout)
    if _output_is_error(code, out):
        return False, out or f"hyprctl dispatch failed (exit {code})"
    return True, out


def _workspace_arg(workspace: int | str) -> int | str:
    if isinstance(workspace, int):
        return workspace
    text = str(workspace).strip()
    if text.isdigit():
        return int(text)
    return text


def _window_selector(address: str | None) -> str | None:
    if not address:
        return None
    addr = str(address).strip()
    return addr if addr.startswith("address:") else f"address:{addr}"


def focus_workspace(workspace: int | str, *, lua_mode: bool | None = None, run=default_run) -> tuple[bool, str]:
    ws = _workspace_arg(workspace)
    return dispatch(
        f"hl.dsp.focus({{ workspace = {_lua_value(ws)} }})",
        ("workspace", str(ws)),
        lua_mode=lua_mode,
        run=run,
    )


def move_window_to_workspace(
    workspace: int | str,
    address: str | None = None,
    *,
    lua_mode: bool | None = None,
    run=default_run,
) -> tuple[bool, str]:
    ws = _workspace_arg(workspace)
    params: dict[str, Any] = {"workspace": ws}
    selector = _window_selector(address)
    if selector:
        params["window"] = selector
    legacy = ["movetoworkspace", f"{ws},{selector}" if selector else str(ws)]
    return dispatch(f"hl.dsp.window.move({_lua_value(params)})", legacy, lua_mode=lua_mode, run=run)


def focus_window(address: str, *, lua_mode: bool | None = None, run=default_run) -> tuple[bool, str]:
    selector = _window_selector(address)
    if not selector:
        return False, "Missing window address."
    return dispatch(
        f"hl.dsp.focus({{ window = {lua_quote(selector)} }})",
        ("focuswindow", selector),
        lua_mode=lua_mode,
        run=run,
    )


def focus_direction(direction: str, *, lua_mode: bool | None = None, run=default_run) -> tuple[bool, str]:
    norm = _DIRECTION_MAP.get(str(direction).lower())
    legacy_dir = _LEGACY_DIRECTION_MAP.get(str(direction).lower())
    if not norm or not legacy_dir:
        return False, f"Unknown focus direction: {direction!r}"
    return dispatch(
        f"hl.dsp.focus({{ direction = {lua_quote(norm)} }})",
        ("movefocus", legacy_dir),
        lua_mode=lua_mode,
        run=run,
    )


def toggle_floating(address: str | None = None, *, lua_mode: bool | None = None, run=default_run) -> tuple[bool, str]:
    params: dict[str, Any] = {"action": "toggle"}
    selector = _window_selector(address)
    legacy = ["togglefloating"]
    if selector:
        params["window"] = selector
        legacy.append(selector)
    return dispatch(f"hl.dsp.window.float({_lua_value(params)})", legacy, lua_mode=lua_mode, run=run)


def pin_window(
    address: str | None = None,
    action: str = "toggle",
    *,
    lua_mode: bool | None = None,
    run=default_run,
) -> tuple[bool, str]:
    if action not in ("toggle", "enable", "disable"):
        return False, f"Invalid pin action: {action!r}"
    params: dict[str, Any] = {"action": action}
    selector = _window_selector(address)
    legacy = ["pin"]
    if selector:
        params["window"] = selector
        legacy.append(selector)
    return dispatch(f"hl.dsp.window.pin({_lua_value(params)})", legacy, lua_mode=lua_mode, run=run)


def move_window_exact(
    x: int,
    y: int,
    address: str | None = None,
    *,
    lua_mode: bool | None = None,
    run=default_run,
) -> tuple[bool, str]:
    params: dict[str, Any] = {"x": int(x), "y": int(y)}
    selector = _window_selector(address)
    if selector:
        params["window"] = selector
        legacy = ["movewindowpixel", "exact", str(int(x)), f"{int(y)},{selector}"]
    else:
        legacy = ["moveactive", "exact", str(int(x)), str(int(y))]
    return dispatch(f"hl.dsp.window.move({_lua_value(params)})", legacy, lua_mode=lua_mode, run=run)


def resize_window_exact(
    width: int,
    height: int,
    address: str | None = None,
    *,
    lua_mode: bool | None = None,
    run=default_run,
) -> tuple[bool, str]:
    params: dict[str, Any] = {"x": int(width), "y": int(height)}
    selector = _window_selector(address)
    if selector:
        params["window"] = selector
        legacy = ["resizewindowpixel", "exact", str(int(width)), f"{int(height)},{selector}"]
    else:
        legacy = ["resizeactive", "exact", str(int(width)), str(int(height))]
    return dispatch(f"hl.dsp.window.resize({_lua_value(params)})", legacy, lua_mode=lua_mode, run=run)


def set_option(
    option_name: str,
    value: Any,
    *,
    lua_mode: bool | None = None,
    run=default_run,
    timeout: float = DEFAULT_TIMEOUT,
) -> tuple[bool, str]:
    """Set a Hyprland option (`section:key` or `section:sub:key`).

    In Lua mode evaluates `hl.config({ section = { key = value } })`.
    In legacy mode calls `hyprctl keyword section:key value`.
    """
    parts = [p.strip() for p in str(option_name).split(":")]
    if not parts or any(not _KEY_RE.match(p) for p in parts):
        return False, f"Unsafe option name: {option_name!r}"
    use_lua = is_lua_mode(run=run, timeout=timeout) if lua_mode is None else lua_mode
    if not use_lua:
        legacy_val = ("true" if value else "false") if isinstance(value, bool) else str(value)
        code, out = run(["hyprctl", "keyword", option_name, legacy_val], timeout=timeout)
        if _output_is_error(code, out):
            return False, out or f"hyprctl keyword failed (exit {code})"
        return True, out or "ok"

    nested: Any = value
    for key in reversed(parts):
        nested = {key: nested}
    return eval_lua(f"hl.config({_lua_value(nested)})", run=run, timeout=timeout)


def set_monitor(
    spec: dict[str, Any],
    legacy_rule: str,
    *,
    lua_mode: bool | None = None,
    run=default_run,
    timeout: float = DEFAULT_TIMEOUT,
) -> tuple[bool, str]:
    """Apply a monitor configuration; callers should ALWAYS read back `monitors()`."""
    use_lua = is_lua_mode(run=run, timeout=timeout) if lua_mode is None else lua_mode
    if use_lua:
        return eval_lua(f"hl.monitor({_lua_value(spec)})", run=run, timeout=timeout)
    code, out = run(["hyprctl", "keyword", "monitor", legacy_rule], timeout=timeout)
    if _output_is_error(code, out):
        return False, out or "Hyprland did not answer."
    return True, out or "ok"


def reload(run=default_run, timeout: float = DEFAULT_TIMEOUT) -> tuple[bool, str]:
    """Reload Hyprland configuration."""
    code, out = run(["hyprctl", "reload"], timeout=timeout)
    if _output_is_error(code, out):
        return False, out or f"hyprctl reload failed (exit {code})"
    return True, out or "ok"


def config_errors(run=default_run, timeout: float = DEFAULT_TIMEOUT) -> tuple[bool, list[str]]:
    """Return (ok, [error_lines]). An empty list means clean config."""
    code, out = run(["hyprctl", "configerrors"], timeout=timeout)
    if code != 0:
        return False, [out or f"hyprctl configerrors failed (exit {code})"]
    lines = [line.strip() for line in (out or "").splitlines() if line.strip()]
    # Some Hyprland builds print a benign "none" or empty output when clean.
    if lines and len(lines) == 1 and lines[0].lower() in ("none", "ok", "no errors"):
        return True, []
    return True, lines
