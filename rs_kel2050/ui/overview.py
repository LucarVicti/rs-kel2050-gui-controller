from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING

from rs_kel2050.client import VALID_MODES
from rs_kel2050.ui.widgets import LiveChart

if TYPE_CHECKING:
    from rs_kel2050.ui.app import RSKEL2050App


def build_overview_page(app: RSKEL2050App, parent: tk.Widget) -> ttk.Frame:
    page = ttk.Frame(parent, style="App.TFrame")
    page.columnconfigure(0, weight=1)
    page.columnconfigure(1, weight=1)
    page.rowconfigure(0, weight=0)
    page.rowconfigure(1, weight=1)

    live = ttk.LabelFrame(page, text="Live Measurements", style="Panel.TLabelframe", padding=14)
    live.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
    live.columnconfigure(0, weight=1)
    live.columnconfigure(1, weight=1)

    badge_row = ttk.Frame(live, style="Card.TFrame")
    badge_row.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
    ttk.Label(badge_row, text="Load Input:", style="Section.TLabel").pack(side=tk.LEFT, padx=(0, 8))
    app.input_badge = ttk.Label(badge_row, textvariable=app.input_status_var, style="StateBadgeOff.TLabel")
    app.input_badge.pack(side=tk.LEFT, padx=(0, 18))
    ttk.Label(badge_row, text="Polarity:", style="Section.TLabel").pack(side=tk.LEFT, padx=(0, 8))
    app.polarity_badge = ttk.Label(badge_row, textvariable=app.polarity_var, style="StateBadgeOn.TLabel")
    app.polarity_badge.pack(side=tk.LEFT)

    ttk.Label(live, text="Voltage (V)", style="Subtle.TLabel").grid(row=1, column=0, sticky="w")
    ttk.Label(live, textvariable=app.v_meas_var, style="BigValue.TLabel").grid(row=2, column=0, sticky="w", pady=(2, 6))
    ttk.Label(live, text="Current (A)", style="Subtle.TLabel").grid(row=1, column=1, sticky="w")
    ttk.Label(live, textvariable=app.i_meas_var, style="BigValue.TLabel").grid(row=2, column=1, sticky="w", pady=(2, 6))

    ttk.Label(live, text="Power (W)", style="Subtle.TLabel").grid(row=3, column=0, sticky="w")
    ttk.Label(live, textvariable=app.p_meas_var, style="BigValue.TLabel").grid(row=4, column=0, sticky="w", pady=(2, 6))
    ttk.Label(live, text="Heatsink Temp (°C)", style="Subtle.TLabel").grid(row=3, column=1, sticky="w")
    ttk.Label(live, textvariable=app.temp_var, style="BigValue.TLabel").grid(row=4, column=1, sticky="w", pady=(2, 6))

    ttk.Separator(live, orient="horizontal").grid(row=5, column=0, columnspan=2, sticky="ew", pady=(4, 10))
    ttk.Label(live, text="Stored Setpoints", style="Section.TLabel").grid(row=6, column=0, columnspan=2, sticky="w", pady=(0, 6))

    sp_grid = ttk.Frame(live, style="Card.TFrame")
    sp_grid.grid(row=7, column=0, columnspan=2, sticky="ew")
    for i in range(4):
        sp_grid.columnconfigure(i, weight=1)
    ttk.Label(sp_grid, text="CV Set", style="Subtle.TLabel").grid(row=0, column=0, sticky="w")
    ttk.Label(sp_grid, textvariable=app.v_set_read_var, style="SmallValue.TLabel").grid(row=1, column=0, sticky="w")
    ttk.Label(sp_grid, text="CC Set", style="Subtle.TLabel").grid(row=0, column=1, sticky="w")
    ttk.Label(sp_grid, textvariable=app.i_set_read_var, style="SmallValue.TLabel").grid(row=1, column=1, sticky="w")
    ttk.Label(sp_grid, text="CR Set", style="Subtle.TLabel").grid(row=0, column=2, sticky="w")
    ttk.Label(sp_grid, textvariable=app.r_set_read_var, style="SmallValue.TLabel").grid(row=1, column=2, sticky="w")
    ttk.Label(sp_grid, text="CW Set", style="Subtle.TLabel").grid(row=0, column=3, sticky="w")
    ttk.Label(sp_grid, textvariable=app.p_set_read_var, style="SmallValue.TLabel").grid(row=1, column=3, sticky="w")

    ttk.Label(live, textvariable=app.limits_info_var, style="Subtle.TLabel").grid(row=8, column=0, columnspan=2, sticky="w", pady=(10, 8))

    energy_row = ttk.Frame(live, style="Card.TFrame")
    energy_row.grid(row=9, column=0, columnspan=2, sticky="ew")
    ttk.Label(energy_row, text="Accumulated:", style="Section.TLabel").pack(side=tk.LEFT, padx=(0, 10))
    ttk.Label(energy_row, textvariable=app.ah_var, style="SmallValue.TLabel").pack(side=tk.LEFT, padx=(0, 14))
    ttk.Label(energy_row, textvariable=app.wh_var, style="SmallValue.TLabel").pack(side=tk.LEFT, padx=(0, 14))
    ttk.Button(energy_row, text="Reset Ah/Wh", style="Secondary.TButton", command=app._reset_energy_counters).pack(side=tk.RIGHT)

    _build_overview_controls(app, page)
    _build_live_chart_panel(app, page)
    return page


def _build_overview_controls(app: RSKEL2050App, page: ttk.Frame) -> None:
    ctrl = ttk.LabelFrame(page, text="Mode & Setpoint Control", style="Panel.TLabelframe", padding=14)
    ctrl.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
    ctrl.columnconfigure(0, weight=1, uniform="ctrl_half")
    ctrl.columnconfigure(1, weight=1, uniform="ctrl_half")

    ttk.Label(ctrl, text="Operating Mode", style="Section.TLabel").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))
    mode_bar = ttk.Frame(ctrl, style="Card.TFrame")
    mode_bar.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 8))
    for m in VALID_MODES:
        btn = ttk.Button(
            mode_bar,
            text=m,
            style="ModeShort.TButton" if m == "SHORT" else "Mode.TButton",
            command=lambda mode=m: app._on_mode_button_clicked(mode),
        )
        btn.pack(side=tk.LEFT, padx=(0, 6))
        app.mode_buttons[m] = btn

    ttk.Label(ctrl, textvariable=app.setpoint_label_var).grid(row=2, column=0, sticky="w")
    ttk.Label(ctrl, text="Hardware Protection Limit").grid(row=2, column=1, sticky="w", padx=(10, 0))

    app.setpoint_entry = ttk.Entry(ctrl, textvariable=app.setpoint_var, style="Field.TEntry", width=18)
    app.setpoint_entry.grid(row=3, column=0, sticky="ew", pady=(4, 8))
    ttk.Label(ctrl, textvariable=app.hw_limit_var, style="Subtle.TLabel").grid(row=3, column=1, sticky="w", padx=(10, 0), pady=(4, 8))

    app.apply_setpoint_btn = ttk.Button(
        ctrl,
        text="Apply Setpoint",
        style="Primary.TButton",
        command=lambda: app.run_action(app._apply_setpoint, "Setpoint applied"),
    )
    app.apply_setpoint_btn.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(0, 8))

    ttk.Label(ctrl, text="Quick Presets (active mode)", style="Section.TLabel").grid(row=5, column=0, columnspan=2, sticky="w", pady=(4, 6))
    preset_frame = ttk.Frame(ctrl, style="Card.TFrame")
    preset_frame.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(0, 8))
    for i in range(4):
        preset_frame.columnconfigure(i, weight=1)
        btn = ttk.Button(preset_frame, text="-", style="Preset.TButton")
        btn.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 4, 0))
        app.preset_buttons.append(btn)

    ttk.Button(
        ctrl,
        text="Save Current Setpoint to Preset...",
        style="Secondary.TButton",
        command=app._save_current_to_preset_dialog,
    ).grid(row=7, column=0, columnspan=2, sticky="w", pady=(4, 6))

    ttk.Separator(ctrl, orient="horizontal").grid(row=8, column=0, columnspan=2, sticky="ew", pady=(4, 10))
    ttk.Label(ctrl, text="Live CSV Data Logger", style="Section.TLabel").grid(row=9, column=0, columnspan=2, sticky="w", pady=(0, 6))
    csv_row = ttk.Frame(ctrl, style="Card.TFrame")
    csv_row.grid(row=10, column=0, columnspan=2, sticky="ew")
    app.csv_btn = ttk.Button(csv_row, text="Start CSV Logging...", style="Secondary.TButton", command=app._toggle_csv_logging)
    app.csv_btn.pack(side=tk.LEFT)
    ttk.Label(csv_row, text="Interval:", style="Subtle.TLabel").pack(side=tk.LEFT, padx=(10, 4))
    ttk.Combobox(csv_row, textvariable=app.csv_interval_var, values=["Live", "1 s", "2 s", "5 s"], width=6, state="readonly", style="Field.TCombobox").pack(side=tk.LEFT)
    ttk.Label(ctrl, textvariable=app.csv_status_var, style="Subtle.TLabel").grid(row=11, column=0, columnspan=2, sticky="w", pady=(6, 0))


def _build_live_chart_panel(app: RSKEL2050App, page: ttk.Frame) -> None:
    chart_box = ttk.LabelFrame(page, text="Live Trend (V / I / P / Temp)", style="Panel.TLabelframe", padding=10)
    chart_box.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(8, 0))
    chart_box.columnconfigure(0, weight=1)
    chart_box.rowconfigure(1, weight=1)

    hdr = ttk.Frame(chart_box, style="Card.TFrame")
    hdr.grid(row=0, column=0, sticky="ew", pady=(0, 6))
    for key, label in (("V", "Voltage (V)"), ("I", "Current (A)"), ("P", "Power (W)"), ("T", "Temp (°C)")):
        ttk.Checkbutton(
            hdr,
            text=label,
            variable=app.chart_trace_vars[key],
            style="Field.TCheckbutton",
            command=lambda k=key: app._toggle_chart_trace(k),
        ).pack(side=tk.LEFT, padx=(0, 12))
    ttk.Button(hdr, text="Clear Chart", style="Secondary.TButton", command=lambda: app.live_chart.clear() if app.live_chart else None).pack(side=tk.RIGHT)

    app.live_chart = LiveChart(chart_box, max_points=400, height=105)
    app.live_chart.apply_theme(app._theme_colors)
    app.live_chart.grid(row=1, column=0, sticky="nsew")
