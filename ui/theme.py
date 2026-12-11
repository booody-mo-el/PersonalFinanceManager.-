"""Design tokens: colors (light, dark), typography and icon glyphs.

CustomTkinter accepts ``(light, dark)`` tuples and switches automatically.
Matplotlib and ttk need concrete hex values, so ``resolve()`` picks the value
for the current appearance mode.
"""
from __future__ import annotations

import tkinter.font as tkfont

import customtkinter as ctk

PALETTE: dict[str, tuple[str, str]] = {
    "bg":            ("#F2F5FA", "#060A14"),
    "sidebar":       ("#FFFFFF", "#090F1E"),
    "card":          ("#FFFFFF", "#0E1729"),
    "card_alt":      ("#F6F8FC", "#0B1323"),
    "card_hover":    ("#EEF3FA", "#142039"),
    "border":        ("#E2E8F0", "#1B2842"),
    "input":         ("#F8FAFC", "#0A1222"),
    "text":          ("#0F172A", "#E6EDF7"),
    "muted":         ("#64748B", "#8C9CB8"),
    "faint":         ("#94A3B8", "#56657F"),
    "accent":        ("#0891B2", "#22D3EE"),
    "accent_hover":  ("#0E7490", "#06B6D4"),
    "accent_soft":   ("#E0F7FC", "#0B2A3A"),
    "accent_text":   ("#FFFFFF", "#04111D"),
    "blue":          ("#2563EB", "#3B82F6"),
    "blue_hover":    ("#1D4ED8", "#2563EB"),
    "good":          ("#047857", "#34D399"),
    "good_soft":     ("#DCFCE7", "#0B2E24"),
    "bad":           ("#DC2626", "#FB7185"),
    "bad_soft":      ("#FEE2E2", "#3A1420"),
    "warn":          ("#B45309", "#FBBF24"),
    "warn_soft":     ("#FEF3C7", "#33270B"),
    "critical":      ("#C2410C", "#FB923C"),
    "critical_soft": ("#FFEDD5", "#3A1E0C"),
    "neutral_btn":   ("#E8EEF6", "#16223A"),
    "neutral_hover": ("#DCE4EF", "#1E2D4B"),
    # data-viz series (validated categorical slots 1 & 2, stepped per mode)
    "income":        ("#2A78D6", "#3987E5"),
    "expense":       ("#EB6834", "#D95926"),
    "grid":          ("#E8EDF4", "#1A2640"),
}

LEVEL_COLORS = {
    "normal": ("good", "good_soft"),
    "warning": ("warn", "warn_soft"),
    "critical": ("critical", "critical_soft"),
    "exceeded": ("bad", "bad_soft"),
}

FONT_FAMILY = "Segoe UI"
ICONS = {
    "dashboard": "\uF246", "transactions": "\uE8AB", "income": "\uE74A", "expense": "\uE74B",
    "categories": "\uE8EC", "budgets": "\uEB05", "groups": "\uE716", "members": "\uE77B",
    "analytics": "\uE9D2", "reports": "\uE9F9", "settings": "\uE713", "add": "\uE710", "edit": "\uE70F",
    "delete": "\uE74D", "search": "\uE721", "export": "\uE896", "import": "\uE898", "warning": "\uE7BA",
    "check": "\uE73E", "bank": "\uE825", "card": "\uE8C7", "wallet": "\uE8C7", "calendar": "\uE787",
    "prev": "\uE76B", "next": "\uE76C", "chart": "\uE9D2", "insight": "\uE82F", "info": "\uE946",
    "person_add": "\uE8FA", "pie": "\uEB05", "list": "\uE8FD", "swap": "\uE8AB", "money": "\uE825",
    "trend_up": "\uE70E", "trend_down": "\uE70D", "close": "\uE711", "refresh": "\uE72C",
    "save": "\uE74E", "folder": "\uE8B7", "moon": "\uE708", "sun": "\uE706", "handshake": "\uE73E",
    "receipt": "\uE8A5",
}
_icon_family: str | None = None


def color(name: str) -> tuple[str, str]:
    return PALETTE[name]


def is_dark() -> bool:
    return ctk.get_appearance_mode().lower() == "dark"


def resolve(name_or_tuple) -> str:
    """Concrete hex for the active mode (accepts a palette key or a tuple)."""
    pair = PALETTE[name_or_tuple] if isinstance(name_or_tuple, str) else name_or_tuple
    return pair[1] if is_dark() else pair[0]


def icon_family() -> str:
    """Segoe Fluent Icons (Win 11) -> Segoe MDL2 Assets (Win 10) fallback."""
    global _icon_family
    if _icon_family is None:
        families = set(tkfont.families())
        _icon_family = next((f for f in ("Segoe Fluent Icons", "Segoe MDL2 Assets") if f in families), "")
    return _icon_family


def has_icons() -> bool:
    return bool(icon_family())


def icon(name: str) -> str:
    return ICONS.get(name, "") if has_icons() else ""


_font_cache: dict = {}


def font(size: int = 13, weight: str = "normal") -> ctk.CTkFont:
    key = (size, weight)
    if key not in _font_cache:
        _font_cache[key] = ctk.CTkFont(family=FONT_FAMILY, size=size, weight=weight)
    return _font_cache[key]


def icon_font(size: int = 16) -> ctk.CTkFont:
    key = ("icon", size)
    if key not in _font_cache:
        _font_cache[key] = ctk.CTkFont(family=icon_family() or FONT_FAMILY, size=size)
    return _font_cache[key]


def blend(hex_a: str, hex_b: str, t: float) -> str:
    """Mix two hex colours (t=0 -> a, t=1 -> b). Used for tinted icon chips."""
    a = [int(hex_a[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(hex_b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02X}" for x, y in zip(a, b))


def tint(hex_color: str) -> tuple[str, str]:
    """Soft background tint of a colour for both modes."""
    return blend(hex_color, PALETTE["card"][0], 0.86), blend(hex_color, PALETTE["card"][1], 0.78)
