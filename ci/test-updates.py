#!/usr/bin/env python3
"""Tests for the Update Center backend (darkos_shell/updates.py). Pure Python."""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
UPDATES_PY = ROOT / "airootfs/usr/local/bin/darkos_shell/updates.py"
spec = importlib.util.spec_from_file_location("darkos_updates", UPDATES_PY)
updates = importlib.util.module_from_spec(spec)
sys.modules["darkos_updates"] = updates
spec.loader.exec_module(updates)


class UpdatesBackendTests(unittest.TestCase):
    def test_groups_darkos_system_flatpak_and_firmware_updates(self):
        def stub_run(argv, timeout=30.0):
            if argv[0] == "findmnt":
                return 0, "btrfs rw,compress=zstd:1\n", ""
            if argv[0] == "checkupdates":
                return 0, "darkos-shell 0.1.0-1 -> 0.2.0-1\nlinux 7.3.10-1 -> 7.3.11-2\n", ""
            if argv[0] == "flatpak":
                return 0, "org.signal.Signal\t7.40.0\n", ""
            if argv[0] == "fwupdmgr":
                return 0, json.dumps({"Devices": [{"Name": "BIOS", "Version": "1.0", "Releases": [{"Version": "1.1"}]}]}), ""
            return 127, "", "not found"

        fake_usage = lambda _p: SimpleNamespace(free=10 * 1024**3)
        report = updates.check_all_updates(run=stub_run, is_live=False, disk_usage=fake_usage)
        grouped = report.grouped()
        self.assertEqual([i.name for i in grouped["darkos"]], ["darkos-shell"])
        self.assertEqual([i.name for i in grouped["system"]], ["linux"])
        self.assertEqual([i.name for i in grouped["flatpak"]], ["org.signal.Signal"])
        self.assertEqual([i.name for i in grouped["firmware"]], ["BIOS"])
        self.assertTrue(report.reboot_recommended)
        self.assertTrue(report.preflight.ok)

    def test_preflight_blocks_low_space_or_readonly_root(self):
        def ro_run(argv, timeout=30.0):
            return 0, "ext4 ro,relatime\n", ""

        res = updates.validate_environment(run=ro_run, disk_usage=lambda _p: SimpleNamespace(free=50 * 1024**2))
        self.assertFalse(res.ok)
        self.assertFalse(res.writable)
        self.assertGreaterEqual(len(res.issues), 2)

    def test_safety_update_sequence_refuses_live_and_records_history(self):
        live = updates.run_safety_update(is_live=True)
        self.assertFalse(live["ok"])
        self.assertEqual(live["stage"], "live-check")

        calls = []

        def stub_run(argv, timeout=30.0):
            calls.append(argv)
            if argv[0] == "findmnt":
                return 0, "btrfs rw\n", ""
            if argv[:3] == ["pkexec", "snapper", "-c"]:
                return 0, "42\n", ""
            if argv[:3] == ["pkexec", "pacman", "-Syu"]:
                return 0, "updated\n", ""
            if argv[:2] == ["flatpak", "update"]:
                return 127, "", "not installed"
            return 1, "", ""

        with tempfile.TemporaryDirectory() as tmp:
            hist = Path(tmp) / "history.json"
            result = updates.run_safety_update(
                reason="Test update",
                run=stub_run,
                is_live=False,
                disk_usage=lambda _p: SimpleNamespace(free=5 * 1024**3),
                history_file=hist,
            )
            self.assertTrue(result["ok"])
            self.assertEqual(result["snapshot_status"], "created")
            # Restore point MUST be attempted before pacman -Syu.
            snap_idx = next(i for i, c in enumerate(calls) if "snapper" in c)
            pac_idx = next(i for i, c in enumerate(calls) if "pacman" in c)
            self.assertLess(snap_idx, pac_idx)
            saved = updates.load_history(hist)
            self.assertEqual(len(saved), 1)
            self.assertTrue(saved[0]["ok"])

    def test_snapshot_deletion_protection_and_recovery_honesty(self):
        protected = updates.SnapshotInfo(id="0", source="snapper", created="now", description="current", protected=True)
        allowed = updates.SnapshotInfo(id="5", source="snapper", created="old", description="pre", protected=False)
        self.assertFalse(updates.can_delete_snapshot(protected)[0])
        self.assertTrue(updates.can_delete_snapshot(allowed)[0])
        text = updates.recovery_instructions()
        self.assertIn("NOT complete backups", text)
        self.assertIn("grub-btrfs", text)


if __name__ == "__main__":
    sys.exit(unittest.main(verbosity=1))
