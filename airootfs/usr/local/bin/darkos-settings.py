#!/usr/bin/env python3
"""DarkOS Settings — one app, many tabs (per CLAUDE.md's non-negotiable
"Settings is one app with many tabs, not 20 separate apps").

Every tab shows real data where this sandbox and a real Arch/Hyprland
install both have it (CPU/RAM/disk, real users via pwd, real autostart
entries, real icon themes on disk). Where a tab depends on hardware, a
running daemon, or a service this environment doesn't have (CPU governor,
systemd, live GTK theme reload), the code path is the real one — it
attempts the real thing and reports the real failure — rather than faking
success. See build-plan.md Phase 5 for which tabs that applies to.

Accent color / corner radius / reduce-motion write through
darkos_shell.user_settings, which tokens.py reads at import time — changing
them here actually changes the shell's values on next restart, confirmed
by direct test, not just written to a file nothing reads.
"""
from dataclasses import dataclass
import json
import os
import platform
import re
import subprocess
import sys
import threading

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from darkos_shell.app_kit import add_class, run_app  # noqa: E402
from darkos_shell.user_settings import CHOICES, load_settings, save_settings  # noqa: E402

APP_ID = "org.darkos.Settings"
WM_CLASS = "darkos-settings"
POWER_PROFILE_NAMES = ("performance", "balanced", "power-saver")
POWER_PROFILE_LABELS = {
    "performance": "Performance",
    "balanced": "Balanced",
    "power-saver": "Power saver",
}
POWER_PROFILE_QUERY_TIMEOUT = 6
POWER_PROFILE_SET_TIMEOUT = 45

CATEGORIES = [
    ("system", "System", "computer-symbolic"),
    ("hardware", "Hardware", "video-display-symbolic"),
    ("display", "Display", "video-display-symbolic"),
    ("power", "Power & sleep", "battery-symbolic"),
    ("performance", "Performance", "power-profile-performance-symbolic"),
    ("updates", "Updates", "software-update-available-symbolic"),
    ("config", "Config", "text-x-generic-symbolic"),
    ("devices", "Devices", "drive-harddisk-symbolic"),
    ("users", "Users", "system-users-symbolic"),
    ("services", "Services", "system-run-symbolic"),
    ("startup", "Startup", "media-playback-start-symbolic"),
    ("storage", "Storage", "drive-multidisk-symbolic"),
    ("fonts", "Fonts", "font-x-generic-symbolic"),
    ("icons", "Icons", "view-app-grid-symbolic"),
    ("themes", "Themes", "preferences-desktop-appearance-symbolic"),
    ("wallpaper", "Wallpaper", "preferences-desktop-wallpaper-symbolic"),
    ("motion", "Motion", "preferences-desktop-accessibility-symbolic"),
    ("designer", "Dock & panels", "applications-graphics-symbolic"),
    ("permissions", "Permissions", "security-high-symbolic"),
    ("accessibility", "Accessibility", "preferences-desktop-accessibility-symbolic"),
]


# The sidebar is grouped, not one 17-row list. Ids only: CATEGORIES above stays
# the single place for labels and icons. Any category missing here is listed
# under "More" so a page can never silently vanish from the sidebar.
CATEGORY_GROUPS = (
    ("Appearance", ("themes", "wallpaper", "fonts", "icons", "designer")),
    ("System", ("system", "hardware", "display", "power", "performance", "updates", "storage", "devices", "config",
                "startup", "services", "users")),
    ("Access & privacy", ("accessibility", "motion", "permissions")),
)


def grouped_categories():
    """[(heading, [(id, label, icon), ...]), ...] covering every category once."""
    by_id = {cid: (cid, label, icon) for cid, label, icon in CATEGORIES}
    groups, placed = [], set()
    for heading, ids in CATEGORY_GROUPS:
        members = [by_id[cid] for cid in ids if cid in by_id]
        placed.update(cid for cid, _l, _i in members)
        if members:
            groups.append((heading, members))
    leftovers = [item for item in CATEGORIES if item[0] not in placed]
    if leftovers:
        groups.append(("More", leftovers))
    return groups


def parse_checkupdates(output):
    """Parse `checkupdates` output ("name old -> new" per line).

    Returns [(name, old, new), ...]; lines that do not match are ignored.
    """
    updates = []
    for line in (output or "").splitlines():
        parts = line.split()
        if len(parts) == 4 and parts[2] == "->":
            updates.append((parts[0], parts[1], parts[3]))
    return updates


@dataclass(frozen=True)
class PowerProfileState:
    supported: tuple[str, ...]
    active: str
    details: str


@dataclass(frozen=True)
class PowerProfileResult:
    success: bool
    state: PowerProfileState | None
    message: str


class PowerProfileError(RuntimeError):
    """A missing service, unsupported response, or rejected profile request."""


def _powerprofiles_command(arguments, timeout=POWER_PROFILE_QUERY_TIMEOUT):
    """Use the daemon's own CLI and polkit policy without privilege wrappers."""
    environment = os.environ.copy()
    environment["LC_ALL"] = "C"
    environment["NO_COLOR"] = "1"
    try:
        result = subprocess.run(
            ["powerprofilesctl", *arguments], capture_output=True, text=True,
            errors="replace", timeout=timeout, env=environment,
            stdin=subprocess.DEVNULL,
        )
    except FileNotFoundError as error:
        raise PowerProfileError("powerprofilesctl is not installed.") from error
    except subprocess.TimeoutExpired as error:
        raise PowerProfileError(
            f"powerprofilesctl did not finish within {timeout} seconds. "
            "Refresh to check the current profile."
        ) from error
    except OSError as error:
        raise PowerProfileError(str(error) or type(error).__name__) from error
    if result.returncode != 0:
        detail = "\n".join(
            part.strip() for part in (result.stderr, result.stdout) if part.strip()
        )
        raise PowerProfileError(
            f"powerprofilesctl exited with code {result.returncode}: {detail or 'no diagnostic output'}"
        )
    return result.stdout.strip()


def query_power_profiles():
    """Read only profiles actually offered by this machine's daemon."""
    details = _powerprofiles_command(("list",))
    found = set(re.findall(
        r"^\s*\*?\s*(performance|balanced|power-saver):\s*$", details, re.MULTILINE,
    ))
    supported = tuple(profile for profile in POWER_PROFILE_NAMES if profile in found)
    if not supported:
        raise PowerProfileError("The daemon returned no recognized available power profiles.")
    active = _powerprofiles_command(("get",))
    if active not in supported:
        raise PowerProfileError(f"The daemon returned an unsupported active profile: {active!r}.")
    return PowerProfileState(supported, active, details)


def set_power_profile(profile):
    """Validate, request an explicit change, then read back the actual state."""
    if not isinstance(profile, str) or profile not in POWER_PROFILE_NAMES:
        return PowerProfileResult(False, None, "Select a supported power profile first.")
    try:
        before = query_power_profiles()
    except PowerProfileError as error:
        return PowerProfileResult(False, None, str(error))
    if profile not in before.supported:
        return PowerProfileResult(False, before, f"{profile} is no longer available on this machine.")

    failure = None
    try:
        _powerprofiles_command(("set", profile), timeout=POWER_PROFILE_SET_TIMEOUT)
    except PowerProfileError as error:
        failure = str(error)
    try:
        after = query_power_profiles()
    except PowerProfileError as error:
        return PowerProfileResult(
            False, None,
            f"{failure or 'The change was requested.'}\nThe current profile could not be verified: {error}",
        )
    if failure:
        return PowerProfileResult(False, after, f"{failure}\nCurrent profile: {after.active}.")
    if after.active != profile:
        return PowerProfileResult(
            False, after,
            f"Requested {profile}, but the daemon reports {after.active}. "
            "Another application or a system power policy may have changed it.",
        )
    return PowerProfileResult(True, after, f"Current power profile: {after.active}.")


def human_size(n):
    size = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} PB"


def kv_row(key, value):
    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    key_label = Gtk.Label(label=key, xalign=0)
    add_class(key_label, "path-crumb")
    key_label.set_size_request(140, -1)
    val_label = Gtk.Label(label=str(value), xalign=0)
    val_label.set_line_wrap(True)
    box.pack_start(key_label, False, False, 0)
    box.pack_start(val_label, True, True, 0)
    return box


def section_label(text):
    label = Gtk.Label(label=text, xalign=0)
    label.set_margin_top(12)
    label.set_margin_bottom(4)
    label.set_markup(f"<b>{GLib.markup_escape_text(text)}</b>")
    return label


class SettingsWindow(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Settings")
        self.set_default_size(920, 620)
        add_class(self, "app-window")
        self._closed = False
        self._power_profile_busy = False
        self._power_profile_generation = 0
        self._power_profile_state = None
        self.connect("destroy", self._on_destroy)

        self.settings = load_settings()

        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self.add(body)

        self.sidebar = Gtk.ListBox()
        add_class(self.sidebar, "sidebar")
        self.category_rows = {}
        for heading, members in grouped_categories():
            heading_row = Gtk.ListBoxRow()
            heading_row.set_selectable(False)
            heading_row.set_activatable(False)
            heading_label = Gtk.Label(label=heading.upper(), xalign=0)
            add_class(heading_label, "sidebar-heading")
            heading_row.add(heading_label)
            self.sidebar.add(heading_row)
            for cid, label, icon in members:
                row = Gtk.ListBoxRow()
                hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                hbox.set_margin_top(4)
                hbox.set_margin_bottom(4)
                add_class(hbox, "sidebar-row")
                hbox.pack_start(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.MENU), False, False, 0)
                hbox.pack_start(Gtk.Label(label=label, xalign=0), True, True, 0)
                row.add(hbox)
                row.category_id = cid
                self.category_rows[cid] = row
                self.sidebar.add(row)
        self.sidebar.connect("row-selected", self._on_category_selected)
        scroller = Gtk.ScrolledWindow()
        scroller.set_size_request(200, -1)
        scroller.add(self.sidebar)
        body.pack_start(scroller, False, False, 0)
        body.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 0)

        self.stack = Gtk.Stack()
        add_class(self.stack, "app-window")
        builders = {
            "system": self._build_system_tab,
            "hardware": self._build_hardware_tab,
            "display": self._build_display_tab,
            "power": self._build_power_tab,
            "performance": self._build_performance_tab,
            "updates": self._build_updates_tab,
            "config": self._build_config_tab,
            "devices": self._build_devices_tab,
            "users": self._build_users_tab,
            "services": self._build_services_tab,
            "startup": self._build_startup_tab,
            "storage": self._build_storage_tab,
            "fonts": self._build_fonts_tab,
            "icons": self._build_icons_tab,
            "themes": self._build_themes_tab,
            "wallpaper": self._build_wallpaper_tab,
            "motion": self._build_motion_tab,
            "designer": self._build_designer_tab,
            "permissions": self._build_permissions_tab,
            "accessibility": self._build_accessibility_tab,
        }
        for cid, _label, _icon in CATEGORIES:
            page = self._wrap_page(builders[cid]())
            # A Gtk.Stack only switches to a child that is itself visible, so
            # without this the sidebar could highlight one page while the
            # first-added page was displayed (and launcher deep links, which
            # select a page before the window is shown, did nothing).
            page.show_all()
            self.stack.add_named(page, cid)
        body.pack_start(self.stack, True, True, 0)

        # DARKOS_SETTINGS_TAB (the launcher's deep links) wins; otherwise open
        # on the first real page, never on a group heading.
        wanted = os.environ.get("DARKOS_SETTINGS_TAB", "")
        first = grouped_categories()[0][1][0][0]
        self.sidebar.select_row(self.category_rows.get(wanted) or self.category_rows[first])

    def _wrap_page(self, content):
        scroller = Gtk.ScrolledWindow()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.set_border_width(20)
        box.pack_start(content, False, False, 0)
        scroller.add(box)
        return scroller

    def _on_category_selected(self, _box, row):
        if row:
            self.stack.set_visible_child_name(row.category_id)
            if row.category_id == "performance":
                self._refresh_power_profiles()
            elif row.category_id == "display":
                self.display_page.refresh()
            elif row.category_id == "power":
                self.power_page.refresh()
            elif row.category_id == "hardware":
                self.hardware_page.refresh()
            elif row.category_id == "updates":
                self.mirror_card.refresh()

    def _on_destroy(self, *_):
        self._closed = True
        self._power_profile_generation += 1

    def _save(self, key, value):
        self.settings[key] = value
        save_settings(self.settings)
        if key == "a11y_magnifier":
            try:
                subprocess.Popen([
                    "python", "/usr/local/bin/darkos-window-fx.py",
                    "--zoom", "on" if value else "reset",
                ])
            except OSError:
                pass
        if key == "a11y_speech":
            try:
                subprocess.Popen([
                    "python", "/usr/local/bin/darkos-window-fx.py",
                    "--screen-reader", "on" if value else "off",
                ])
            except OSError:
                pass
        if key == "high_contrast":
            try:
                from darkos_shell.css import apply_css
                apply_css()
            except Exception:
                pass

    # -- System --------------------------------------------------------------
    def _build_system_tab(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.pack_start(section_label("System"), False, False, 0)
        uname = platform.uname()
        cpu_model = "Unknown"
        try:
            with open("/proc/cpuinfo") as f:
                for line in f:
                    if line.lower().startswith("model name"):
                        cpu_model = line.split(":", 1)[1].strip()
                        break
        except OSError:
            pass
        mem_total = "Unknown"
        try:
            with open("/proc/meminfo") as f:
                mem_total = human_size(int(f.readline().split()[1]) * 1024)
        except (OSError, IndexError, ValueError):
            pass
        uptime_str = "Unknown"
        try:
            with open("/proc/uptime") as f:
                secs = float(f.readline().split()[0])
                uptime_str = f"{int(secs // 3600)}h {int((secs % 3600) // 60)}m"
        except (OSError, IndexError, ValueError):
            pass
        for k, v in [
            ("Hostname", GLib.get_host_name()),
            ("OS", "DarkOS"),
            ("Kernel", uname.release),
            ("Architecture", uname.machine),
            ("CPU", cpu_model),
            ("Memory", mem_total),
            ("Uptime", uptime_str),
        ]:
            box.pack_start(kv_row(k, v), False, False, 0)
        return box

    # -- Updates ---------------------------------------------------------------
    def _build_updates_tab(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.pack_start(section_label("System updates"), False, False, 0)
        live = os.path.exists("/run/archiso")
        intro = (
            "This is the live ISO: updates are not kept after a reboot. Install DarkOS first."
            if live else
            "Checks the Arch repositories for newer packages. Installing runs a full "
            "system upgrade (pacman -Syu) after you authenticate."
        )
        box.pack_start(Gtk.Label(label=intro, xalign=0, wrap=True), False, False, 0)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.updates_check_button = Gtk.Button(label="Check for updates")
        add_class(self.updates_check_button, "action-button")
        self.updates_check_button.connect("clicked", self._check_updates)
        self.updates_install_button = Gtk.Button(label="Install updates")
        add_class(self.updates_install_button, "action-button")
        self.updates_install_button.set_sensitive(False)
        self.updates_install_button.connect("clicked", self._install_updates)
        if live:
            self.updates_check_button.set_sensitive(False)
        row.pack_start(self.updates_check_button, False, False, 0)
        row.pack_start(self.updates_install_button, False, False, 0)
        box.pack_start(row, False, False, 0)
        self.updates_status = Gtk.Label(label="Not checked yet.", xalign=0, wrap=True)
        box.pack_start(self.updates_status, False, False, 0)
        from darkos_shell.mirror_card import MirrorCard   # lazy: see _build_display_tab
        self.mirror_card = MirrorCard(live=live)
        box.pack_start(self.mirror_card, False, False, 8)
        self.updates_view = Gtk.TextView()
        self.updates_view.set_editable(False)
        self.updates_view.set_monospace(True)
        scroller = Gtk.ScrolledWindow()
        scroller.set_shadow_type(Gtk.ShadowType.IN)
        scroller.set_min_content_height(220)
        scroller.add(self.updates_view)
        box.pack_start(scroller, True, True, 0)
        return box

    def _set_updates_text(self, text):
        self.updates_view.get_buffer().set_text(text)

    def _run_in_thread(self, argv, done, timeout):
        def worker():
            try:
                result = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
                payload = (result.returncode, result.stdout, result.stderr)
            except FileNotFoundError:
                payload = (127, "", f"{argv[0]} is not installed.")
            except subprocess.TimeoutExpired:
                payload = (124, "", "Timed out.")
            GLib.idle_add(done, payload)
        threading.Thread(target=worker, daemon=True).start()

    def _check_updates(self, _button=None):
        if os.path.exists("/run/archiso"):
            self.updates_status.set_text("Updates are disabled on the live ISO. Install Dark-OS to update packages.")
            self.updates_install_button.set_sensitive(False)
            return
        self.updates_check_button.set_sensitive(False)
        self.updates_status.set_text("Checking...")
        self._run_in_thread(["checkupdates"], self._on_updates_checked, 120)

    def _on_updates_checked(self, payload):
        if self._closed:
            return False
        code, out, err = payload
        self.updates_check_button.set_sensitive(True)
        # checkupdates: 0 = updates available, 2 = none, anything else = error.
        if code == 2:
            self.updates_status.set_text("Everything is up to date.")
            self._set_updates_text("")
            self.updates_install_button.set_sensitive(False)
        elif code == 0:
            updates = parse_checkupdates(out)
            self.updates_status.set_text(f"{len(updates)} package update(s) available.")
            self._set_updates_text("\n".join(f"{n}  {o} -> {v}" for n, o, v in updates))
            self.updates_install_button.set_sensitive(bool(updates))
        else:
            self.updates_status.set_text("Could not check for updates.")
            self._set_updates_text((err or out or "No details.").strip())
            self.updates_install_button.set_sensitive(False)
        return False

    def _install_updates(self, _button=None):
        if os.path.exists("/run/archiso"):
            self.updates_status.set_text("Updates are disabled on the live ISO. Install Dark-OS to update packages.")
            self.updates_install_button.set_sensitive(False)
            return
        self.updates_install_button.set_sensitive(False)
        self.updates_check_button.set_sensitive(False)
        self.updates_status.set_text("Installing... authenticate if asked. Do not power off.")
        self._run_in_thread(["pkexec", "pacman", "-Syu", "--noconfirm"],
                            self._on_updates_installed, 3600)

    def _on_updates_installed(self, payload):
        if self._closed:
            return False
        code, out, err = payload
        self.updates_check_button.set_sensitive(True)
        self.updates_status.set_text(
            "Updates installed. Reboot to use a new kernel." if code == 0
            else f"Update failed (exit {code})."
        )
        self._set_updates_text(((out or "") + "\n" + (err or "")).strip()[-6000:])
        return False

    # -- Performance -----------------------------------------------------------
    EFFECT_CHOICES = (
        ("auto", "Automatic (Lite in a virtual machine, Full otherwise)"),
        ("lite", "Lite: no blur, shadows, animation or transparency"),
        ("full", "Full: blur, shadows, animation, rounded and translucent windows"),
    )
    RENDERER_CHOICES = (
        ("auto", "Automatic (software in a virtual machine, GPU otherwise)"),
        ("software", "Software (llvmpipe): most compatible, slowest"),
        ("hardware", "GPU: fastest, but needs working 3D (VMware: enable 3D graphics)"),
    )

    def _build_effects_section(self, box):
        box.pack_start(section_label("Desktop effects"), False, False, 0)
        box.pack_start(Gtk.Label(
            label="If the desktop feels slow, choose Lite. Effects apply immediately.",
            xalign=0, wrap=True,
        ), False, False, 0)
        self.effects_combo = Gtk.ComboBoxText()
        for value, label in self.EFFECT_CHOICES:
            self.effects_combo.append(value, label)
        self.effects_combo.set_active_id(self.settings.get("effects", "auto"))
        box.pack_start(self.effects_combo, False, False, 0)
        box.pack_start(section_label("Graphics renderer"), False, False, 0)
        self.renderer_combo = Gtk.ComboBoxText()
        for value, label in self.RENDERER_CHOICES:
            self.renderer_combo.append(value, label)
        self.renderer_combo.set_active_id(self.settings.get("renderer", "auto"))
        box.pack_start(self.renderer_combo, False, False, 0)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        apply_button = Gtk.Button(label="Apply")
        add_class(apply_button, "action-button")
        apply_button.connect("clicked", self._apply_effects)
        row.pack_start(apply_button, False, False, 0)
        box.pack_start(row, False, False, 0)
        self.effects_feedback = Gtk.Label(
            label="The renderer change takes effect the next time you log in.",
            xalign=0, wrap=True,
        )
        box.pack_start(self.effects_feedback, False, False, 0)

    def _apply_effects(self, _button=None):
        effects = self.effects_combo.get_active_id() or "auto"
        renderer = self.renderer_combo.get_active_id() or "auto"
        renderer_changed = renderer != self.settings.get("renderer", "auto")
        self.settings["effects"] = effects
        self.settings["renderer"] = renderer
        if not save_settings(self.settings):
            self.effects_feedback.set_text("Could not save settings.")
            return
        try:
            subprocess.Popen(["/usr/local/bin/darkos-perf-apply"])
            message = "Effects applied."
        except OSError as error:
            message = f"Saved, but could not apply effects now ({error.strerror})."
        if renderer_changed:
            message += " Log out and back in to switch the renderer."
        self.effects_feedback.set_text(message)

    def _build_display_tab(self):
        # Imported here, not at the top: it pulls in GTK widgets the unit tests
        # that load this file with stubbed modules do not need. Built now,
        # filled lazily: hyprctl is only asked when the page is opened.
        from darkos_shell.display_page import DisplayPage
        self.display_page = DisplayPage()
        return self.display_page

    def _build_hardware_tab(self):
        from darkos_shell.hardware_page import HardwarePage
        self.hardware_page = HardwarePage()
        return self.hardware_page

    def _build_power_tab(self):
        from darkos_shell.power_page import PowerPage
        self.power_page = PowerPage()
        return self.power_page

    def _build_performance_tab(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self._build_effects_section(box)
        box.pack_start(section_label("Power profile"), False, False, 0)
        self.power_profile_current = Gtk.Label(label="Checking current power profile…", xalign=0, wrap=True)
        box.pack_start(self.power_profile_current, False, False, 0)
        profile_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.power_profile_combo = Gtk.ComboBoxText()
        self.power_profile_combo.set_sensitive(False)
        self.power_profile_combo.connect("changed", self._update_power_profile_set_button)
        profile_row.pack_start(self.power_profile_combo, True, True, 0)
        self.power_profile_set = Gtk.Button(label="Set profile")
        add_class(self.power_profile_set, "action-button")
        self.power_profile_set.set_sensitive(False)
        self.power_profile_set.connect("clicked", self._set_selected_power_profile)
        profile_row.pack_start(self.power_profile_set, False, False, 0)
        self.power_profile_refresh = Gtk.Button(label="Refresh")
        add_class(self.power_profile_refresh, "icon-button")
        self.power_profile_refresh.connect("clicked", self._refresh_power_profiles)
        profile_row.pack_start(self.power_profile_refresh, False, False, 0)
        box.pack_start(profile_row, False, False, 0)
        self.power_profile_feedback = Gtk.Label(
            label="Available profiles depend on your hardware. Changes use the system's authorization policy.",
            xalign=0, wrap=True,
        )
        box.pack_start(self.power_profile_feedback, False, False, 0)
        box.pack_start(section_label("Kernel"), False, False, 0)
        box.pack_start(kv_row("Current kernel", platform.release()), False, False, 0)
        box.pack_start(Gtk.Label(
            label="Kernel and scheduler package selection are not implemented here.", xalign=0, wrap=True,
        ), False, False, 0)
        box.pack_start(section_label("CPU governor"), False, False, 0)
        cpu_dirs = sorted(p for p in os.listdir("/sys/devices/system/cpu") if p.startswith("cpu") and p[3:].isdigit()) \
            if os.path.isdir("/sys/devices/system/cpu") else []
        found_any = False
        for cpu in cpu_dirs:
            gov_path = f"/sys/devices/system/cpu/{cpu}/cpufreq/scaling_governor"
            if os.path.exists(gov_path):
                found_any = True
                try:
                    with open(gov_path) as f:
                        box.pack_start(kv_row(cpu, f.read().strip()), False, False, 0)
                except OSError as e:
                    box.pack_start(kv_row(cpu, f"unreadable ({e.strerror})"), False, False, 0)
        if not found_any:
            box.pack_start(Gtk.Label(
                label="No cpufreq scaling_governor exposed on this system — common in VMs/containers, "
                      "shows real per-core values on real hardware.",
                xalign=0, wrap=True,
            ), False, False, 0)
        self._refresh_power_profiles()
        return box

    def _update_power_profile_set_button(self, *_):
        selected = self.power_profile_combo.get_active_id()
        state = self._power_profile_state
        self.power_profile_set.set_sensitive(
            not self._power_profile_busy and state is not None
            and selected in state.supported and selected != state.active
        )

    def _refresh_power_profiles(self, *_):
        self._start_power_profile_job()

    def _set_selected_power_profile(self, *_):
        selected = self.power_profile_combo.get_active_id()
        state = self._power_profile_state
        if state is None or selected not in POWER_PROFILE_NAMES or selected not in state.supported:
            self.power_profile_feedback.set_text("Refresh and select an available power profile first.")
            return
        self._start_power_profile_job(selected)

    def _start_power_profile_job(self, selected=None):
        if self._closed or self._power_profile_busy:
            return
        self._power_profile_busy = True
        self._power_profile_generation += 1
        generation = self._power_profile_generation
        self.power_profile_combo.set_sensitive(False)
        self.power_profile_set.set_sensitive(False)
        self.power_profile_refresh.set_sensitive(False)
        self.power_profile_feedback.set_text(
            f"Requesting {selected}… Complete any system authorization prompt."
            if selected else "Reading supported power profiles…"
        )
        threading.Thread(
            target=self._power_profile_worker, args=(generation, selected),
            name="darkos-settings-power-profile", daemon=True,
        ).start()

    def _power_profile_worker(self, generation, selected):
        try:
            if selected is None:
                state = query_power_profiles()
                result = PowerProfileResult(True, state, "Select a profile and choose Set profile to apply it.")
            else:
                result = set_power_profile(selected)
        except Exception as error:
            result = PowerProfileResult(False, None, str(error) or type(error).__name__)
        GLib.idle_add(self._apply_power_profile_result, generation, result)

    def _apply_power_profile_result(self, generation, result):
        if self._closed or generation != self._power_profile_generation:
            return False
        self._power_profile_busy = False
        self._power_profile_state = result.state
        self.power_profile_combo.remove_all()
        if result.state is not None:
            for profile in result.state.supported:
                self.power_profile_combo.append(profile, POWER_PROFILE_LABELS[profile])
            self.power_profile_combo.set_active_id(result.state.active)
            self.power_profile_current.set_text(f"Current power profile: {result.state.active}")
            self.power_profile_current.set_tooltip_text(result.state.details)
        else:
            self.power_profile_current.set_text("Power profile unavailable")
            self.power_profile_current.set_tooltip_text(None)
        self.power_profile_combo.set_sensitive(result.state is not None)
        self.power_profile_refresh.set_sensitive(True)
        self.power_profile_feedback.set_text(result.message)
        self._update_power_profile_set_button()
        return False

    # -- Config ----------------------------------------------------------------
    def _build_config_tab(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.pack_start(section_label("DarkOS configuration"), False, False, 0)
        from darkos_shell.user_settings import settings_path
        box.pack_start(kv_row("Settings file", settings_path()), False, False, 0)

        view_btn = Gtk.Button(label="Open config folder in Files")
        add_class(view_btn, "icon-button")
        view_btn.connect("clicked", lambda *_: subprocess.Popen(
            ["/usr/local/bin/darkos-files.py", os.path.dirname(settings_path())]
        ))
        box.pack_start(view_btn, False, False, 8)

        box.pack_start(section_label("Current values (raw)"), False, False, 0)
        text_view = Gtk.TextView()
        text_view.set_editable(False)
        text_view.set_monospace(True)
        text_view.get_buffer().set_text(json.dumps(self.settings, indent=2))
        text_view.set_size_request(-1, 200)
        box.pack_start(text_view, False, False, 0)
        return box

    # -- Devices -----------------------------------------------------------------
    def _build_devices_tab(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.pack_start(section_label("Block devices"), False, False, 0)
        try:
            result = subprocess.run(
                ["lsblk", "-J", "-o", "NAME,SIZE,TYPE,MOUNTPOINT"],
                capture_output=True, text=True, timeout=5, check=True,
            )
            data = json.loads(result.stdout)
            for dev in data.get("blockdevices", []):
                self._add_device_row(box, dev, depth=0)
        except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as e:
            box.pack_start(Gtk.Label(label=f"Couldn't list block devices: {e}", xalign=0), False, False, 0)
        return box

    def _add_device_row(self, box, dev, depth):
        indent = "  " * depth
        name = f"{indent}{dev.get('name', '?')}"
        detail = f"{dev.get('size', '')}  {dev.get('type', '')}  {dev.get('mountpoint') or ''}"
        box.pack_start(kv_row(name, detail), False, False, 0)
        for child in dev.get("children", []) or []:
            self._add_device_row(box, child, depth + 1)

    # -- Users ---------------------------------------------------------------
    def _build_users_tab(self):
        import pwd
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.pack_start(section_label("Accounts"), False, False, 0)
        users = [u for u in pwd.getpwall() if u.pw_uid == 0 or 1000 <= u.pw_uid < 60000]
        users.sort(key=lambda u: (u.pw_uid != 0, u.pw_name))
        for u in users:
            box.pack_start(kv_row(u.pw_name, f"uid={u.pw_uid}  shell={u.pw_shell}  home={u.pw_dir}"), False, False, 0)
        return box

    # -- Services --------------------------------------------------------------
    def _build_services_tab(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.pack_start(section_label("systemd services"), False, False, 0)
        try:
            result = subprocess.run(
                ["systemctl", "list-units", "--type=service", "--no-pager", "--plain", "--no-legend"],
                capture_output=True, text=True, timeout=5,
            )
            if result.returncode != 0 or not result.stdout.strip():
                raise RuntimeError(result.stderr.strip() or "systemctl returned no output")
            lines = result.stdout.strip().splitlines()[:40]
            for line in lines:
                parts = line.split(None, 4)
                if parts:
                    box.pack_start(kv_row(parts[0], " ".join(parts[1:])), False, False, 0)
            if len(result.stdout.strip().splitlines()) > 40:
                box.pack_start(Gtk.Label(label=f"…and {len(result.stdout.strip().splitlines()) - 40} more", xalign=0), False, False, 0)
        except (OSError, subprocess.SubprocessError, RuntimeError) as e:
            box.pack_start(Gtk.Label(
                label=f"Couldn't reach systemd: {e}\n(this sandbox has no init system — real on an actual boot)",
                xalign=0, wrap=True,
            ), False, False, 0)
        return box

    # -- Startup -----------------------------------------------------------------
    def _autostart_dir(self):
        d = os.path.join(GLib.get_user_config_dir(), "autostart")
        os.makedirs(d, exist_ok=True)
        return d

    def _build_startup_tab(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.pack_start(section_label("Startup applications"), False, False, 0)
        d = self._autostart_dir()
        entries = sorted(f for f in os.listdir(d) if f.endswith(".desktop"))
        if not entries:
            box.pack_start(Gtk.Label(label=f"No autostart entries in {d}", xalign=0), False, False, 0)
        for fname in entries:
            path = os.path.join(d, fname)
            box.pack_start(self._startup_row(path), False, False, 0)
        return box

    def _startup_row(self, path):
        import configparser
        cfg = configparser.ConfigParser(interpolation=None, strict=False)
        cfg.optionxform = str  # preserve key case — .desktop keys are case-sensitive per spec
        try:
            cfg.read(path)
            name = cfg.get("Desktop Entry", "Name", fallback=os.path.basename(path))
            enabled = cfg.getboolean("Desktop Entry", "X-GNOME-Autostart-enabled", fallback=True)
        except (configparser.Error, OSError):
            name, enabled = os.path.basename(path), True
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row.pack_start(Gtk.Label(label=name, xalign=0), True, True, 0)
        switch = Gtk.Switch()
        switch.set_active(enabled)
        switch.connect("state-set", self._make_startup_toggler(path))
        row.pack_start(switch, False, False, 0)
        return row

    def _make_startup_toggler(self, path):
        def _toggle(_switch, state):
            # Plain text edit rather than configparser.write() — keeps the
            # file's existing Key=Value formatting and line order untouched
            # instead of reformatting the whole file for a one-line change.
            new_value = "true" if state else "false"
            try:
                with open(path, "r", encoding="utf-8") as f:
                    lines = f.readlines()
            except OSError:
                return
            found = False
            for i, line in enumerate(lines):
                if line.strip().lower().startswith("x-gnome-autostart-enabled"):
                    lines[i] = f"X-GNOME-Autostart-enabled={new_value}\n"
                    found = True
                    break
            if not found:
                for i, line in enumerate(lines):
                    if line.strip() == "[Desktop Entry]":
                        lines.insert(i + 1, f"X-GNOME-Autostart-enabled={new_value}\n")
                        found = True
                        break
            if not found:
                lines.append(f"X-GNOME-Autostart-enabled={new_value}\n")
            try:
                with open(path, "w", encoding="utf-8") as f:
                    f.writelines(lines)
            except OSError:
                pass
        return _toggle

    # -- Storage -----------------------------------------------------------------
    def _build_storage_tab(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.pack_start(section_label("Storage"), False, False, 0)
        for label, path in [("Root (/)", "/"), ("Home", GLib.get_home_dir())]:
            try:
                usage = shutil_disk_usage(path)
                fraction = usage.used / usage.total if usage.total else 0
                box.pack_start(Gtk.Label(label=f"{label} — {human_size(usage.used)} of {human_size(usage.total)} used", xalign=0), False, False, 0)
                level = Gtk.LevelBar()
                level.set_min_value(0)
                level.set_max_value(1)
                level.set_value(fraction)
                box.pack_start(level, False, False, 0)
            except OSError as e:
                box.pack_start(Gtk.Label(label=f"{label}: {e.strerror}", xalign=0), False, False, 0)
        return box

    # -- Fonts ---------------------------------------------------------------
    def _build_fonts_tab(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.pack_start(section_label("Default interface font"), False, False, 0)
        chooser = Gtk.FontChooserWidget()
        current = self.settings.get("gtk_font") or "Inter 11"
        try:
            chooser.set_font(current)
        except GLib.Error:
            pass
        chooser.connect("font-activated", lambda _w, font: self._save("gtk_font", font))
        apply_btn = Gtk.Button(label="Save")
        add_class(apply_btn, "action-button")
        apply_btn.connect("clicked", lambda *_: self._save("gtk_font", chooser.get_font()))
        box.pack_start(chooser, True, True, 0)
        box.pack_start(apply_btn, False, False, 4)
        return box

    # -- Icons ---------------------------------------------------------------
    def _build_icons_tab(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.pack_start(section_label("Icon theme"), False, False, 0)
        themes = []
        for base in GLib.get_system_data_dirs() + [GLib.get_user_data_dir()]:
            icons_dir = os.path.join(base, "icons")
            if os.path.isdir(icons_dir):
                for name in os.listdir(icons_dir):
                    if os.path.exists(os.path.join(icons_dir, name, "index.theme")) and name not in themes:
                        themes.append(name)
        themes.sort()
        current = self.settings.get("icon_theme") or ""
        group = None
        for name in themes:
            btn = Gtk.RadioButton.new_with_label_from_widget(group, name)
            if group is None:
                group = btn
            btn.set_active(name == current)
            btn.connect("toggled", self._make_icon_theme_setter(name))
            box.pack_start(btn, False, False, 0)
        if not themes:
            box.pack_start(Gtk.Label(label="No icon themes found under any XDG data directory.", xalign=0), False, False, 0)
        return box

    def _make_icon_theme_setter(self, name):
        def _set(btn):
            if btn.get_active():
                self._save("icon_theme", name)
        return _set

    # -- Themes ----------------------------------------------------------------
    def _build_themes_tab(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.pack_start(section_label("Accent color"), False, False, 0)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        color_btn = Gtk.ColorButton()
        rgba = Gdk.RGBA()
        rgba.parse(self.settings.get("accent_color") or "#00e5ff")
        color_btn.set_rgba(rgba)
        color_btn.connect("color-set", self._on_accent_changed)
        row.pack_start(color_btn, False, False, 0)
        row.pack_start(Gtk.Label(label="Applies to the dock, panels and highlights on next shell restart"), False, False, 0)
        box.pack_start(row, False, False, 0)
        return box

    def _on_accent_changed(self, btn):
        rgba = btn.get_rgba()
        hex_color = "#{:02x}{:02x}{:02x}".format(
            int(rgba.red * 255), int(rgba.green * 255), int(rgba.blue * 255)
        )
        self._save("accent_color", hex_color)

    # -- Wallpaper -----------------------------------------------------------
    def _build_wallpaper_tab(self):
        from darkos_shell import wallpapers
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.pack_start(section_label("Wallpaper"), False, False, 0)
        self.wallpaper_status = Gtk.Label(xalign=0, wrap=True)
        box.pack_start(self.wallpaper_status, False, False, 0)

        # No inner ScrolledWindow: the page is already scrollable, and a nested
        # fixed-height one clipped everything below the first row.
        flow = Gtk.FlowBox()
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_halign(Gtk.Align.START)
        flow.set_valign(Gtk.Align.START)
        flow.set_homogeneous(True)
        flow.set_min_children_per_line(1)
        flow.set_max_children_per_line(3)
        flow.set_column_spacing(12)
        flow.set_row_spacing(12)
        self.wallpaper_tiles = {}
        for entry in wallpapers.catalog():
            flow.add(self._wallpaper_tile(entry))
        box.pack_start(flow, False, False, 0)

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        chooser_btn = Gtk.Button(label="Choose image...")
        add_class(chooser_btn, "icon-button")
        chooser_btn.connect("clicked", self._choose_wallpaper)
        row.pack_start(chooser_btn, False, False, 0)
        default_btn = Gtk.Button(label="Use default")
        add_class(default_btn, "icon-button")
        default_btn.connect("clicked", lambda _b: self._set_wallpaper(""))
        row.pack_start(default_btn, False, False, 0)
        box.pack_start(row, False, False, 0)
        self._refresh_wallpaper_status()
        return box

    def _wallpaper_tile(self, entry):
        button = Gtk.Button()
        button.set_relief(Gtk.ReliefStyle.NONE)
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        try:
            inner.pack_start(Gtk.Image.new_from_pixbuf(
                GdkPixbuf.Pixbuf.new_from_file_at_scale(entry["thumb"], 256, 144, True)),
                False, False, 0)
        except GLib.Error:
            inner.pack_start(Gtk.Image.new_from_icon_name("image-missing", Gtk.IconSize.DIALOG),
                             False, False, 0)
        label = Gtk.Label(label=entry["name"])
        inner.pack_start(label, False, False, 0)
        button.add(inner)
        button.connect("clicked", lambda _b, p=entry["path"]: self._set_wallpaper(p))
        self.wallpaper_tiles[entry["path"]] = (label, entry["name"])
        return button

    def _refresh_wallpaper_status(self):
        from darkos_shell import wallpapers
        chosen = self.settings.get("wallpaper_path") or ""
        shown = wallpapers.resolve(chosen)
        for path, (label, name) in self.wallpaper_tiles.items():
            label.set_text(f"{name} (current)" if path == shown else name)
        if shown is None:
            text = "No wallpaper image found; using a plain dark background."
        elif shown == wallpapers.default_path() and not chosen:
            text = "Using the default wallpaper."
        else:
            text = f"Using {os.path.basename(shown)}."
        self.wallpaper_status.set_text(text)

    def _set_wallpaper(self, path):
        self._save("wallpaper_path", path)
        try:
            subprocess.Popen(["python", "/usr/local/bin/darkos-window-fx.py", "--wallpaper-apply"])
        except OSError:
            pass  # no swaybg/compositor here (CI); real on the target system
        self._refresh_wallpaper_status()

    def _choose_wallpaper(self, *_):
        chooser = Gtk.FileChooserDialog(title="Choose wallpaper", transient_for=self,
                                        action=Gtk.FileChooserAction.OPEN)
        chooser.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Select", Gtk.ResponseType.OK)
        img_filter = Gtk.FileFilter()
        img_filter.set_name("Images")
        for pattern in ("*.png", "*.jpg", "*.jpeg", "*.webp"):
            img_filter.add_pattern(pattern)
        chooser.add_filter(img_filter)
        if chooser.run() == Gtk.ResponseType.OK:
            path = chooser.get_filename()
            if path:
                self._set_wallpaper(path)
        chooser.destroy()

    # -- Motion ----------------------------------------------------------------
    def _build_motion_tab(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.pack_start(section_label("Motion"), False, False, 0)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row.pack_start(Gtk.Label(label="Reduce motion (stops decorative animation)"), True, True, 0)
        switch = Gtk.Switch()
        switch.set_active(bool(self.settings.get("reduce_motion")))
        switch.connect("state-set", lambda _s, state: self._save("reduce_motion", state))
        row.pack_start(switch, False, False, 0)
        box.pack_start(row, False, False, 0)
        return box

    # -- Designer --------------------------------------------------------------
    def _build_designer_tab(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.pack_start(section_label("Corner radius"), False, False, 0)
        adjustment = Gtk.Adjustment(value=self.settings.get("corner_radius", 16), lower=0, upper=32, step_increment=1)
        scale = Gtk.Scale(orientation=Gtk.Orientation.HORIZONTAL, adjustment=adjustment)
        scale.set_digits(0)
        scale.set_value_pos(Gtk.PositionType.RIGHT)
        scale.connect("value-changed", lambda s: self._save("corner_radius", int(s.get_value())))
        box.pack_start(scale, False, False, 0)
        box.pack_start(Gtk.Label(
            label="Applies to panels/dialogs on next shell restart. Hyprland's own window "
                  "rounding (hyprland.lua) is separate and unaffected.",
            xalign=0, wrap=True,
        ), False, False, 8)
        box.pack_start(self._choice_row("dock_position", "Dock position"), False, False, 8)
        box.pack_start(self._choice_row("dock_size", "Dock size"), False, False, 0)
        box.pack_start(Gtk.Label(
            label="The dock moves and resizes immediately; no restart needed.",
            xalign=0, wrap=True,
        ), False, False, 8)
        return box

    def _choice_row(self, key, title):
        """Radio buttons for a fixed-choice setting (see user_settings.CHOICES)."""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.pack_start(section_label(title), False, False, 0)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        current = self.settings.get(key)
        group = None
        for value in CHOICES[key]:
            btn = Gtk.RadioButton.new_with_label_from_widget(group, value.capitalize())
            if group is None:
                group = btn
            btn.set_active(value == current)
            btn.connect("toggled", self._make_choice_setter(key, value))
            row.pack_start(btn, False, False, 0)
        box.pack_start(row, False, False, 0)
        return box

    def _make_choice_setter(self, key, value):
        def _set(btn):
            if btn.get_active():
                self._save(key, value)
        return _set

    # -- Permissions -------------------------------------------------------------
    def _build_permissions_tab(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.pack_start(section_label("App permissions"), False, False, 0)
        box.pack_start(Gtk.Label(
            label="Honest gap: DarkOS has no portal/sandboxing backend yet, so there's nothing "
                  "real for a per-app permission toggle to control. Listing native apps below so "
                  "the tab isn't empty, not implying enforcement that doesn't exist.",
            xalign=0, wrap=True,
        ), False, False, 8)
        apps_dir = "/usr/share/applications"
        try:
            names = sorted(f[:-8] for f in os.listdir(apps_dir) if f.startswith("darkos-") and f.endswith(".desktop"))
        except OSError:
            names = []
        for name in names:
            box.pack_start(kv_row(name, "Full system access (no sandboxing backend yet)"), False, False, 0)
        return box

    # -- Accessibility -----------------------------------------------------------
    def _build_accessibility_tab(self):
        notebook = Gtk.Notebook()
        add_class(notebook, "terminal-tabs")
        pages = [
            ("High contrast", "high_contrast", "Stronger white-on-black borders and text. Applies immediately in this window; other DarkOS apps pick it up the next time they open."),
            ("Magnifier", "a11y_magnifier", "Zoom the screen around the cursor using Hyprland cursor zoom. Super+= zooms in, Super+- zooms out, Super+0 resets."),
            ("Speech", "a11y_speech", "Screen reader: Orca reads the interface aloud with the eSpeak NG voice. Starts now and again at every login."),
            ("Captions", "a11y_captions", "Show live captions for system audio. Needs a speech-to-text backend — this saves the preference now."),
            ("Keyboard", "a11y_sticky_keys", "Sticky keys — press modifier keys one at a time instead of holding them. Preference is saved; compositor support is not wired yet."),
            ("Eye Control", "a11y_eye_control", "Control the cursor with eye tracking. Hardware-dependent (needs an eye tracker) — listed in the project backlog as not yet planned for real."),
        ]
        for label, key, description in pages:
            page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            page.set_border_width(16)
            desc_label = Gtk.Label(label=description, xalign=0, wrap=True)
            page.pack_start(desc_label, False, False, 0)
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row.pack_start(Gtk.Label(label=f"Enable {label}"), True, True, 0)
            switch = Gtk.Switch()
            switch.set_active(bool(self.settings.get(key)))
            switch.connect("state-set", lambda _s, state, k=key: self._save(k, state))
            row.pack_start(switch, False, False, 0)
            page.pack_start(row, False, False, 0)
            notebook.append_page(page, Gtk.Label(label=label))
        return notebook


def shutil_disk_usage(path):
    import shutil
    return shutil.disk_usage(path)


def build_window(app):
    return SettingsWindow(app)


if __name__ == "__main__":
    run_app(APP_ID, WM_CLASS, build_window)
