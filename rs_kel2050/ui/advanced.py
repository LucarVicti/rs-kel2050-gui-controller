from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING

from rs_kel2050.theme import ui_font

if TYPE_CHECKING:
    from rs_kel2050.ui.app import RSKEL2050App


def build_advanced_page(app: RSKEL2050App, parent: tk.Widget) -> ttk.Frame:
    page = ttk.Frame(parent, style="App.TFrame")
    page.columnconfigure(0, weight=1)
    page.rowconfigure(1, weight=1)

    cmd_frame = ttk.LabelFrame(page, text="Manual SCPI Console", style="Panel.TLabelframe", padding=12)
    cmd_frame.grid(row=0, column=0, sticky="ew", pady=(0, 10))
    cmd_frame.columnconfigure(0, weight=1)

    entry = ttk.Entry(cmd_frame, textvariable=app.manual_cmd_var, style="Field.TEntry")
    entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
    entry.bind("<Return>", lambda _e: app.run_action(app._send_manual_cmd, "Manual SCPI sent"))
    ttk.Checkbutton(cmd_frame, text="Expect Response (Query)", variable=app.manual_query_var, style="Field.TCheckbutton").grid(row=0, column=1, padx=(0, 8))
    ttk.Button(cmd_frame, text="Send", style="Primary.TButton", command=lambda: app.run_action(app._send_manual_cmd, "Manual SCPI sent")).grid(row=0, column=2)

    log_frame = ttk.LabelFrame(page, text="TX / RX Communication Log", style="Panel.TLabelframe", padding=12)
    log_frame.grid(row=1, column=0, sticky="nsew")
    log_frame.columnconfigure(0, weight=1)
    log_frame.rowconfigure(0, weight=1)

    c = app._theme_colors
    app.log_text = tk.Text(
        log_frame,
        wrap="word",
        font=ui_font(10, mono=True),
        background=c["text_bg"],
        foreground=c["text_fg"],
        insertbackground=c["insert_fg"],
        relief="flat",
        padx=8,
        pady=8,
    )
    app.log_text.grid(row=0, column=0, sticky="nsew")
    scroll = ttk.Scrollbar(log_frame, orient="vertical", command=app.log_text.yview)
    scroll.grid(row=0, column=1, sticky="ns")
    app.log_text.configure(yscrollcommand=scroll.set)
    return page
