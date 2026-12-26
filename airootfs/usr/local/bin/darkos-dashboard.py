#!/usr/bin/env python3
"""DarkOS Dashboard — live CPU/memory/disk overview + top processes by memory.

All sampling runs on a background worker thread directly from /proc (via
darkos_shell.procinfo.Sampler) and hands snapshots back to the GTK main thread
with GLib.idle_add. No blocking `ps` subprocess ever runs on the main thread,
callbacks after close are ignored, and polling pauses while the window is
unmapped/hidden.
"""
import os
import shutil
import sys
import threading

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from darkos_shell.app_kit import add_class, run_app  # noqa: E402
from darkos_shell.procinfo import Sampler, human_bytes  # noqa: E402

APP_ID = "org.darkos.Dashboard"
WM_CLASS = "darkos-dashboard"


def human_size(n):
    return human_bytes(n)


def top_processes_from_snapshot(snapshot, limit=8):
    """Return top `limit` processes by resident memory from a procinfo Snapshot."""
    mem_total = snapshot.mem_total or 0
    ordered = sorted(snapshot.procs, key=lambda p: (p.rss, p.cpu, -p.pid), reverse=True)[:limit]
    rows = []
    for proc in ordered:
        pct_mem = (100.0 * proc.rss / mem_total) if mem_total > 0 else 0.0
        rows.append((str(proc.pid), proc.name, f"{pct_mem:.1f}", human_size(proc.rss)))
    return rows


def collect_sample(sampler, disk_path="/", limit=8):
    """Pure worker function: sample /proc and disk usage without touching GTK."""
    snapshot = sampler.sample()
    try:
        usage = shutil.disk_usage(disk_path)
        disk = (usage.used, usage.total)
    except OSError:
        disk = None
    return {
        "cpu_percent": snapshot.cpu_percent,
        "mem_total": snapshot.mem_total,
        "mem_used": snapshot.mem_used,
        "disk": disk,
        "top_procs": top_processes_from_snapshot(snapshot, limit=limit),
    }


class DashboardWindow(Gtk.ApplicationWindow):
    def __init__(self, app, sampler=None, interval_seconds=2):
        super().__init__(application=app, title="Dashboard")
        self.set_default_size(560, 620)
        add_class(self, "app-window")

        self._sampler = sampler or Sampler()
        self._interval_seconds = interval_seconds
        self._timer_id = 0
        self._sampling = False
        self._closed = False
        self._generation = 0

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        box.set_border_width(20)

        box.pack_start(self._section_title("CPU"), False, False, 0)
        self.cpu_label = Gtk.Label(label="—%", xalign=0)
        self.cpu_bar = Gtk.LevelBar(min_value=0, max_value=100)
        box.pack_start(self.cpu_label, False, False, 0)
        box.pack_start(self.cpu_bar, False, False, 0)

        box.pack_start(self._section_title("Memory"), False, False, 0)
        self.mem_label = Gtk.Label(label="—", xalign=0)
        self.mem_bar = Gtk.LevelBar(min_value=0, max_value=100)
        box.pack_start(self.mem_label, False, False, 0)
        box.pack_start(self.mem_bar, False, False, 0)

        box.pack_start(self._section_title("Disk (/)"), False, False, 0)
        self.disk_label = Gtk.Label(label="—", xalign=0)
        self.disk_bar = Gtk.LevelBar(min_value=0, max_value=100)
        box.pack_start(self.disk_label, False, False, 0)
        box.pack_start(self.disk_bar, False, False, 0)

        box.pack_start(self._section_title("Top processes by memory"), False, False, 0)
        self.proc_list = Gtk.ListBox()
        self.proc_list.set_selection_mode(Gtk.SelectionMode.NONE)
        add_class(self.proc_list, "darkos-list")
        scroller = Gtk.ScrolledWindow()
        scroller.add(self.proc_list)
        box.pack_start(scroller, True, True, 0)

        self.add(box)
        self.connect("map", self._on_map)
        self.connect("unmap", self._on_unmap)
        self.connect("destroy", self._on_destroy)

    def _section_title(self, text):
        label = Gtk.Label(label=text, xalign=0)
        label.set_markup(f"<b>{GLib.markup_escape_text(text)}</b>")
        return label

    def _on_map(self, *_):
        if self._closed:
            return
        self._start_polling()

    def _on_unmap(self, *_):
        self._stop_polling()

    def _on_destroy(self, *_):
        self._closed = True
        self._generation += 1
        self._stop_polling()

    def _start_polling(self):
        if self._closed or self._timer_id:
            return
        self._tick()
        self._timer_id = GLib.timeout_add_seconds(self._interval_seconds, self._tick)

    def _stop_polling(self):
        if self._timer_id:
            GLib.source_remove(self._timer_id)
            self._timer_id = 0

    def _tick(self):
        if self._closed:
            self._timer_id = 0
            return False
        if self._sampling:
            return True
        self._sampling = True
        self._generation += 1
        generation = self._generation
        threading.Thread(
            target=self._sample_worker,
            args=(generation,),
            name="darkos-dashboard-sampler",
            daemon=True,
        ).start()
        return True

    def _sample_worker(self, generation):
        try:
            sample = collect_sample(self._sampler)
        except Exception:  # noqa: BLE001 - keep UI alive if /proc disappears mid-read
            sample = None
        GLib.idle_add(self._apply_sample, generation, sample)

    def _apply_sample(self, generation, sample):
        self._sampling = False
        if self._closed or generation != self._generation or sample is None:
            return False

        pct = sample["cpu_percent"]
        self.cpu_label.set_text(f"{pct:.0f}%")
        self.cpu_bar.set_value(pct)

        mem_total = sample["mem_total"]
        mem_used = sample["mem_used"]
        mem_pct = 0.0 if mem_total <= 0 else 100.0 * mem_used / mem_total
        self.mem_label.set_text(f"{human_size(mem_used)} of {human_size(mem_total)} ({mem_pct:.0f}%)")
        self.mem_bar.set_value(mem_pct)

        disk = sample["disk"]
        if disk is not None:
            used, total = disk
            disk_pct = 100.0 * used / total if total else 0.0
            self.disk_label.set_text(f"{human_size(used)} of {human_size(total)} ({disk_pct:.0f}%)")
            self.disk_bar.set_value(disk_pct)
        else:
            self.disk_label.set_text("Unavailable")

        for child in list(self.proc_list.get_children()):
            self.proc_list.remove(child)
        for pid, comm, pct_mem, rss in sample["top_procs"]:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            add_class(row, "sidebar-row")
            row.pack_start(Gtk.Label(label=comm, xalign=0), True, True, 0)
            row.pack_start(Gtk.Label(label=f"{rss} ({pct_mem}%)  pid {pid}"), False, False, 0)
            self.proc_list.add(row)
        self.proc_list.show_all()
        return False


def build_window(app):
    return DashboardWindow(app)


if __name__ == "__main__":
    run_app(APP_ID, WM_CLASS, build_window)
