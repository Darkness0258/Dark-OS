#!/usr/bin/env python3
"""Tests for hardware detection (darkos_shell/hardware.py), repeatable CSV
performance benchmark (darkos-perf-bench.py), zram config, and base-image diet.

Pure Python, stdlib only.
"""
import csv
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HW_PY = ROOT / "airootfs/usr/local/bin/darkos_shell/hardware.py"
BENCH_PY = ROOT / "airootfs/usr/local/bin/darkos-perf-bench.py"
ZRAM_CONF = ROOT / "airootfs/etc/systemd/zram-generator.conf"
PKGS = ROOT / "packages.x86_64"

_hw_spec = importlib.util.spec_from_file_location("darkos_hardware", HW_PY)
hardware = importlib.util.module_from_spec(_hw_spec)
sys.modules["darkos_hardware"] = hardware
_hw_spec.loader.exec_module(hardware)

_bench_spec = importlib.util.spec_from_file_location("darkos_perf_bench", BENCH_PY)
bench = importlib.util.module_from_spec(_bench_spec)
sys.modules["darkos_perf_bench"] = bench
_bench_spec.loader.exec_module(bench)


class HardwareDetectionTests(unittest.TestCase):
    def test_parses_hybrid_intel_hd530_and_nvidia_940mx_safely(self):
        lspci = """\
00:02.0 VGA compatible controller [0300]: Intel Corporation HD Graphics 530 [8086:191b] (rev 06)
\tSubsystem: Dell Device [1028:06e0]
\tKernel driver in use: i915
02:00.0 3D controller [0302]: NVIDIA Corporation GM108M [GeForce 940MX] [10de:134d] (rev a2)
\tKernel driver in use: nouveau
"""
        gpus = hardware.parse_lspci_gpus(lspci)
        self.assertEqual(len(gpus), 2)
        self.assertEqual(gpus[0].generation, "intel")
        self.assertEqual(gpus[1].generation, "nvidia-legacy")

        rec = hardware.recommend_drivers(gpus, "none")
        self.assertNotIn("nvidia-open-dkms", rec.packages)
        self.assertIn("nouveau", rec.summary.lower())
        self.assertIn("580xx", rec.safety_note)
        self.assertIn("AQ_DRM_DEVICES", rec.hybrid_hint)

    def test_turing_plus_recommends_optional_nvidia_open(self):
        gpus = hardware.parse_lspci_gpus(
            "01:00.0 VGA compatible controller [0300]: NVIDIA Corporation AD107 [GeForce RTX 4060] [10de:28e0]\n"
            "\tKernel driver in use: nouveau\n"
        )
        rec = hardware.recommend_drivers(gpus, "none")
        self.assertEqual(gpus[0].generation, "nvidia-turing+")
        self.assertIn("nvidia-open-dkms", rec.packages)

    def test_vm_never_recommends_proprietary_gpu_drivers(self):
        gpus = hardware.parse_lspci_gpus(
            "00:0f.0 VGA compatible controller [0300]: VMware SVGA II Adapter [15ad:0405]\n"
            "\tKernel driver in use: vmwgfx\n"
        )
        rec = hardware.recommend_drivers(gpus, "vmware")
        self.assertEqual(rec.packages, ())
        self.assertIn("virtual machine", rec.summary.lower())

    def test_waydroid_readiness_lists_exact_blockers(self):
        with tempfile.TemporaryDirectory() as fake_dev:
            st = hardware.check_waydroid_support(env={}, dev_root=Path(fake_dev), renderer="llvmpipe (LLVM)")
            self.assertFalse(st.supported)
            joined = " ".join(st.reasons)
            self.assertIn("Wayland", joined)
            self.assertIn("binder", joined)
            self.assertIn("Software GL", joined)

            (Path(fake_dev) / "binderfs").mkdir()
            ok = hardware.check_waydroid_support(
                env={"WAYLAND_DISPLAY": "wayland-1"},
                dev_root=Path(fake_dev),
                renderer="Mesa Intel(R) HD Graphics 530",
            )
            self.assertTrue(ok.supported)
            self.assertEqual(ok.reasons, ())

    def test_gather_report_uses_real_sysfs_structure_with_no_fabrication(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            proc = root / "proc"
            sysd = root / "sys"
            dev = root / "dev"
            (proc).mkdir()
            (sysd / "firmware/efi").mkdir(parents=True)
            (sysd / "class/power_supply/BAT0").mkdir(parents=True)
            (sysd / "class/thermal/thermal_zone0").mkdir(parents=True)
            dev.mkdir()

            (proc / "cpuinfo").write_text("model name\t: Intel Core i5-6440HQ\n")
            (proc / "meminfo").write_text("MemTotal: 16384000 kB\nMemAvailable: 12288000 kB\nSwapTotal: 4096000 kB\n")
            (sysd / "class/power_supply/BAT0/type").write_text("Battery\n")
            (sysd / "class/power_supply/BAT0/capacity").write_text("82\n")
            (sysd / "class/power_supply/BAT0/status").write_text("Discharging\n")
            (sysd / "class/power_supply/BAT0/energy_full").write_text("40000\n")
            (sysd / "class/power_supply/BAT0/energy_full_design").write_text("50000\n")
            (sysd / "class/thermal/thermal_zone0/type").write_text("x86_pkg_temp\n")
            (sysd / "class/thermal/thermal_zone0/temp").write_text("51000\n")

            def stub_run(argv, timeout=3.0):
                if argv == ["systemd-detect-virt"]:
                    return 1, ""
                if argv == ["glxinfo", "-B"]:
                    return 0, "OpenGL renderer string: Mesa Intel(R) HD Graphics 530"
                return 127, ""

            rep = hardware.gather_hardware_report(
                run=stub_run, proc_root=proc, sys_root=sysd, dev_root=dev, env={"WAYLAND_DISPLAY": "wayland-1"}
            )
            self.assertEqual(rep.firmware_mode, "UEFI")
            self.assertEqual(rep.cpu_model, "Intel Core i5-6440HQ")
            self.assertIn("health 80%", rep.batteries[0])
            self.assertIn("51.0 C", rep.thermals[0])
            text = hardware.render_text_report(rep)
            self.assertIn("Unavailable", text)  # missing lspci/lsblk/audio honestly reported


class PerfBenchAndBaseDietTests(unittest.TestCase):
    def test_perf_bench_computes_cpu_and_median_summary(self):
        prev = {("darkos-shell.py", 123): (100, 51200)}
        curr = {("darkos-shell.py", 123): (150, 53248)}
        rows = bench.compute_rows(prev, curr, 2.0, 2.0, "idle-lite", "2026-12-26T00:00:00Z", 16000000, 12000000, 100)
        self.assertEqual(rows[0]["cpu_pct"], "25.00")
        summary = bench.summarize(rows)
        self.assertEqual(summary["darkos-shell.py"]["median_cpu_pct"], 25.0)
        self.assertEqual(summary["darkos-shell.py"]["median_rss_mb"], 52.0)

        with tempfile.TemporaryDirectory() as tmp:
            out_csv = Path(tmp) / "smoke.csv"
            rc = bench.main(["--once", "--label", "smoke", "--out", str(out_csv)])
            self.assertEqual(rc, 0)
            self.assertTrue(out_csv.is_file())
            with out_csv.open(encoding="utf-8") as fh:
                reader = csv.DictReader(fh)
                self.assertEqual(tuple(reader.fieldnames), bench.CSV_FIELDS)

    def test_base_safety_nets_present_and_opt_in_bloat_removed(self):
        pkgs = {
            line.strip()
            for line in PKGS.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")
        }
        for needed in (
            "linux-lts", "linux-lts-headers", "zram-generator", "fwupd",
            "cups", "cups-filters", "xdg-desktop-portal-gtk", "gnome-keyring",
            "snapper", "snap-pac", "grub-btrfs", "pciutils", "smartmontools",
        ):
            self.assertIn(needed, pkgs, f"missing base safety-net package: {needed}")
        for moved in (
            "steam", "lutris", "wine", "wine-gecko", "wine-mono", "winetricks",
            "waydroid", "geary", "kooha", "lib32-vulkan-intel",
            "lib32-vulkan-radeon", "lib32-vulkan-nouveau", "lib32-nvidia-utils",
        ):
            self.assertNotIn(moved, pkgs, f"opt-in package should live in Store packs, not base ISO: {moved}")

    def test_zram_generator_config_present(self):
        text = ZRAM_CONF.read_text(encoding="utf-8")
        self.assertIn("[zram0]", text)
        self.assertIn("compression-algorithm = zstd", text)


if __name__ == "__main__":
    sys.exit(unittest.main(verbosity=1))
