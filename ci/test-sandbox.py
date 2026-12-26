#!/usr/bin/env python3
"""Tests for firewall hardening (Issue #5), sandbox launcher (Issue #10),
and stale hardware-audit references (Issue #3). Pure Python, no GTK needed.
"""
import importlib.util
import io
import os
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SANDBOX_PY = ROOT / "airootfs/usr/local/bin/darkos-sandbox-launch.py"
NFT_CONF = ROOT / "airootfs/etc/nftables.conf"
LIVE_SSH_UNIT = ROOT / "airootfs/etc/systemd/system/darkos-live-ssh-fw.service"
LIVE_SSHD_DROPIN = ROOT / "airootfs/etc/ssh/sshd_config.d/20-darkos-live.conf"
MULTI_USER_WANTS = ROOT / "airootfs/etc/systemd/system/multi-user.target.wants"
BUILD_ISO = ROOT / "build-iso.sh"
VERIFY_ISO = ROOT / "ci/verify-iso.sh"
LIVE_CLEANUP = ROOT / "airootfs/etc/calamares/modules/shellprocess@live-cleanup.conf"
CALAMARES_USERS = ROOT / "airootfs/etc/calamares/modules/users.conf"
CALAMARES_REMOVEUSER = ROOT / "airootfs/etc/calamares/modules/removeuser.conf"
CALAMARES_SERVICES = ROOT / "airootfs/etc/calamares/modules/services-systemd.conf"
CALAMARES_SETTINGS = ROOT / "airootfs/etc/calamares/settings.conf"
SHADOW_FILE = ROOT / "airootfs/etc/shadow"
SUDOERS_LIVE = ROOT / "airootfs/etc/sudoers.d/darkos"
AUTOLOGIN_CONF = ROOT / "airootfs/etc/systemd/system/getty@tty1.service.d/autologin.conf"
TTY1_LOGIN = ROOT / "airootfs/usr/local/bin/darkos-tty1-login"
GREETD_CONF = ROOT / "airootfs/etc/greetd/config.toml"
LOCK_BIN = ROOT / "airootfs/usr/local/bin/darkos-lock"
SETTINGS_PY = ROOT / "airootfs/usr/local/bin/darkos-settings.py"
INSTALLER_BIN = ROOT / "airootfs/usr/local/bin/darkos-installer"
UPDATES_PY = ROOT / "airootfs/usr/local/bin/darkos_shell/updates.py"
HW_AUDIT = ROOT / "ci/hardware-audit.sh"

_spec = importlib.util.spec_from_file_location("darkos_sandbox_launch", SANDBOX_PY)
sandbox = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sandbox)

# Load updates.py and mirrors.py directly so test-sandbox.py stays pure Python (no GTK/gi).
_updates_spec = importlib.util.spec_from_file_location("darkos_updates_standalone", UPDATES_PY)
darkos_updates = importlib.util.module_from_spec(_updates_spec)
sys.modules["darkos_updates_standalone"] = darkos_updates
_updates_spec.loader.exec_module(darkos_updates)

_mirrors_spec = importlib.util.spec_from_file_location(
    "darkos_mirrors_standalone", ROOT / "airootfs/usr/local/bin/darkos_shell/mirrors.py"
)
darkos_mirrors = importlib.util.module_from_spec(_mirrors_spec)
sys.modules["darkos_mirrors_standalone"] = darkos_mirrors
_mirrors_spec.loader.exec_module(darkos_mirrors)


class SecurityHardeningTests(unittest.TestCase):
    def test_installed_nftables_has_default_deny_and_no_unconditional_ssh(self):
        text = NFT_CONF.read_text(encoding="utf-8")
        input_chain = re.search(r"chain\s+input\s*\{([^}]*)\}", text, re.S)
        self.assertIsNotNone(input_chain, "nftables.conf must define chain input")
        self.assertRegex(input_chain.group(1), r"policy\s+drop;")
        self.assertIsNone(re.search(r"^\s*tcp\s+dport\s+22\s+accept", text, re.M))

    def test_ssh_and_live_fw_are_not_auto_enabled(self):
        for unit_name in ("sshd.service", "darkos-live-ssh-fw.service"):
            self.assertFalse(
                (MULTI_USER_WANTS / unit_name).exists(),
                f"{unit_name} must not be present in multi-user.target.wants/",
            )
            self.assertFalse(
                (MULTI_USER_WANTS / unit_name).is_symlink(),
                f"{unit_name} must not be symlinked in multi-user.target.wants/",
            )

        build_text = BUILD_ISO.read_text(encoding="utf-8")
        self.assertNotIn("multi-user.target.wants/sshd.service", build_text)
        self.assertNotIn("multi-user.target.wants/darkos-live-ssh-fw.service", build_text)

        verify_text = VERIFY_ISO.read_text(encoding="utf-8")
        self.assertNotIn('[sshd]="/usr/lib/systemd/system/sshd.service"', verify_text)
        self.assertNotIn('[darkos-live-ssh-fw]="../darkos-live-ssh-fw.service"', verify_text)
        self.assertIn("etc/ssh/sshd_config.d/20-darkos-live.conf", verify_text)

    def test_live_ssh_firewall_unit_is_live_only_manual_and_no_install_target(self):
        unit = LIVE_SSH_UNIT.read_text(encoding="utf-8")
        self.assertIn("ConditionPathExists=/run/archiso", unit)
        self.assertIn("tcp dport 22 accept", unit)
        self.assertIsNone(re.search(r"^\s*\[Install\]\s*$", unit, re.M))
        self.assertIsNone(re.search(r"^\s*WantedBy\s*=", unit, re.M))

    def test_live_sshd_dropin_requires_pubkey_and_disables_password_and_root(self):
        self.assertTrue(LIVE_SSHD_DROPIN.is_file(), "20-darkos-live.conf must exist")
        lines = [
            line.strip()
            for line in LIVE_SSHD_DROPIN.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        for required in (
            "PasswordAuthentication no",
            "KbdInteractiveAuthentication no",
            "PermitRootLogin no",
            "PubkeyAuthentication yes",
            "AuthenticationMethods publickey",
        ):
            self.assertIn(required, lines)

    def test_calamares_live_cleanup_removes_live_ssh_artifacts(self):
        cleanup = LIVE_CLEANUP.read_text(encoding="utf-8")
        for expected in (
            "/usr/bin/rm -f /etc/systemd/system/multi-user.target.wants/sshd.service",
            "/usr/bin/test ! -e /etc/systemd/system/multi-user.target.wants/sshd.service",
            "/usr/bin/rm -f /etc/systemd/system/multi-user.target.wants/darkos-live-ssh-fw.service /etc/systemd/system/darkos-live-ssh-fw.service",
            "/usr/bin/test ! -e /etc/systemd/system/multi-user.target.wants/darkos-live-ssh-fw.service",
            "/usr/bin/test ! -e /etc/systemd/system/darkos-live-ssh-fw.service",
            "/usr/bin/rm -f /etc/ssh/sshd_config.d/20-darkos-live.conf",
            "/usr/bin/test ! -e /etc/ssh/sshd_config.d/20-darkos-live.conf",
        ):
            self.assertIn(expected, cleanup)

    def test_live_shadow_accounts_are_locked_without_static_hashes(self):
        seen = set()
        for raw in SHADOW_FILE.read_text(encoding="utf-8").splitlines():
            if not raw or raw.startswith("#"):
                continue
            parts = raw.split(":")
            self.assertEqual(len(parts), 9, f"shadow entry for {parts[0]} must have 9 fields")
            user, pw = parts[0], parts[1]
            seen.add(user)
            self.assertNotEqual(pw, "", f"shadow password for {user} must not be empty")
            self.assertTrue(
                pw.startswith(("!", "*")),
                f"shadow password for {user} must be locked, not a static hash",
            )
        self.assertTrue({"root", "darkos"}.issubset(seen))

    def test_live_local_install_workflow_and_non_default_username_login(self):
        sudoers = SUDOERS_LIVE.read_text(encoding="utf-8")
        self.assertIn("darkos ALL=(ALL:ALL) NOPASSWD: ALL", sudoers)
        self.assertTrue(AUTOLOGIN_CONF.is_file())
        tty_login = TTY1_LOGIN.read_text(encoding="utf-8")
        self.assertIn("/run/archiso", tty_login)
        self.assertIn("agetty --autologin darkos", tty_login)

        installer = INSTALLER_BIN.read_text(encoding="utf-8")
        self.assertIn("/run/archiso", installer)
        self.assertIn('sudo --preserve-env="$preserve_env" -- calamares "$@"', installer)

        # Installed system must NOT depend on the removed live `darkos` account.
        greetd = tomllib.loads(GREETD_CONF.read_text(encoding="utf-8"))
        self.assertNotIn("initial_session", greetd)
        self.assertEqual(greetd["default_session"]["user"], "greeter")
        self.assertIn("cage", greetd["default_session"]["command"])
        self.assertIn("regreet", greetd["default_session"]["command"])

        users_conf = CALAMARES_USERS.read_text(encoding="utf-8")
        for pattern in (
            r"(?m)^setRootPassword:\s*true\s*$",
            r"(?m)^doAutologin:\s*false\s*$",
            r"(?m)^displayAutologin:\s*false\s*$",
            r"(?m)^sudoersGroup:\s*wheel\s*$",
            r"(?m)^sudoersConfigureWithGroup:\s*true\s*$",
        ):
            self.assertRegex(users_conf, pattern)

        self.assertRegex(CALAMARES_REMOVEUSER.read_text(encoding="utf-8"), r"(?m)^username:\s*darkos\s*$")
        self.assertRegex(CALAMARES_SERVICES.read_text(encoding="utf-8"), r"(?m)^\s*-\s*name:\s*greetd\s*$")

        settings_conf = CALAMARES_SETTINGS.read_text(encoding="utf-8")
        exec_section = settings_conf[settings_conf.index("- exec:"):]
        exec_order = [
            exec_section.index("- removeuser"),
            exec_section.index("- shellprocess@live-cleanup"),
            exec_section.index("- services-systemd"),
            exec_section.index("- users"),
            exec_section.index("- shellprocess@fix-greeter-groups"),
        ]
        self.assertEqual(exec_order, sorted(exec_order))

    def test_calamares_live_cleanup_simulation_removes_all_live_artifacts(self):
        conf = LIVE_CLEANUP.read_text(encoding="utf-8")
        cmds = re.findall(r'^\s*-\s+"([^"]+)"\s*$', conf, re.M)
        live_cmds = [c for c in cmds if c.startswith("/usr/bin/rm -f ") or c.startswith("/usr/bin/test ! -e ")]
        self.assertTrue(live_cmds)
        targets = (
            "etc/sudoers.d/darkos",
            "etc/systemd/system/getty@tty1.service.d/autologin.conf",
            "usr/local/bin/darkos-tty1-login",
            "usr/share/applications/darkos-installer.desktop",
            "etc/systemd/system/multi-user.target.wants/sshd.service",
            "etc/systemd/system/multi-user.target.wants/darkos-live-ssh-fw.service",
            "etc/systemd/system/darkos-live-ssh-fw.service",
            "etc/ssh/sshd_config.d/20-darkos-live.conf",
        )
        with tempfile.TemporaryDirectory(prefix="darkos-cleanup-test-") as root:
            root_p = Path(root)
            for rel in targets:
                fp = root_p / rel
                fp.parent.mkdir(parents=True, exist_ok=True)
                fp.write_text("placeholder\n", encoding="utf-8")
            for cmd in live_cmds:
                rewritten = (
                    cmd.replace(" /etc/", f" {root}/etc/")
                    .replace(" /usr/", f" {root}/usr/")
                    .replace("/usr/bin/rm", "rm")
                    .replace("/usr/bin/test", "test")
                )
                subprocess.run(rewritten, shell=True, check=True)
            for rel in targets:
                self.assertFalse((root_p / rel).exists(), f"{rel} survived live-cleanup")

    def test_live_session_lock_prevents_lockout_without_weakening_installed_lock(self):
        source = LOCK_BIN.read_text(encoding="utf-8")
        self.assertIn("[[ -d /run/archiso ]]", source)
        self.assertNotIn("DARKOS_ARCHISO_DIR", source)
        self.assertIn('exec /usr/bin/hyprlock "$@"', source)

        def run_case(live_exists: bool, username: str):
            with tempfile.TemporaryDirectory(prefix="darkos-lock-test-") as tmp:
                tmp_p = Path(tmp)
                archiso_dir = tmp_p / "archiso"
                if live_exists:
                    archiso_dir.mkdir()
                marker = tmp_p / "hyprlock.called"
                notify_log = tmp_p / "notify.called"
                stub_bin = tmp_p / "bin"
                stub_bin.mkdir()

                stub_hyprlock = tmp_p / "fake-hyprlock"
                stub_hyprlock.write_text(f"#!/usr/bin/env bash\ntouch {marker}\n", encoding="utf-8")
                stub_hyprlock.chmod(0o755)

                stub_id = stub_bin / "id"
                stub_id.write_text(f"#!/usr/bin/env bash\necho {username}\n", encoding="utf-8")
                stub_id.chmod(0o755)

                stub_notify = stub_bin / "notify-send"
                stub_notify.write_text(f'#!/usr/bin/env bash\nprintf "%s\\n" "$*" > {notify_log}\n', encoding="utf-8")
                stub_notify.chmod(0o755)

                patched = source.replace("/run/archiso", str(archiso_dir)).replace(
                    "/usr/bin/hyprlock", str(stub_hyprlock)
                )
                script = tmp_p / "darkos-lock"
                script.write_text(patched, encoding="utf-8")
                script.chmod(0o755)

                env = dict(os.environ)
                env["PATH"] = f"{stub_bin}:{env.get('PATH', '')}"
                env["WAYLAND_DISPLAY"] = "wayland-1"
                env["DARKOS_HYPRLOCK_RENDERER"] = "software"
                res = subprocess.run(["bash", str(script)], capture_output=True, text=True, env=env)
                return res, marker.exists(), notify_log.exists()

        # Live ISO as locked `darkos` account: must NOT lock out user.
        res, locked, notified = run_case(live_exists=True, username="darkos")
        self.assertEqual(res.returncode, 0)
        self.assertFalse(locked, "live darkos session must not invoke hyprlock")
        self.assertTrue(notified, "live darkos session should explain why lock was skipped")
        self.assertIn("locked for security", res.stderr)

        # Live ISO as another account (e.g., alice): must still lock.
        res, locked, _ = run_case(live_exists=True, username="alice")
        self.assertEqual(res.returncode, 0)
        self.assertTrue(locked, "non-darkos account must still invoke hyprlock")

        # Installed system (no /run/archiso): must always lock.
        for user in ("alice", "darkos"):
            res, locked, _ = run_case(live_exists=False, username=user)
            self.assertEqual(res.returncode, 0)
            self.assertTrue(locked, f"installed session for {user} must invoke hyprlock")

    def test_pkexec_operations_are_audited_and_blocked_on_live_iso(self):
        # Inventory guard: fail if a new un-audited pkexec callsite appears.
        allowed_pkexec_files = {
            "airootfs/usr/local/bin/darkos-settings.py",
            "airootfs/usr/local/bin/darkos_shell/mirror_card.py",
            "airootfs/usr/local/bin/darkos_shell/updates.py",
        }
        found_pkexec = set()
        for py_file in (ROOT / "airootfs/usr/local/bin").rglob("*.py"):
            rel = py_file.relative_to(ROOT).as_posix()
            text = py_file.read_text(encoding="utf-8")
            if re.search(r'["\']pkexec["\']', text):
                found_pkexec.add(rel)
        self.assertEqual(found_pkexec, allowed_pkexec_files)

        # Ensure no passwordless polkit rules exist in airootfs/etc/polkit-1.
        polkit_dir = ROOT / "airootfs/etc/polkit-1"
        if polkit_dir.exists():
            self.assertEqual(list(polkit_dir.rglob("*.rules")), [])

        # Updates backend refuses restore-point creation and pacman -Syu on live ISO.
        called = []
        def fail_if_called(*args, **kwargs):
            called.append(args)
            raise AssertionError(f"unexpected privileged call on live ISO: {args}")

        status, detail = darkos_updates.create_restore_point(run=fail_if_called, is_live=True)
        self.assertEqual(status, "skipped")
        self.assertIn("Live ISO", detail)
        res = darkos_updates.run_safety_update(run=fail_if_called, is_live=True)
        self.assertFalse(res["ok"])
        self.assertEqual(res["stage"], "live-check")
        self.assertEqual(called, [])

        # Settings updates handlers defensively reject live ISO before spawning subprocesses.
        settings_src = SETTINGS_PY.read_text(encoding="utf-8")
        for fn in ("def _check_updates(", "def _install_updates("):
            start = settings_src.index(fn)
            body = settings_src[start:start + 320]
            self.assertIn('os.path.exists("/run/archiso")', body)
        self.assertIn("MirrorCard(live=live)", settings_src)

        # Mirrors backend refuses unprivileged restore/rank when not root.
        with self.assertRaises(darkos_mirrors.MirrorError):
            darkos_mirrors.restore(euid=lambda: 1000)
        with self.assertRaises(darkos_mirrors.MirrorError):
            darkos_mirrors.rank([], 5, euid=lambda: 1000)

    def test_hardware_audit_has_no_stale_ui_rules_reference(self):
        text = HW_AUDIT.read_text(encoding="utf-8")
        self.assertNotIn("ui-rules.md", text)
        self.assertIn("docs/MASTER-PLAN.md", text)
        self.assertIn("docs/STATUS.md", text)


class SandboxLauncherTests(unittest.TestCase):
    def test_build_bwrap_args_binds_etc_and_isolates_network_and_home(self):
        with tempfile.TemporaryDirectory() as rt:
            with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": rt, "HOME": "/fake/calc-home"}):
                args = sandbox.build_bwrap_args(sandbox.PROFILES["calculator"])
        self.assertIn("--unshare-net", args)
        self.assertIn("--die-with-parent", args)
        self.assertIn("/etc", args)
        self.assertIn("--tmpfs", args)
        self.assertNotIn("/fake/calc-home", args)

        # Reader profile gets read-only HOME, never --bind HOME
        with tempfile.TemporaryDirectory() as rt:
            with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": rt, "HOME": "/fake/home"}):
                args = sandbox.build_bwrap_args(sandbox.PROFILES["reader"])
        idx = args.index("/fake/home")
        self.assertEqual(args[idx - 1], "--ro-bind")

    def test_missing_bwrap_fails_gracefully_with_127(self):
        stderr = io.StringIO()
        with mock.patch.object(sys, "argv", ["darkos-sandbox-launch.py", "calculator", "--", "/bin/true"]), \
             mock.patch.object(sandbox.shutil, "which", return_value=None), \
             redirect_stderr(stderr):
            code = sandbox.main()
        self.assertEqual(code, 127)
        self.assertIn("bubblewrap", stderr.getvalue())

    def test_coverage_report_is_truthful_for_shipped_desktop_files(self):
        report = sandbox.coverage_report(ROOT / "airootfs/usr/share/applications")
        self.assertEqual(report["profile_count"], 5)
        # No pilot .desktop file is silently claimed as wired until Wayland-verified.
        self.assertEqual(report["wired_count"], 0)
        self.assertEqual(len(report["unwired"]), 5)


if __name__ == "__main__":
    sys.exit(unittest.main(verbosity=1))
