from __future__ import annotations

import time
from collections import deque
import tkinter as tk
from tkinter import ttk
from typing import Optional


class MetricTile(ttk.Frame):
    def __init__(
        self,
        master: tk.Widget,
        title: str,
        value_var: tk.StringVar,
        value_style: str = "TileValue.TLabel",
    ) -> None:
        super().__init__(master, padding=(14, 10), style="Card.TFrame")
        self.header_frame = ttk.Frame(self, style="Card.TFrame")
        self.header_frame.pack(fill=tk.X)
        ttk.Label(self.header_frame, text=title, style="TileTitle.TLabel").pack(side=tk.LEFT, anchor="w")
        ttk.Label(self, textvariable=value_var, style=value_style).pack(anchor="w", pady=(6, 0))


class CommLed(tk.Canvas):
    """Small theme-aware status LED indicating active serial/LAN polling."""

    def __init__(self, master: tk.Widget, size: int = 12) -> None:
        super().__init__(master, width=size, height=size, highlightthickness=0, bd=0)
        self._size = size
        self._state = "off"
        self._pulse_after_id: Optional[str] = None
        self._last_toggle_ts = 0.0
        self._colors = {
            "bg": "#1d242d",
            "off": "#4a5565",
            "idle": "#25303b",
            "pulse": "#38d39f",
            "error": "#e46c6c",
            "ring": "#33404d",
        }
        self._oval = self.create_oval(1, 1, size - 2, size - 2, fill=self._colors["off"], outline=self._colors["ring"])

    def apply_theme(self, theme_colors: dict[str, str]) -> None:
        self._colors.update({
            "bg": theme_colors["card"],
            "off": theme_colors["border"],
            "idle": theme_colors["card2"],
            "pulse": theme_colors["green"],
            "error": theme_colors["red"],
            "ring": theme_colors["border"],
        })
        self.configure(bg=self._colors["bg"])
        self._redraw()

    def set_state(self, state: str) -> None:
        if self._pulse_after_id is not None:
            try:
                self.after_cancel(self._pulse_after_id)
            except Exception:
                pass
            self._pulse_after_id = None
        self._state = state
        self._redraw()

    def pulse(self, min_interval_s: float = 0.45) -> None:
        now = time.monotonic()
        if self._state == "error" or (now - self._last_toggle_ts) >= min_interval_s:
            self._last_toggle_ts = now
            self._state = "idle" if self._state == "pulse" else "pulse"
            self._redraw()

    def _finish_pulse(self) -> None:
        self._pulse_after_id = None
        if self._state == "pulse":
            self._state = "idle"
            self._redraw()

    def _redraw(self) -> None:
        fill = self._colors.get(self._state, self._colors["off"])
        self.itemconfigure(self._oval, fill=fill, outline=self._colors["ring"])


class LiveChart(tk.Canvas):
    """Lightweight circular-buffer multi-trace chart using pure tk.Canvas."""

    def __init__(self, master: tk.Widget, max_points: int = 400, height: int = 165) -> None:
        super().__init__(master, height=height, highlightthickness=1, bd=0)
        self._max_points = max_points
        self._samples: dict[str, deque[float]] = {
            "V": deque(maxlen=max_points),
            "I": deque(maxlen=max_points),
            "P": deque(maxlen=max_points),
            "T": deque(maxlen=max_points),
        }
        self._visible: dict[str, bool] = {"V": True, "I": True, "P": True, "T": False}
        self._colors: dict[str, str] = {
            "bg": "#0f141a",
            "grid": "#26313d",
            "text": "#8f9dab",
            "border": "#33404d",
            "V": "#59d7ff",
            "I": "#f3b85a",
            "P": "#38d39f",
            "T": "#e46c6c",
        }
        self.bind("<Configure>", lambda _e: self.redraw())

    def apply_theme(self, theme_colors: dict[str, str]) -> None:
        self._colors.update({
            "bg": theme_colors["field"],
            "grid": theme_colors["border"],
            "text": theme_colors["muted"],
            "border": theme_colors["border"],
            "V": theme_colors["cyan"],
            "I": theme_colors["amber"],
            "P": theme_colors["green"],
            "T": theme_colors["red"],
        })
        self.configure(bg=self._colors["bg"], highlightbackground=self._colors["border"])
        self.redraw()

    def set_visible(self, key: str, visible: bool) -> None:
        if key in self._visible:
            self._visible[key] = visible
            self.redraw()

    def append(self, v: float, i: float, p: float, temp: float) -> None:
        self._samples["V"].append(v)
        self._samples["I"].append(i)
        self._samples["P"].append(p)
        self._samples["T"].append(temp)
        self.redraw()

    def clear(self) -> None:
        for buf in self._samples.values():
            buf.clear()
        self.redraw()

    def redraw(self) -> None:
        self.delete("all")
        w = max(self.winfo_width(), 120)
        h = max(self.winfo_height(), 80)
        pad_x, pad_y = 8, 12

        for frac in (0.25, 0.5, 0.75):
            y = pad_y + (h - 2 * pad_y) * frac
            self.create_line(pad_x, y, w - pad_x, y, fill=self._colors["grid"], dash=(2, 4))

        active = [k for k, vis in self._visible.items() if vis and len(self._samples[k]) >= 2]
        if not active:
            self.create_text(w // 2, h // 2, text="Waiting for live samples...", fill=self._colors["text"])
            return

        legend_x = pad_x + 4
        for key in active:
            vals = list(self._samples[key])
            vmin, vmax = min(vals), max(vals)
            span = max(vmax - vmin, 1e-3)
            n = len(vals)
            pts: list[float] = []
            for idx, val in enumerate(vals):
                x = pad_x + (idx / max(n - 1, 1)) * (w - 2 * pad_x)
                y = (h - pad_y) - ((val - vmin) / span) * (h - 2 * pad_y)
                pts.extend((x, y))
            self.create_line(*pts, fill=self._colors[key], width=2, smooth=False)
            lbl = f"{key}: {vals[-1]:.2f}"
            self.create_text(legend_x, 8, text=lbl, anchor="nw", fill=self._colors[key])
            legend_x += 76

