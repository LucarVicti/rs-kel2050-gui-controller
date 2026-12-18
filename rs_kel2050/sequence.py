from __future__ import annotations

import json
import math
import threading
import time
from typing import Callable

from rs_kel2050.client import KEL2050Client, MODE_META

SEQUENCE_MODES = ("CC", "CV", "CR", "CW", "SHORT", "OFF")

DEFAULT_SEQUENCE_STEPS: list[dict[str, object]] = [
    {"mode": "CC", "value": 1.0, "duration": 10.0},
    {"mode": "OFF", "value": 0.0, "duration": 5.0},
    {"mode": "CV", "value": 12.0, "duration": 10.0},
]


def format_step_setpoint(mode: str, val: float) -> str:
    if mode in ("OFF", "SHORT"):
        return "-"
    unit = MODE_META[mode][1] if mode in MODE_META else ""
    return f"{val:g} {unit}"


def generate_sweep_steps(
    mode: str,
    start: float,
    stop: float,
    step: float,
    duration: float,
) -> list[dict[str, object]]:
    norm_mode = str(mode).strip().upper()
    if norm_mode not in MODE_META:
        raise ValueError(f"Sweep mode must be one of {tuple(MODE_META.keys())}, got {mode!r}.")
    s_val = float(start)
    e_val = float(stop)
    inc = float(step)
    dur = float(duration)
    if not (math.isfinite(s_val) and math.isfinite(e_val) and math.isfinite(inc) and math.isfinite(dur)):
        raise ValueError("All sweep parameters must be finite numbers.")
    if s_val < 0 or e_val < 0:
        raise ValueError("Start and Stop values must be non-negative.")
    if inc <= 0:
        raise ValueError("Step increment must be greater than 0.")
    if dur <= 0:
        raise ValueError("Step duration must be greater than 0 seconds.")

    direction = 1.0 if e_val >= s_val else -1.0
    delta = inc * direction
    est_steps = int(math.floor(abs(e_val - s_val) / inc + 1e-6)) + 1
    if est_steps > 500:
        raise ValueError(f"Sweep would generate {est_steps} steps (maximum is 500). Increase the step increment.")
    steps: list[dict[str, object]] = []
    cur = s_val
    eps = inc * 1e-6
    for _ in range(500):
        if (direction > 0 and cur > e_val + eps) or (direction < 0 and cur < e_val - eps):
            break
        steps.append(validate_step(norm_mode, round(cur, 6), dur))
        cur += delta
    if not steps:
        steps.append(validate_step(norm_mode, round(s_val, 6), dur))
    return steps


def validate_step(mode: str, value: float, duration: float) -> dict[str, object]:
    norm_mode = str(mode).strip().upper()
    if norm_mode not in SEQUENCE_MODES:
        raise ValueError(f"Unsupported sequence mode: {mode!r}. Expected one of {SEQUENCE_MODES}.")
    dur = float(duration)
    if not math.isfinite(dur) or dur <= 0:
        raise ValueError("Duration must be greater than 0 seconds.")
    if norm_mode in ("OFF", "SHORT"):
        val = 0.0
    else:
        val = float(value)
        if not math.isfinite(val) or val < 0:
            raise ValueError(f"Setpoint must be a finite non-negative number, got {value!r}.")
    return {"mode": norm_mode, "value": val, "duration": dur}


def parse_sequence_json(raw_json: str) -> list[dict[str, object]]:
    data = json.loads(raw_json)
    if not isinstance(data, list):
        raise ValueError("Sequence JSON must be a list of step objects.")
    steps: list[dict[str, object]] = []
    for idx, item in enumerate(data, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Step #{idx} must be a JSON object.")
        if "mode" not in item or "duration" not in item:
            raise ValueError(f"Step #{idx} must include 'mode' and 'duration'.")
        steps.append(validate_step(str(item["mode"]), float(item.get("value", 0.0)), float(item["duration"])))
    return steps


class SequenceRunner:
    """Executes timed SCPI sequence steps in a background thread."""

    def __init__(
        self,
        get_device: Callable[[], KEL2050Client],
        on_progress: Callable[[str, str, float], None],
        on_done: Callable[[str], None],
    ) -> None:
        self._get_device = get_device
        self._on_progress = on_progress
        self._on_done = on_done
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()
        self.thread: threading.Thread | None = None

    @property
    def is_running(self) -> bool:
        return self.thread is not None and self.thread.is_alive()

    def start(self, steps: list[dict[str, object]], repeats: int, dwell: float, safe_stop: bool) -> None:
        if self.is_running:
            return
        step_copy = [dict(s) for s in steps]
        self.stop_event.clear()
        self.pause_event.clear()

        def worker() -> None:
            dev: Optional[KEL2050Client] = None
            cycle = 0
            try:
                dev = self._get_device()
                while not self.stop_event.is_set() and (repeats == 0 or cycle < repeats):
                    cycle += 1
                    cycle_lbl = f"Cycle {cycle}" + (f"/{repeats}" if repeats > 0 else "/∞")
                    for idx, step in enumerate(step_copy, start=1):
                        if self.stop_event.is_set():
                            break
                        mode = str(step["mode"])
                        val = float(step["value"])
                        dur = float(step["duration"])

                        dev.set_input(False)
                        self._on_progress(
                            f"{cycle_lbl} | Step {idx}/{len(step_copy)}: Safety OFF Dwell ({dwell:.1f}s)...",
                            f"Switching to {mode}...",
                            0.0,
                        )
                        if self.stop_event.wait(dwell):
                            break

                        if mode != "OFF":
                            dev.set_mode(mode)
                            time.sleep(0.08)
                            if mode == "CC":
                                dev.set_current(val)
                            elif mode == "CV":
                                dev.set_voltage(val)
                            elif mode == "CR":
                                dev.set_resistance(val)
                            elif mode == "CW":
                                dev.set_power(val)
                            time.sleep(0.05)
                            dev.set_input(True)

                        elapsed = 0.0
                        last_t = time.monotonic()
                        while elapsed < dur and not self.stop_event.is_set():
                            now = time.monotonic()
                            dt = now - last_t
                            last_t = now
                            if not self.pause_event.is_set():
                                elapsed += dt
                            rem = max(0.0, dur - elapsed)
                            pct = min(100.0, (elapsed / dur) * 100.0)
                            state_tag = " [PAUSED]" if self.pause_event.is_set() else ""
                            self._on_progress(
                                f"{cycle_lbl} | Step {idx}/{len(step_copy)}: {mode} {format_step_setpoint(mode, val)}{state_tag}",
                                f"Remaining: {rem:.1f} s / {dur:g} s",
                                pct,
                            )
                            self.stop_event.wait(0.1)
                final_msg = "Sequence: Stopped" if self.stop_event.is_set() else "Sequence: Completed"
            except Exception as exc:
                final_msg = f"Sequence Error: {exc}"
            finally:
                if safe_stop and dev is not None:
                    try:
                        dev.set_input(False)
                    except Exception:
                        pass
                self._on_done(final_msg)

        self.thread = threading.Thread(target=worker, daemon=True)
        self.thread.start()

    def toggle_pause(self) -> bool:
        if self.pause_event.is_set():
            self.pause_event.clear()
            return False
        self.pause_event.set()
        return True

    def stop(self, wait: bool = False) -> None:
        self.stop_event.set()
        self.pause_event.clear()
        if wait and self.thread is not None and self.thread.is_alive():
            self.thread.join(timeout=1.5)

