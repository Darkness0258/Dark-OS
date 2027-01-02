#!/usr/bin/env python3
"""Dark-OS repeatable performance benchmark logger (stdlib only, no GTK).

Samples CPU% and RSS memory for key desktop processes from /proc at a fixed
interval, writes CSV rows, and prints median summary statistics alongside
environment metadata (Hyprland version, virtualization status, GL renderer,
and active effects profile).

Usage:
    darkos-perf-bench.py --duration 60 --interval 1 --label idle-lite --out perf.csv
    darkos-perf-bench.py --once --out smoke.csv
"""
from __future__ import annotations

import argparse
import csv
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

TARGET_PROCESSES = (
    "Hyprland",
    "darkos-shell.py",
    "darkos-shell",
    "swaybg",
    "waybar",
    "mako",
    "clamd",
    "darkos-protect.py",
    "darkos-netwatch.py",
    "darkos-power-watch.py",
)

CSV_FIELDS = (
    "timestamp",
    "elapsed_s",
    "label",
    "process",
    "pid",
    "cpu_pct",
    "rss_kb",
    "mem_total_kb",
    "mem_avail_kb",
)


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _read_meminfo(proc_root: Path = Path("/proc")) -> tuple[int, int]:
    total_kb = 0
    avail_kb = 0
    for line in _read_text(proc_root / "meminfo").splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        if parts[0] == "MemTotal:":
            total_kb = int(parts[1])
        elif parts[0] == "MemAvailable:":
            avail_kb = int(parts[1])
    return total_kb, avail_kb


def _parse_proc_stat(stat_text: str) -> tuple[str, int, int] | None:
    """Return (comm, total_ticks, rss_pages) from /proc/<pid>/stat."""
    try:
        left = stat_text.index("(")
        right = stat_text.rindex(")")
        comm = stat_text[left + 1 : right]
        fields = stat_text[right + 2 :].split()
        utime = int(fields[11])
        stime = int(fields[12])
        rss_pages = int(fields[21])
        return comm, utime + stime, rss_pages
    except (ValueError, IndexError):
        return None


def _friendly_name(comm: str, cmdline_bytes: bytes) -> str:
    if comm.startswith("python") or comm in ("sh", "bash"):
        argv = [part.decode("utf-8", "replace") for part in cmdline_bytes.split(b"\0") if part]
        for arg in argv[1:]:
            if arg and not arg.startswith("-"):
                return os.path.basename(arg)
    return comm


def sample_processes(
    targets: tuple[str, ...] = TARGET_PROCESSES,
    proc_root: Path = Path("/proc"),
    page_size: int | None = None,
) -> dict[tuple[str, int], tuple[int, int]]:
    """Return {(name, pid): (cpu_ticks, rss_kb)} for matching processes."""
    if page_size is None:
        page_size = os.sysconf("SC_PAGE_SIZE") if hasattr(os, "sysconf") else 4096
    page_kb = max(1, page_size // 1024)
    target_set = set(targets)
    found: dict[tuple[str, int], tuple[int, int]] = {}
    try:
        entries = list(proc_root.iterdir())
    except OSError:
        return found
    for entry in entries:
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        parsed = _parse_proc_stat(_read_text(entry / "stat"))
        if parsed is None:
            continue
        comm, ticks, rss_pages = parsed
        try:
            cmdline = (entry / "cmdline").read_bytes()
        except OSError:
            cmdline = b""
        name = _friendly_name(comm, cmdline)
        matched = name if name in target_set else (comm if comm in target_set else None)
        if matched is not None:
            found[(matched, pid)] = (ticks, rss_pages * page_kb)
    return found


def compute_rows(
    prev: dict[tuple[str, int], tuple[int, int]],
    curr: dict[tuple[str, int], tuple[int, int]],
    elapsed_delta: float,
    elapsed_total: float,
    label: str,
    timestamp: str,
    mem_total_kb: int,
    mem_avail_kb: int,
    clk_tck: int = 100,
) -> list[dict]:
    rows = []
    for (name, pid), (ticks, rss_kb) in sorted(curr.items()):
        prev_entry = prev.get((name, pid))
        if prev_entry is not None and elapsed_delta > 0 and clk_tck > 0:
            cpu_pct = max(0.0, (ticks - prev_entry[0]) / clk_tck / elapsed_delta * 100.0)
        else:
            cpu_pct = 0.0
        rows.append(
            {
                "timestamp": timestamp,
                "elapsed_s": f"{elapsed_total:.2f}",
                "label": label,
                "process": name,
                "pid": pid,
                "cpu_pct": f"{cpu_pct:.2f}",
                "rss_kb": rss_kb,
                "mem_total_kb": mem_total_kb,
                "mem_avail_kb": mem_avail_kb,
            }
        )
    return rows


def summarize(rows: list[dict]) -> dict[str, dict[str, float]]:
    """Compute median CPU% and RSS (KB) per process name across samples."""
    by_proc: dict[str, tuple[list[float], list[int]]] = {}
    for row in rows:
        name = str(row["process"])
        cpus, rsss = by_proc.setdefault(name, ([], []))
        cpus.append(float(row["cpu_pct"]))
        rsss.append(int(row["rss_kb"]))
    return {
        name: {
            "samples": len(cpus),
            "median_cpu_pct": round(statistics.median(cpus), 2),
            "median_rss_mb": round(statistics.median(rsss) / 1024.0, 2),
        }
        for name, (cpus, rsss) in sorted(by_proc.items())
    }


def _cmd_line(argv: list[str], timeout: float = 3.0) -> str:
    try:
        done = subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=timeout)
        return (done.stdout or done.stderr or "").strip().splitlines()[0] if (done.stdout or done.stderr) else ""
    except (OSError, subprocess.SubprocessError):
        return "unavailable"


def collect_environment() -> dict[str, str]:
    effects_file = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "hypr/conf.d/perf-auto.lua"
    effects_header = _read_text(effects_file).splitlines()[0] if effects_file.is_file() else "unknown"
    return {
        "hyprctl_version": _cmd_line(["hyprctl", "version"]),
        "virt": _cmd_line(["systemd-detect-virt"]),
        "gl_renderer": _cmd_line(["glxinfo", "-B"]),
        "effects_profile": effects_header,
        "software_gl": os.environ.get("LIBGL_ALWAYS_SOFTWARE", "unset"),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dark-OS repeatable performance CSV logger")
    parser.add_argument("--duration", type=float, default=60.0, help="Total seconds to sample (default: 60)")
    parser.add_argument("--interval", type=float, default=1.0, help="Seconds between samples (default: 1)")
    parser.add_argument("--label", default="baseline", help="Label written into every CSV row")
    parser.add_argument("--out", required=True, help="Output CSV file path")
    parser.add_argument("--once", action="store_true", help="Take a single sample and exit")
    args = parser.parse_args(argv)

    interval = max(0.2, args.interval)
    duration = 0.0 if args.once else max(interval, args.duration)
    clk_tck = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []

    start = time.monotonic()
    prev_t = start
    prev = sample_processes()
    mem_total, mem_avail = _read_meminfo()
    ts = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    rows.extend(compute_rows({}, prev, 0.0, 0.0, args.label, ts, mem_total, mem_avail, clk_tck))

    while not args.once:
        now = time.monotonic()
        if now - start >= duration:
            break
        time.sleep(min(interval, max(0.05, duration - (now - start))))
        t = time.monotonic()
        curr = sample_processes()
        mem_total, mem_avail = _read_meminfo()
        ts = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        rows.extend(compute_rows(prev, curr, t - prev_t, t - start, args.label, ts, mem_total, mem_avail, clk_tck))
        prev, prev_t = curr, t

    with out_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    env = collect_environment()
    print(f"Wrote {len(rows)} row(s) to {out_path}")
    for key, val in env.items():
        print(f"  {key}: {val}")
    summary = summarize(rows)
    if summary:
        print("Median summary:")
        for name, stats in summary.items():
            print(f"  {name:24s} cpu={stats['median_cpu_pct']:6.2f}%  rss={stats['median_rss_mb']:7.2f} MB  (n={stats['samples']})")
    else:
        print("No tracked desktop processes matched.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
