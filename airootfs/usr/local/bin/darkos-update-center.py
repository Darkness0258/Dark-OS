#!/usr/bin/env python3
"""Dark-OS Update Center — grouped updates, pre-update safety checks,
restore points, and update history.

All package/snapshot commands run on worker threads and never block the GTK
main thread. A snapshot is explicitly labeled as a local restore point, never
as a complete backup.
"""
import os
import sys
import threading

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from darkos_shell import updates  # noqa: E402
from darkos_shell.app_kit import add_class, run_app  # noqa: E402

APP_ID = "org.darkos.UpdateCenter"
WM_CLASS = "darkos-update-center"


class UpdateCenterWindow(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Update Center")
        self.set_default_size(780, 580)
        add_class(self, "app-window")
        self._closed = False
        self._busy = False
        self.connect("destroy", self._on_destroy)

        notebook = Gtk.Notebook()
        add_class(notebook, "terminal-tabs")
        notebook.append_page(self._build_updates_tab(), Gtk.Label(label="Updates"))
        notebook.append_page(self._build_snapshots_tab(), Gtk.Label(label="Restore points"))
        notebook.append_page(self._build_history_tab(), Gtk.Label(label="History"))
        self.add(notebook)

        self._refresh_snapshots()
        self._refresh_history()

    def _on_destroy(self, *_):
        self._closed = True

    def _build_updates_tab(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_border_width(20)

        live = os.path.exists("/run/archiso")
        banner = (
            "Live ISO session: updates and persistent restore points are disabled until Dark-OS is installed."
            if live else
            "Pre-update sequence: validate filesystem & space, attempt a restore point, apply updates, record history."
        )
        note = Gtk.Label(label=banner, xalign=0, wrap=True)
        add_class(note, "body-muted")
        box.pack_start(note, False, False, 0)

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.check_btn = Gtk.Button(label="Check for updates")
        add_class(self.check_btn, "action-button")
        self.check_btn.connect("clicked", lambda *_: self._check_updates())
        self.update_btn = Gtk.Button(label="Create restore point & update")
        add_class(self.update_btn, "action-button")
        add_class(self.update_btn, "primary")
        self.update_btn.set_sensitive(False)
        self.update_btn.connect("clicked", lambda *_: self._run_update())
        if live:
            self.check_btn.set_sensitive(False)
        row.pack_start(self.check_btn, False, False, 0)
        row.pack_start(self.update_btn, False, False, 0)
        box.pack_start(row, False, False, 0)

        self.status_label = Gtk.Label(label="Not checked yet.", xalign=0, wrap=True)
        box.pack_start(self.status_label, False, False, 0)

        self.updates_view = Gtk.TextView(editable=False, cursor_visible=False, monospace=True)
        self.updates_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        scroller = Gtk.ScrolledWindow()
        scroller.set_shadow_type(Gtk.ShadowType.IN)
        scroller.add(self.updates_view)
        box.pack_start(scroller, True, True, 0)
        return box

    def _build_snapshots_tab(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_border_width(20)
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        header.pack_start(
            Gtk.Label(label="<b>Restore points (Btrfs snapshots)</b>", xalign=0, use_markup=True),
            True, True, 0,
        )
        refresh = Gtk.Button(label="Refresh")
        add_class(refresh, "action-button")
        refresh.connect("clicked", lambda *_: self._refresh_snapshots())
        header.pack_end(refresh, False, False, 0)
        guide_btn = Gtk.Button(label="Recovery guide")
        add_class(guide_btn, "action-button")
        guide_btn.connect("clicked", self._show_recovery_guide)
        header.pack_end(guide_btn, False, False, 0)
        box.pack_start(header, False, False, 0)

        caveat = Gtk.Label(
            label="Important: a snapshot is NOT a complete backup. Keep separate backups in the Backup app.",
            xalign=0, wrap=True,
        )
        add_class(caveat, "body-muted")
        box.pack_start(caveat, False, False, 0)

        self.snapshot_list = Gtk.ListBox()
        self.snapshot_list.set_selection_mode(Gtk.SelectionMode.NONE)
        add_class(self.snapshot_list, "darkos-list")
        scroller = Gtk.ScrolledWindow()
        scroller.add(self.snapshot_list)
        box.pack_start(scroller, True, True, 0)
        self.snapshot_status = Gtk.Label(label="", xalign=0, wrap=True)
        box.pack_start(self.snapshot_status, False, False, 0)
        return box

    def _build_history_tab(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_border_width(20)
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        header.pack_start(Gtk.Label(label="<b>Update history</b>", xalign=0, use_markup=True), True, True, 0)
        refresh = Gtk.Button(label="Refresh")
        add_class(refresh, "action-button")
        refresh.connect("clicked", lambda *_: self._refresh_history())
        header.pack_end(refresh, False, False, 0)
        box.pack_start(header, False, False, 0)

        self.history_list = Gtk.ListBox()
        self.history_list.set_selection_mode(Gtk.SelectionMode.NONE)
        add_class(self.history_list, "darkos-list")
        scroller = Gtk.ScrolledWindow()
        scroller.add(self.history_list)
        box.pack_start(scroller, True, True, 0)
        return box

    def _check_updates(self):
        if self._busy:
            return
        self._busy = True
        self.check_btn.set_sensitive(False)
        self.update_btn.set_sensitive(False)
        self.status_label.set_text("Checking repositories, Flatpak, and firmware…")

        def worker():
            report = updates.check_all_updates()
            GLib.idle_add(self._on_checked, report)

        threading.Thread(target=worker, name="darkos-update-check", daemon=True).start()

    def _on_checked(self, report):
        self._busy = False
        if self._closed:
            return False
        self.check_btn.set_sensitive(not report.live_iso)
        grouped = report.grouped()
        lines = [
            f"Filesystem: {report.preflight.filesystem} "
            f"({'rw' if report.preflight.writable else 'ro'}), "
            f"free on /: {report.preflight.root_free_bytes // (1024 * 1024)} MiB",
        ]
        if report.preflight.issues:
            lines.append("Preflight warnings: " + " ".join(report.preflight.issues))
        for key, label in (("darkos", "Dark-OS packages"), ("system", "System packages"),
                           ("flatpak", "Flatpak apps"), ("firmware", "Firmware")):
            rows = grouped.get(key) or []
            lines.append(f"\n== {label} ({len(rows)}) ==")
            if not rows:
                lines.append("  None reported.")
            for item in rows:
                lines.append(f"  {item.name}: {item.old_version} -> {item.new_version}")
        if report.errors:
            lines.append("\n== Unavailable checks ==")
            for err in report.errors:
                lines.append(f"  {err}")
        if report.reboot_recommended:
            lines.append("\nReboot recommended after applying these updates.")
        self.updates_view.get_buffer().set_text("\n".join(lines))
        count = len(report.items)
        self.status_label.set_text(
            f"{count} pending update(s)." if count else "No updates reported (check unavailable lines below if offline)."
        )
        self.update_btn.set_sensitive(not report.live_iso and report.preflight.ok and count > 0)
        return False

    def _run_update(self):
        if self._busy:
            return
        self._busy = True
        self.check_btn.set_sensitive(False)
        self.update_btn.set_sensitive(False)
        self.status_label.set_text("Running pre-update safety sequence… authenticate if prompted.")

        def worker():
            result = updates.run_safety_update()
            GLib.idle_add(self._on_updated, result)

        threading.Thread(target=worker, name="darkos-update-apply", daemon=True).start()

    def _on_updated(self, result):
        self._busy = False
        if self._closed:
            return False
        self.check_btn.set_sensitive(True)
        self.status_label.set_text(result.get("message", "Finished."))
        body = (
            f"Restore point: {result.get('snapshot_status', 'unknown')} — {result.get('snapshot_detail', '')}\n\n"
            + result.get("log", "")
        )
        self.updates_view.get_buffer().set_text(body.strip())
        self._refresh_snapshots()
        self._refresh_history()
        return False

    def _refresh_snapshots(self):
        def worker():
            snaps, err = updates.list_snapshots()
            GLib.idle_add(self._apply_snapshots, snaps, err)

        threading.Thread(target=worker, name="darkos-snap-list", daemon=True).start()

    def _apply_snapshots(self, snaps, err):
        if self._closed:
            return False
        for child in list(self.snapshot_list.get_children()):
            self.snapshot_list.remove(child)
        if err and not snaps:
            self.snapshot_status.set_text(err)
            self.snapshot_list.add(Gtk.Label(label="No snapshots available.", xalign=0))
        else:
            self.snapshot_status.set_text(f"{len(snaps)} snapshot(s) found.")
            for snap in snaps:
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                add_class(row, "sidebar-row")
                tag = " [protected]" if snap.protected else ""
                row.pack_start(
                    Gtk.Label(label=f"{snap.id} ({snap.source}) — {snap.description}{tag}", xalign=0),
                    True, True, 0,
                )
                row.pack_end(Gtk.Label(label=snap.created, xalign=1), False, False, 0)
                self.snapshot_list.add(row)
        self.snapshot_list.show_all()
        return False

    def _show_recovery_guide(self, *_):
        dialog = Gtk.MessageDialog(
            transient_for=self,
            modal=True,
            message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.OK,
            text="System recovery instructions",
            secondary_text=updates.recovery_instructions(),
        )
        dialog.run()
        dialog.destroy()

    def _refresh_history(self):
        for child in list(self.history_list.get_children()):
            self.history_list.remove(child)
        entries = updates.load_history()
        if not entries:
            self.history_list.add(Gtk.Label(label="No update history recorded yet.", xalign=0))
        else:
            for raw in entries:
                row_data = updates.format_history_row(raw)
                line = f"{row_data['timestamp']}  [{row_data['status']}]  snapshot={row_data['snapshot']}  —  {row_data['summary']}"
                self.history_list.add(Gtk.Label(label=line, xalign=0, wrap=True))
        self.history_list.show_all()


def build_window(app):
    return UpdateCenterWindow(app)


if __name__ == "__main__":
    run_app(APP_ID, WM_CLASS, build_window)
