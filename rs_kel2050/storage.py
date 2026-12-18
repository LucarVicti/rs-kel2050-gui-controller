from __future__ import annotations

import csv
import json
import math
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from rs_kel2050.client import MODE_META, Snapshot

PRESET_FILE = Path.home() / ".rs_kel2050_presets.json"
DEFAULT_PRESETS: dict[str, list[dict[str, object]]] = {
    "CC": [
        {"label": "0.5 A", "value": 0.500},
        {"label": "1.0 A", "value": 1.000},
        {"label": "5.0 A", "value": 5.000},
        {"label": "10.0 A", "value": 10.000},
    ],
    "CV": [
        {"label": "5.0 V", "value": 5.000},
        {"label": "12.0 V", "value": 12.000},
        {"label": "24.0 V", "value": 24.000},
        {"label": "48.0 V", "value": 48.000},
    ],
    "CR": [
        {"label": "5 Ω", "value": 5.000},
        {"label": "10 Ω", "value": 10.000},
        {"label": "50 Ω", "value": 50.000},
        {"label": "100 Ω", "value": 100.000},
    ],
    "CW": [
        {"label": "10 W", "value": 10.00},
        {"label": "50 W", "value": 50.00},
        {"label": "100 W", "value": 100.00},
        {"label": "250 W", "value": 250.00},
    ],
}


def load_presets(path: Path = PRESET_FILE) -> dict[str, list[dict[str, object]]]:
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return json.loads(json.dumps(DEFAULT_PRESETS))


def save_presets(presets: dict[str, list[dict[str, object]]], path: Path = PRESET_FILE) -> None:
    path.write_text(json.dumps(presets, indent=2), encoding="utf-8")


class CsvLogger:
    def __init__(self) -> None:
        self._file = None
        self._writer = None
        self.path: Optional[Path] = None
        self.interval_s: float = 0.0
        self._start_mono: float = 0.0
        self._last_write_mono: float = 0.0

    @property
    def is_active(self) -> bool:
        return self._writer is not None

    def start(self, path: Path, interval_s: float = 0.0) -> None:
        self.stop()
        self.path = path
        self.interval_s = max(0.0, float(interval_s))
        self._start_mono = time.monotonic()
        self._last_write_mono = 0.0
        self._file = open(path, "w", newline="", encoding="utf-8")
        self._writer = csv.writer(self._file)
        self._writer.writerow([
            "timestamp",
            "elapsed_s",
            "mode",
            "input_on",
            "active_setpoint",
            "voltage_V",
            "current_A",
            "power_W",
            "temp_C",
            "reverse_polarity",
            "ah",
            "wh",
        ])

    @staticmethod
    def _active_setpoint(snap: Snapshot) -> str:
        if snap.mode in MODE_META:
            val = getattr(snap, MODE_META[snap.mode][2])
            if not math.isnan(val):
                return f"{val:.4f}"
        return ""

    def log_snapshot(self, snap: Snapshot, ah: float = 0.0, wh: float = 0.0) -> None:
        if self._writer is None:
            return
        now = time.monotonic()
        if self.interval_s > 0.0 and self._last_write_mono > 0.0 and (now - self._last_write_mono) < self.interval_s:
            return
        self._last_write_mono = now
        elapsed = max(0.0, now - self._start_mono)
        self._writer.writerow([
            datetime.now().isoformat(timespec="milliseconds"),
            f"{elapsed:.2f}",
            snap.mode,
            int(snap.input_on),
            self._active_setpoint(snap),
            f"{snap.v_meas:.4f}",
            f"{snap.i_meas:.4f}",
            f"{snap.p_meas:.4f}",
            f"{snap.temp_c:.1f}",
            int(snap.status.reverse_polarity),
            f"{ah:.6f}",
            f"{wh:.6f}",
        ])
        if self._file is not None:
            self._file.flush()

    def stop(self) -> None:
        if self._file is not None:
            try:
                self._file.close()
            except Exception:
                pass
        self._file = None
        self._writer = None
        self.path = None
        self._last_write_mono = 0.0
