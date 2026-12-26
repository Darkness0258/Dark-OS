"""Optional Web App launcher manager (stdlib only, no GTK).

Creates isolated browser-profile `.desktop` entries for user-requested HTTPS
URLs and removes them safely. Rejects non-HTTP(S) schemes, newlines, and unsafe
identifiers so a crafted URL or name cannot inject desktop-entry keys or shell
commands.
"""
from __future__ import annotations

import os
import re
import shutil
import urllib.parse
from dataclasses import dataclass
from pathlib import Path

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,48}$")
DESKTOP_PREFIX = "darkos-webapp-"


@dataclass(frozen=True)
class WebApp:
    slug: str
    name: str
    url: str
    desktop_path: Path
    profile_dir: Path
    browser: str


def slugify(name: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    cleaned = cleaned[:49].strip("-")
    if not cleaned or not SLUG_RE.match(cleaned):
        raise ValueError("Web app name must contain at least one letter or digit.")
    return cleaned


def validate_url(url: str) -> str:
    text = (url or "").strip()
    if any(ch in text for ch in ("\r", "\n", "\0", '"', "'")):
        raise ValueError("URL contains disallowed control or quote characters.")
    parsed = urllib.parse.urlparse(text)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Only http:// and https:// URLs are supported.")
    return text


def detect_browser(which=shutil.which) -> tuple[str, str] | None:
    """Return (kind, executable) for an installed browser, or None."""
    for kind, binary in (
        ("chromium", "chromium"),
        ("chromium", "chromium-browser"),
        ("chromium", "google-chrome-stable"),
        ("chromium", "brave"),
        ("firefox", "firefox"),
    ):
        found = which(binary)
        if found:
            return kind, found
    return None


def _apps_dir(home: Path | None = None) -> Path:
    base = home or Path.home()
    return base / ".local/share/applications"


def _profiles_root(home: Path | None = None) -> Path:
    base = home or Path.home()
    return base / ".local/share/darkos/webapps"


def _escape_desktop_value(value: str) -> str:
    return value.replace("\r", " ").replace("\n", " ").strip()


def _exec_line(kind: str, binary: str, url: str, profile_dir: Path) -> str:
    if kind == "firefox":
        return f"{binary} --new-instance --profile {profile_dir} --ssb {url}"
    return f"{binary} --user-data-dir={profile_dir} --app={url}"


def install_webapp(
    name: str,
    url: str,
    *,
    icon: str = "web-browser-symbolic",
    home: Path | None = None,
    which=shutil.which,
) -> WebApp:
    browser_info = detect_browser(which=which)
    if browser_info is None:
        raise RuntimeError("No supported browser (firefox, chromium, or brave) is installed.")
    kind, binary = browser_info
    safe_name = _escape_desktop_value(name)
    if not safe_name:
        raise ValueError("Web app name cannot be empty.")
    safe_url = validate_url(url)
    slug = slugify(safe_name)

    safe_icon = _escape_desktop_value(icon) or "web-browser-symbolic"
    if "/" in safe_icon and not Path(safe_icon).is_file():
        safe_icon = "web-browser-symbolic"

    apps_dir = _apps_dir(home)
    profile_dir = _profiles_root(home) / slug
    desktop_path = apps_dir / f"{DESKTOP_PREFIX}{slug}.desktop"
    apps_dir.mkdir(parents=True, exist_ok=True)
    profile_dir.mkdir(parents=True, exist_ok=True)

    content = "\n".join([
        "[Desktop Entry]",
        "Type=Application",
        f"Name={safe_name}",
        f"Comment=Web app ({safe_url})",
        f"Exec={_exec_line(kind, binary, safe_url, profile_dir)}",
        f"Icon={safe_icon}",
        "Terminal=false",
        "Categories=Network;WebBrowser;",
        f"X-DarkOS-WebApp-Slug={slug}",
        f"X-DarkOS-WebApp-URL={safe_url}",
        f"X-DarkOS-WebApp-Browser={kind}",
        "",
    ])
    desktop_path.write_text(content, encoding="utf-8")
    return WebApp(
        slug=slug,
        name=safe_name,
        url=safe_url,
        desktop_path=desktop_path,
        profile_dir=profile_dir,
        browser=kind,
    )


def list_webapps(home: Path | None = None) -> list[WebApp]:
    apps_dir = _apps_dir(home)
    if not apps_dir.is_dir():
        return []
    out: list[WebApp] = []
    for path in sorted(apps_dir.glob(f"{DESKTOP_PREFIX}*.desktop")):
        fields: dict[str, str] = {}
        try:
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                if "=" in line and not line.startswith("#"):
                    k, v = line.split("=", 1)
                    fields[k.strip()] = v.strip()
        except OSError:
            continue
        slug = fields.get("X-DarkOS-WebApp-Slug") or path.stem.removeprefix(DESKTOP_PREFIX)
        if not SLUG_RE.match(slug):
            continue
        out.append(
            WebApp(
                slug=slug,
                name=fields.get("Name") or slug,
                url=fields.get("X-DarkOS-WebApp-URL") or "",
                desktop_path=path,
                profile_dir=_profiles_root(home) / slug,
                browser=fields.get("X-DarkOS-WebApp-Browser") or "unknown",
            )
        )
    return out


def remove_webapp(slug: str, *, delete_profile: bool = False, home: Path | None = None) -> bool:
    if not SLUG_RE.match(slug or ""):
        raise ValueError(f"Unsafe web app slug: {slug!r}")
    desktop_path = _apps_dir(home) / f"{DESKTOP_PREFIX}{slug}.desktop"
    removed = False
    if desktop_path.is_file():
        desktop_path.unlink()
        removed = True
    if delete_profile:
        root = _profiles_root(home).resolve()
        profile_dir = (root / slug).resolve()
        # Only delete a direct child of the webapps profile root, never follow outside.
        if profile_dir.parent == root and profile_dir.is_dir() and not profile_dir.is_symlink():
            shutil.rmtree(profile_dir)
    return removed
