from __future__ import annotations

import argparse
import json
import math
import platform
import queue
import re
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

import serial
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from rs_kel2050.client import (
    BAUD_RATES,
    DEFAULT_TCP_PORT,
    MODE_META,
    DeviceLimits,
    KEL2050Client,
    PortInfo,
    Snapshot,
    list_serial_ports,
)
from rs_kel2050.sequence import (
    DEFAULT_SEQUENCE_STEPS,
    SequenceRunner,
    format_step_setpoint,
    generate_sweep_steps,
    parse_sequence_json,
    validate_step,
)
from rs_kel2050.storage import DEFAULT_PRESETS, CsvLogger, load_presets, save_presets
from rs_kel2050.theme import (
    configure_style,
    enable_windows_dpi_awareness,
    has_darkdetect,
    resolve_theme,
    start_darkdetect_listener,
)
from rs_kel2050.ui.advanced import build_advanced_page
from rs_kel2050.ui.modes import build_modes_page
from rs_kel2050.ui.overview import build_overview_page
from rs_kel2050.ui.sequence import build_sequence_page
from rs_kel2050.ui.widgets import CommLed, LiveChart, MetricTile

MAX_LOG_LINES = 2000
MAX_QUEUE_BATCH = 64


class RSKEL2050App(tk.Tk):
    def __init__(self, preselected_port: str = "") -> None:
        super().__init__()
        self.title("RS-KEL2050 Electronic Load Controller")
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"{min(1440, max(960, sw - 80))}x{min(920, max(660, sh - 100))}")
        self.minsize(960, 660)

        self.device: Optional[KEL2050Client] = None
        self._connecting = False
        self.limits = DeviceLimits()
        self.ports_cache: list[PortInfo] = []
        self.stop_event = threading.Event()
        self.poll_thread: Optional[threading.Thread] = None
        self.ui_queue: queue.Queue[tuple[str, object]] = queue.Queue()

        self.theme_mode = "system"
        self.current_theme = resolve_theme(self.theme_mode)
        self.theme_toggle_btn: Optional[ttk.Button] = None
        self._theme_colors: dict[str, str] = {}
        self.csv_logger = CsvLogger()
        self._action_gen = 0
        self._action_lock = threading.Lock()
        self._logo_label: Optional[tk.Label] = None

        self._init_vars(preselected_port)
        self.seq_steps: list[dict[str, object]] = [dict(s) for s in DEFAULT_SEQUENCE_STEPS]
        self.seq_runner = SequenceRunner(
            get_device=self._dev,
            on_progress=lambda s, r, p: self.ui_queue.put(("seq_progress", (s, r, p))),
            on_done=lambda msg: self.ui_queue.put(("seq_done", msg)),
        )

        self.seq_tree: Optional[ttk.Treeview] = None
        self.seq_start_btn: Optional[ttk.Button] = None
        self.seq_pause_btn: Optional[ttk.Button] = None
        self.seq_stop_btn: Optional[ttk.Button] = None
        self.connect_btn: Optional[ttk.Button] = None
        self.port_combo: Optional[ttk.Combobox] = None
        self.input_badge: Optional[ttk.Label] = None
        self.polarity_badge: Optional[ttk.Label] = None
        self.log_text: Optional[tk.Text] = None
        self.csv_btn: Optional[ttk.Button] = None
        self.live_chart: Optional[LiveChart] = None
        self.comm_led: Optional[CommLed] = None
        self.setpoint_entry: Optional[ttk.Entry] = None
        self.apply_setpoint_btn: Optional[ttk.Button] = None
        self._ah_total = 0.0
        self._wh_total = 0.0
        self._last_energy_ts: Optional[float] = None
        self.nav_buttons: dict[str, ttk.Button] = {}
        self.mode_buttons: dict[str, ttk.Button] = {}
        self.preset_buttons: list[ttk.Button] = []
        self.pages: dict[str, ttk.Frame] = {}

        self.presets = load_presets()
        self._theme_colors = configure_style(self, self.current_theme)
        self._build_ui()
        self._apply_window_icon()
        self.refresh_ports()
        self._refresh_preset_buttons()
        self.show_page("Overview")
        self.after(100, self._process_ui_queue)
        self._start_system_theme_listener()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _init_vars(self, preselected_port: str) -> None:
        self.transport_var = tk.StringVar(value="USB / Serial")
        self.port_var = tk.StringVar(value=preselected_port)
        self.baud_var = tk.StringVar(value="115200")
        self.tcp_host_var = tk.StringVar(value="192.168.1.100")
        self.tcp_port_var = tk.StringVar(value=str(DEFAULT_TCP_PORT))
        self.line_end_var = tk.StringVar(value="LF (\\n)")
        self.connection_var = tk.StringVar(value="Disconnected")
        self.mode_status_var = tk.StringVar(value="--")
        self.input_status_var = tk.StringVar(value="OFF")
        self.polarity_var = tk.StringVar(value="OK")
        self.idn_var = tk.StringVar(value="--")
        self.footer_var = tk.StringVar(value="Ready.")
        self.tx_last_var = tk.StringVar(value="TX: -")
        self.rx_last_var = tk.StringVar(value="RX: -")

        self.v_meas_var = tk.StringVar(value="--.--- V")
        self.i_meas_var = tk.StringVar(value="--.---- A")
        self.p_meas_var = tk.StringVar(value="--.--- W")
        self.temp_var = tk.StringVar(value="--.- °C")
        self.v_set_read_var = tk.StringVar(value="--.--- V")
        self.i_set_read_var = tk.StringVar(value="--.---- A")
        self.r_set_read_var = tk.StringVar(value="--.--- Ω")
        self.p_set_read_var = tk.StringVar(value="--.--- W")
        self.limits_info_var = tk.StringVar(value="Limits: 0.1–80 V | 0–85 A | 0.2–7500 Ω | 0–1200 W")

        self.active_mode_var = tk.StringVar(value="CC")
        self.setpoint_label_var = tk.StringVar(value="Setpoint Current (A)")
        self.setpoint_var = tk.StringVar(value="1.000")
        self.hw_limit_var = tk.StringVar(value="0.000 – 85.000 A")
        self.csv_status_var = tk.StringVar(value="CSV Logger: Idle")
        self.csv_interval_var = tk.StringVar(value="Live")
        self.ah_var = tk.StringVar(value="0.0000 Ah")
        self.wh_var = tk.StringVar(value="0.0000 Wh")
        self.chart_trace_vars: dict[str, tk.BooleanVar] = {
            "V": tk.BooleanVar(value=True),
            "I": tk.BooleanVar(value=True),
            "P": tk.BooleanVar(value=True),
            "T": tk.BooleanVar(value=False),
        }

        self.dyn_mode_var = tk.StringVar(value="CC")
        self.dyn_val1_var = tk.StringVar(value="1.000")
        self.dyn_val2_var = tk.StringVar(value="2.000")
        self.dyn_rise_var = tk.StringVar(value="0.500")
        self.dyn_fall_var = tk.StringVar(value="0.500")
        self.dyn_freq_var = tk.StringVar(value="100.0")
        self.dyn_duty_var = tk.StringVar(value="50.0")
        self.dyn_readback_var = tk.StringVar(value="Dynamic: --")

        self.batt_slot_var = tk.StringVar(value="1")
        self.batt_range_var = tk.StringVar(value="30.0")
        self.batt_curr_var = tk.StringVar(value="2.000")
        self.batt_vcut_var = tk.StringVar(value="10.500")
        self.batt_capcut_var = tk.StringVar(value="5.000")
        self.batt_timelimit_var = tk.StringVar(value="60")
        self.batt_readback_var = tk.StringVar(value="Time: -- | Cap: --")

        self.mem_slot_var = tk.StringVar(value="1")
        self.beep_var = tk.BooleanVar(value=True)
        self.lock_var = tk.BooleanVar(value=False)
        self.comp_var = tk.BooleanVar(value=False)
        self.limit_v_upp_var = tk.StringVar(value="80.000")
        self.limit_i_upp_var = tk.StringVar(value="85.000")
        self.limit_r_upp_var = tk.StringVar(value="7500.00")
        self.limit_p_upp_var = tk.StringVar(value="1200.10")
        self.safe_disconnect_var = tk.BooleanVar(value=True)
        self.auto_lock_on_connect_var = tk.BooleanVar(value=True)
        self.auto_stop_alarm_var = tk.BooleanVar(value=True)
        self.temp_alarm_c_var = tk.StringVar(value="75.0")
        self._alarm_latched = False
        self.manual_cmd_var = tk.StringVar(value="*IDN?")
        self.manual_query_var = tk.BooleanVar(value=True)

        self.seq_mode_var = tk.StringVar(value="CC")
        self.seq_val_var = tk.StringVar(value="1.000")
        self.seq_dur_var = tk.StringVar(value="10")
        self.seq_repeat_var = tk.StringVar(value="1")
        self.seq_dwell_var = tk.StringVar(value="1.0")
        self.seq_safe_stop_var = tk.BooleanVar(value=True)
        self.seq_status_var = tk.StringVar(value="Sequence: Idle")
        self.seq_remaining_var = tk.StringVar(value="Remaining: --")
        self.seq_progress_var = tk.DoubleVar(value=0.0)

    # --- Theme & UI Building ---
    def _theme_button_label(self) -> str:
        active = "Dark" if self.current_theme == "dark" else "Light"
        return f"Theme: {self.theme_mode.title()} ({active})"

    def _toggle_theme_mode(self) -> None:
        order = ["system", "light", "dark"]
        self.theme_mode = order[(order.index(self.theme_mode) + 1) % len(order)]
        self._apply_theme(resolve_theme(self.theme_mode))

    def _on_system_theme_changed(self, theme_name: str) -> None:
        if self.theme_mode == "system":
            self.after(0, lambda: self._apply_theme("light" if theme_name == "Light" else "dark"))

    def _poll_system_theme(self) -> None:
        if self.theme_mode == "system":
            resolved = resolve_theme("system")
            if resolved != self.current_theme:
                self._apply_theme(resolved)
        self.after(1500, self._poll_system_theme)

    def _start_system_theme_listener(self) -> None:
        if has_darkdetect():
            try:
                if start_darkdetect_listener(self._on_system_theme_changed):
                    return
            except Exception:
                pass
        self.after(1500, self._poll_system_theme)

    def _apply_theme(self, theme_name: str) -> None:
        self.current_theme = theme_name
        self._theme_colors = configure_style(self, theme_name)
        if self.theme_toggle_btn is not None:
            self.theme_toggle_btn.configure(text=self._theme_button_label())
        if self._logo_label is not None:
            self._logo_label.configure(bg=self._theme_colors["bg"])
        if self.log_text is not None:
            c = self._theme_colors
            self.log_text.configure(background=c["text_bg"], foreground=c["text_fg"], insertbackground=c["insert_fg"])
        if self.live_chart is not None:
            self.live_chart.apply_theme(self._theme_colors)
        if self.comm_led is not None:
            self.comm_led.apply_theme(self._theme_colors)
        if getattr(self, "_scroll_canvas", None) is not None:
            self._scroll_canvas.configure(bg=self._theme_colors["bg"])

    def _build_ui(self) -> None:
        root = ttk.Frame(self, padding=12, style="App.TFrame")
        root.pack(fill=tk.BOTH, expand=True)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(3, weight=1)

        self._build_top_bar(root).grid(row=0, column=0, sticky="ew", pady=(0, 8))
        self._build_status_bar(root).grid(row=1, column=0, sticky="ew", pady=(0, 8))
        self._build_nav_bar(root).grid(row=2, column=0, sticky="ew", pady=(0, 8))

        scroll_wrap = ttk.Frame(root, style="App.TFrame")
        scroll_wrap.grid(row=3, column=0, sticky="nsew")
        scroll_wrap.columnconfigure(0, weight=1)
        scroll_wrap.rowconfigure(0, weight=1)

        self._scroll_canvas = tk.Canvas(scroll_wrap, bg=self._theme_colors["bg"], highlightthickness=0, bd=0)
        self._scroll_canvas.grid(row=0, column=0, sticky="nsew")
        v_scroll = ttk.Scrollbar(scroll_wrap, orient="vertical", command=self._scroll_canvas.yview)
        v_scroll.grid(row=0, column=1, sticky="ns")
        self._scroll_canvas.configure(yscrollcommand=v_scroll.set)

        container = ttk.Frame(self._scroll_canvas, style="App.TFrame")
        container.columnconfigure(0, weight=1)
        container.rowconfigure(0, weight=1)
        win_id = self._scroll_canvas.create_window((0, 0), window=container, anchor="nw")

        def _sync_scroll(_event: object = None) -> None:
            cw = self._scroll_canvas.winfo_width()
            ch = self._scroll_canvas.winfo_height()
            req_h = container.winfo_reqheight()
            needs_scroll = req_h > ch + 2
            if needs_scroll:
                v_scroll.grid()
            else:
                v_scroll.grid_remove()
                self._scroll_canvas.yview_moveto(0.0)
            self._scroll_canvas.itemconfigure(win_id, width=cw, height=max(ch, req_h))
            self._scroll_canvas.configure(scrollregion=(0, 0, cw, max(ch, req_h)))

        container.bind("<Configure>", _sync_scroll)
        self._scroll_canvas.bind("<Configure>", _sync_scroll)

        def _should_skip_scroll(widget: object) -> bool:
            return isinstance(widget, (tk.Text, ttk.Treeview))

        def _on_mousewheel(event: tk.Event) -> None:  # type: ignore[type-arg]
            if self._scroll_canvas.winfo_height() >= container.winfo_reqheight():
                return
            if _should_skip_scroll(event.widget):
                return
            if platform.system() == "Darwin":
                units = -int(event.delta)
            else:
                units = int(-event.delta / 120) or (-1 if event.delta > 0 else 1)
            self._scroll_canvas.yview_scroll(units, "units")

        def _on_linux_scroll(units: int, event: tk.Event) -> None:  # type: ignore[type-arg]
            if self._scroll_canvas.winfo_height() >= container.winfo_reqheight():
                return
            if _should_skip_scroll(event.widget):
                return
            self._scroll_canvas.yview_scroll(units, "units")

        self._scroll_canvas.bind_all("<MouseWheel>", _on_mousewheel)
        if platform.system() == "Linux":
            self._scroll_canvas.bind_all("<Button-4>", lambda e: _on_linux_scroll(-1, e))
            self._scroll_canvas.bind_all("<Button-5>", lambda e: _on_linux_scroll(1, e))

        self.pages["Overview"] = build_overview_page(self, container)
        self.pages["Modes & Tests"] = build_modes_page(self, container)
        self.pages["Sequence / Timer"] = build_sequence_page(self, container)
        self.pages["Advanced & SCPI"] = build_advanced_page(self, container)

        for page in self.pages.values():
            page.grid(row=0, column=0, sticky="nsew")

        footer = ttk.Frame(root, style="App.TFrame")
        footer.grid(row=4, column=0, sticky="ew", pady=(10, 0))
        footer.columnconfigure(0, weight=1)
        ttk.Label(footer, textvariable=self.footer_var, style="Footer.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(footer, textvariable=self.tx_last_var, style="Footer.TLabel").grid(row=0, column=1, sticky="e", padx=(16, 8))
        ttk.Label(footer, textvariable=self.rx_last_var, style="Footer.TLabel").grid(row=0, column=2, sticky="e", padx=(8, 8))
        ttk.Button(footer, text="Clear Log", style="Secondary.TButton", command=self.clear_log).grid(row=0, column=3, sticky="e")

    @staticmethod
    def _resource_path(filename: str) -> Optional[Path]:
        candidates = []
        if hasattr(sys, "_MEIPASS"):
            candidates.append(Path(getattr(sys, "_MEIPASS")) / filename)
        candidates.append(Path(__file__).resolve().parents[2] / filename)
        candidates.append(Path(__file__).with_name(filename))
        return next((p for p in candidates if p.exists()), None)

    def _apply_window_icon(self) -> None:
        try:
            from PIL import Image, ImageTk
            icon_path = self._resource_path("icon.png") or self._resource_path("logo.png")
            if icon_path is None:
                return
            img = Image.open(icon_path).convert("RGBA")
            self._window_icons = []
            for sz in (128, 64, 32, 16):
                resized = img.resize((sz, sz), Image.Resampling.LANCZOS)
                self._window_icons.append(ImageTk.PhotoImage(resized))
            self.iconphoto(False, *self._window_icons)
        except Exception:
            pass

    def _build_top_bar(self, parent: tk.Widget) -> ttk.Frame:
        frame = ttk.Frame(parent, style="App.TFrame")
        frame.columnconfigure(1, weight=1)

        logo_path = self._resource_path("logo.png")
        if logo_path is not None:
            try:
                from PIL import Image, ImageTk
                logo_img = Image.open(logo_path).convert("RGBA")
                logo_img.thumbnail((56, 56), Image.Resampling.LANCZOS)
                self._header_logo_img = ImageTk.PhotoImage(logo_img)
                self._logo_label = tk.Label(frame, image=self._header_logo_img, bg=self._theme_colors["bg"], bd=0)
                self._logo_label.grid(row=0, column=0, sticky="w", padx=(0, 10))
            except Exception:
                pass

        title_box = ttk.Frame(frame, style="App.TFrame")
        title_box.grid(row=0, column=1, sticky="w")
        ttk.Label(title_box, text="RS-KEL2050 Controller", style="Header.TLabel").pack(anchor="w")
        ttk.Label(title_box, text="Cross-platform DC Electronic Load GUI (USB CDC / LAN SCPI)", style="SubHeader.TLabel").pack(anchor="w")

        top_actions = ttk.Frame(frame, style="App.TFrame")
        top_actions.grid(row=0, column=2, sticky="e")
        self.connect_btn = ttk.Button(top_actions, text="Connect", style="Primary.TButton", command=self.toggle_connection)
        self.connect_btn.pack(side=tk.LEFT, padx=(0, 8))
        self.theme_toggle_btn = ttk.Button(top_actions, text=self._theme_button_label(), style="Secondary.TButton", command=self._toggle_theme_mode)
        self.theme_toggle_btn.pack(side=tk.LEFT)

        conn_bar = ttk.Frame(frame, style="App.TFrame")
        conn_bar.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(8, 0))

        ttk.Label(conn_bar, text="Interface", style="MutedDark.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 8))
        iface_cb = ttk.Combobox(
            conn_bar,
            textvariable=self.transport_var,
            values=["USB / Serial", "Ethernet (UDP)"],
            width=15,
            state="readonly",
            style="Field.TCombobox",
        )
        iface_cb.grid(row=1, column=0, sticky="w", padx=(0, 10))
        iface_cb.bind("<<ComboboxSelected>>", self._on_transport_changed)

        self._serial_conn_frame = ttk.Frame(conn_bar, style="App.TFrame")
        self._serial_conn_frame.grid(row=0, column=1, rowspan=2, sticky="w")
        ttk.Label(self._serial_conn_frame, text="Serial Port", style="MutedDark.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 6))
        self.port_combo = ttk.Combobox(self._serial_conn_frame, textvariable=self.port_var, width=28, state="readonly", style="Field.TCombobox")
        self.port_combo.grid(row=1, column=0, sticky="w", padx=(0, 6))
        ttk.Button(self._serial_conn_frame, text="Refresh", style="Secondary.TButton", command=self.refresh_ports).grid(row=1, column=1, sticky="w", padx=(0, 10))
        ttk.Label(self._serial_conn_frame, text="Baud", style="MutedDark.TLabel").grid(row=0, column=2, sticky="w", padx=(0, 6))
        ttk.Combobox(self._serial_conn_frame, textvariable=self.baud_var, values=[str(b) for b in BAUD_RATES], width=9, state="readonly", style="Field.TCombobox").grid(row=1, column=2, sticky="w", padx=(0, 10))

        self._tcp_conn_frame = ttk.Frame(conn_bar, style="App.TFrame")
        ttk.Label(self._tcp_conn_frame, text="IP / Host", style="MutedDark.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 6))
        ttk.Entry(self._tcp_conn_frame, textvariable=self.tcp_host_var, width=20, style="Field.TEntry").grid(row=1, column=0, sticky="w", padx=(0, 8))
        ttk.Label(self._tcp_conn_frame, text="Port", style="MutedDark.TLabel").grid(row=0, column=1, sticky="w", padx=(0, 6))
        ttk.Entry(self._tcp_conn_frame, textvariable=self.tcp_port_var, width=8, style="Field.TEntry").grid(row=1, column=1, sticky="w", padx=(0, 10))

        ttk.Label(conn_bar, text="Ending", style="MutedDark.TLabel").grid(row=0, column=2, sticky="w")
        ttk.Combobox(conn_bar, textvariable=self.line_end_var, values=["LF (\\n)", "CR (\\r)", "CRLF (\\r\\n)"], width=11, state="readonly", style="Field.TCombobox").grid(row=1, column=2, sticky="w")
        return frame

    def _on_transport_changed(self, _event: object = None) -> None:
        if self.transport_var.get().startswith("Ethernet"):
            self._serial_conn_frame.grid_remove()
            self._tcp_conn_frame.grid(row=0, column=1, rowspan=2, sticky="w")
        else:
            self._tcp_conn_frame.grid_remove()
            self._serial_conn_frame.grid(row=0, column=1, rowspan=2, sticky="w")

    def _build_status_bar(self, parent: tk.Widget) -> ttk.Frame:
        frame = ttk.Frame(parent, style="App.TFrame")
        for i in range(5):
            frame.columnconfigure(i, weight=1, uniform="status_tile")
        conn_tile = MetricTile(frame, "Connection", self.connection_var)
        conn_tile.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.comm_led = CommLed(conn_tile.header_frame, size=12)
        self.comm_led.apply_theme(self._theme_colors)
        self.comm_led.pack(side=tk.RIGHT)
        MetricTile(frame, "Mode", self.mode_status_var).grid(row=0, column=1, sticky="ew", padx=6)
        MetricTile(frame, "Input", self.input_status_var).grid(row=0, column=2, sticky="ew", padx=6)
        MetricTile(frame, "Polarity", self.polarity_var).grid(row=0, column=3, sticky="ew", padx=6)
        MetricTile(frame, "Device IDN", self.idn_var).grid(row=0, column=4, sticky="ew", padx=(6, 0))
        return frame

    def _build_nav_bar(self, parent: tk.Widget) -> ttk.Frame:
        frame = ttk.Frame(parent, style="App.TFrame")
        left = ttk.Frame(frame, style="App.TFrame")
        left.pack(side=tk.LEFT)
        right = ttk.Frame(frame, style="App.TFrame")
        right.pack(side=tk.RIGHT)

        for page in ("Overview", "Modes & Tests", "Sequence / Timer", "Advanced & SCPI"):
            btn = ttk.Button(left, text=page, style="Nav.TButton", command=lambda p=page: self.show_page(p))
            btn.pack(side=tk.LEFT, padx=(0, 8))
            self.nav_buttons[page] = btn

        ttk.Button(right, text="INPUT ON", style="Primary.TButton", command=lambda: self.run_action(lambda: self._set_input(True), "Input ON")).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(right, text="INPUT OFF", style="Danger.TButton", command=lambda: self.run_action(lambda: self._set_input(False), "Input OFF")).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(right, text="Refresh", style="Secondary.TButton", command=lambda: self.run_action(self._refresh_snapshot_now, "Refreshed")).pack(side=tk.LEFT)
        return frame

    def show_page(self, name: str) -> None:
        for page_name, frame in self.pages.items():
            if page_name == name:
                frame.tkraise()
                self.nav_buttons[page_name].configure(style="NavActive.TButton")
            else:
                self.nav_buttons[page_name].configure(style="Nav.TButton")

    def refresh_ports(self) -> None:
        self.ports_cache = list_serial_ports()
        labels = [p.label for p in self.ports_cache]
        if self.port_combo is not None:
            self.port_combo.configure(values=labels)
        if not labels:
            self.port_var.set("")
            return
        current = self.port_var.get()
        if current:
            for p in self.ports_cache:
                if p.device == current or p.label == current:
                    self.port_var.set(p.label)
                    return
        korad = next((p for p in self.ports_cache if p.is_korad), self.ports_cache[0])
        self.port_var.set(korad.label)

    def _selected_port_device(self) -> str:
        val = self.port_var.get().strip()
        for p in self.ports_cache:
            if p.label == val or p.device == val:
                return p.device
        return val.split(" - ")[0].strip()

    def _selected_line_ending(self) -> str:
        mapping = {"LF (\\n)": "\n", "CR (\\r)": "\r", "CRLF (\\r\\n)": "\r\n"}
        return mapping.get(self.line_end_var.get(), "\n")

    # --- Connection & Polling ---
    def toggle_connection(self) -> None:
        if self._connecting:
            return
        if self.device is not None and self.device.is_open:
            self._disconnect()
        else:
            self._connect()

    def _connect(self) -> None:
        ending = self._selected_line_ending()
        logger = lambda d, p: self.ui_queue.put(("io", (d, p)))
        iface = self.transport_var.get()
        if iface.startswith("Ethernet"):
            proto = "tcp" if "TCP" in iface else "udp"
            host = self.tcp_host_var.get().strip()
            if not host:
                messagebox.showwarning("No Host", "Enter a valid IP address or hostname first.")
                return
            try:
                net_port = int(self.tcp_port_var.get().strip())
                if not 1 <= net_port <= 65535:
                    raise ValueError
            except ValueError:
                messagebox.showwarning("Invalid Port", "Network Port must be between 1 and 65535.")
                return
            target_label = f"{host}:{net_port}"
            baud_label = proto.upper()
            client = KEL2050Client(
                transport=proto,
                host=host,
                tcp_port=net_port,
                timeout=0.8,
                line_ending=ending,
                io_logger=logger,
            )
        else:
            port = self._selected_port_device()
            if not port:
                messagebox.showwarning("No Port", "Select a valid serial port first.")
                return
            baud = int(self.baud_var.get())
            target_label = port
            baud_label = f"{baud} baud"
            client = KEL2050Client(
                port=port,
                baudrate=baud,
                line_ending=ending,
                io_logger=logger,
            )

        self._connecting = True
        self.connection_var.set(f"Connecting ({target_label})...")
        self.footer_var.set(f"Connecting to {target_label} ({baud_label})...")
        if self.connect_btn is not None:
            self.connect_btn.configure(text="Connecting...", state="disabled")

        auto_lock = self.auto_lock_on_connect_var.get()

        def worker() -> None:
            try:
                client.open()
                idn = client.idn()
                limits = client.get_limits()
                if auto_lock:
                    client.set_lock(True)
                snap = client.read_snapshot()
                self.ui_queue.put(("connect_ok", (client, target_label, baud_label, idn, limits, snap)))
            except Exception as exc:
                client.close()
                self.ui_queue.put(("connect_err", (target_label, str(exc))))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_connect_ok(
        self,
        client: KEL2050Client,
        target_label: str,
        baud_label: str,
        idn: str,
        limits: DeviceLimits,
        snap: Snapshot,
    ) -> None:
        self._connecting = False
        self.device = client
        self.limits = limits
        display_idn = re.sub(r",?\s*SN:[^,]*", "", idn, flags=re.IGNORECASE).strip(" ,")
        self.idn_var.set(display_idn or idn)
        self.connection_var.set(f"Connected ({target_label})")
        self.limits_info_var.set(
            f"Limits: {limits.v_min:.2f}–{limits.v_max:.1f} V | "
            f"{limits.i_min:.2f}–{limits.i_max:.1f} A | "
            f"{limits.r_min:.2f}–{limits.r_max:.1f} Ω | "
            f"{limits.p_min:.2f}–{limits.p_max:.1f} W"
        )
        self._sync_limit_vars(limits)
        self._alarm_latched = False
        if self.connect_btn is not None:
            self.connect_btn.configure(text="Disconnect", style="Danger.TButton", state="normal")
        self._apply_snapshot_to_ui(snap, sync_inputs=True)
        self.footer_var.set(f"Connected to {idn} on {target_label} ({baud_label}).")

        self.stop_event.clear()
        self.poll_thread = threading.Thread(target=self._poll_loop, daemon=True)
        self.poll_thread.start()

    def _reset_ui_disconnected(self) -> None:
        self.connection_var.set("Disconnected")
        self.mode_status_var.set("--")
        self.input_status_var.set("OFF")
        self.polarity_var.set("OK")
        self.idn_var.set("--")
        self.v_meas_var.set("--.--- V")
        self.i_meas_var.set("--.---- A")
        self.p_meas_var.set("--.--- W")
        self.temp_var.set("--.- °C")
        self.v_set_read_var.set("--.--- V")
        self.i_set_read_var.set("--.---- A")
        self.r_set_read_var.set("--.--- Ω")
        self.p_set_read_var.set("--.--- W")
        if self.input_badge is not None:
            self.input_badge.configure(style="StateBadgeOff.TLabel")
        if self.polarity_badge is not None:
            self.polarity_badge.configure(style="StateBadgeOn.TLabel")
        if self.comm_led is not None:
            self.comm_led.set_state("off")
        for m, btn in self.mode_buttons.items():
            btn.configure(style="ModeShort.TButton" if m == "SHORT" else "Mode.TButton")
        self._last_energy_ts = None

    def _reset_energy_counters(self) -> None:
        self._ah_total = 0.0
        self._wh_total = 0.0
        self._last_energy_ts = None
        self.ah_var.set("0.0000 Ah")
        self.wh_var.set("0.0000 Wh")

    def _toggle_chart_trace(self, key: str) -> None:
        if self.live_chart is not None:
            self.live_chart.set_visible(key, self.chart_trace_vars[key].get())

    def _disconnect(self, *, skip_safe_disconnect: bool = False, send_close_commands: bool = True) -> None:
        self._connecting = False
        self.seq_runner.stop(wait=True)
        self.stop_event.set()
        if self.poll_thread is not None and self.poll_thread.is_alive():
            self.poll_thread.join(timeout=1.0)
        self.poll_thread = None
        if self.device is not None:
            if send_close_commands and self.device.is_open:
                if self.safe_disconnect_var.get() and not skip_safe_disconnect:
                    try:
                        self.device.set_input(False)
                    except Exception:
                        pass
                if self.auto_lock_on_connect_var.get():
                    try:
                        self.device.set_lock(False)
                    except Exception:
                        pass
            self.device.close()
            self.device = None
        self._alarm_latched = False
        self._reset_ui_disconnected()
        if self.connect_btn is not None:
            self.connect_btn.configure(text="Connect", style="Primary.TButton", state="normal")
        self.footer_var.set("Disconnected.")

    def _poll_loop(self) -> None:
        tick = 0
        while not self.stop_event.is_set():
            if self.device is None or not self.device.is_open:
                break
            gen_before = self._action_gen
            try:
                snap = self.device.read_snapshot(silent=True, include_setpoints=(tick % 8 == 0))
                if gen_before == self._action_gen:
                    self.ui_queue.put(("snapshot", (gen_before, snap)))
                tick += 1
            except (serial.SerialException, ConnectionError, OSError) as exc:
                self.seq_runner.stop_event.set()
                self.ui_queue.put(("serial_lost", str(exc)))
                break
            except Exception as exc:
                self.ui_queue.put(("poll_error", str(exc)))
                time.sleep(0.5)
            self.stop_event.wait(0.35)

    def _process_ui_queue(self) -> None:
        pending_errors: list[tuple[str, str]] = []
        processed = 0
        try:
            while processed < MAX_QUEUE_BATCH:
                kind, payload = self.ui_queue.get_nowait()
                processed += 1
                if kind == "snapshot":
                    gen, snap_obj = payload  # type: ignore[misc]
                    if gen == self._action_gen:
                        self._apply_snapshot_to_ui(snap_obj, sync_inputs=False)
                elif kind == "snapshot_sync":
                    snap_obj = payload  # type: ignore[assignment]
                    self._apply_snapshot_to_ui(snap_obj, sync_inputs=True)
                elif kind == "io":
                    direction, text = payload  # type: ignore[misc]
                    self._append_log(direction, text)
                elif kind == "connect_ok":
                    client, port, baud, idn, limits, snap = payload  # type: ignore[misc]
                    self._finish_connect_ok(client, port, baud, idn, limits, snap)
                elif kind == "connect_err":
                    port, err_msg = payload  # type: ignore[misc]
                    self._connecting = False
                    self._reset_ui_disconnected()
                    if self.connect_btn is not None:
                        self.connect_btn.configure(text="Connect", style="Primary.TButton", state="normal")
                    self.footer_var.set(f"Connection failed on {port}.")
                    pending_errors.append(("Connection Error", f"Failed to connect on {port}:\n{err_msg}"))
                elif kind == "serial_lost":
                    err_msg = str(payload)
                    self._disconnect(send_close_commands=False)
                    self.footer_var.set(f"Serial connection lost: {err_msg}")
                    pending_errors.append(("Serial Connection Lost", f"Device disconnected:\n{err_msg}"))
                elif kind == "status":
                    self.footer_var.set(str(payload))
                elif kind == "error":
                    self.footer_var.set(f"Error: {payload}")
                    pending_errors.append(("Device Error", str(payload)))
                elif kind == "poll_error":
                    self.footer_var.set(f"Polling warning: {payload}")
                    if self.comm_led is not None:
                        self.comm_led.set_state("error")
                elif kind == "dyn_readback":
                    self.dyn_readback_var.set(f"Dynamic: {payload}")
                elif kind == "batt_readback":
                    self.batt_readback_var.set(str(payload))
                elif kind == "limits_updated":
                    limits_obj = payload  # type: ignore[assignment]
                    self.limits = limits_obj
                    self._sync_limit_vars(limits_obj)
                    self.limits_info_var.set(
                        f"Limits: {limits_obj.v_min:.2f}–{limits_obj.v_max:.1f} V | "
                        f"{limits_obj.i_min:.2f}–{limits_obj.i_max:.1f} A | "
                        f"{limits_obj.r_min:.2f}–{limits_obj.r_max:.1f} Ω | "
                        f"{limits_obj.p_min:.2f}–{limits_obj.p_max:.1f} W"
                    )
                elif kind == "safety_alarm":
                    reason = str(payload)
                    self.footer_var.set(f"SAFETY ALARM: {reason}")
                    pending_errors.append(("SAFETY ALARM - INPUT OFF", f"{reason}\n\nLoad INPUT has been forced OFF."))
                elif kind == "seq_progress":
                    status_txt, rem_txt, pct = payload  # type: ignore[misc]
                    self.seq_status_var.set(status_txt)
                    self.seq_remaining_var.set(rem_txt)
                    self.seq_progress_var.set(pct)
                elif kind == "seq_done":
                    self.seq_status_var.set(str(payload))
                    self.seq_remaining_var.set("Remaining: --")
                    self.seq_progress_var.set(0.0)
                    self._set_seq_running_ui(False)
        except queue.Empty:
            pass
        finally:
            if pending_errors:
                title, msg = pending_errors[0]
                self.after(0, lambda t=title, m=msg: messagebox.showerror(t, m))
            self.after(80, self._process_ui_queue)

    # --- Snapshot & Actions ---
    def _dev(self) -> KEL2050Client:
        if self.device is None or not self.device.is_open:
            raise RuntimeError("Not connected to RS-KEL2050.")
        return self.device

    def run_action(self, fn: Callable[[], None], ok_msg: str) -> None:
        self._action_gen += 1

        def worker() -> None:
            with self._action_lock:
                try:
                    fn()
                    self.ui_queue.put(("status", ok_msg))
                except Exception as exc:
                    self.ui_queue.put(("error", str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def _apply_snapshot_to_ui(self, snap: Snapshot, sync_inputs: bool = False) -> None:
        if self.comm_led is not None:
            self.comm_led.pulse()
        self.v_meas_var.set(f"{snap.v_meas:06.3f} V")
        self.i_meas_var.set(f"{snap.i_meas:07.4f} A")
        self.p_meas_var.set(f"{snap.p_meas:06.3f} W")
        self.temp_var.set(f"{snap.temp_c:.1f} °C")

        if not math.isnan(snap.v_set):
            self.v_set_read_var.set(f"{snap.v_set:.3f} V")
        if not math.isnan(snap.i_set):
            self.i_set_read_var.set(f"{snap.i_set:.4f} A")
        if not math.isnan(snap.r_set):
            self.r_set_read_var.set(f"{snap.r_set:.3f} Ω")
        if not math.isnan(snap.p_set):
            self.p_set_read_var.set(f"{snap.p_set:.3f} W")

        self.mode_status_var.set(snap.mode)
        self.input_status_var.set("ON" if snap.input_on else "OFF")
        if self.input_badge is not None:
            self.input_badge.configure(style="StateBadgeOn.TLabel" if snap.input_on else "StateBadgeOff.TLabel")

        rev = snap.status.reverse_polarity
        self.polarity_var.set("REVERSE!" if rev else "OK")
        if self.polarity_badge is not None:
            self.polarity_badge.configure(style="StateBadgeOff.TLabel" if rev else "StateBadgeOn.TLabel")

        for m, btn in self.mode_buttons.items():
            if m == "SHORT":
                btn.configure(style="ModeShortActive.TButton" if m == snap.mode else "ModeShort.TButton")
            else:
                btn.configure(style="ModeActive.TButton" if m == snap.mode else "Mode.TButton")

        if sync_inputs or self.active_mode_var.get() != snap.mode:
            self.active_mode_var.set(snap.mode)
            self._update_mode_fields(snap)

        self.beep_var.set(snap.status.beep)
        self.lock_var.set(snap.status.key_lock)
        self.comp_var.set(snap.status.remote_comp)

        now_mono = time.monotonic()
        if snap.input_on:
            if self._last_energy_ts is not None:
                dt = max(0.0, now_mono - self._last_energy_ts)
                self._ah_total += max(0.0, snap.i_meas) * (dt / 3600.0)
                self._wh_total += max(0.0, snap.p_meas) * (dt / 3600.0)
            self._last_energy_ts = now_mono
        else:
            self._last_energy_ts = None
        self.ah_var.set(f"{self._ah_total:.4f} Ah")
        self.wh_var.set(f"{self._wh_total:.4f} Wh")

        if self.live_chart is not None:
            self.live_chart.append(snap.v_meas, snap.i_meas, snap.p_meas, snap.temp_c)

        self.csv_logger.log_snapshot(snap, ah=self._ah_total, wh=self._wh_total)
        self._check_safety_alarms(snap)

    def _update_mode_fields(self, snap: Snapshot) -> None:
        mode = snap.mode
        if mode in MODE_META:
            label, unit, attr, min_attr, max_attr = MODE_META[mode]
            self.setpoint_label_var.set(f"Setpoint {label}")
            val = getattr(snap, attr)
            if not math.isnan(val):
                self.setpoint_var.set(f"{val:.4f}")
            lo = getattr(self.limits, min_attr)
            hi = getattr(self.limits, max_attr)
            self.hw_limit_var.set(f"{lo:.3f} – {hi:.3f} {unit}")
        else:
            self.setpoint_label_var.set("SHORT Mode Active")
            self.hw_limit_var.set(f"Max {self.limits.i_max:.1f} A / {self.limits.p_max:.1f} W")
        is_short = mode == "SHORT"
        if self.setpoint_entry is not None:
            self.setpoint_entry.configure(state="disabled" if is_short else "normal")
        if self.apply_setpoint_btn is not None:
            self.apply_setpoint_btn.configure(state="disabled" if is_short else "normal")
        self._refresh_preset_buttons()

    def _refresh_snapshot_now(self) -> None:
        snap = self._dev().read_snapshot(silent=True, include_setpoints=True)
        self.ui_queue.put(("snapshot_sync", snap))

    def _set_input(self, on: bool) -> None:
        self._dev().set_input(on)
        self._refresh_snapshot_now()

    def _on_mode_button_clicked(self, mode: str) -> None:
        if mode == "SHORT":
            if self.device is None or not self.device.is_open:
                messagebox.showwarning("Not Connected", "Connect to RS-KEL2050 first.")
                return
            is_input_on = self.input_status_var.get() == "ON"
            msg = (
                "WARNING: Load INPUT is currently ON!\n\n"
                "Switching to SHORT mode will immediately apply a controlled short circuit "
                "across the input terminals.\n\nProceed with SHORT mode?"
                if is_input_on
                else "Switch operating mode to SHORT (controlled short circuit across terminals)?"
            )
            if not messagebox.askyesno("Confirm SHORT Mode", msg, icon="warning"):
                return
        self.run_action(lambda m=mode: self._apply_mode(m), f"Mode -> {mode}")

    def _apply_mode(self, mode: str) -> None:
        dev = self._dev()
        dev.set_mode(mode)
        time.sleep(0.08)
        self._refresh_snapshot_now()

    def _apply_setpoint(self) -> None:
        dev = self._dev()
        mode = self.active_mode_var.get()
        val = float(self.setpoint_var.get())
        if mode not in MODE_META:
            raise ValueError("Cannot apply setpoint in SHORT mode.")
        _lbl, unit, _attr, min_attr, max_attr = MODE_META[mode]
        lo = getattr(self.limits, min_attr)
        hi = getattr(self.limits, max_attr)
        if not (lo <= val <= hi):
            raise ValueError(f"Value {val} {unit} is outside hardware limits ({lo:.3f} – {hi:.3f} {unit}).")
        if mode == "CC":
            dev.set_current(val)
        elif mode == "CV":
            dev.set_voltage(val)
        elif mode == "CR":
            dev.set_resistance(val)
        elif mode == "CW":
            dev.set_power(val)
        self._refresh_snapshot_now()

    def _apply_dynamic(self) -> None:
        dev = self._dev()
        mode = self.dyn_mode_var.get()
        v1 = float(self.dyn_val1_var.get())
        v2 = float(self.dyn_val2_var.get())
        freq = float(self.dyn_freq_var.get())
        duty = float(self.dyn_duty_var.get())
        if mode == "CC":
            rise = float(self.dyn_rise_var.get())
            fall = float(self.dyn_fall_var.get())
            dev.set_dynamic_cc(rise, fall, v1, v2, freq, duty)
        elif mode == "CV":
            dev.set_dynamic_cv(v1, v2, freq, duty)
        elif mode == "CR":
            dev.set_dynamic_cr(v1, v2, freq, duty)
        elif mode == "CW":
            dev.set_dynamic_cw(v1, v2, freq, duty)

    def _query_dynamic(self) -> None:
        resp = self._dev().get_dynamic()
        self.ui_queue.put(("dyn_readback", resp))

    def _apply_battery(self) -> None:
        self._dev().set_battery(
            slot=int(self.batt_slot_var.get()),
            i_range=float(self.batt_range_var.get()),
            i_discharge=float(self.batt_curr_var.get()),
            v_cutoff=float(self.batt_vcut_var.get()),
            cap_cutoff_ah=float(self.batt_capcut_var.get()),
            time_limit_min=int(self.batt_timelimit_var.get()),
        )

    def _query_battery(self) -> None:
        dev = self._dev()
        recalled = dev.recall_battery(int(self.batt_slot_var.get()))
        t = dev.get_battery_time()
        cap = dev.get_battery_capacity()
        self.ui_queue.put(("batt_readback", f"Slot: {recalled} | Time: {t} | Cap: {cap}"))

    def _recall_memory(self) -> None:
        self._dev().recall_memory(int(self.mem_slot_var.get()))
        self._refresh_snapshot_now()

    def _sync_limit_vars(self, limits: DeviceLimits) -> None:
        self.limit_v_upp_var.set(f"{limits.v_max:.3f}")
        self.limit_i_upp_var.set(f"{limits.i_max:.3f}")
        self.limit_r_upp_var.set(f"{limits.r_max:.2f}")
        self.limit_p_upp_var.set(f"{limits.p_max:.2f}")

    def _apply_upper_limits(self) -> None:
        dev = self._dev()
        v_upp = float(self.limit_v_upp_var.get())
        i_upp = float(self.limit_i_upp_var.get())
        r_upp = float(self.limit_r_upp_var.get())
        p_upp = float(self.limit_p_upp_var.get())
        dev.set_voltage_upper(v_upp)
        dev.set_current_upper(i_upp)
        dev.set_resistance_upper(r_upp)
        dev.set_power_upper(p_upp)
        limits = dev.get_limits(silent=True)
        self.ui_queue.put(("limits_updated", limits))
        self._refresh_snapshot_now()

    def _check_safety_alarms(self, snap: Snapshot) -> None:
        if not self.auto_stop_alarm_var.get():
            self._alarm_latched = False
            return
        try:
            temp_limit = float(self.temp_alarm_c_var.get())
        except ValueError:
            temp_limit = 75.0
        reason = ""
        if snap.status.reverse_polarity:
            reason = "Reverse polarity detected on input terminals!"
        elif snap.temp_c >= temp_limit:
            reason = f"Heatsink temperature {snap.temp_c:.1f} °C >= {temp_limit:.1f} °C threshold!"

        if not reason:
            self._alarm_latched = False
            return
        if self._alarm_latched:
            return
        if snap.input_on or self.seq_runner.is_running:
            self._alarm_latched = True
            self.seq_runner.stop(wait=False)
            self.bell()

            def force_off() -> None:
                try:
                    self._dev().set_input(False)
                    self._refresh_snapshot_now()
                except Exception:
                    pass
                self.ui_queue.put(("safety_alarm", reason))

            threading.Thread(target=force_off, daemon=True).start()

    def _send_manual_cmd(self) -> None:
        cmd = self.manual_cmd_var.get().strip()
        if not cmd:
            return
        dev = self._dev()
        if self.manual_query_var.get() or cmd.endswith("?"):
            dev.query_text(cmd)
        else:
            dev.write(cmd)

    # --- Presets & CSV ---
    def _refresh_preset_buttons(self) -> None:
        mode = self.active_mode_var.get()
        items = self.presets.get(mode, [])
        for idx, btn in enumerate(self.preset_buttons):
            if idx < len(items):
                item = items[idx]
                val = float(item["value"])
                btn.configure(text=str(item["label"]), state="normal", command=lambda v=val: self._apply_preset_value(v))
            else:
                btn.configure(text="-", state="disabled", command=lambda: None)

    def _apply_preset_value(self, value: float) -> None:
        self.setpoint_var.set(f"{value:.4f}")
        self.run_action(self._apply_setpoint, f"Preset {value} applied")

    def _save_current_to_preset_dialog(self) -> None:
        mode = self.active_mode_var.get()
        if mode not in MODE_META:
            messagebox.showinfo("Presets", "Switch to CC, CV, CR, or CW to save a preset.")
            return
        val = float(self.setpoint_var.get())
        win = tk.Toplevel(self)
        win.title(f"Save {mode} Preset")
        win.transient(self)
        win.grab_set()
        slot_var = tk.StringVar(value="1")
        label_var = tk.StringVar(value=f"{val:g} {MODE_META[mode][1]}")
        ttk.Label(win, text="Preset Slot (1–4):").grid(row=0, column=0, padx=10, pady=8, sticky="w")
        ttk.Combobox(win, textvariable=slot_var, values=["1", "2", "3", "4"], state="readonly", width=6).grid(row=0, column=1, padx=10, pady=8)
        ttk.Label(win, text="Button Label:").grid(row=1, column=0, padx=10, pady=8, sticky="w")
        ttk.Entry(win, textvariable=label_var, width=18).grid(row=1, column=1, padx=10, pady=8)

        def save_action() -> None:
            idx = int(slot_var.get()) - 1
            mode_presets = self.presets.setdefault(mode, list(DEFAULT_PRESETS[mode]))
            while len(mode_presets) <= idx:
                mode_presets.append({"label": "-", "value": 0.0})
            mode_presets[idx] = {
                "label": label_var.get().strip() or f"{val:g}",
                "value": val,
            }
            save_presets(self.presets)
            self._refresh_preset_buttons()
            win.destroy()

        ttk.Button(win, text="Save", command=save_action).grid(row=2, column=0, columnspan=2, pady=10)

    def _toggle_csv_logging(self) -> None:
        if self.csv_logger.is_active:
            self._stop_csv_logging()
            return
        path_str = filedialog.asksaveasfilename(
            title="Save CSV Log",
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
            initialfile=f"kel2050_log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
        )
        if not path_str:
            return
        interval_map = {"Live": 0.0, "1 s": 1.0, "2 s": 2.0, "5 s": 5.0}
        interval_s = interval_map.get(self.csv_interval_var.get(), 0.0)
        p = Path(path_str)
        self.csv_logger.start(p, interval_s=interval_s)
        self.csv_status_var.set(f"Logging -> {p.name} ({self.csv_interval_var.get()})")
        if self.csv_btn is not None:
            self.csv_btn.configure(text="Stop CSV Logging", style="Danger.TButton")

    def _stop_csv_logging(self) -> None:
        self.csv_logger.stop()
        self.csv_status_var.set("CSV Logger: Idle")
        if self.csv_btn is not None:
            self.csv_btn.configure(text="Start CSV Logging...", style="Secondary.TButton")

    # --- Sequence / Timer ---
    def _refresh_seq_tree(self) -> None:
        if self.seq_tree is None:
            return
        for item in self.seq_tree.get_children():
            self.seq_tree.delete(item)
        for idx, step in enumerate(self.seq_steps, start=1):
            mode = str(step["mode"])
            val = float(step["value"])
            dur = float(step["duration"])
            self.seq_tree.insert("", "end", iid=str(idx - 1), values=(idx, mode, format_step_setpoint(mode, val), f"{dur:g}"))

    def _on_seq_select(self, _event: object = None) -> None:
        if self.seq_tree is None:
            return
        sel = self.seq_tree.selection()
        if not sel:
            return
        step = self.seq_steps[int(sel[0])]
        self.seq_mode_var.set(str(step["mode"]))
        self.seq_val_var.set(f"{float(step['value']):g}")
        self.seq_dur_var.set(f"{float(step['duration']):g}")

    def _parse_seq_editor(self) -> dict[str, object]:
        mode = self.seq_mode_var.get().strip().upper()
        dur = float(self.seq_dur_var.get())
        val = 0.0 if mode in ("OFF", "SHORT") else float(self.seq_val_var.get())
        return validate_step(mode, val, dur)

    def _add_seq_step(self) -> None:
        try:
            self.seq_steps.append(self._parse_seq_editor())
            self._refresh_seq_tree()
        except Exception as exc:
            messagebox.showerror("Invalid Step", str(exc))

    def _update_seq_step(self) -> None:
        if self.seq_tree is None:
            return
        sel = self.seq_tree.selection()
        if not sel:
            return
        try:
            idx = int(sel[0])
            self.seq_steps[idx] = self._parse_seq_editor()
            self._refresh_seq_tree()
            self.seq_tree.selection_set(str(idx))
        except Exception as exc:
            messagebox.showerror("Invalid Step", str(exc))

    def _remove_seq_step(self) -> None:
        if self.seq_tree is None:
            return
        sel = self.seq_tree.selection()
        if not sel:
            return
        del self.seq_steps[int(sel[0])]
        self._refresh_seq_tree()

    def _move_seq_step(self, delta: int) -> None:
        if self.seq_tree is None:
            return
        sel = self.seq_tree.selection()
        if not sel:
            return
        idx = int(sel[0])
        new_idx = idx + delta
        if 0 <= new_idx < len(self.seq_steps):
            self.seq_steps[idx], self.seq_steps[new_idx] = self.seq_steps[new_idx], self.seq_steps[idx]
            self._refresh_seq_tree()
            self.seq_tree.selection_set(str(new_idx))

    def _clear_seq_steps(self) -> None:
        self.seq_steps.clear()
        self._refresh_seq_tree()

    def _open_sweep_wizard(self) -> None:
        win = tk.Toplevel(self)
        win.title("Sweep / Ramp Generator")
        win.transient(self)
        win.grab_set()
        win.configure(bg=self._theme_colors["card"])

        mode_v = tk.StringVar(value="CC")
        start_v = tk.StringVar(value="0.5")
        stop_v = tk.StringVar(value="5.0")
        step_v = tk.StringVar(value="0.5")
        dur_v = tk.StringVar(value="2.0")
        replace_v = tk.BooleanVar(value=True)

        ttk.Label(win, text="Mode").grid(row=0, column=0, padx=12, pady=6, sticky="w")
        ttk.Combobox(win, textvariable=mode_v, values=["CC", "CV", "CR", "CW"], state="readonly", width=12, style="Field.TCombobox").grid(row=0, column=1, padx=12, pady=6, sticky="ew")
        ttk.Label(win, text="Start Value").grid(row=1, column=0, padx=12, pady=6, sticky="w")
        ttk.Entry(win, textvariable=start_v, style="Field.TEntry").grid(row=1, column=1, padx=12, pady=6, sticky="ew")
        ttk.Label(win, text="Stop Value").grid(row=2, column=0, padx=12, pady=6, sticky="w")
        ttk.Entry(win, textvariable=stop_v, style="Field.TEntry").grid(row=2, column=1, padx=12, pady=6, sticky="ew")
        ttk.Label(win, text="Step Increment").grid(row=3, column=0, padx=12, pady=6, sticky="w")
        ttk.Entry(win, textvariable=step_v, style="Field.TEntry").grid(row=3, column=1, padx=12, pady=6, sticky="ew")
        ttk.Label(win, text="Duration per Step (s)").grid(row=4, column=0, padx=12, pady=6, sticky="w")
        ttk.Entry(win, textvariable=dur_v, style="Field.TEntry").grid(row=4, column=1, padx=12, pady=6, sticky="ew")
        ttk.Checkbutton(win, text="Replace existing steps", variable=replace_v, style="Field.TCheckbutton").grid(row=5, column=0, columnspan=2, padx=12, pady=6, sticky="w")

        def generate_action() -> None:
            try:
                generated = generate_sweep_steps(
                    mode_v.get(),
                    float(start_v.get()),
                    float(stop_v.get()),
                    float(step_v.get()),
                    float(dur_v.get()),
                )
            except Exception as exc:
                messagebox.showerror("Invalid Sweep", str(exc), parent=win)
                return
            if replace_v.get():
                self.seq_steps = generated
            else:
                self.seq_steps.extend(generated)
            self._refresh_seq_tree()
            win.destroy()

        ttk.Button(win, text="Generate Steps", style="Primary.TButton", command=generate_action).grid(row=6, column=0, columnspan=2, padx=12, pady=(8, 12), sticky="ew")

    def _save_seq_json(self) -> None:
        path_str = filedialog.asksaveasfilename(title="Save Sequence", defaultextension=".json", filetypes=[("JSON files", "*.json")])
        if path_str:
            Path(path_str).write_text(json.dumps(self.seq_steps, indent=2), encoding="utf-8")

    def _load_seq_json(self) -> None:
        path_str = filedialog.askopenfilename(title="Load Sequence", filetypes=[("JSON files", "*.json")])
        if not path_str:
            return
        try:
            self.seq_steps = parse_sequence_json(Path(path_str).read_text(encoding="utf-8"))
            self._refresh_seq_tree()
        except Exception as exc:
            messagebox.showerror("Load Error", str(exc))

    def _set_seq_running_ui(self, running: bool) -> None:
        if self.seq_start_btn is not None:
            self.seq_start_btn.configure(state="disabled" if running else "normal")
        if self.seq_pause_btn is not None:
            self.seq_pause_btn.configure(state="normal" if running else "disabled", text="Pause")
        if self.seq_stop_btn is not None:
            self.seq_stop_btn.configure(state="normal" if running else "disabled")

    def _start_sequence(self) -> None:
        if self.device is None or not self.device.is_open:
            messagebox.showwarning("Not Connected", "Connect to RS-KEL2050 first.")
            return
        if not self.seq_steps:
            messagebox.showwarning("Empty Sequence", "Add at least one step first.")
            return
        if self.seq_runner.is_running:
            return
        try:
            repeats = int(self.seq_repeat_var.get())
            if repeats < 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Invalid Repeat", "Repeat cycles must be 0 (infinite) or a positive integer.")
            return
        try:
            dwell = max(0.2, float(self.seq_dwell_var.get()))
        except ValueError:
            messagebox.showerror("Invalid Dwell", "Safety OFF dwell must be a positive number (e.g. 1.0).")
            return
        for idx, step in enumerate(self.seq_steps, start=1):
            m = str(step["mode"]).upper()
            if m in MODE_META:
                _lbl, unit, _attr, min_attr, max_attr = MODE_META[m]
                lo = getattr(self.limits, min_attr)
                hi = getattr(self.limits, max_attr)
                val = float(step["value"])
                if not (lo <= val <= hi):
                    messagebox.showerror(
                        "Step Outside Limits",
                        f"Step #{idx} ({m} {val:g} {unit}) is outside hardware limits ({lo:.3f} – {hi:.3f} {unit}).",
                    )
                    return
        self._set_seq_running_ui(True)
        self.seq_runner.start(self.seq_steps, repeats, dwell, self.seq_safe_stop_var.get())

    def _toggle_pause_sequence(self) -> None:
        paused = self.seq_runner.toggle_pause()
        if self.seq_pause_btn is not None:
            self.seq_pause_btn.configure(text="Resume" if paused else "Pause")

    def _stop_sequence(self, wait: bool = False) -> None:
        self.seq_runner.stop(wait=wait)

    # --- Logging & Lifecycle ---
    def _append_log(self, direction: str, text: str) -> None:
        if direction == "TX":
            self.tx_last_var.set(f"TX: {text}")
        else:
            self.rx_last_var.set(f"RX: {text}")
        if self.log_text is None:
            return
        stamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        self.log_text.insert("end", f"[{stamp}] {direction}: {text}\n")
        line_count = int(self.log_text.index("end-1c").split(".")[0])
        if line_count > MAX_LOG_LINES:
            excess = line_count - MAX_LOG_LINES
            self.log_text.delete("1.0", f"{excess + 1}.0")
        self.log_text.see("end")

    def clear_log(self) -> None:
        if self.log_text is not None:
            self.log_text.delete("1.0", "end")

    def _on_close(self) -> None:
        skip_safe_disconnect = False
        if self.device is not None and self.device.is_open and self.input_status_var.get() == "ON":
            choice = messagebox.askyesnocancel(
                "Load Input Still ON",
                "Load INPUT is currently ON.\n\n"
                "Yes: Turn INPUT OFF and exit\n"
                "No: Exit without turning INPUT OFF\n"
                "Cancel: Keep application open",
                icon="warning",
            )
            if choice is None:
                return
            if choice:
                self.seq_runner.stop(wait=True)
                self.stop_event.set()
                if self.poll_thread is not None and self.poll_thread.is_alive():
                    self.poll_thread.join(timeout=1.0)
                self.poll_thread = None
                try:
                    self.device.set_input(False)
                except Exception:
                    pass
            else:
                skip_safe_disconnect = True
        self._stop_csv_logging()
        self._disconnect(skip_safe_disconnect=skip_safe_disconnect)
        self.destroy()


def main() -> None:
    enable_windows_dpi_awareness()
    parser = argparse.ArgumentParser(description="RS PRO RS-KEL2050 DC Electronic Load GUI Controller")
    parser.add_argument("--port", default="", help="Preselected serial port (e.g. COM8 or /dev/cu.usbmodem...)")
    args = parser.parse_args()
    app = RSKEL2050App(preselected_port=args.port)
    app.mainloop()
