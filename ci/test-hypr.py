#!/usr/bin/env python3
"""Tests for the centralized Hyprland IPC adapter (darkos_shell/hypr.py) and
the shipped Hyprland 0.57+ Lua configuration (airootfs/etc/xdg/hypr/hyprland.lua).

Pure Python: loads hypr.py directly without importing darkos_shell/__init__.py
(no GTK or running compositor needed).
"""
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HYPR_PY = ROOT / "airootfs/usr/local/bin/darkos_shell/hypr.py"
HYPR_LUA = ROOT / "airootfs/etc/xdg/hypr/hyprland.lua"
HYPRIDLE_CONF = ROOT / "airootfs/etc/xdg/hypr/hypridle.conf"

_spec = importlib.util.spec_from_file_location("darkos_hypr", HYPR_PY)
hypr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hypr)


class StubRunner:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, argv, timeout=3):
        self.calls.append((list(argv), timeout))
        if not self.responses:
            return 127, "unexpected call"
        return self.responses.pop(0)


class HyprAdapterTests(unittest.TestCase):
    def test_lua_quote_escapes_control_and_quote_chars(self):
        self.assertEqual(hypr.lua_quote('a"b\\c\nd\re\0'), '"a\\"b\\\\c\\nd\\re\\0"')

    def test_detect_version_json_and_text_fallback(self):
        ok, raw, ver = hypr.detect_version(run=StubRunner([(0, json.dumps({"tag": "v0.57.2"}))]))
        self.assertTrue(ok)
        self.assertEqual(raw, "v0.57.2")
        self.assertEqual(ver, (0, 57, 2))
        self.assertTrue(hypr.is_lua_mode(run=StubRunner([(0, json.dumps({"tag": "v0.57.2"}))])))
        self.assertFalse(hypr.is_lua_mode(run=StubRunner([(0, json.dumps({"tag": "v0.53.3"}))])))

        # Text fallback when -j fails
        runner = StubRunner([(1, "bad"), (0, "Hyprland 0.56.2 built from branch")])
        ok, raw, ver = hypr.detect_version(run=runner)
        self.assertEqual((ok, ver), (True, (0, 56, 2)))

    def test_successful_default_version_probe_is_cached_but_fake_and_failed_ones_are_not(self):
        class Done:
            returncode = 0
            stdout = json.dumps({"tag": "v0.57.2"})
            stderr = ""

        calls = []
        orig_run = hypr.subprocess.run
        hypr._CACHED_VERSION = None
        try:
            hypr.subprocess.run = lambda argv, **kw: calls.append(list(argv)) or Done()
            self.assertEqual(hypr.detect_version(), (True, "v0.57.2", (0, 57, 2)))
            self.assertEqual(hypr.detect_version(), (True, "v0.57.2", (0, 57, 2)))
            self.assertEqual(len(calls), 1, "a successful default_run probe must be cached")
        finally:
            hypr.subprocess.run = orig_run
            hypr._CACHED_VERSION = None

        stub = StubRunner([(0, json.dumps({"tag": "v0.57.2"})),
                           (0, json.dumps({"tag": "v0.57.2"}))])
        hypr.detect_version(run=stub)
        hypr.detect_version(run=stub)
        self.assertEqual(len(stub.calls), 2, "fake runners must not use or fill the cache")

        hypr._CACHED_VERSION = None
        calls.clear()
        try:
            hypr.subprocess.run = lambda argv, **kw: calls.append(list(argv)) or Done()
            Done.returncode = 1
            Done.stdout = ""
            self.assertFalse(hypr.detect_version()[0])
            self.assertFalse(hypr.detect_version()[0])
            self.assertEqual(len(calls), 4, "failed probes (version -j + text) are not cached")
        finally:
            hypr.subprocess.run = orig_run
            hypr._CACHED_VERSION = None

    def test_is_lua_mode_defaults_true_when_unreachable(self):
        self.assertTrue(hypr.is_lua_mode(run=StubRunner([(127, "hyprctl is not installed")])))

    def test_run_json_handles_errors_empty_and_bad_json(self):
        self.assertEqual(hypr.monitors(run=StubRunner([(127, "hyprctl is not installed")]))[0], False)
        self.assertEqual(hypr.clients(run=StubRunner([(0, "")]))[0], False)
        ok, msg = hypr.workspaces(run=StubRunner([(0, "{not json")]))
        self.assertFalse(ok)
        self.assertIn("invalid JSON", msg)
        ok, data = hypr.active_window(run=StubRunner([(0, '{"address":"0xabc"}')]))
        self.assertTrue(ok)
        self.assertEqual(data["address"], "0xabc")

    def test_dispatch_lua_vs_legacy_and_output_error_detection(self):
        # Lua mode uses hl.dsp expression
        runner = StubRunner([(0, "ok")])
        ok, _ = hypr.focus_workspace(3, lua_mode=True, run=runner)
        self.assertTrue(ok)
        self.assertEqual(runner.calls[0][0], ["hyprctl", "dispatch", "hl.dsp.focus({ workspace = 3 })"])

        # Silent exit-0 with error text must be treated as failure (H1)
        runner = StubRunner([(0, "error: expected a dispatcher")])
        ok, msg = hypr.focus_workspace(3, lua_mode=True, run=runner)
        self.assertFalse(ok)
        self.assertIn("expected a dispatcher", msg)

        # Legacy mode preserves positional form
        runner = StubRunner([(0, "ok")])
        ok, _ = hypr.focus_workspace("3", lua_mode=False, run=runner)
        self.assertTrue(ok)
        self.assertEqual(runner.calls[0][0], ["hyprctl", "dispatch", "workspace", "3"])

    def test_window_dispatch_helpers_lua_mode(self):
        runner = StubRunner([(0, "ok")] * 6)
        self.assertTrue(hypr.focus_window("0x123", lua_mode=True, run=runner)[0])
        self.assertTrue(hypr.focus_direction("l", lua_mode=True, run=runner)[0])
        self.assertTrue(hypr.toggle_floating("0x123", lua_mode=True, run=runner)[0])
        self.assertTrue(hypr.pin_window("0x123", "toggle", lua_mode=True, run=runner)[0])
        self.assertTrue(hypr.move_window_exact(10, 20, "0x123", lua_mode=True, run=runner)[0])
        self.assertTrue(hypr.resize_window_exact(800, 600, "0x123", lua_mode=True, run=runner)[0])
        sent = [c[0][2] for c in runner.calls]
        self.assertIn('hl.dsp.focus({ window = "address:0x123" })', sent[0])
        self.assertIn('hl.dsp.focus({ direction = "left" })', sent[1])
        self.assertIn('hl.dsp.window.float({ action = "toggle", window = "address:0x123" })', sent[2])
        self.assertIn('hl.dsp.window.pin({ action = "toggle", window = "address:0x123" })', sent[3])
        self.assertIn('hl.dsp.window.move({ x = 10, y = 20, window = "address:0x123" })', sent[4])
        self.assertIn('hl.dsp.window.resize({ x = 800, y = 600, window = "address:0x123" })', sent[5])

    def test_set_option_uses_eval_in_lua_and_rejects_injection_keys(self):
        runner = StubRunner([(0, "ok")])
        ok, _ = hypr.set_option("cursor:zoom_factor", 1.5, lua_mode=True, run=runner)
        self.assertTrue(ok)
        self.assertEqual(runner.calls[0][0], ["hyprctl", "eval", "hl.config({ cursor = { zoom_factor = 1.5 } })"])

        ok, msg = hypr.set_option("cursor;os.execute('x'):zoom", 1.0, lua_mode=True, run=runner)
        self.assertFalse(ok)
        self.assertIn("Unsafe option name", msg)

        runner_legacy = StubRunner([(0, "ok")])
        ok, _ = hypr.set_option("cursor:zoom_factor", 2.0, lua_mode=False, run=runner_legacy)
        self.assertTrue(ok)
        self.assertEqual(runner_legacy.calls[0][0], ["hyprctl", "keyword", "cursor:zoom_factor", "2.0"])

    def test_set_monitor_rejects_error_output(self):
        runner = StubRunner([(0, "invalid monitor mode")])
        ok, msg = hypr.set_monitor({"output": "eDP-1", "mode": "bad"}, "eDP-1,bad", lua_mode=True, run=runner)
        self.assertFalse(ok)
        self.assertIn("invalid", msg)

    def test_config_errors_and_reload(self):
        self.assertEqual(hypr.config_errors(run=StubRunner([(0, "")])), (True, []))
        self.assertEqual(hypr.config_errors(run=StubRunner([(0, "none\n")])), (True, []))
        self.assertEqual(
            hypr.config_errors(run=StubRunner([(0, "err line 1\nerr line 2\n")])),
            (True, ["err line 1", "err line 2"]),
        )
        self.assertFalse(hypr.config_errors(run=StubRunner([(127, "not running")]))[0])
        self.assertTrue(hypr.reload(run=StubRunner([(0, "ok")]))[0])
        self.assertFalse(hypr.reload(run=StubRunner([(0, "error reloading")]))[0])


class StartHyprlandTests(unittest.TestCase):
    """The wrapper must not copy the system config into the user's home folder."""

    def run_wrapper(self, user_lua=None):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            home = tmp / "home"
            home.mkdir()
            system_lua = tmp / "system-hyprland.lua"
            system_lua.write_text("-- system config\n", encoding="utf-8")
            perf = tmp / "darkos-perf-apply"
            perf.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            perf.chmod(0o755)
            script = (ROOT / "airootfs/usr/local/bin/start-hyprland").read_text(encoding="utf-8")
            script = script.replace("/etc/xdg/hypr/hyprland.lua", str(system_lua))
            script = script.replace("/usr/local/bin/darkos-perf-apply", str(perf))
            script = script.replace("/usr/bin/start-hyprland", "/bin/true")
            script = script.replace("/usr/bin/Hyprland", "/bin/true")
            wrapper = tmp / "start-hyprland"
            wrapper.write_text(script, encoding="utf-8")
            wrapper.chmod(0o755)
            conf = home / ".config/hypr"
            if user_lua is not None:
                conf.mkdir(parents=True)
                (conf / "hyprland.lua").write_text(user_lua, encoding="utf-8")
            env = dict(os.environ)
            env["HOME"] = str(home)
            env["XDG_CONFIG_HOME"] = str(home / ".config")
            result = subprocess.run(["bash", str(wrapper)], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            user = conf / "hyprland.lua"
            backup = conf / "hyprland.lua.autogenerated.bak"
            return {
                "user_exists": user.exists(),
                "user_text": user.read_text(encoding="utf-8") if user.exists() else None,
                "backup_exists": backup.exists(),
                "backup_text": backup.read_text(encoding="utf-8") if backup.exists() else None,
                "conf_d": (conf / "conf.d").is_dir(),
            }

    def test_no_user_file_none_is_created_and_conf_d_exists(self):
        state = self.run_wrapper()
        self.assertFalse(state["user_exists"], "must not copy the system config into HOME")
        self.assertFalse(state["backup_exists"])
        self.assertTrue(state["conf_d"])

    def test_autogenerated_file_is_renamed(self):
        state = self.run_wrapper("-- autogenerated = true\n")
        self.assertFalse(state["user_exists"])
        self.assertEqual(state["backup_text"], "-- autogenerated = true\n")

    def test_custom_file_is_untouched(self):
        state = self.run_wrapper("-- my custom config\n")
        self.assertEqual(state["user_text"], "-- my custom config\n")
        self.assertFalse(state["backup_exists"])


class ShippedLuaConfigTests(unittest.TestCase):
    def test_legacy_conf_is_removed_and_lua_exists(self):
        self.assertFalse((ROOT / "airootfs/etc/xdg/hypr/hyprland.conf").exists())
        self.assertTrue(HYPR_LUA.is_file())

    def test_lua_config_has_no_autogenerated_banner_or_dead_kitty_rules(self):
        text = HYPR_LUA.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"autogenerated\s*=\s*(true|1)", text))
        self.assertNotIn("kitty", text)
        self.assertNotRegex(text, r'hl\.exec_cmd\("(pipewire|pipewire-pulse|wireplumber)"\)')

    def test_lua_config_wires_all_darkos_subsystems(self):
        text = HYPR_LUA.read_text(encoding="utf-8")
        for needle in (
            'hl.monitor(',
            'conf_dir .. "/monitors.lua"',
            'conf_dir .. "/perf-auto.lua"',
            'hl.on("hyprland.start"',
            'darkos-window-fx.py --wallpaper-apply',
            'darkos-window-fx.py --a11y-apply',
            'darkos-shell.py',
            'darkos-power-watch.py',
            'darkos-welcome.py --first-run',
            'darkos-taskmgr.py',
            'the-void.sh',
            'hl.layer_rule(',
            'namespace = "^(darkos-dock)$"',
            'blur = true',
            'hl.curve("darkBezier"',
            'hl.animation(',
        ):
            self.assertIn(needle, text, f"missing {needle!r} in hyprland.lua")
        # perf-auto.lua must be the last non-empty statement
        last_line = [l.strip() for l in text.splitlines() if l.strip() and not l.strip().startswith("--")][-1]
        self.assertEqual(last_line, 'load_optional(conf_dir .. "/perf-auto.lua")')

    def test_lua_config_has_balanced_delimiters(self):
        text = HYPR_LUA.read_text(encoding="utf-8")
        # Strip quoted strings and `--` comments in one pass so `--` inside a
        # string or quotes inside a comment cannot skew counts. (Arch CI also runs luac -p.)
        cleaned = re.sub(r'"(?:\\.|[^"\\])*"|--[^\n]*', "", text)
        for opener, closer in (("(", ")"), ("{", "}")):
            self.assertEqual(cleaned.count(opener), cleaned.count(closer),
                             f"unbalanced {opener}{closer} in hyprland.lua")

    def test_failed_drop_in_also_shows_a_notification(self):
        text = HYPR_LUA.read_text(encoding="utf-8")
        self.assertIn('pcall(hl.notification.create, { text = "DarkOS: could not load " .. path, duration = 10000 })', text)

    def test_foot_terminal_bind_is_present(self):
        text = HYPR_LUA.read_text(encoding="utf-8")
        self.assertIn('hl.bind(mainMod .. " + SHIFT + Return", hl.dsp.exec_cmd("foot"))', text)
        self.assertIn("\nfoot\n", (ROOT / "packages.x86_64").read_text(encoding="utf-8"))

    def test_hypridle_uses_lua_dpms_syntax(self):
        text = HYPRIDLE_CONF.read_text(encoding="utf-8")
        self.assertIn('hl.dsp.dpms({ action = "enable" })', text)
        self.assertNotIn("hyprctl dispatch dpms off", text)


if __name__ == "__main__":
    sys.exit(unittest.main(verbosity=1))
