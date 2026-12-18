from __future__ import annotations

import math
import platform
import re
import socket
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Callable, Iterator, Optional

import serial
import serial.tools.list_ports

KORAD_VID = 0x0416
KORAD_PID = 0x5011
DEFAULT_TCP_PORT = 18190

BAUD_RATES = [9600, 19200, 38400, 57600, 115200]
BAUD_INDEX_TO_RATE = {0: 9600, 1: 19200, 2: 38400, 3: 57600, 4: 115200}

VALID_MODES = ("CC", "CV", "CR", "CW", "SHORT")
MODE_TO_SCPI = {
    "CC": "CC",
    "CV": "CV",
    "CR": "CR",
    "CW": "CW",
    "SHORT": "SHORt",
}
MODE_META = {
    "CC": ("Current (A)", "A", "i_set", "i_min", "i_max"),
    "CV": ("Voltage (V)", "V", "v_set", "v_min", "v_max"),
    "CR": ("Resistance (Ω)", "OHM", "r_set", "r_min", "r_max"),
    "CW": ("Power (W)", "W", "p_set", "p_min", "p_max"),
}

_FLOAT_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")


class ProtocolError(RuntimeError):
    """Raised when the device returns an unexpected or unparseable response."""


@dataclass
class PortInfo:
    device: str
    description: str
    hwid: str
    is_korad: bool = False

    @property
    def label(self) -> str:
        tag = " [RS-KEL2050 / Korad]" if self.is_korad else ""
        desc = self.description or "Serial Port"
        return f"{self.device} - {desc}{tag}"


@dataclass
class DeviceLimits:
    v_min: float = 0.1000
    v_max: float = 80.000
    i_min: float = 0.0000
    i_max: float = 85.000
    r_min: float = 0.2000
    r_max: float = 7500.0
    p_min: float = 0.0100
    p_max: float = 1200.1


@dataclass
class DeviceStatus:
    beep: bool
    baud_index: int
    baud_rate: int
    key_lock: bool
    ext_trigger: bool
    remote_comp: bool
    reverse_polarity: bool
    raw: str = ""


@dataclass
class Snapshot:
    mode: str
    input_on: bool
    v_meas: float
    i_meas: float
    p_meas: float
    temp_c: float
    v_set: float
    i_set: float
    r_set: float
    p_set: float
    status: DeviceStatus


def parse_float_with_unit(text: str) -> float:
    """Parse numeric responses that may include units like '10.895V', '50.200OHM', '27.0'."""
    match = _FLOAT_RE.search(text.strip())
    if not match:
        raise ProtocolError(f"Non-numeric response: {text!r}")
    return float(match.group(0))


def parse_bool_response(text: str) -> bool:
    norm = text.strip().upper()
    if norm in ("1", "ON", "TRUE"):
        return True
    if norm in ("0", "OFF", "FALSE"):
        return False
    raise ProtocolError(f"Unexpected boolean response: {text!r}")


def list_serial_ports() -> list[PortInfo]:
    """List serial ports cross-platform, prioritizing /dev/cu.* on macOS and Korad VID/PID."""
    system = platform.system()
    ports: list[PortInfo] = []
    for p in serial.tools.list_ports.comports():
        dev = p.device
        if system == "Darwin" and dev.startswith("/dev/tty."):
            continue
        is_korad = (p.vid == KORAD_VID and p.pid == KORAD_PID) or (
            "VID_0416" in (p.hwid or "").upper() and "PID_5011" in (p.hwid or "").upper()
        )
        ports.append(
            PortInfo(
                device=dev,
                description=p.description or "",
                hwid=p.hwid or "",
                is_korad=is_korad,
            )
        )
    ports.sort(key=lambda item: (not item.is_korad, item.device))
    return ports


class KEL2050Client:
    """Thread-safe SCPI client (Serial USB or Ethernet TCP) for RS PRO RS-KEL2050 / Korad KEL2000."""

    def __init__(
        self,
        port: str = "",
        baudrate: int = 115200,
        timeout: float = 0.5,
        line_ending: str = "\n",
        encoding: str = "ascii",
        io_logger: Optional[Callable[[str, str], None]] = None,
        *,
        transport: str = "serial",
        host: str = "",
        tcp_port: int = DEFAULT_TCP_PORT,
    ) -> None:
        self.transport = transport.strip().lower()
        if self.transport not in ("serial", "udp", "tcp"):
            raise ValueError(f"Unsupported transport: {transport!r}. Expected 'serial', 'udp', or 'tcp'.")
        self.port = port
        self.baudrate = baudrate
        self.host = host.strip()
        self.tcp_port = int(tcp_port)
        self.timeout = timeout
        self.line_ending = line_ending
        self.encoding = encoding
        self.io_logger = io_logger
        self._serial: Optional[serial.Serial] = None
        self._sock: Optional[socket.socket] = None
        self._io_lock = threading.Lock()
        self._log_local = threading.local()

    @property
    def is_open(self) -> bool:
        if self.transport in ("udp", "tcp"):
            return self._sock is not None
        return self._serial is not None and self._serial.is_open

    def open(self) -> None:
        with self._io_lock:
            if self.transport == "udp":
                if self._sock is not None:
                    return
                if not self.host:
                    raise ValueError("Ethernet host / IP address cannot be empty.")
                if not 1 <= self.tcp_port <= 65535:
                    raise ValueError(f"Invalid UDP port: {self.tcp_port}.")
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                try:
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    sock.settimeout(self.timeout)
                    # Korad / RS-KEL2050 replies to the fixed instrument port (18190)
                    sock.bind(("", self.tcp_port))
                except Exception:
                    sock.close()
                    raise
                self._sock = sock
                return

            if self.transport == "tcp":
                if self._sock is not None:
                    return
                if not self.host:
                    raise ValueError("Ethernet host / IP address cannot be empty.")
                if not 1 <= self.tcp_port <= 65535:
                    raise ValueError(f"Invalid TCP port: {self.tcp_port}.")
                sock = socket.create_connection((self.host, self.tcp_port), timeout=self.timeout)
                try:
                    sock.settimeout(self.timeout)
                    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                except Exception:
                    sock.close()
                    raise
                self._sock = sock
                return

            if self._serial is not None and self._serial.is_open:
                return
            ser = serial.Serial(
                port=self.port,
                baudrate=self.baudrate,
                timeout=self.timeout,
                write_timeout=self.timeout,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                xonxoff=False,
                rtscts=False,
                dsrdtr=False,
            )
            try:
                time.sleep(0.05)
                ser.reset_input_buffer()
            except Exception:
                ser.close()
                raise
            self._serial = ser

    def close(self) -> None:
        with self._io_lock:
            if self._sock is not None:
                try:
                    self._sock.close()
                except Exception:
                    pass
                finally:
                    self._sock = None
            if self._serial is not None:
                try:
                    if self._serial.is_open:
                        self._serial.close()
                finally:
                    self._serial = None

    def __enter__(self) -> KEL2050Client:
        self.open()
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()

    def _ser(self) -> serial.Serial:
        if self._serial is None or not self._serial.is_open:
            raise RuntimeError("Device not connected.")
        return self._serial

    def _sock_obj(self) -> socket.socket:
        if self._sock is None:
            raise RuntimeError("Device not connected.")
        return self._sock

    def _drain_tcp(self, sock: socket.socket) -> None:
        sock.settimeout(0.0)
        try:
            while True:
                chunk = sock.recv(512)
                if not chunk:
                    break
        except (BlockingIOError, InterruptedError):
            pass
        finally:
            sock.settimeout(self.timeout)

    def _read_tcp_until(self, sock: socket.socket, expected: bytes, max_bytes: int) -> bytes:
        buf = bytearray()
        while len(buf) < max_bytes:
            try:
                chunk = sock.recv(min(256, max_bytes - len(buf)))
            except socket.timeout:
                break
            if not chunk:
                if not buf:
                    raise ConnectionResetError("Remote TCP peer closed the connection.")
                break
            buf.extend(chunk)
            if expected in buf:
                break
        return bytes(buf)

    @contextmanager
    def _muted_log(self, enabled: bool = True) -> Iterator[None]:
        prev = getattr(self._log_local, "muted", False)
        if enabled:
            self._log_local.muted = True
        try:
            yield
        finally:
            self._log_local.muted = prev

    def _log(self, direction: str, payload: str) -> None:
        if getattr(self._log_local, "muted", False):
            return
        if self.io_logger is not None:
            try:
                self.io_logger(direction, payload)
            except Exception:
                pass

    def _cmd_bytes(self, command: str) -> bytes:
        return command.strip().encode(self.encoding, errors="ignore") + self.line_ending.encode(self.encoding)

    def _drain_udp(self, sock: socket.socket) -> None:
        sock.settimeout(0.0)
        try:
            while True:
                sock.recvfrom(512)
        except (BlockingIOError, InterruptedError, OSError):
            pass
        finally:
            sock.settimeout(self.timeout)

    def _read_udp_until(self, sock: socket.socket, expected: bytes, max_bytes: int) -> bytes:
        buf = bytearray()
        while len(buf) < max_bytes:
            try:
                chunk, _addr = sock.recvfrom(min(512, max_bytes - len(buf)))
            except socket.timeout:
                break
            if not chunk:
                break
            buf.extend(chunk)
            if expected in buf:
                break
        return bytes(buf)

    def write(self, command: str) -> None:
        cmd = command.strip()
        payload = self._cmd_bytes(cmd)
        with self._io_lock:
            if self.transport == "udp":
                sock = self._sock_obj()
                self._log("TX", cmd)
                sock.sendto(payload, (self.host, self.tcp_port))
                time.sleep(0.02)
                return
            if self.transport == "tcp":
                sock = self._sock_obj()
                self._log("TX", cmd)
                sock.sendall(payload)
                time.sleep(0.02)
                return
            ser = self._ser()
            self._log("TX", cmd)
            ser.write(payload)
            ser.flush()
            time.sleep(0.02)

    def query_raw(
        self,
        command: str,
        max_bytes: int = 512,
        rx_line_ending: Optional[bytes] = None,
    ) -> bytes:
        cmd = command.strip()
        if rx_line_ending is not None:
            expected = rx_line_ending
        elif self.line_ending == "\r":
            expected = b"\r"
        else:
            expected = b"\n"
        payload = self._cmd_bytes(cmd)
        with self._io_lock:
            if self.transport == "udp":
                sock = self._sock_obj()
                self._drain_udp(sock)
                self._log("TX", cmd)
                sock.sendto(payload, (self.host, self.tcp_port))
                return self._read_udp_until(sock, expected, max_bytes)
            if self.transport == "tcp":
                sock = self._sock_obj()
                self._drain_tcp(sock)
                self._log("TX", cmd)
                sock.sendall(payload)
                return self._read_tcp_until(sock, expected, max_bytes)
            ser = self._ser()
            ser.reset_input_buffer()
            self._log("TX", cmd)
            ser.write(payload)
            ser.flush()
            data = ser.read_until(expected=expected, size=max_bytes)
            waiting = getattr(ser, "in_waiting", 0)
            if not data and waiting > 0:
                data = ser.read(min(max_bytes, waiting))
            return data

    def query_text(self, command: str) -> str:
        data = self.query_raw(command)
        if not data:
            self._log("RX", "<TIMEOUT>")
            raise TimeoutError(f"No response for command: {command}")
        text = data.decode(self.encoding, errors="ignore").strip("\r\n\x00 ")
        if not text:
            self._log("RX", "<EMPTY>")
            raise ProtocolError(f"Empty text response for command: {command}")
        self._log("RX", text)
        return text

    def query_float(self, command: str) -> float:
        text = self.query_text(command)
        return parse_float_with_unit(text)

    # --- Identification & Memory ---
    def idn(self) -> str:
        return self.query_text("*IDN?")

    def save_memory(self, slot: int) -> None:
        if not 1 <= slot <= 100:
            raise ValueError("Memory slot must be between 1 and 100.")
        self.write(f"*SAV {slot}")

    def recall_memory(self, slot: int) -> None:
        if not 1 <= slot <= 100:
            raise ValueError("Memory slot must be between 1 and 100.")
        self.write(f"*RCL {slot}")

    def trigger(self) -> None:
        self.write("*TRG")

    # --- System & Status ---
    @staticmethod
    def decode_status(raw: str) -> DeviceStatus:
        parts = [p.strip() for p in raw.split(",") if p.strip() != ""]
        if len(parts) < 6:
            raise ProtocolError(f"Invalid :STAT? response: {raw!r}")
        try:
            vals = [int(p) for p in parts[:6]]
        except ValueError as exc:
            raise ProtocolError(f"Invalid :STAT? response: {raw!r}") from exc
        baud_idx = vals[1]
        return DeviceStatus(
            beep=bool(vals[0]),
            baud_index=baud_idx,
            baud_rate=BAUD_INDEX_TO_RATE.get(baud_idx, 115200),
            key_lock=bool(vals[2]),
            ext_trigger=bool(vals[3]),
            remote_comp=bool(vals[4]),
            reverse_polarity=bool(vals[5]),
            raw=raw,
        )

    def get_status(self) -> DeviceStatus:
        return self.decode_status(self.query_text(":STAT?"))

    def set_beep(self, enabled: bool) -> None:
        self.write(f":SYST:BEEP {'ON' if enabled else 'OFF'}")

    def set_lock(self, enabled: bool) -> None:
        self.write(f":SYST:LOCK {'ON' if enabled else 'OFF'}")

    def set_remote_comp(self, enabled: bool) -> None:
        self.write(f":SYST:COMP {'ON' if enabled else 'OFF'}")

    def set_ext_trigger(self, mode: int) -> None:
        if mode not in (0, 1, 2):
            raise ValueError("External trigger mode must be 0 (OFF), 1 (TRIG), or 2 (REMOTE).")
        self.write(f":SYST:EXIT {mode}")

    # --- Input & Mode ---
    def get_input(self) -> bool:
        return parse_bool_response(self.query_text(":INP?"))

    def set_input(self, on: bool) -> None:
        self.write(f":INP {'ON' if on else 'OFF'}")

    def get_mode(self) -> str:
        raw = self.query_text(":FUNC?").upper()
        if raw.startswith("SHOR"):
            return "SHORT"
        return raw

    def set_mode(self, mode: str) -> None:
        norm = mode.strip().upper()
        if norm not in MODE_TO_SCPI:
            raise ValueError(f"Unsupported mode: {mode}. Expected one of {VALID_MODES}.")
        self.write(f":FUNC {MODE_TO_SCPI[norm]}")

    # --- Limits & Setpoints ---
    @staticmethod
    def _validate_number(
        name: str,
        value: float,
        *,
        min_value: float = 0.0,
        strict_min: bool = False,
        max_value: Optional[float] = None,
    ) -> float:
        val = float(value)
        if not math.isfinite(val):
            raise ValueError(f"{name} must be a finite number, got {value!r}.")
        if strict_min:
            if val <= min_value:
                raise ValueError(f"{name} must be > {min_value}, got {val}.")
        else:
            if val < min_value:
                raise ValueError(f"{name} must be >= {min_value}, got {val}.")
        if max_value is not None and val > max_value:
            raise ValueError(f"{name} must be <= {max_value}, got {val}.")
        return val

    def get_limits(self, silent: bool = True) -> DeviceLimits:
        with self._muted_log(silent):
            return DeviceLimits(
                v_min=self.query_float(":VOLT:LOW?"),
                v_max=self.query_float(":VOLT:UPP?"),
                i_min=self.query_float(":CURR:LOW?"),
                i_max=self.query_float(":CURR:UPP?"),
                r_min=self.query_float(":RES:LOW?"),
                r_max=self.query_float(":RES:UPP?"),
                p_min=self.query_float(":POW:LOW?"),
                p_max=self.query_float(":POW:UPP?"),
            )

    def get_voltage(self) -> float:
        return self.query_float(":VOLT?")

    def set_voltage(self, volts: float) -> None:
        val = self._validate_number("Voltage", volts)
        self.write(f":VOLT {val:.4f}V")

    def set_voltage_upper(self, volts: float) -> None:
        val = self._validate_number("Voltage upper limit", volts)
        self.write(f":VOLT:UPP {val:.3f}V")

    def get_current(self) -> float:
        return self.query_float(":CURR?")

    def set_current(self, amps: float) -> None:
        val = self._validate_number("Current", amps)
        self.write(f":CURR {val:.4f}A")

    def set_current_upper(self, amps: float) -> None:
        val = self._validate_number("Current upper limit", amps)
        self.write(f":CURR:UPP {val:.3f}A")

    def get_resistance(self) -> float:
        return self.query_float(":RES?")

    def set_resistance(self, ohms: float) -> None:
        val = self._validate_number("Resistance", ohms)
        self.write(f":RES {val:.4f}OHM")

    def set_resistance_upper(self, ohms: float) -> None:
        val = self._validate_number("Resistance upper limit", ohms)
        self.write(f":RES:UPP {val:.2f}OHM")

    def get_power(self) -> float:
        return self.query_float(":POW?")

    def set_power(self, watts: float) -> None:
        val = self._validate_number("Power", watts)
        self.write(f":POW {val:.4f}W")

    def set_power_upper(self, watts: float) -> None:
        val = self._validate_number("Power upper limit", watts)
        self.write(f":POW:UPP {val:.2f}W")


    # --- Live Measurements ---
    def measure_voltage(self) -> float:
        return self.query_float(":MEAS:VOLT?")

    def measure_current(self) -> float:
        return self.query_float(":MEAS:CURR?")

    def measure_power(self) -> float:
        return self.query_float(":MEAS:POW?")

    def measure_temp(self) -> float:
        return self.query_float(":MEAS:TEMP?")

    def read_snapshot(self, silent: bool = True, include_setpoints: bool = True) -> Snapshot:
        with self._muted_log(silent):
            status = self.get_status()
            mode = self.get_mode()
            input_on = self.get_input()
            v_meas = self.measure_voltage()
            i_meas = self.measure_current()
            p_meas = self.measure_power()
            temp_c = self.measure_temp()
            if include_setpoints:
                v_set = self.get_voltage()
                i_set = self.get_current()
                r_set = self.get_resistance()
                p_set = self.get_power()
            else:
                v_set = float("nan")
                i_set = float("nan")
                r_set = float("nan")
                p_set = float("nan")
        return Snapshot(
            mode=mode,
            input_on=input_on,
            v_meas=v_meas,
            i_meas=i_meas,
            p_meas=p_meas,
            temp_c=temp_c,
            v_set=v_set,
            i_set=i_set,
            r_set=r_set,
            p_set=p_set,
            status=status,
        )

    # --- Dynamic & Battery Helpers ---
    def get_dynamic(self) -> str:
        return self.query_text(":DYN?")

    def set_dynamic_cc(
        self,
        slope_rise: float,
        slope_fall: float,
        i1: float,
        i2: float,
        freq_hz: float,
        duty_pct: float,
    ) -> None:
        sr = self._validate_number("Rise slope", slope_rise, strict_min=True)
        sf = self._validate_number("Fall slope", slope_fall, strict_min=True)
        c1 = self._validate_number("Current 1", i1)
        c2 = self._validate_number("Current 2", i2)
        freq = self._validate_number("Frequency", freq_hz, strict_min=True)
        duty = self._validate_number("Duty cycle", duty_pct, min_value=0.0, max_value=100.0)
        self.write(
            f":DYN 2,{sr:.4f}A/uS,{sf:.4f}A/uS,"
            f"{c1:.4f}A,{c2:.4f}A,{freq:.2f}HZ,{duty:.2f}%"
        )

    def set_dynamic_cv(self, v1: float, v2: float, freq_hz: float, duty_pct: float) -> None:
        val1 = self._validate_number("Voltage 1", v1)
        val2 = self._validate_number("Voltage 2", v2)
        freq = self._validate_number("Frequency", freq_hz, strict_min=True)
        duty = self._validate_number("Duty cycle", duty_pct, min_value=0.0, max_value=100.0)
        self.write(f":DYN 1,{val1:.4f}V,{val2:.4f}V,{freq:.2f}HZ,{duty:.2f}%")

    def set_dynamic_cr(self, r1: float, r2: float, freq_hz: float, duty_pct: float) -> None:
        val1 = self._validate_number("Resistance 1", r1)
        val2 = self._validate_number("Resistance 2", r2)
        freq = self._validate_number("Frequency", freq_hz, strict_min=True)
        duty = self._validate_number("Duty cycle", duty_pct, min_value=0.0, max_value=100.0)
        self.write(f":DYN 3,{val1:.4f}OHM,{val2:.4f}OHM,{freq:.2f}HZ,{duty:.2f}%")

    def set_dynamic_cw(self, p1: float, p2: float, freq_hz: float, duty_pct: float) -> None:
        val1 = self._validate_number("Power 1", p1)
        val2 = self._validate_number("Power 2", p2)
        freq = self._validate_number("Frequency", freq_hz, strict_min=True)
        duty = self._validate_number("Duty cycle", duty_pct, min_value=0.0, max_value=100.0)
        self.write(f":DYN 4,{val1:.3f}W,{val2:.3f}W,{freq:.2f}HZ,{duty:.2f}%")

    def set_battery(
        self,
        slot: int,
        i_range: float,
        i_discharge: float,
        v_cutoff: float,
        cap_cutoff_ah: float,
        time_limit_min: int,
    ) -> None:
        if not 1 <= slot <= 7:
            raise ValueError("Battery slot must be between 1 and 7.")
        ir = self._validate_number("Battery current range", i_range, strict_min=True)
        idisc = self._validate_number("Battery discharge current", i_discharge)
        vcut = self._validate_number("Battery cutoff voltage", v_cutoff)
        cap = self._validate_number("Battery cutoff capacity", cap_cutoff_ah)
        if time_limit_min < 0:
            raise ValueError("Battery time limit must be >= 0 minutes.")
        self.write(
            f":BATT {slot},{ir:.1f}A,{idisc:.3f}A,"
            f"{vcut:.3f}V,{cap:.3f}AH,{time_limit_min}M"
        )

    def recall_battery(self, slot: int) -> str:
        if not 1 <= slot <= 7:
            raise ValueError("Battery slot must be between 1 and 7.")
        self.write(f":RCL:BATT {slot}")
        return self.query_text(":RCL:BATT?")

    def get_battery_time(self) -> str:
        return self.query_text(":BATT:TIM?")

    def get_battery_capacity(self) -> str:
        return self.query_text(":BATT:CAP?")


