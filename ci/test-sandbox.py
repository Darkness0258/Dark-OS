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
LIVE_CLEANUP = ROOT / "airootfs/etc/calamares/modules/shellprocess@live-cleanup.conf"
HW_AUDIT = ROOT / "ci/hardware-audit.sh"

_spec = importlib.util.spec_from_file_location("darkos_sandbox_launch", SANDBOX_PY)
sandbox = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sandbox)


class SecurityHardeningTests(unittest.TestCase):
    def test_installed_nftables_has_default_deny_and_no_unconditional_ssh(self):
        text = NFT_CONF.read_text(encoding="utf-8")
        self.assertRegex(text, r"policy\s+drop;")
        self.assertIsNone(re.search(r"^\s*tcp\s+dport\s+22\s+accept", text, re.M))

    def test_live_ssh_firewall_unit_is_live_only_and_cleaned_on_install(self):
        unit = LIVE_SSH_UNIT.read_text(encoding="utf-8")
        self.assertIn("ConditionPathExists=/run/archiso", unit)
        self.assertIn("tcp dport 22 accept", unit)
        cleanup = LIVE_CLEANUP.read_text(encoding="utf-8")
        self.assertIn("darkos-live-ssh-fw.service", cleanup)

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
