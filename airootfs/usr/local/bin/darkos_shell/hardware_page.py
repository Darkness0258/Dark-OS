"""Settings > Hardware page: factual system, GPU, driver-safety, and Waydroid report.

All detection runs on a worker thread (darkos_shell.hardware.gather_hardware_report)
so lspci/lsblk/glxinfo never block the GTK main thread.
"""
import threading

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from darkos_shell import hardware  # noqa: E402
from darkos_shell.app_kit import add_class  # noqa: E402


class HardwarePage(Gtk.Box):
    def __init__(self, gather=hardware.gather_hardware_report):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self._gather = gather
        self._closed = False
        self._loading = False
        self.connect("destroy", self._on_destroy)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        title = Gtk.Label(label="<b>Hardware compatibility</b>", xalign=0, use_markup=True)
        header.pack_start(title, True, True, 0)
        self.refresh_btn = Gtk.Button(label="Refresh")
        add_class(self.refresh_btn, "action-button")
        self.refresh_btn.connect("clicked", lambda *_: self.refresh())
        header.pack_end(self.refresh_btn, False, False, 0)
        self.pack_start(header, False, False, 0)

        self.status = Gtk.Label(label="Open this tab to inspect hardware.", xalign=0, wrap=True)
        add_class(self.status, "body-muted")
        self.pack_start(self.status, False, False, 0)

        self.report_view = Gtk.TextView(editable=False, cursor_visible=False, monospace=True)
        self.report_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        scroller = Gtk.ScrolledWindow()
        scroller.set_shadow_type(Gtk.ShadowType.IN)
        scroller.set_min_content_height(320)
        scroller.add(self.report_view)
        self.pack_start(scroller, True, True, 0)

    def _on_destroy(self, *_):
        self._closed = True

    def refresh(self):
        if self._closed or self._loading:
            return
        self._loading = True
        self.refresh_btn.set_sensitive(False)
        self.status.set_text("Inspecting hardware…")

        def worker():
            try:
                report = self._gather()
                text = hardware.render_text_report(report)
                err = None
            except Exception as exc:  # noqa: BLE001
                text = ""
                err = str(exc) or type(exc).__name__
            GLib.idle_add(self._apply, text, err)

        threading.Thread(target=worker, name="darkos-hardware-probe", daemon=True).start()

    def _apply(self, text, err):
        self._loading = False
        if self._closed:
            return False
        self.refresh_btn.set_sensitive(True)
        if err:
            self.status.set_text(f"Hardware probe failed: {err}")
            self.report_view.get_buffer().set_text("")
        else:
            self.status.set_text("Metrics come directly from /proc, /sys, and installed system tools.")
            self.report_view.get_buffer().set_text(text)
        return False
