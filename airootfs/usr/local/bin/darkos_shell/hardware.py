"""Hardware detection, driver policy, and compatibility diagnostics (stdlib only).

No GTK, no fabricated metrics: every field is read from real system files or
standard diagnostic commands, or reported explicitly as "Unavailable".

NVIDIA policy (docs/MASTER-PLAN.md H3):
  - Never install or recommend `nvidia-open` on Maxwell/Pascal/Volta GPUs
    (such as GeForce 940MX — Arch's 590+ nvidia-open dropped pre-Turing).
  - Virtual machines always default to software/paravirtual rendering.
  - Intel and AMD GPUs use built-in Mesa drivers (`i915`/`xe`, `amdgpu`).
"""
from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path

_NVIDIA_PRE_TURING_RE = re.compile(
    r"(?i)\b(9[0-9]{2}m?x?|8[0-9]{2}m|7[0-9]{2}|6[0-9]{2}|10[0-9]{2}|gt\s*1030|titan\s*(x|xp|v)|mx1[135]0|mx2[35]0|quadro\s*(k|m|p)|tesla\s*(k|m|p|v))\b"
)
_NVIDIA_TURING_PLUS_RE = re.compile(
    r"(?i)\b(rtx\s*[2-9][0-9]{3}|gtx\s*16[0-9]{2}|mx[3-5][0-9]{2}|l4|l40|a100|h100|t4)\b"
)


@dataclass(frozen=True)
class GPUDevice:
    pci_slot: str
    vendor: str
    model: str
    driver: str
    generation: str  # "intel" | "amd" | "nvidia-legacy" | "nvidia-turing+" | "nvidia-unknown" | "vm" | "other"


@dataclass(frozen=True)
class DriverRecommendation:
    summary: str
    packages: tuple[str, ...]
    safety_note: str
    hybrid_hint: str = ""


@dataclass(frozen=True)
class WaydroidStatus:
    supported: bool
    reasons: tuple[str, ...]


@dataclass
class HardwareReport:
    cpu_model: str
    cpu_cores: int
    architecture: str
    ram_total_mb: int
    ram_avail_mb: int
    swap_total_mb: int
    firmware_mode: str
    virtualization: str
    renderer: str
    gpus: list[GPUDevice] = field(default_factory=list)
    driver_recommendation: DriverRecommendation | None = None
    storage: list[str] = field(default_factory=list)
    network: list[str] = field(default_factory=list)
    bluetooth: str = "Unavailable"
    audio: list[str] = field(default_factory=list)
    batteries: list[str] = field(default_factory=list)
    thermals: list[str] = field(default_factory=list)
    waydroid: WaydroidStatus | None = None


def _default_run(argv: list[str], timeout: float = 3.0) -> tuple[int, str]:
    try:
        done = subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=timeout)
        return done.returncode, (done.stdout or "").strip()
    except (OSError, subprocess.SubprocessError):
        return 127, ""


def _read_file(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def classify_gpu(model: str, driver: str = "") -> tuple[str, str]:
    """Return (vendor, generation) from a PCI display device description."""
    text = model.lower()
    drv = driver.lower()
    if any(tok in text for tok in ("vmware", "virtualbox", "virtio", "qxl", "bochs", "svga")) or drv in ("vmwgfx", "vboxvideo", "virtio-pci", "qxl"):
        return "Virtual", "vm"
    if "nvidia" in text or drv in ("nvidia", "nouveau"):
        if _NVIDIA_TURING_PLUS_RE.search(model):
            return "NVIDIA", "nvidia-turing+"
        if _NVIDIA_PRE_TURING_RE.search(model):
            return "NVIDIA", "nvidia-legacy"
        return "NVIDIA", "nvidia-unknown"
    if "intel" in text or drv in ("i915", "xe"):
        return "Intel", "intel"
    if any(tok in text for tok in ("amd", "ati ", "radeon")) or drv in ("amdgpu", "radeon"):
        return "AMD", "amd"
    return "Other", "other"


def parse_lspci_gpus(output: str) -> list[GPUDevice]:
    """Parse `lspci -nnk` output into GPUDevice entries."""
    gpus: list[GPUDevice] = []
    current_slot = ""
    current_model = ""
    current_driver = ""

    def flush():
        if current_slot and current_model:
            vendor, gen = classify_gpu(current_model, current_driver)
            gpus.append(GPUDevice(current_slot, vendor, current_model, current_driver or "none", gen))

    for raw in (output or "").splitlines():
        if not raw.strip():
            continue
        if not raw[0].isspace():
            flush()
            current_slot = ""
            current_model = ""
            current_driver = ""
            if any(k in raw for k in ("VGA compatible controller", "3D controller", "Display controller")):
                parts = raw.split(" ", 1)
                current_slot = parts[0]
                if len(parts) > 1 and ": " in parts[1]:
                    current_model = parts[1].split(": ", 1)[1].strip()
                else:
                    current_model = parts[1].strip() if len(parts) > 1 else raw.strip()
        elif current_slot and "Kernel driver in use:" in raw:
            current_driver = raw.split(":", 1)[1].strip()
    flush()
    return gpus


def recommend_drivers(gpus: list[GPUDevice], virtualization: str) -> DriverRecommendation:
    """Return conservative, safe GPU driver guidance (never auto-installs)."""
    is_vm = virtualization not in ("", "none", "unavailable")
    if is_vm or (gpus and all(g.generation == "vm" for g in gpus)):
        return DriverRecommendation(
            summary="Virtual machine graphics detected; use Mesa software/paravirtual rendering.",
            packages=(),
            safety_note="Do not install proprietary NVIDIA or AMD host drivers inside a VM guest.",
        )
    if not gpus:
        return DriverRecommendation(
            summary="No GPU detected via lspci; falling back to default Mesa drivers.",
            packages=(),
            safety_note="Ensure pciutils is installed for detailed GPU identification.",
        )

    gens = {g.generation for g in gpus}
    has_igpu = "intel" in gens or "amd" in gens
    has_nvidia = any(g.startswith("nvidia") for g in gens)
    hybrid_hint = (
        "Hybrid GPU laptop detected: prefer the integrated GPU for the compositor "
        "(AQ_DRM_DEVICES) and keep the discrete NVIDIA GPU for opt-in offload."
        if has_igpu and has_nvidia else ""
    )

    if "nvidia-legacy" in gens:
        return DriverRecommendation(
            summary="Legacy NVIDIA GPU (Maxwell/Pascal/Volta): keep open-source nouveau by default.",
            packages=("mesa", "vulkan-nouveau"),
            safety_note=(
                "Do NOT install nvidia-open: Arch driver 590+ dropped Maxwell/Pascal/Volta GPUs "
                "(including GeForce 940MX). If proprietary acceleration is required, AUR "
                "nvidia-580xx-dkms is strictly an advanced opt-in."
            ),
            hybrid_hint=hybrid_hint,
        )
    if "nvidia-turing+" in gens:
        return DriverRecommendation(
            summary="Modern NVIDIA GPU (Turing or newer): nvidia-open-dkms is supported as an opt-in.",
            packages=("nvidia-open-dkms", "nvidia-utils", "linux-headers"),
            safety_note=(
                "Not installed automatically in the base ISO. Keep nouveau until verified on your "
                "machine, and install linux-lts-headers too if booting linux-lts."
            ),
            hybrid_hint=hybrid_hint,
        )
    if "nvidia-unknown" in gens:
        return DriverRecommendation(
            summary="NVIDIA GPU generation could not be confirmed; keep nouveau fallback.",
            packages=("mesa", "vulkan-nouveau"),
            safety_note="Check the exact PCI device ID before installing any proprietary NVIDIA driver.",
            hybrid_hint=hybrid_hint,
        )
    if "amd" in gens:
        return DriverRecommendation(
            summary="AMD GPU: built-in amdgpu kernel driver and Mesa RADV Vulkan.",
            packages=("mesa", "vulkan-radeon"),
            safety_note="No out-of-tree driver installation needed.",
        )
    if "intel" in gens:
        return DriverRecommendation(
            summary="Intel GPU: built-in i915/xe kernel driver and Mesa ANV Vulkan.",
            packages=("mesa", "vulkan-intel"),
            safety_note="No out-of-tree driver installation needed.",
        )
    return DriverRecommendation(
        summary="Generic display adapter; using default Mesa drivers.",
        packages=("mesa",),
        safety_note="Verify kernel modesetting support for this GPU.",
    )


def check_waydroid_support(
    *,
    env: dict[str, str] | None = None,
    dev_root: Path = Path("/dev"),
    renderer: str = "",
) -> WaydroidStatus:
    """Honest Waydroid readiness check listing every unmet prerequisite."""
    env = dict(os.environ) if env is None else env
    reasons: list[str] = []
    if not env.get("WAYLAND_DISPLAY"):
        reasons.append("Not running in a Wayland session (WAYLAND_DISPLAY is unset).")
    has_binder = (dev_root / "binder").exists() or (dev_root / "binderfs").exists() or (dev_root / "anbox-binder").exists()
    if not has_binder:
        reasons.append("Kernel binder device not found (/dev/binder or /dev/binderfs missing).")
    if "llvmpipe" in (renderer or "").lower() or "software" in (renderer or "").lower():
        reasons.append("Software GL rendering detected; Waydroid is experimental and very slow without GPU acceleration.")
    return WaydroidStatus(supported=len(reasons) == 0, reasons=tuple(reasons))


def _read_batteries(power_root: Path = Path("/sys/class/power_supply")) -> list[str]:
    out: list[str] = []
    if not power_root.is_dir():
        return out
    for entry in sorted(power_root.iterdir()):
        if _read_file(entry / "type") != "Battery":
            continue
        if _read_file(entry / "scope") == "Device":
            continue
        cap = _read_file(entry / "capacity")
        status = _read_file(entry / "status") or "Unknown"
        full = _read_file(entry / "energy_full") or _read_file(entry / "charge_full")
        design = _read_file(entry / "energy_full_design") or _read_file(entry / "charge_full_design")
        health = ""
        if full.isdigit() and design.isdigit() and int(design) > 0:
            pct = round(100.0 * int(full) / int(design))
            health = f", health {pct}%"
        level = f"{cap}%" if cap else "Unavailable"
        out.append(f"{entry.name}: {level} ({status}{health})")
    return out


def _read_thermals(thermal_root: Path = Path("/sys/class/thermal")) -> list[str]:
    out: list[str] = []
    if not thermal_root.is_dir():
        return out
    for entry in sorted(thermal_root.glob("thermal_zone*")):
        kind = _read_file(entry / "type") or entry.name
        raw = _read_file(entry / "temp")
        if raw.lstrip("-").isdigit():
            celsius = int(raw) / 1000.0
            out.append(f"{kind}: {celsius:.1f} C")
    return out[:12]


def gather_hardware_report(
    run=_default_run,
    proc_root: Path = Path("/proc"),
    sys_root: Path = Path("/sys"),
    dev_root: Path = Path("/dev"),
    env: dict[str, str] | None = None,
) -> HardwareReport:
    """Gather factual hardware diagnostics with zero fabricated metrics."""
    cpu_model = "Unavailable"
    cpu_cores = os.cpu_count() or 0
    for line in _read_file(proc_root / "cpuinfo").splitlines():
        if line.lower().startswith("model name"):
            cpu_model = line.split(":", 1)[1].strip()
            break

    mem_total_kb = mem_avail_kb = swap_total_kb = 0
    for line in _read_file(proc_root / "meminfo").splitlines():
        parts = line.split()
        if len(parts) < 2 or not parts[1].isdigit():
            continue
        if parts[0] == "MemTotal:":
            mem_total_kb = int(parts[1])
        elif parts[0] == "MemAvailable:":
            mem_avail_kb = int(parts[1])
        elif parts[0] == "SwapTotal:":
            swap_total_kb = int(parts[1])

    firmware_mode = "UEFI" if (sys_root / "firmware/efi").is_dir() else "BIOS/Legacy"
    rc_virt, virt_out = run(["systemd-detect-virt"])
    virtualization = virt_out if (rc_virt == 0 and virt_out) else ("none" if rc_virt == 1 else "unavailable")

    rc_gl, gl_out = run(["glxinfo", "-B"])
    renderer = "Unavailable"
    if rc_gl == 0 and gl_out:
        for line in gl_out.splitlines():
            if "OpenGL renderer string:" in line:
                renderer = line.split(":", 1)[1].strip()
                break

    rc_pci, pci_out = run(["lspci", "-nnk"])
    gpus = parse_lspci_gpus(pci_out) if rc_pci == 0 else []
    recommendation = recommend_drivers(gpus, virtualization)

    storage: list[str] = []
    rc_blk, blk_out = run(["lsblk", "-J", "-d", "-o", "NAME,SIZE,MODEL,TRAN,ROTA"])
    if rc_blk == 0 and blk_out:
        try:
            for dev in json.loads(blk_out).get("blockdevices", []):
                name = dev.get("name", "?")
                size = dev.get("size", "")
                model = (dev.get("model") or "").strip()
                tran = dev.get("tran") or ""
                media = "HDD" if dev.get("rota") else "SSD/Flash"
                storage.append(f"{name}: {size} {media} {tran} {model}".strip())
        except ValueError:
            pass

    network: list[str] = []
    rc_ip, ip_out = run(["ip", "-brief", "link"])
    if rc_ip == 0 and ip_out:
        for line in ip_out.splitlines():
            if not line.startswith("lo "):
                network.append(" ".join(line.split()[:2]))

    bluetooth = "Unavailable"
    rc_bt, bt_out = run(["bluetoothctl", "show"], timeout=2.0)
    if rc_bt == 0 and bt_out:
        powered = "Powered: yes" in bt_out
        bluetooth = "Available (powered on)" if powered else "Available (powered off)"

    audio: list[str] = []
    rc_au, au_out = run(["aplay", "-l"])
    if rc_au == 0 and au_out:
        audio = [line.strip() for line in au_out.splitlines() if line.startswith("card ")][:8]

    return HardwareReport(
        cpu_model=cpu_model,
        cpu_cores=cpu_cores,
        architecture=platform.machine() or "unknown",
        ram_total_mb=mem_total_kb // 1024,
        ram_avail_mb=mem_avail_kb // 1024,
        swap_total_mb=swap_total_kb // 1024,
        firmware_mode=firmware_mode,
        virtualization=virtualization,
        renderer=renderer,
        gpus=gpus,
        driver_recommendation=recommendation,
        storage=storage,
        network=network,
        bluetooth=bluetooth,
        audio=audio,
        batteries=_read_batteries(sys_root / "class/power_supply"),
        thermals=_read_thermals(sys_root / "class/thermal"),
        waydroid=check_waydroid_support(env=env, dev_root=dev_root, renderer=renderer),
    )


def render_text_report(report: HardwareReport) -> str:
    lines = [
        f"CPU: {report.cpu_model} ({report.cpu_cores} cores, {report.architecture})",
        f"Memory: {report.ram_total_mb} MB total, {report.ram_avail_mb} MB available (swap: {report.swap_total_mb} MB)",
        f"Firmware: {report.firmware_mode}",
        f"Virtualization: {report.virtualization}",
        f"GL Renderer: {report.renderer}",
        "GPUs:",
    ]
    if report.gpus:
        for gpu in report.gpus:
            lines.append(f"  - [{gpu.pci_slot}] {gpu.vendor} {gpu.model} (driver: {gpu.driver}, class: {gpu.generation})")
    else:
        lines.append("  - Unavailable")
    if report.driver_recommendation:
        rec = report.driver_recommendation
        lines.append(f"Driver guidance: {rec.summary}")
        lines.append(f"  Safety: {rec.safety_note}")
        if rec.hybrid_hint:
            lines.append(f"  Hybrid: {rec.hybrid_hint}")
    lines.append("Storage: " + ("; ".join(report.storage) if report.storage else "Unavailable"))
    lines.append("Network: " + ("; ".join(report.network) if report.network else "Unavailable"))
    lines.append(f"Bluetooth: {report.bluetooth}")
    lines.append("Audio: " + ("; ".join(report.audio) if report.audio else "Unavailable"))
    lines.append("Battery: " + ("; ".join(report.batteries) if report.batteries else "No system battery reported"))
    lines.append("Thermals: " + ("; ".join(report.thermals) if report.thermals else "Unavailable"))
    if report.waydroid:
        status = "Prerequisites met" if report.waydroid.supported else "Unavailable: " + " ".join(report.waydroid.reasons)
        lines.append(f"Waydroid: {status}")
    return "\n".join(lines)


def render_json_report(report: HardwareReport) -> str:
    return json.dumps(asdict(report), indent=2)


if __name__ == "__main__":
    import sys
    rep = gather_hardware_report()
    if "--json" in sys.argv[1:]:
        print(render_json_report(rep))
    else:
        print(render_text_report(rep))
