from __future__ import annotations

import ctypes
import platform
import threading
import tkinter as tk
from tkinter import ttk
from typing import Any

try:
    import winreg
except ImportError:
    winreg = None  # type: ignore[assignment]

try:
    import darkdetect
except ImportError:
    darkdetect = None  # type: ignore[assignment]


def enable_windows_dpi_awareness() -> None:
    if platform.system() != "Windows":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def ui_font(size: int, weight: str = "normal", mono: bool = False) -> tuple[str, int, str] | tuple[str, int]:
    sys_name = platform.system()
    if mono:
        family = "Menlo" if sys_name == "Darwin" else ("Consolas" if sys_name == "Windows" else "DejaVu Sans Mono")
    else:
        family = "SF Pro Text" if sys_name == "Darwin" else ("Segoe UI" if sys_name == "Windows" else "DejaVu Sans")
    if weight == "normal":
        return (family, size)
    return (family, size, weight)


def resolve_theme(mode: str) -> str:
    if mode in ("light", "dark"):
        return mode
    if platform.system() == "Windows" and winreg is not None:
        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            ) as key:
                value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return "light" if int(value) == 1 else "dark"
        except Exception:
            pass
    if darkdetect is not None:
        try:
            return "light" if darkdetect.theme() == "Light" else "dark"
        except Exception:
            return "dark"
    return "dark"


def has_darkdetect() -> bool:
    return darkdetect is not None


def start_darkdetect_listener(callback: Any) -> bool:
    if darkdetect is None:
        return False
    threading.Thread(target=darkdetect.listener, args=(callback,), daemon=True).start()
    return True



def configure_style(root: tk.Tk, theme_name: str) -> dict[str, str]:
    root.option_add("*tearOff", False)
    style = ttk.Style(root)
    try:
        if "clam" in style.theme_names():
            style.theme_use("clam")
    except tk.TclError:
        pass

    if theme_name == "light":
        bg, card, card2 = "#eef3f8", "#ffffff", "#e7edf4"
        fg, muted = "#1c2430", "#5d6b7a"
        cyan, teal, amber, red, green = "#1998d6", "#198f83", "#c98a1a", "#c94a4a", "#1f9d68"
        field, border, footer_fg = "#f7fbff", "#c7d3df", "#516170"
        badge_on_bg, badge_on_fg = "#dff5ea", "#176746"
        badge_off_bg, badge_off_fg = "#fbe1e1", "#8d2d2d"
        text_bg, text_fg, insert_fg = "#e8edf3", "#111111", "#111111"
        short_bg, short_fg, short_hover = "#f7dada", "#8d2d2d", "#f1c4c4"
    else:
        bg, card, card2 = "#151a20", "#1d242d", "#232c37"
        fg, muted = "#edf3f8", "#8f9dab"
        cyan, teal, amber, red, green = "#59d7ff", "#27c3b2", "#f3b85a", "#e46c6c", "#38d39f"
        field, border, footer_fg = "#0f141a", "#33404d", "#c5d2de"
        badge_on_bg, badge_on_fg = "#16362f", "#98f2cb"
        badge_off_bg, badge_off_fg = "#43282c", "#ffc0c0"
        text_bg, text_fg, insert_fg = "#13171d", "#d7e3ec", "#ffffff"
        short_bg, short_fg, short_hover = "#46262a", "#ffb3b3", "#5a3136"

    root.configure(bg=bg)
    colors = {
        "bg": bg, "card": card, "card2": card2, "fg": fg, "muted": muted,
        "cyan": cyan, "teal": teal, "amber": amber, "red": red, "green": green,
        "field": field, "border": border, "footer_fg": footer_fg,
        "badge_on_bg": badge_on_bg, "badge_on_fg": badge_on_fg,
        "badge_off_bg": badge_off_bg, "badge_off_fg": badge_off_fg,
        "text_bg": text_bg, "text_fg": text_fg, "insert_fg": insert_fg,
    }

    style.configure("App.TFrame", background=bg)
    style.configure("Card.TFrame", background=card)
    style.configure("Panel.TLabelframe", background=card, foreground=fg, borderwidth=1, relief="solid", bordercolor=border)
    style.configure("Panel.TLabelframe.Label", background=card, foreground=fg, font=ui_font(11, "bold"), padding=(8, 2))
    style.configure("Header.TLabel", background=bg, foreground=fg, font=ui_font(22, "bold"))
    style.configure("SubHeader.TLabel", background=bg, foreground=muted, font=ui_font(10))
    style.configure("TLabel", background=card, foreground=fg, font=ui_font(10))
    style.configure("MutedDark.TLabel", background=bg, foreground=muted, font=ui_font(10))
    style.configure("Footer.TLabel", background=bg, foreground=footer_fg, font=ui_font(10))
    style.configure("Subtle.TLabel", background=card, foreground=muted, font=ui_font(10))
    style.configure("Section.TLabel", background=card, foreground=fg, font=ui_font(11, "bold"))
    style.configure("BigValue.TLabel", background=card, foreground=cyan, font=ui_font(20, "bold", mono=True), anchor="w")
    style.configure("SmallValue.TLabel", background=card, foreground=fg, font=ui_font(12, "bold", mono=True), anchor="w")
    style.configure("TileTitle.TLabel", background=card, foreground=muted, font=ui_font(10))
    style.configure("TileValue.TLabel", background=card, foreground=fg, font=ui_font(13, "bold"), anchor="w")
    _configure_button_and_input_styles(root, style, theme_name, colors)
    return colors


def _configure_button_and_input_styles(
    root: tk.Tk,
    style: ttk.Style,
    theme_name: str,
    colors: dict[str, str],
) -> None:
    card = colors["card"]
    card2 = colors["card2"]
    fg = colors["fg"]
    muted = colors["muted"]
    cyan = colors["cyan"]
    teal = colors["teal"]
    amber = colors["amber"]
    red = colors["red"]
    field = colors["field"]
    border = colors["border"]
    insert_fg = colors["insert_fg"]
    badge_on_bg = colors["badge_on_bg"]
    badge_on_fg = colors["badge_on_fg"]
    badge_off_bg = colors["badge_off_bg"]
    badge_off_fg = colors["badge_off_fg"]
    short_bg = "#46262a" if theme_name == "dark" else "#f7dada"
    short_fg = "#ffb3b3" if theme_name == "dark" else "#8d2d2d"
    short_hover = "#5a3136" if theme_name == "dark" else "#f1c4c4"

    style.configure("Primary.TButton", font=ui_font(10, "bold"), padding=(12, 8), background=cyan, foreground="#081018")
    style.map("Primary.TButton", background=[("active", "#7be3ff" if theme_name == "dark" else "#38b2eb"), ("pressed", "#29b6e6"), ("disabled", card2)], foreground=[("disabled", muted)])
    style.configure("Secondary.TButton", font=ui_font(10), padding=(10, 7), background=card2, foreground=fg)
    style.map("Secondary.TButton", background=[("active", "#323e4d" if theme_name == "dark" else "#d6e0ec"), ("pressed", "#3e4d60" if theme_name == "dark" else "#c4d2e3"), ("disabled", card)], foreground=[("disabled", muted)])
    style.configure("Danger.TButton", font=ui_font(10, "bold"), padding=(12, 8), background=red, foreground="#ffffff")
    style.map("Danger.TButton", background=[("active", "#ef7e7e"), ("pressed", "#b84444"), ("disabled", card2)], foreground=[("disabled", muted)])
    style.configure("Preset.TButton", font=ui_font(10, "bold"), padding=(10, 8), background=teal, foreground="#081018" if theme_name == "dark" else "#ffffff")
    style.map("Preset.TButton", background=[("active", "#45dbc9" if theme_name == "dark" else "#12a596"), ("pressed", "#1aa192"), ("disabled", card2)], foreground=[("disabled", muted)])
    style.configure("Nav.TButton", font=ui_font(10, "bold"), padding=(14, 8), background=card2, foreground=fg)
    style.map("Nav.TButton", background=[("active", "#323e4d" if theme_name == "dark" else "#d6e0ec")])
    style.configure("NavActive.TButton", font=ui_font(10, "bold"), padding=(14, 8), background=cyan, foreground="#081018")
    style.map("NavActive.TButton", background=[("active", "#7be3ff" if theme_name == "dark" else "#38b2eb")])
    style.configure("Mode.TButton", font=ui_font(10, "bold"), padding=(12, 7), background=card2, foreground=fg, width=8)
    style.map("Mode.TButton", background=[("active", "#323e4d" if theme_name == "dark" else "#d6e0ec")])
    style.configure("ModeActive.TButton", font=ui_font(10, "bold"), padding=(12, 7), background=amber, foreground="#1f1a10", width=8)
    style.map("ModeActive.TButton", background=[("active", "#ffd074")])
    style.configure("ModeShort.TButton", font=ui_font(10, "bold"), padding=(12, 7), background=short_bg, foreground=short_fg, width=8)
    style.map("ModeShort.TButton", background=[("active", short_hover)])
    style.configure("ModeShortActive.TButton", font=ui_font(10, "bold"), padding=(12, 7), background=red, foreground="#ffffff", width=8)
    style.map("ModeShortActive.TButton", background=[("active", "#ef7e7e")])

    style.configure("Field.TEntry", fieldbackground=field, foreground=fg, bordercolor=border, lightcolor=border, darkcolor=border, insertcolor=insert_fg, padding=(10, 7))
    style.map("Field.TEntry", bordercolor=[("focus", cyan)], lightcolor=[("focus", cyan)], darkcolor=[("focus", cyan)])
    style.configure("Field.TCombobox", fieldbackground=field, background=field, foreground=fg, arrowcolor=cyan, bordercolor=border, lightcolor=border, darkcolor=border, padding=(8, 6))
    style.map(
        "Field.TCombobox",
        fieldbackground=[("readonly", field), ("active", field)],
        background=[("readonly", field), ("active", card2)],
        foreground=[("readonly", fg), ("disabled", muted)],
        bordercolor=[("focus", cyan), ("readonly", border)],
        lightcolor=[("focus", cyan), ("readonly", border)],
        darkcolor=[("focus", cyan), ("readonly", border)],
        arrowcolor=[("active", cyan), ("readonly", cyan)],
    )
    style.configure(
        "Field.TCheckbutton",
        background=card,
        foreground=fg,
        font=ui_font(10),
        padding=(2, 2),
        indicatorcolor=field,
        indicatorbackground=field,
        indicatorforeground="#081018" if theme_name == "dark" else "#ffffff",
    )
    style.map(
        "Field.TCheckbutton",
        background=[("active", card)],
        foreground=[("active", cyan)],
        indicatorcolor=[("selected", cyan), ("active", border)],
        indicatorbackground=[("selected", cyan), ("active", card2)],
    )
    style.configure(
        "Vertical.TScrollbar",
        troughcolor=field,
        background=card2,
        bordercolor=border,
        lightcolor=card2,
        darkcolor=card2,
        arrowcolor=cyan,
        gripcount=0,
    )
    style.map(
        "Vertical.TScrollbar",
        background=[("active", border), ("pressed", cyan)],
        arrowcolor=[("active", fg)],
    )
    style.configure("Seq.Treeview", background=field, fieldbackground=field, foreground=fg, bordercolor=border, rowheight=28, font=ui_font(10))
    style.map("Seq.Treeview", background=[("selected", cyan)], foreground=[("selected", "#081018")])
    style.configure("Seq.Treeview.Heading", background=card2, foreground=fg, font=ui_font(10, "bold"), relief="flat")
    style.map("Seq.Treeview.Heading", background=[("active", card2)])
    style.configure("Seq.Horizontal.TProgressbar", troughcolor=field, background=cyan, bordercolor=border, lightcolor=cyan, darkcolor=cyan)
    root.option_add("*TCombobox*Listbox.background", field)
    root.option_add("*TCombobox*Listbox.foreground", fg)
    root.option_add("*TCombobox*Listbox.selectBackground", cyan)
    root.option_add("*TCombobox*Listbox.selectForeground", "#081018" if theme_name == "dark" else "#ffffff")
    style.configure("StateBadgeOn.TLabel", background=badge_on_bg, foreground=badge_on_fg, font=ui_font(11, "bold"), padding=(12, 5), anchor="center", width=10)
    style.configure("StateBadgeOff.TLabel", background=badge_off_bg, foreground=badge_off_fg, font=ui_font(11, "bold"), padding=(12, 5), anchor="center", width=10)

