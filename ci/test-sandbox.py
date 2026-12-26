#!/usr/bin/env python3
"""Tests for firewall hardening (Issue #5), sandbox launcher (Issue #10),
and stale hardware-audit references (Issue #3). Pure Python, no GTK needed.
"""
import importlib.util
import io
import os
import re
import sys
import tempfile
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
SHADOW_FILE = ROOT / "airootfs/etc/shadow"
SUDOERS_LIVE = ROOT / "airootfs/etc/sudoers.d/darkos"
AUTOLOGIN_CONF = ROOT / "airootfs/etc/systemd/system/getty@tty1.service.d/autologin.conf"
TTY1_LOGIN = ROOT / "airootfs/usr/local/bin/darkos-tty1-login"
GREETD_CONF = ROOT / "airootfs/etc/greetd/config.toml"
HW_AUDIT = ROOT / "ci/hardware-audit.sh"

_spec = importlib.util.spec_from_file_location("darkos_sandbox_launch", SANDBOX_PY)
sandbox = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sandbox)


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

    def test_live_local_install_workflow_and_root_password_setup_preserved(self):
        sudoers = SUDOERS_LIVE.read_text(encoding="utf-8")
        self.assertIn("darkos ALL=(ALL:ALL) NOPASSWD: ALL", sudoers)
        self.assertTrue(AUTOLOGIN_CONF.is_file())
        tty_login = TTY1_LOGIN.read_text(encoding="utf-8")
        self.assertIn("/run/archiso", tty_login)
        self.assertIn("agetty --autologin darkos", tty_login)
        greetd = GREETD_CONF.read_text(encoding="utf-8")
        self.assertIn("[initial_session]", greetd)
        self.assertIn('user = "darkos"', greetd)
        users_conf = CALAMARES_USERS.read_text(encoding="utf-8")
        self.assertRegex(users_conf, r"(?m)^setRootPassword:\s*true\s*$")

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
