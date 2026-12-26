"""Multilingual, keyboard-layout, and RTL groundwork helpers (stdlib only).

Prioritizes English (LTR), Urdu (RTL + bidi handling), and Japanese input
method discovery (`fcitx5` / `ibus`). Honest status: reports missing fonts or
input-method frameworks instead of claiming full localized translations.
"""
from __future__ import annotations

import shutil
import unicodedata
from dataclasses import dataclass

SUPPORTED_LOCALES = {
    "en": {"label": "English", "direction": "ltr", "locale": "en_US.UTF-8"},
    "ur": {"label": "Urdu (\u0627\u0631\u062f\u0648)", "direction": "rtl", "locale": "ur_PK.UTF-8"},
    "ja": {"label": "Japanese (\u65e5\u672c\u8a9e)", "direction": "ltr", "locale": "ja_JP.UTF-8"},
}

KEYBOARD_LAYOUTS = (
    ("us", "English (US)"),
    ("pk", "Urdu (Pakistan)"),
    ("jp", "Japanese (JP)"),
    ("gb", "English (UK)"),
    ("de", "German"),
    ("fr", "French"),
    ("es", "Spanish"),
    ("ar", "Arabic"),
)


@dataclass(frozen=True)
class InputMethodStatus:
    framework: str | None
    available: bool
    japanese_ready: bool
    note: str


def text_direction(text: str, locale: str = "en") -> str:
    """Return 'rtl' or 'ltr' based on locale and Unicode bidirectional class."""
    lang = (locale or "en").split("_", 1)[0].split("-", 1)[0].lower()
    if SUPPORTED_LOCALES.get(lang, {}).get("direction") == "rtl":
        return "rtl"
    for ch in text or "":
        bidi = unicodedata.bidirectional(ch)
        if bidi in ("AL", "R"):
            return "rtl"
        if bidi == "L":
            return "ltr"
    return "ltr"


def contains_urdu_script(text: str) -> bool:
    return any("\u0600" <= ch <= "\u06ff" or "\ufb50" <= ch <= "\ufdff" or "\ufe70" <= ch <= "\ufeff" for ch in (text or ""))


def contains_japanese_script(text: str) -> bool:
    return any(
        "\u3040" <= ch <= "\u30ff" or "\u4e00" <= ch <= "\u9fff"
        for ch in (text or "")
    )


def detect_input_method(which=shutil.which) -> InputMethodStatus:
    """Detect whether fcitx5 or ibus is installed for CJK / Japanese input."""
    if which("fcitx5"):
        mozc = bool(which("mozc_server") or which("fcitx5-configtool"))
        return InputMethodStatus(
            framework="fcitx5",
            available=True,
            japanese_ready=mozc,
            note="fcitx5 detected." + (" Install fcitx5-mozc for Japanese kana/kanji." if not mozc else " Ready for Japanese configuration."),
        )
    if which("ibus"):
        return InputMethodStatus(
            framework="ibus",
            available=True,
            japanese_ready=False,
            note="ibus detected. Install ibus-mozc or ibus-anthy for Japanese input.",
        )
    return InputMethodStatus(
        framework=None,
        available=False,
        japanese_ready=False,
        note="No IME framework installed. Install fcitx5 and fcitx5-mozc (opt-in) for Japanese input.",
    )


def hyprland_kb_layout_expr(layouts: list[str]) -> tuple[bool, str]:
    """Build a safe Hyprland Lua expression for keyboard layouts."""
    allowed = {code for code, _label in KEYBOARD_LAYOUTS}
    chosen = [code.strip().lower() for code in layouts if code.strip().lower() in allowed]
    if not chosen:
        return False, "No supported keyboard layouts selected."
    joined = ",".join(dict.fromkeys(chosen))
    return True, f'hl.config({{ input = {{ kb_layout = "{joined}" }} }})'
