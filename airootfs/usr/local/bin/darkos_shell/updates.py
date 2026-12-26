"""Update Center backend: pre-update safety sequence, update grouping, history,
and honest Btrfs snapshot listing (stdlib only, no GTK).

Important distinction:
  - A Btrfs snapshot is a local restore point, NOT a complete backup.
  - Live ISO sessions cannot persist updates or create bootable restore points.
  - When a backend (Snapper, fwupdmgr, checkupdates, flatpak) is missing or
    fails, this module reports the gap plainly instead of faking success.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

MIN_ROOT_FREE_BYTES = 2 * 1024 * 1024 * 1024   # 2 GiB
MIN_BOOT_FREE_BYTES = 100 * 1024 * 1024        # 100 MiB
REBOOT_SENSITIVE_PREFIXES = ("linux", "systemd", "glibc", "hyprland", "mesa", "grub", "mkinitcpio")


@dataclass(frozen=True)
class UpdateItem:
    group: str          # "darkos" | "system" | "flatpak" | "firmware"
    name: str
    old_version: str
    new_version: str
    size_bytes: int | None = None


@dataclass(frozen=True)
class PreflightResult:
    ok: bool
    filesystem: str
    writable: bool
    root_free_bytes: int
    boot_free_bytes: int | None
    issues: tuple[str, ...] = ()


@dataclass(frozen=True)
class SnapshotInfo:
    id: str
    source: str         # "snapper" | "darkos-snapshot"
    created: str
    description: str
    protected: bool = False


@dataclass
class UpdateCheckReport:
    live_iso: bool
    preflight: PreflightResult
    items: list[UpdateItem] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def reboot_recommended(self) -> bool:
        for item in self.items:
            low = item.name.lower()
            if item.group == "firmware" or any(low == p or low.startswith(p + "-") for p in REBOOT_SENSITIVE_PREFIXES):
                return True
        return False

    def grouped(self) -> dict[str, list[UpdateItem]]:
        out = {"darkos": [], "system": [], "flatpak": [], "firmware": []}
        for item in self.items:
            out.setdefault(item.group, []).append(item)
        return out


def default_run(argv: list[str], timeout: float = 30.0) -> tuple[int, str, str]:
    try:
        done = subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=timeout)
        return done.returncode, (done.stdout or ""), (done.stderr or "")
    except FileNotFoundError:
        return 127, "", f"{argv[0]} is not installed."
    except subprocess.TimeoutExpired:
        return 124, "", f"{argv[0]} timed out."
    except OSError as exc:
        return 127, "", str(exc)


def history_path() -> Path:
    base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    return base / "darkos" / "update-history.json"


def load_history(path: Path | None = None) -> list[dict]:
    target = path or history_path()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def record_history(entry: dict, path: Path | None = None, max_entries: int = 100) -> Path:
    target = path or history_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    items = load_history(target)
    items.insert(0, entry)
    items = items[:max_entries]
    fd, tmp = tempfile.mkstemp(prefix=".update-history.", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(items, fh, indent=2)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, target)
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return target


def validate_environment(
    *,
    run=default_run,
    disk_usage=shutil.disk_usage,
    root_path: str = "/",
    boot_path: str = "/boot",
) -> PreflightResult:
    """Validate filesystem type, writability, and minimum free space before updates."""
    issues: list[str] = []
    rc_fs, fs_out, _ = run(["findmnt", "-n", "-o", "FSTYPE,OPTIONS", root_path], timeout=5.0)
    filesystem = "unknown"
    writable = True
    if rc_fs == 0 and fs_out.strip():
        parts = fs_out.strip().split(None, 1)
        filesystem = parts[0]
        opts = parts[1].split(",") if len(parts) > 1 else []
        if "ro" in opts:
            writable = False
            issues.append("Root filesystem is mounted read-only.")
    try:
        root_free = int(disk_usage(root_path).free)
    except OSError as exc:
        root_free = 0
        issues.append(f"Could not inspect free space on {root_path}: {exc}")
    if root_free and root_free < MIN_ROOT_FREE_BYTES:
        issues.append(
            f"Low free space on {root_path}: {root_free // (1024 * 1024)} MiB free "
            f"(minimum {MIN_ROOT_FREE_BYTES // (1024 * 1024)} MiB recommended)."
        )

    boot_free: int | None = None
    if os.path.isdir(boot_path):
        try:
            boot_free = int(disk_usage(boot_path).free)
            if boot_free < MIN_BOOT_FREE_BYTES:
                issues.append(
                    f"Low free space on {boot_path}: {boot_free // (1024 * 1024)} MiB free "
                    f"(minimum {MIN_BOOT_FREE_BYTES // (1024 * 1024)} MiB recommended)."
                )
        except OSError:
            boot_free = None

    return PreflightResult(
        ok=len(issues) == 0,
        filesystem=filesystem,
        writable=writable,
        root_free_bytes=root_free,
        boot_free_bytes=boot_free,
        issues=tuple(issues),
    )


def parse_pacman_updates(output: str) -> list[UpdateItem]:
    items: list[UpdateItem] = []
    for line in (output or "").splitlines():
        parts = line.split()
        if len(parts) == 4 and parts[2] == "->":
            name, old_ver, _arrow, new_ver = parts
            group = "darkos" if name.startswith("darkos-") else "system"
            items.append(UpdateItem(group=group, name=name, old_version=old_ver, new_version=new_ver))
    return items


def parse_flatpak_updates(output: str) -> list[UpdateItem]:
    items: list[UpdateItem] = []
    for line in (output or "").splitlines():
        line = line.strip()
        if not line:
            continue
        cols = line.split("\t")
        name = cols[0].strip()
        new_ver = cols[1].strip() if len(cols) > 1 else "update"
        if name:
            items.append(UpdateItem(group="flatpak", name=name, old_version="installed", new_version=new_ver))
    return items


def parse_fwupd_json(output: str) -> list[UpdateItem]:
    try:
        data = json.loads(output)
    except ValueError:
        return []
    items: list[UpdateItem] = []
    for device in data.get("Devices", []) if isinstance(data, dict) else []:
        if not isinstance(device, dict):
            continue
        releases = device.get("Releases") or []
        if not releases:
            continue
        rel = releases[0] if isinstance(releases[0], dict) else {}
        items.append(
            UpdateItem(
                group="firmware",
                name=str(device.get("Name") or "Firmware device"),
                old_version=str(device.get("Version") or "unknown"),
                new_version=str(rel.get("Version") or "update"),
            )
        )
    return items


def check_all_updates(
    *,
    run=default_run,
    is_live: bool | None = None,
    disk_usage=shutil.disk_usage,
) -> UpdateCheckReport:
    live = os.path.exists("/run/archiso") if is_live is None else is_live
    preflight = validate_environment(run=run, disk_usage=disk_usage)
    items: list[UpdateItem] = []
    errors: list[str] = []

    rc, out, err = run(["checkupdates"], timeout=120.0)
    if rc == 0:
        items.extend(parse_pacman_updates(out))
    elif rc != 2:  # 2 = no updates
        errors.append(f"System packages check failed: {(err or out).strip() or f'exit {rc}'}")

    rc_fp, out_fp, err_fp = run(["flatpak", "remote-ls", "--updates", "--columns=application,version"], timeout=60.0)
    if rc_fp == 0:
        items.extend(parse_flatpak_updates(out_fp))
    elif rc_fp != 127:
        errors.append(f"Flatpak check failed: {(err_fp or out_fp).strip() or f'exit {rc_fp}'}")

    rc_fw, out_fw, err_fw = run(["fwupdmgr", "get-updates", "--json"], timeout=30.0)
    if rc_fw == 0 and out_fw.strip():
        items.extend(parse_fwupd_json(out_fw))
    elif rc_fw not in (0, 2, 127):  # 2 = no updates available
        errors.append(f"Firmware check unavailable: {(err_fw or out_fw).strip() or f'exit {rc_fw}'}")

    return UpdateCheckReport(live_iso=live, preflight=preflight, items=items, errors=errors)


def list_snapshots(*, run=default_run) -> tuple[list[SnapshotInfo], str]:
    """List restore points from Snapper first, then darkos-snapshot.py."""
    rc, out, _err = run(["snapper", "-c", "root", "list", "--columns", "number,type,date,description,cleanup"], timeout=10.0)
    if rc == 0 and out.strip():
        snaps: list[SnapshotInfo] = []
        for idx, line in enumerate(out.splitlines()):
            if idx == 0 or line.startswith("-"):
                continue
            parts = [p.strip() for p in line.split("│")] if "│" in line else line.split(None, 4)
            if not parts or not parts[0].isdigit():
                continue
            number = parts[0]
            stype = parts[1] if len(parts) > 1 else ""
            created = parts[2] if len(parts) > 2 else ""
            desc = parts[3] if len(parts) > 3 else ""
            protected = number == "0" or stype == "pre"
            snaps.append(SnapshotInfo(id=number, source="snapper", created=created, description=desc, protected=protected))
        if snaps:
            return snaps, ""

    rc2, out2, err2 = run(["python3", "/usr/local/bin/darkos-snapshot.py", "--list", "root"], timeout=10.0)
    if rc2 == 0:
        names = [n.strip() for n in out2.splitlines() if n.strip()]
        snaps = [
            SnapshotInfo(
                id=name,
                source="darkos-snapshot",
                created=name,
                description="Read-only root snapshot",
                protected=(i == len(names) - 1),
            )
            for i, name in enumerate(names)
        ]
        return snaps, ""
    return [], (err2 or out2 or "No snapshot tool configured (Snapper root config or Btrfs required).").strip()


def can_delete_snapshot(snapshot: SnapshotInfo) -> tuple[bool, str]:
    if snapshot.protected or snapshot.id == "0":
        return False, "This snapshot is protected (current system or latest restore point)."
    return True, "Eligible for manual removal."


def create_restore_point(reason: str = "Pre-update restore point", *, run=default_run, is_live: bool | None = None) -> tuple[str, str]:
    """Attempt to create a pre-update restore point.

    Returns (status, detail) where status is "created" | "skipped" | "failed".
    Never claims a snapshot was created if the command did not succeed.
    """
    live = os.path.exists("/run/archiso") if is_live is None else is_live
    if live:
        return "skipped", "Live ISO session: persistent restore points are unavailable."
    safe_reason = " ".join(str(reason).split())[:80] or "Pre-update restore point"
    rc, out, err = run(["pkexec", "snapper", "-c", "root", "create", "-t", "single", "-d", safe_reason], timeout=60.0)
    if rc == 0:
        return "created", f"Snapper restore point created ({out.strip() or safe_reason})."
    rc2, out2, err2 = run(["pkexec", "python3", "/usr/local/bin/darkos-snapshot.py", "--take"], timeout=60.0)
    if rc2 == 0:
        return "created", "Dark-OS read-only Btrfs snapshot created."
    detail = (err or out or err2 or out2 or "No Btrfs snapshot backend succeeded.").strip()
    return "failed", detail


def run_safety_update(
    *,
    reason: str = "Update Center transaction",
    run=default_run,
    is_live: bool | None = None,
    disk_usage=shutil.disk_usage,
    history_file: Path | None = None,
    include_flatpak: bool = True,
) -> dict:
    """Execute the explicit pre-update safety sequence and record the outcome."""
    live = os.path.exists("/run/archiso") if is_live is None else is_live
    if live:
        return {"ok": False, "stage": "live-check", "message": "Updates are disabled on the live ISO."}

    preflight = validate_environment(run=run, disk_usage=disk_usage)
    if not preflight.ok:
        return {
            "ok": False,
            "stage": "preflight",
            "message": "Pre-update checks failed: " + " ".join(preflight.issues),
        }

    snap_status, snap_detail = create_restore_point(reason, run=run, is_live=live)
    rc, out, err = run(["pkexec", "pacman", "-Syu", "--noconfirm"], timeout=3600.0)
    ok = rc == 0
    fp_msg = ""
    if ok and include_flatpak:
        rc_fp, out_fp, err_fp = run(["flatpak", "update", "--user", "--noninteractive", "-y"], timeout=600.0)
        if rc_fp == 0:
            fp_msg = " Flatpak apps updated."
        elif rc_fp != 127:
            fp_msg = f" Flatpak update reported exit {rc_fp}: {(err_fp or out_fp).strip()}"

    record = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "ok": ok,
        "exit_code": rc,
        "snapshot_status": snap_status,
        "snapshot_detail": snap_detail,
        "summary": (("System updated successfully." + fp_msg) if ok else f"Update failed (exit {rc})."),
    }
    try:
        record_history(record, path=history_file)
    except OSError:
        pass
    return {
        "ok": ok,
        "stage": "complete" if ok else "pacman",
        "snapshot_status": snap_status,
        "snapshot_detail": snap_detail,
        "message": record["summary"],
        "log": ((out or "") + "\n" + (err or "")).strip()[-6000:],
    }


def recovery_instructions() -> str:
    return (
        "Snapshots are local restore points, NOT complete backups.\n\n"
        "1. Bootable GRUB rollback (when Snapper + grub-btrfs are configured):\n"
        "   - Reboot and choose 'Arch Linux snapshots' in GRUB.\n"
        "   - Boot the pre-update snapshot and verify your desktop loads.\n"
        "   - Follow docs/RECOVERY.md to restore cleanly with snapper rollback.\n\n"
        "2. Manual Dark-OS Btrfs staging fallback:\n"
        "   - Run: sudo python3 /usr/local/bin/darkos-snapshot.py --list root\n"
        "   - Run: sudo python3 /usr/local/bin/darkos-snapshot.py --restore <NAME> --which root\n"
        "   - Follow the printed commands from a live/rescue environment."
    )


def format_history_row(entry: dict) -> dict:
    return {
        "timestamp": str(entry.get("timestamp", "")),
        "status": "OK" if entry.get("ok") else "FAILED",
        "snapshot": str(entry.get("snapshot_status", "unknown")),
        "summary": str(entry.get("summary", "")),
    }


def serialize_check_report(report: UpdateCheckReport) -> str:
    return json.dumps(asdict(report), indent=2)
