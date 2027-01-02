#!/usr/bin/env python3
"""Tests for darkos-dashboard.py (off-main-thread /proc sampling, no blocking ps)."""
import ast
import importlib.util
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
DASHBOARD_PY = ROOT / "airootfs/usr/local/bin/darkos-dashboard.py"
BIN = ROOT / "airootfs/usr/local/bin"


class DashboardStaticAndLogicTests(unittest.TestCase):
    def test_dashboard_does_not_call_subprocess_or_ps(self):
        text = DASHBOARD_PY.read_text(encoding="utf-8")
        tree = ast.parse(text)
        imported = {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
        imported |= {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        self.assertNotIn("subprocess", imported, "Dashboard must read /proc instead of spawning ps")
        self.assertNotIn("ps", [c.value for c in ast.walk(tree) if isinstance(c, ast.Constant) and isinstance(c.value, str)])

    def test_dashboard_pauses_polling_on_unmap_and_uses_worker_thread(self):
        text = DASHBOARD_PY.read_text(encoding="utf-8")
        self.assertIn('self.connect("map", self._on_map)', text)
        self.assertIn('self.connect("unmap", self._on_unmap)', text)
        self.assertIn('self.connect("destroy", self._on_destroy)', text)
        self.assertIn("threading.Thread(", text)
        self.assertIn("GLib.idle_add(self._apply_sample", text)
        self.assertIn('add_class(self.proc_list, "darkos-list")', text)

    def test_top_processes_ranking_and_collect_sample(self):
        sys.path.insert(0, str(BIN))
        # Load pure helper functions without requiring GTK display
        source = DASHBOARD_PY.read_text(encoding="utf-8")
        spec_mod = importlib.util.spec_from_file_location("procinfo_for_dash", BIN / "darkos_shell/procinfo.py")
        procinfo = importlib.util.module_from_spec(spec_mod)
        spec_mod.loader.exec_module(procinfo)
        start = source.index("def human_size(")
        end = source.index("class DashboardWindow")
        ns = {"shutil": __import__("shutil"), "human_bytes": procinfo.human_bytes}
        exec(source[start:end], ns)

        fake_snap = SimpleNamespace(
            cpu_percent=42.5,
            mem_total=1000,
            mem_used=600,
            procs=[
                SimpleNamespace(pid=10, name="small", cpu=1.0, rss=100),
                SimpleNamespace(pid=20, name="big", cpu=2.0, rss=500),
                SimpleNamespace(pid=30, name="mid", cpu=3.0, rss=250),
            ],
        )
        rows = ns["top_processes_from_snapshot"](fake_snap, limit=2)
        self.assertEqual([r[0] for r in rows], ["20", "30"])
        self.assertEqual(rows[0][1], "big")
        self.assertEqual(rows[0][2], "50.0")

        sample = ns["collect_sample"](SimpleNamespace(sample=lambda: fake_snap), disk_path="/", limit=2)
        self.assertEqual(sample["cpu_percent"], 42.5)
        self.assertEqual(sample["mem_used"], 600)
        self.assertEqual(len(sample["top_procs"]), 2)


if __name__ == "__main__":
    sys.exit(unittest.main(verbosity=1))
