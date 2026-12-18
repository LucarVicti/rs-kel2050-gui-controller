import unittest

from kel2050_client import (
    KEL2050Client,
    ProtocolError,
    parse_bool_response,
    parse_float_with_unit,
)


class TestKEL2050Parsing(unittest.TestCase):
    def test_parse_float_with_unit(self) -> None:
        self.assertAlmostEqual(parse_float_with_unit("10.895V"), 10.895)
        self.assertAlmostEqual(parse_float_with_unit("2.3456A"), 2.3456)
        self.assertAlmostEqual(parse_float_with_unit("50.200OHM"), 50.2)
        self.assertAlmostEqual(parse_float_with_unit("12.100W"), 12.1)
        self.assertAlmostEqual(parse_float_with_unit("27.0"), 27.0)
        self.assertAlmostEqual(parse_float_with_unit("00.000V"), 0.0)
        with self.assertRaises(ProtocolError):
            parse_float_with_unit("ERR")

    def test_parse_bool_response(self) -> None:
        self.assertTrue(parse_bool_response("ON"))
        self.assertTrue(parse_bool_response("1"))
        self.assertFalse(parse_bool_response("OFF"))
        self.assertFalse(parse_bool_response("0"))
        with self.assertRaises(ProtocolError):
            parse_bool_response("MAYBE")

    def test_decode_status(self) -> None:
        status = KEL2050Client.decode_status("1,4,0,0,0,0")
        self.assertTrue(status.beep)
        self.assertEqual(status.baud_index, 4)
        self.assertEqual(status.baud_rate, 115200)
        self.assertFalse(status.key_lock)
        self.assertFalse(status.ext_trigger)
        self.assertFalse(status.remote_comp)
        self.assertFalse(status.reverse_polarity)

        status_rev = KEL2050Client.decode_status("0,0,1,1,1,1")
        self.assertFalse(status_rev.beep)
        self.assertEqual(status_rev.baud_rate, 9600)
        self.assertTrue(status_rev.key_lock)
        self.assertTrue(status_rev.ext_trigger)
        self.assertTrue(status_rev.remote_comp)
        self.assertTrue(status_rev.reverse_polarity)

        with self.assertRaises(ProtocolError):
            KEL2050Client.decode_status("1,4,0")

        with self.assertRaises(ProtocolError):
            KEL2050Client.decode_status("1,4,x,0,0,0")


class _DummySerial:
    def __init__(self, response: bytes = b"") -> None:
        self.is_open = True
        self.in_waiting = 0
        self.response = response
        self.written: list[bytes] = []
        self.read_until_calls: list[bytes] = []
        self.closed = False

    def reset_input_buffer(self) -> None:
        pass

    def write(self, data: bytes) -> int:
        self.written.append(data)
        return len(data)

    def flush(self) -> None:
        pass

    def read_until(self, expected: bytes = b"\n", size: int | None = None) -> bytes:
        self.read_until_calls.append(expected)
        return self.response

    def read(self, size: int = 1) -> bytes:
        return self.response

    def close(self) -> None:
        self.closed = True
        self.is_open = False


class TestKEL2050ClientBehavior(unittest.TestCase):
    def test_query_raw_uses_cr_line_ending(self) -> None:
        logs: list[tuple[str, str]] = []
        client = KEL2050Client("COM1", line_ending="\r", io_logger=lambda d, p: logs.append((d, p)))
        dummy = _DummySerial(response=b"KORAD-KEL2050\r")
        client._serial = dummy  # type: ignore[assignment]

        resp = client.query_text("*IDN?")
        self.assertEqual(resp, "KORAD-KEL2050")
        self.assertEqual(dummy.read_until_calls, [b"\r"])
        self.assertEqual(logs, [("TX", "*IDN?"), ("RX", "KORAD-KEL2050")])

    def test_query_text_logs_timeout(self) -> None:
        logs: list[tuple[str, str]] = []
        client = KEL2050Client("COM1", io_logger=lambda d, p: logs.append((d, p)))
        dummy = _DummySerial(response=b"")
        client._serial = dummy  # type: ignore[assignment]

        with self.assertRaises(TimeoutError):
            client.query_text("*IDN?")
        self.assertEqual(logs, [("TX", "*IDN?"), ("RX", "<TIMEOUT>")])

    def test_setter_validation_rejects_non_finite_and_negative(self) -> None:
        client = KEL2050Client("COM1")
        client._serial = _DummySerial()  # type: ignore[assignment]

        for bad in (float("nan"), float("inf"), float("-inf"), -1.0):
            with self.assertRaises(ValueError):
                client.set_voltage(bad)
            with self.assertRaises(ValueError):
                client.set_current(bad)
        with self.assertRaises(ValueError):
            client.set_dynamic_cc(0.0, 1.0, 1.0, 2.0, 100.0, 50.0)
        with self.assertRaises(ValueError):
            client.set_dynamic_cv(5.0, 10.0, 100.0, 120.0)
        with self.assertRaises(ValueError):
            client.set_battery(1, 10.0, 1.0, 10.5, 2.0, -5)

    def test_set_mode_and_invalid_mode(self) -> None:
        client = KEL2050Client("COM1")
        dummy = _DummySerial()
        client._serial = dummy  # type: ignore[assignment]

        client.set_mode("cc")
        client.set_mode("short")
        self.assertEqual(dummy.written, [b":FUNC CC\n", b":FUNC SHORt\n"])

        with self.assertRaises(ValueError):
            client.set_mode("INVALID")

    def test_dynamic_and_battery_commands(self) -> None:
        client = KEL2050Client("COM1")
        dummy = _DummySerial()
        client._serial = dummy  # type: ignore[assignment]

        client.set_dynamic_cc(0.5, 0.25, 1.0, 5.0, 100.0, 50.0)
        client.set_dynamic_cv(5.0, 12.0, 50.0, 25.0)
        client.set_dynamic_cr(10.0, 20.0, 10.0, 75.0)
        client.set_dynamic_cw(15.0, 30.0, 20.0, 40.0)
        client.set_battery(2, 30.0, 2.5, 10.5, 4.0, 60)

        self.assertEqual(
            dummy.written,
            [
                b":DYN 2,0.5000A/uS,0.2500A/uS,1.0000A,5.0000A,100.00HZ,50.00%\n",
                b":DYN 1,5.0000V,12.0000V,50.00HZ,25.00%\n",
                b":DYN 3,10.0000OHM,20.0000OHM,10.00HZ,75.00%\n",
                b":DYN 4,15.000W,30.000W,20.00HZ,40.00%\n",
                b":BATT 2,30.0A,2.500A,10.500V,4.000AH,60M\n",
            ],
        )

    def test_read_snapshot_and_get_limits(self) -> None:
        responses = iter([
            b"1,4,0,0,0,0\n",  # :STAT?
            b"CC\n",           # :FUNC?
            b"ON\n",           # :INP?
            b"12.345V\n",      # :MEAS:VOLT?
            b"2.5000A\n",      # :MEAS:CURR?
            b"30.862W\n",      # :MEAS:POW?
            b"31.5\n",         # :MEAS:TEMP?
            b"12.000V\n",      # :VOLT?
            b"2.5000A\n",      # :CURR?
            b"50.000OHM\n",    # :RES?
            b"100.000W\n",     # :POW?
        ])

        class _SeqSerial(_DummySerial):
            def read_until(self, expected: bytes = b"\n", size: int | None = None) -> bytes:
                self.read_until_calls.append(expected)
                return next(responses)

        client = KEL2050Client("COM1")
        client._serial = _SeqSerial()  # type: ignore[assignment]
        snap = client.read_snapshot(silent=True, include_setpoints=True)

        self.assertEqual(snap.mode, "CC")
        self.assertTrue(snap.input_on)
        self.assertAlmostEqual(snap.v_meas, 12.345)
        self.assertAlmostEqual(snap.i_meas, 2.5)
        self.assertAlmostEqual(snap.p_meas, 30.862)
        self.assertAlmostEqual(snap.temp_c, 31.5)
        self.assertAlmostEqual(snap.i_set, 2.5)
        self.assertEqual(snap.status.baud_rate, 115200)

        limit_resps = iter([
            b"0.1V\n", b"80.0V\n",
            b"0.0A\n", b"85.0A\n",
            b"0.2OHM\n", b"7500.0OHM\n",
            b"0.01W\n", b"1200.1W\n",
        ])

        class _LimitSerial(_DummySerial):
            def read_until(self, expected: bytes = b"\n", size: int | None = None) -> bytes:
                return next(limit_resps)

        client._serial = _LimitSerial()  # type: ignore[assignment]
        limits = client.get_limits()
        self.assertAlmostEqual(limits.v_max, 80.0)
        self.assertAlmostEqual(limits.i_max, 85.0)
        self.assertAlmostEqual(limits.r_max, 7500.0)
        self.assertAlmostEqual(limits.p_max, 1200.1)

    def test_memory_ext_trigger_and_close_idempotent(self) -> None:
        client = KEL2050Client("COM1")
        dummy = _DummySerial()
        client._serial = dummy  # type: ignore[assignment]

        client.save_memory(1)
        client.recall_memory(100)
        client.set_ext_trigger(2)
        with self.assertRaises(ValueError):
            client.save_memory(0)
        with self.assertRaises(ValueError):
            client.set_ext_trigger(3)

        client.close()
        self.assertTrue(dummy.closed)
        self.assertFalse(client.is_open)
        client.close()  # idempotent

    def test_tcp_transport_end_to_end(self) -> None:
        import socket
        import threading

        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]
        received: list[bytes] = []

        def serve() -> None:
            conn, _addr = srv.accept()
            with conn:
                while True:
                    data = conn.recv(1024)
                    if not data:
                        break
                    received.append(data)
                    if b"*IDN?" in data:
                        conn.sendall(b"KORAD-KEL2050-LAN\n")
                    elif b":MEAS:VOLT?" in data:
                        conn.sendall(b"12.345V\n")

        t = threading.Thread(target=serve, daemon=True)
        t.start()
        try:
            with KEL2050Client(transport="tcp", host="127.0.0.1", tcp_port=port, timeout=1.0) as client:
                self.assertTrue(client.is_open)
                self.assertEqual(client.idn(), "KORAD-KEL2050-LAN")
                self.assertAlmostEqual(client.measure_voltage(), 12.345)
                client.set_current(2.5)
            self.assertIn(b":CURR 2.5000A\n", b"".join(received))
        finally:
            srv.close()
            t.join(timeout=1.0)

    def test_udp_transport_end_to_end(self) -> None:
        import socket
        import threading

        # Verify UDP transport against a local UDP echo/SCPI responder on an ephemeral port
        srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        srv.bind(("127.0.0.1", 0))
        srv_port = srv.getsockname()[1]

        # Ensure client binds to a free port; in real KEL2050 both sides use 18190,
        # here we test KEL2050Client(transport="udp") sendto/recvfrom & framing.
        received: list[bytes] = []

        def serve() -> None:
            srv.settimeout(1.5)
            for _ in range(2):
                data, addr = srv.recvfrom(512)
                received.append(data)
                if b"*IDN?" in data:
                    srv.sendto(b"RS-KEL2050,V1.15\n", addr)

        t = threading.Thread(target=serve, daemon=True)
        t.start()
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.settimeout(1.0)
            client = KEL2050Client(transport="udp", host="127.0.0.1", tcp_port=srv_port, timeout=1.0)
            client._sock = sock
            self.assertTrue(client.is_open)
            self.assertEqual(client.idn(), "RS-KEL2050,V1.15")
            client.set_current(1.25)
            client.close()
            self.assertIn(b":CURR 1.2500A\n", b"".join(received))
        finally:
            srv.close()
            t.join(timeout=1.0)


if __name__ == "__main__":
    unittest.main()
