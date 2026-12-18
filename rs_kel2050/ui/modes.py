from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from rs_kel2050.ui.app import RSKEL2050App


def build_modes_page(app: RSKEL2050App, parent: tk.Widget) -> ttk.Frame:
    page = ttk.Frame(parent, style="App.TFrame")
    page.columnconfigure(0, weight=1, uniform="modes_half")
    page.columnconfigure(1, weight=1, uniform="modes_half")
    page.rowconfigure(0, weight=1)

    dyn = ttk.LabelFrame(page, text="Dynamic Test", style="Panel.TLabelframe", padding=10)
    dyn.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
    dyn.columnconfigure(0, weight=1)
    dyn.columnconfigure(1, weight=1)

    ttk.Label(dyn, text="Dynamic Mode").grid(row=0, column=0, sticky="w")
    ttk.Combobox(dyn, textvariable=app.dyn_mode_var, values=["CC", "CV", "CR", "CW"], state="readonly", style="Field.TCombobox").grid(row=1, column=0, sticky="ew", pady=(4, 8))
    ttk.Label(dyn, text="Frequency (Hz)").grid(row=0, column=1, sticky="w", padx=(10, 0))
    ttk.Entry(dyn, textvariable=app.dyn_freq_var, style="Field.TEntry").grid(row=1, column=1, sticky="ew", padx=(10, 0), pady=(4, 8))

    ttk.Label(dyn, text="Level 1 (V / A / Ω / W)").grid(row=2, column=0, sticky="w")
    ttk.Entry(dyn, textvariable=app.dyn_val1_var, style="Field.TEntry").grid(row=3, column=0, sticky="ew", pady=(4, 8))
    ttk.Label(dyn, text="Level 2 (V / A / Ω / W)").grid(row=2, column=1, sticky="w", padx=(10, 0))
    ttk.Entry(dyn, textvariable=app.dyn_val2_var, style="Field.TEntry").grid(row=3, column=1, sticky="ew", padx=(10, 0), pady=(4, 8))

    ttk.Label(dyn, text="CC Rise Slope (A/uS)").grid(row=4, column=0, sticky="w")
    ttk.Entry(dyn, textvariable=app.dyn_rise_var, style="Field.TEntry").grid(row=5, column=0, sticky="ew", pady=(4, 8))
    ttk.Label(dyn, text="CC Fall Slope (A/uS)").grid(row=4, column=1, sticky="w", padx=(10, 0))
    ttk.Entry(dyn, textvariable=app.dyn_fall_var, style="Field.TEntry").grid(row=5, column=1, sticky="ew", padx=(10, 0), pady=(4, 8))

    ttk.Label(dyn, text="Duty Cycle (%)").grid(row=6, column=0, sticky="w")
    ttk.Entry(dyn, textvariable=app.dyn_duty_var, style="Field.TEntry").grid(row=7, column=0, sticky="ew", pady=(4, 12))

    ttk.Button(dyn, text="Apply Dynamic", style="Primary.TButton", command=lambda: app.run_action(app._apply_dynamic, "Dynamic config sent")).grid(row=8, column=0, sticky="ew")
    ttk.Button(dyn, text="Query Dynamic", style="Secondary.TButton", command=lambda: app.run_action(app._query_dynamic, "Queried dynamic config")).grid(row=8, column=1, sticky="ew", padx=(10, 0))
    ttk.Button(dyn, text="Send Trigger", style="Secondary.TButton", command=lambda: app.run_action(lambda: app._dev().trigger(), "Sent *TRG")).grid(row=9, column=0, sticky="ew", pady=(8, 0))
    ttk.Label(dyn, textvariable=app.dyn_readback_var, style="Subtle.TLabel", wraplength=420).grid(row=10, column=0, columnspan=2, sticky="w", pady=(10, 0))

    _build_battery_and_system(app, page)
    return page



def _build_battery_and_system(app: RSKEL2050App, page: ttk.Frame) -> None:
    right_col = ttk.Frame(page, style="App.TFrame")
    right_col.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
    right_col.columnconfigure(0, weight=1)

    batt = ttk.LabelFrame(right_col, text="Battery Discharge", style="Panel.TLabelframe", padding=10)
    batt.grid(row=0, column=0, sticky="ew", pady=(0, 8))
    batt.columnconfigure(0, weight=1)
    batt.columnconfigure(1, weight=1)

    ttk.Label(batt, text="Slot (1-7)").grid(row=0, column=0, sticky="w")
    ttk.Entry(batt, textvariable=app.batt_slot_var, style="Field.TEntry").grid(row=1, column=0, sticky="ew", pady=(2, 6))
    ttk.Label(batt, text="Current Range (A)").grid(row=0, column=1, sticky="w", padx=(10, 0))
    ttk.Entry(batt, textvariable=app.batt_range_var, style="Field.TEntry").grid(row=1, column=1, sticky="ew", padx=(10, 0), pady=(2, 6))

    ttk.Label(batt, text="Discharge Current (A)").grid(row=2, column=0, sticky="w")
    ttk.Entry(batt, textvariable=app.batt_curr_var, style="Field.TEntry").grid(row=3, column=0, sticky="ew", pady=(2, 6))
    ttk.Label(batt, text="Cutoff Voltage (V)").grid(row=2, column=1, sticky="w", padx=(10, 0))
    ttk.Entry(batt, textvariable=app.batt_vcut_var, style="Field.TEntry").grid(row=3, column=1, sticky="ew", padx=(10, 0), pady=(2, 6))

    ttk.Label(batt, text="Cutoff Capacity (Ah)").grid(row=4, column=0, sticky="w")
    ttk.Entry(batt, textvariable=app.batt_capcut_var, style="Field.TEntry").grid(row=5, column=0, sticky="ew", pady=(2, 8))
    ttk.Label(batt, text="Time Limit (min)").grid(row=4, column=1, sticky="w", padx=(10, 0))
    ttk.Entry(batt, textvariable=app.batt_timelimit_var, style="Field.TEntry").grid(row=5, column=1, sticky="ew", padx=(10, 0), pady=(2, 8))

    ttk.Button(batt, text="Save Profile", style="Primary.TButton", command=lambda: app.run_action(app._apply_battery, "Battery profile saved")).grid(row=6, column=0, sticky="ew")
    ttk.Button(batt, text="Recall & Read Tim/Cap", style="Secondary.TButton", command=lambda: app.run_action(app._query_battery, "Battery status read")).grid(row=6, column=1, sticky="ew", padx=(10, 0))
    ttk.Label(batt, textvariable=app.batt_readback_var, style="Subtle.TLabel").grid(row=7, column=0, columnspan=2, sticky="w", pady=(8, 0))

    sysf = ttk.LabelFrame(right_col, text="System & Memory", style="Panel.TLabelframe", padding=10)
    sysf.grid(row=1, column=0, sticky="ew")
    sysf.columnconfigure(0, weight=1)
    sysf.columnconfigure(1, weight=1)

    ttk.Checkbutton(sysf, text="Beep", variable=app.beep_var, style="Field.TCheckbutton", command=lambda: app.run_action(lambda: app._dev().set_beep(app.beep_var.get()), "Beep updated")).grid(row=0, column=0, sticky="w")
    ttk.Checkbutton(sysf, text="Front Panel Key Lock", variable=app.lock_var, style="Field.TCheckbutton", command=lambda: app.run_action(lambda: app._dev().set_lock(app.lock_var.get()), "Key lock updated")).grid(row=0, column=1, sticky="w")
    ttk.Checkbutton(sysf, text="Remote Sense (COMP)", variable=app.comp_var, style="Field.TCheckbutton", command=lambda: app.run_action(lambda: app._dev().set_remote_comp(app.comp_var.get()), "Remote sense updated")).grid(row=1, column=0, sticky="w", pady=(6, 4))
    ttk.Checkbutton(sysf, text="Safe Disconnect (Input OFF)", variable=app.safe_disconnect_var, style="Field.TCheckbutton").grid(row=1, column=1, sticky="w", pady=(6, 4))
    ttk.Checkbutton(sysf, text="Auto-Lock Keys on Connect", variable=app.auto_lock_on_connect_var, style="Field.TCheckbutton").grid(row=2, column=0, columnspan=2, sticky="w", pady=(2, 4))

    alarm_row = ttk.Frame(sysf, style="Card.TFrame")
    alarm_row.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(2, 8))
    ttk.Checkbutton(alarm_row, text="Auto-Stop on Reverse Polarity / Temp >=", variable=app.auto_stop_alarm_var, style="Field.TCheckbutton").pack(side=tk.LEFT, padx=(0, 6))
    ttk.Entry(alarm_row, textvariable=app.temp_alarm_c_var, width=6, style="Field.TEntry").pack(side=tk.LEFT, padx=(0, 4))
    ttk.Label(alarm_row, text="°C").pack(side=tk.LEFT)

    mem_row = ttk.Frame(sysf, style="Card.TFrame")
    mem_row.grid(row=4, column=0, columnspan=2, sticky="ew")
    ttk.Label(mem_row, text="Memory Slot (1–100):").pack(side=tk.LEFT, padx=(0, 8))
    ttk.Entry(mem_row, textvariable=app.mem_slot_var, width=8, style="Field.TEntry").pack(side=tk.LEFT, padx=(0, 8))
    ttk.Button(mem_row, text="*SAV", style="Secondary.TButton", command=lambda: app.run_action(lambda: app._dev().save_memory(int(app.mem_slot_var.get())), "Saved memory slot")).pack(side=tk.LEFT, padx=(0, 6))
    ttk.Button(mem_row, text="*RCL", style="Primary.TButton", command=lambda: app.run_action(app._recall_memory, "Recalled memory slot")).pack(side=tk.LEFT)

    limf = ttk.LabelFrame(right_col, text="Hardware Protection Limits", style="Panel.TLabelframe", padding=10)
    limf.grid(row=2, column=0, sticky="ew", pady=(8, 0))
    for i in range(4):
        limf.columnconfigure(i, weight=1)
    ttk.Label(limf, text="OVP (V)").grid(row=0, column=0, sticky="w")
    ttk.Entry(limf, textvariable=app.limit_v_upp_var, width=9, style="Field.TEntry").grid(row=1, column=0, sticky="ew", padx=(0, 6), pady=(2, 8))
    ttk.Label(limf, text="OCP (A)").grid(row=0, column=1, sticky="w")
    ttk.Entry(limf, textvariable=app.limit_i_upp_var, width=9, style="Field.TEntry").grid(row=1, column=1, sticky="ew", padx=(0, 6), pady=(2, 8))
    ttk.Label(limf, text="ORP (Ω)").grid(row=0, column=2, sticky="w")
    ttk.Entry(limf, textvariable=app.limit_r_upp_var, width=9, style="Field.TEntry").grid(row=1, column=2, sticky="ew", padx=(0, 6), pady=(2, 8))
    ttk.Label(limf, text="OPP (W)").grid(row=0, column=3, sticky="w")
    ttk.Entry(limf, textvariable=app.limit_p_upp_var, width=9, style="Field.TEntry").grid(row=1, column=3, sticky="ew", pady=(2, 8))
    ttk.Button(limf, text="Apply Upper Limits", style="Primary.TButton", command=lambda: app.run_action(app._apply_upper_limits, "Upper hardware limits updated")).grid(row=2, column=0, columnspan=4, sticky="ew")


