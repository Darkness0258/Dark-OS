#!/usr/bin/env python3
"""Tests for web-app launchers (webapps.py), multilingual/RTL helpers (i18n.py),
and Store package-ID validation. Pure Python, stdlib only.
"""
import importlib.util
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


webapps = _load("darkos_webapps", "airootfs/usr/local/bin/darkos_shell/webapps.py")
i18n = _load("darkos_i18n", "airootfs/usr/local/bin/darkos_shell/i18n.py")


class WebAppTests(unittest.TestCase):
    def test_validates_urls_and_rejects_injection(self):
        self.assertEqual(webapps.validate_url("https://example.org/app"), "https://example.org/app")
        for bad in ("javascript:alert(1)", "file:///etc/passwd", "https://a.test\nExec=rm", "https://a.test'x"):
            with self.assertRaises(ValueError, msg=bad):
                webapps.validate_url(bad)

    def test_install_list_and_safe_remove_webapp(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            app = webapps.install_webapp(
                "My Docs!",
                "https://docs.example.org",
                home=home,
                which=lambda b: "/usr/bin/firefox" if b == "firefox" else None,
            )
            self.assertEqual(app.slug, "my-docs")
            self.assertTrue(app.desktop_path.is_file())
            self.assertTrue(app.profile_dir.is_dir())
            listed = webapps.list_webapps(home=home)
            self.assertEqual(len(listed), 1)
            self.assertEqual(listed[0].url, "https://docs.example.org")

            # Remove launcher only: isolated profile stays unless delete_profile=True
            self.assertTrue(webapps.remove_webapp("my-docs", delete_profile=False, home=home))
            self.assertFalse(app.desktop_path.exists())
            self.assertTrue(app.profile_dir.is_dir())
            webapps.remove_webapp("my-docs", delete_profile=True, home=home)
            self.assertFalse(app.profile_dir.exists())

            with self.assertRaises(ValueError):
                webapps.remove_webapp("../escape", delete_profile=True, home=home)

    def test_missing_browser_raises_clear_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(RuntimeError):
                webapps.install_webapp("Docs", "https://example.org", home=Path(tmp), which=lambda _b: None)


class I18nAndStoreIdTests(unittest.TestCase):
    def test_urdu_rtl_japanese_and_mixed_text(self):
        self.assertEqual(i18n.text_direction("Hello world", "en_US.UTF-8"), "ltr")
        self.assertEqual(i18n.text_direction("Hello", "ur_PK.UTF-8"), "rtl")
        self.assertEqual(i18n.text_direction("سلام Dark-OS"), "rtl")
        self.assertTrue(i18n.contains_urdu_script("سلام Dark-OS"))
        self.assertTrue(i18n.contains_japanese_script("日本語入力"))
        self.assertFalse(i18n.contains_urdu_script("English only"))

    def test_ime_detection_and_kb_layout_expr(self):
        absent = i18n.detect_input_method(which=lambda _n: None)
        self.assertFalse(absent.available)
        fcitx = i18n.detect_input_method(which=lambda n: f"/usr/bin/{n}" if n in ("fcitx5", "mozc_server") else None)
        self.assertTrue(fcitx.japanese_ready)

        ok, expr = i18n.hyprland_kb_layout_expr(["us", "pk", "jp", "evil;os.execute()"])
        self.assertTrue(ok)
        self.assertEqual(expr, 'hl.config({ input = { kb_layout = "us,pk,jp" } })')
        self.assertFalse(i18n.hyprland_kb_layout_expr(["invalid"])[0])

    def test_store_validates_package_ids_and_avoids_interpolation(self):
        text = (ROOT / "airootfs/usr/local/bin/darkos-store.py").read_text(encoding="utf-8")
        self.assertIn("def is_valid_package_id(", text)
        self.assertNotIn("shlex.quote(pkg)", text)
        self.assertIn('"darkos-store", pkg', text)
        self.assertIn('"darkos-store", target', text)
        m = re.search(r'PKG_ID_RE = re\.compile\(r"([^"]+)"\)', text)
        self.assertIsNotNone(m)
        pat = re.compile(m.group(1))
        self.assertTrue(pat.match("firefox"))
        self.assertTrue(pat.match("org.signal.Signal"))
        self.assertFalse(pat.match("foo;rm -rf /"))
        self.assertFalse(pat.match("foo bar"))


if __name__ == "__main__":
    sys.exit(unittest.main(verbosity=1))
