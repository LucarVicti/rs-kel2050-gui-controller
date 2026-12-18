from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING

from rs_kel2050.sequence import SEQUENCE_MODES

if TYPE_CHECKING:
    from rs_kel2050.ui.app import RSKEL2050App


def build_sequence_page(app: RSKEL2050App, parent: tk.Widget) -> ttk.Frame:
    page = ttk.Frame(parent, style="App.TFrame")
    page.columnconfigure(0, weight=3)
    page.columnconfigure(1, weight=2)
    page.rowconfigure(0, weight=1)

    left = ttk.LabelFrame(page, text="Programmed Steps", style="Panel.TLabelframe", padding=12)
    left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
    left.columnconfigure(0, weight=1)
    left.rowconfigure(0, weight=1)

    cols = ("step", "mode", "setpoint", "duration")
    app.seq_tree = ttk.Treeview(left, columns=cols, show="headings", style="Seq.Treeview", selectmode="browse")
    app.seq_tree.heading("step", text="#")
    app.seq_tree.heading("mode", text="Mode")
    app.seq_tree.heading("setpoint", text="Setpoint")
    app.seq_tree.heading("duration", text="Duration (s)")
    app.seq_tree.column("step", width=48, anchor="center")
    app.seq_tree.column("mode", width=110, anchor="center")
    app.seq_tree.column("setpoint", width=150, anchor="center")
    app.seq_tree.column("duration", width=120, anchor="center")
    app.seq_tree.grid(row=0, column=0, sticky="nsew")
    app.seq_tree.bind("<<TreeviewSelect>>", app._on_seq_select)

    seq_scroll = ttk.Scrollbar(left, orient="vertical", command=app.seq_tree.yview)
    seq_scroll.grid(row=0, column=1, sticky="ns")
    app.seq_tree.configure(yscrollcommand=seq_scroll.set)

    tree_btns = ttk.Frame(left, style="Card.TFrame")
    tree_btns.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 0))
    row_top = ttk.Frame(tree_btns, style="Card.TFrame")
    row_top.pack(fill=tk.X, pady=(0, 6))
    ttk.Button(row_top, text="Move Up", style="Secondary.TButton", command=lambda: app._move_seq_step(-1)).pack(side=tk.LEFT, padx=(0, 6))
    ttk.Button(row_top, text="Move Down", style="Secondary.TButton", command=lambda: app._move_seq_step(1)).pack(side=tk.LEFT, padx=(0, 6))
    ttk.Button(row_top, text="Remove", style="Danger.TButton", command=app._remove_seq_step).pack(side=tk.LEFT, padx=(0, 6))
    ttk.Button(row_top, text="Clear All", style="Secondary.TButton", command=app._clear_seq_steps).pack(side=tk.LEFT)

    row_bot = ttk.Frame(tree_btns, style="Card.TFrame")
    row_bot.pack(fill=tk.X)
    ttk.Button(row_bot, text="Sweep Wizard...", style="Preset.TButton", command=app._open_sweep_wizard).pack(side=tk.LEFT)
    ttk.Button(row_bot, text="Save JSON...", style="Secondary.TButton", command=app._save_seq_json).pack(side=tk.RIGHT)
    ttk.Button(row_bot, text="Load JSON...", style="Secondary.TButton", command=app._load_seq_json).pack(side=tk.RIGHT, padx=(0, 6))

    _build_sequence_right_panel(app, page)
    return page



def _build_sequence_right_panel(app: RSKEL2050App, page: ttk.Frame) -> None:
    right = ttk.Frame(page, style="App.TFrame")
    right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
    right.columnconfigure(0, weight=1)

    editor = ttk.LabelFrame(right, text="Step Editor", style="Panel.TLabelframe", padding=12)
    editor.grid(row=0, column=0, sticky="ew", pady=(0, 10))
    editor.columnconfigure(0, weight=1)
    editor.columnconfigure(1, weight=1)

    ttk.Label(editor, text="Mode").grid(row=0, column=0, sticky="w")
    ttk.Combobox(editor, textvariable=app.seq_mode_var, values=list(SEQUENCE_MODES), state="readonly", style="Field.TCombobox").grid(row=1, column=0, sticky="ew", pady=(4, 8))
    ttk.Label(editor, text="Duration (s)").grid(row=0, column=1, sticky="w", padx=(10, 0))
    ttk.Entry(editor, textvariable=app.seq_dur_var, style="Field.TEntry").grid(row=1, column=1, sticky="ew", padx=(10, 0), pady=(4, 8))

    ttk.Label(editor, text="Setpoint (ignored for SHORT / OFF)").grid(row=2, column=0, columnspan=2, sticky="w")
    ttk.Entry(editor, textvariable=app.seq_val_var, style="Field.TEntry").grid(row=3, column=0, columnspan=2, sticky="ew", pady=(4, 10))

    ttk.Button(editor, text="Add Step", style="Primary.TButton", command=app._add_seq_step).grid(row=4, column=0, sticky="ew")
    ttk.Button(editor, text="Update Selected", style="Secondary.TButton", command=app._update_seq_step).grid(row=4, column=1, sticky="ew", padx=(10, 0))

    runner = ttk.LabelFrame(right, text="Timer Execution", style="Panel.TLabelframe", padding=12)
    runner.grid(row=1, column=0, sticky="ew")
    runner.columnconfigure(0, weight=1)
    runner.columnconfigure(1, weight=1)

    ttk.Label(runner, text="Repeat Cycles (0 = infinite)").grid(row=0, column=0, sticky="w")
    ttk.Entry(runner, textvariable=app.seq_repeat_var, style="Field.TEntry", width=10).grid(row=0, column=1, sticky="ew", pady=(0, 6))
    ttk.Label(runner, text="Safety OFF Dwell between steps (s)").grid(row=1, column=0, sticky="w")
    ttk.Entry(runner, textvariable=app.seq_dwell_var, style="Field.TEntry", width=10).grid(row=1, column=1, sticky="ew", pady=(0, 6))
    ttk.Checkbutton(runner, text="Safe Stop (force Input OFF on finish/stop)", variable=app.seq_safe_stop_var, style="Field.TCheckbutton").grid(row=2, column=0, columnspan=2, sticky="w", pady=(0, 10))

    btn_row = ttk.Frame(runner, style="Card.TFrame")
    btn_row.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(0, 10))
    for i in range(3):
        btn_row.columnconfigure(i, weight=1)
    app.seq_start_btn = ttk.Button(btn_row, text="Start", style="Primary.TButton", command=app._start_sequence)
    app.seq_start_btn.grid(row=0, column=0, sticky="ew", padx=(0, 4))
    app.seq_pause_btn = ttk.Button(btn_row, text="Pause", style="Secondary.TButton", command=app._toggle_pause_sequence, state="disabled")
    app.seq_pause_btn.grid(row=0, column=1, sticky="ew", padx=4)
    app.seq_stop_btn = ttk.Button(btn_row, text="Stop", style="Danger.TButton", command=app._stop_sequence, state="disabled")
    app.seq_stop_btn.grid(row=0, column=2, sticky="ew", padx=(4, 0))

    ttk.Label(runner, textvariable=app.seq_status_var, style="Section.TLabel").grid(row=4, column=0, columnspan=2, sticky="w")
    ttk.Label(runner, textvariable=app.seq_remaining_var, style="SmallValue.TLabel").grid(row=5, column=0, columnspan=2, sticky="w", pady=(4, 6))
    ttk.Progressbar(runner, variable=app.seq_progress_var, maximum=100.0, style="Seq.Horizontal.TProgressbar").grid(row=6, column=0, columnspan=2, sticky="ew")

    app._refresh_seq_tree()

