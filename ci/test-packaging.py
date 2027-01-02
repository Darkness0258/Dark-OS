#!/usr/bin/env python3
"""Tests for the modular Dark-OS PKGBUILDs under packaging/.

Verifies:
- All 8 expected packages exist with valid metadata (pkgname, pkgver, pkgrel, license).
- Every source file explicitly copied by a PKGBUILD exists in airootfs/.
- No two packages claim ownership of the same target path under $pkgdir.
- packaging/build-repo.sh exists, is LF-only, and passes basic structure checks.
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG_ROOT = ROOT / "packaging"

EXPECTED_PACKAGES = (
    "darkos-shell",
    "darkos-apps",
    "darkos-config",
    "darkos-settings",
    "darkos-security",
    "darkos-store",
    "darkos-installer",
    "darkos-meta",
)


def parse_install_targets(text: str) -> list[tuple[str, str]]:
    """Extract literal (source_rel, target_rel) pairs from simple install lines."""
    pairs = []
    for line in text.splitlines():
        m = re.search(r'"\$\{_root\}/([^"$]+)"\s+"\$\{pkgdir\}/([^"$]+)"', line)
        if m:
            pairs.append((m.group(1), m.group(2)))
    return pairs


def expand_loop_items(text: str) -> list[tuple[str, str]]:
    """Expand the deterministic `for mod/app/unit in ...` install loops."""
    pairs = []
    # for mod in ... -> darkos_shell/${mod}
    for m in re.finditer(r"for mod in ([^;]+); do\s+install -Dm0644 \"\$\{_root\}/([^\"]+)\$\{mod\}\" \"\$\{pkgdir\}/([^\"]+)\$\{mod\}\"", text):
        for item in m.group(1).split():
            pairs.append((m.group(2) + item, m.group(3) + item))
    # for app in ... -> darkos-${app}.py and .desktop
    for m in re.finditer(r"for app in ([^;]+); do", text):
        for item in m.group(1).split():
            pairs.append((f"airootfs/usr/local/bin/darkos-{item}.py", f"usr/local/bin/darkos-{item}.py"))
            pairs.append((f"airootfs/usr/share/applications/darkos-{item}.desktop", f"usr/share/applications/darkos-{item}.desktop"))
    # for unit in ...
    for m in re.finditer(r"for unit in ([^;]+); do", text):
        for item in m.group(1).split():
            pairs.append((f"airootfs/etc/systemd/system/{item}", f"usr/lib/systemd/system/{item}"))
    return pairs


class PackagingTests(unittest.TestCase):
    def test_all_expected_pkgbuilds_exist_and_have_metadata(self):
        for pkg in EXPECTED_PACKAGES:
            path = PKG_ROOT / pkg / "PKGBUILD"
            self.assertTrue(path.is_file(), f"missing {path}")
            raw = path.read_bytes()
            self.assertNotIn(b"\r", raw, f"CRLF in {path}")
            text = raw.decode("utf-8")
            self.assertIn(f"pkgname={pkg}", text)
            self.assertRegex(text, r"(?m)^pkgver=[0-9]+\.[0-9]+\.[0-9]+$")
            self.assertRegex(text, r"(?m)^pkgrel=[0-9]+$")
            self.assertRegex(text, r"(?m)^license=\(")

    def test_all_referenced_sources_exist_and_no_target_conflicts(self):
        owners: dict[str, str] = {}
        missing = []
        conflicts = []
        for pkg in EXPECTED_PACKAGES:
            text = (PKG_ROOT / pkg / "PKGBUILD").read_text(encoding="utf-8")
            items = parse_install_targets(text) + expand_loop_items(text)
            for src_rel, dst_rel in items:
                if not (ROOT / src_rel).exists():
                    missing.append(f"{pkg}: missing source {src_rel}")
                if dst_rel in owners and owners[dst_rel] != pkg:
                    conflicts.append(f"{dst_rel} claimed by both {owners[dst_rel]} and {pkg}")
                owners[dst_rel] = pkg
        self.assertEqual(missing, [])
        self.assertEqual(conflicts, [])

    def test_build_repo_script_is_lf_and_lists_all_packages(self):
        script = PKG_ROOT / "build-repo.sh"
        raw = script.read_bytes()
        self.assertNotIn(b"\r", raw)
        text = raw.decode("utf-8")
        self.assertTrue(text.startswith("#!/usr/bin/env bash\n"))
        for pkg in EXPECTED_PACKAGES:
            self.assertIn(pkg, text)


if __name__ == "__main__":
    sys.exit(unittest.main(verbosity=1))
