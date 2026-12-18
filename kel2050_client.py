"""Backward-compatible re-export of rs_kel2050.client."""

from rs_kel2050.client import (
    BAUD_INDEX_TO_RATE,
    BAUD_RATES,
    KORAD_PID,
    KORAD_VID,
    MODE_META,
    MODE_TO_SCPI,
    VALID_MODES,
    DeviceLimits,
    DeviceStatus,
    KEL2050Client,
    PortInfo,
    ProtocolError,
    Snapshot,
    list_serial_ports,
    parse_bool_response,
    parse_float_with_unit,
)

__all__ = [
    "BAUD_INDEX_TO_RATE",
    "BAUD_RATES",
    "KORAD_PID",
    "KORAD_VID",
    "MODE_META",
    "MODE_TO_SCPI",
    "VALID_MODES",
    "DeviceLimits",
    "DeviceStatus",
    "KEL2050Client",
    "PortInfo",
    "ProtocolError",
    "Snapshot",
    "list_serial_ports",
    "parse_bool_response",
    "parse_float_with_unit",
]
