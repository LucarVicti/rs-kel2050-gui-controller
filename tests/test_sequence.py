import json
import unittest

from rs_kel2050.sequence import format_step_setpoint, generate_sweep_steps, parse_sequence_json, validate_step


class TestSequenceLogic(unittest.TestCase):
    def test_validate_step(self) -> None:
        s1 = validate_step("cc", 2.5, 10.0)
        self.assertEqual(s1, {"mode": "CC", "value": 2.5, "duration": 10.0})

        s2 = validate_step("off", 99.0, 5.0)
        self.assertEqual(s2, {"mode": "OFF", "value": 0.0, "duration": 5.0})

        s3 = validate_step("short", 10.0, 2.0)
        self.assertEqual(s3, {"mode": "SHORT", "value": 0.0, "duration": 2.0})

        with self.assertRaises(ValueError):
            validate_step("BAD", 1.0, 5.0)
        with self.assertRaises(ValueError):
            validate_step("CC", 1.0, 0.0)
        with self.assertRaises(ValueError):
            validate_step("CC", -1.0, 5.0)
        with self.assertRaises(ValueError):
            validate_step("CV", float("nan"), 5.0)

    def test_parse_sequence_json(self) -> None:
        raw = json.dumps([
            {"mode": "cc", "value": 1.5, "duration": 4},
            {"mode": "off", "duration": 2},
        ])
        steps = parse_sequence_json(raw)
        self.assertEqual(len(steps), 2)
        self.assertEqual(steps[0]["mode"], "CC")
        self.assertEqual(steps[1]["value"], 0.0)

        with self.assertRaises(ValueError):
            parse_sequence_json("{}")
        with self.assertRaises(ValueError):
            parse_sequence_json(json.dumps([{"mode": "CC"}]))

    def test_format_step_setpoint(self) -> None:
        self.assertEqual(format_step_setpoint("OFF", 0.0), "-")
        self.assertEqual(format_step_setpoint("SHORT", 0.0), "-")
        self.assertEqual(format_step_setpoint("CC", 2.5), "2.5 A")
        self.assertEqual(format_step_setpoint("CR", 50.0), "50 OHM")

    def test_generate_sweep_steps(self) -> None:
        up = generate_sweep_steps("CC", 0.5, 2.0, 0.5, 2.0)
        self.assertEqual([s["value"] for s in up], [0.5, 1.0, 1.5, 2.0])
        self.assertTrue(all(s["mode"] == "CC" and s["duration"] == 2.0 for s in up))

        down = generate_sweep_steps("CV", 12.0, 6.0, 3.0, 1.5)
        self.assertEqual([s["value"] for s in down], [12.0, 9.0, 6.0])

        with self.assertRaises(ValueError):
            generate_sweep_steps("OFF", 0.0, 5.0, 1.0, 1.0)
        with self.assertRaises(ValueError):
            generate_sweep_steps("CC", 0.0, 5.0, 0.0, 1.0)
        with self.assertRaises(ValueError):
            generate_sweep_steps("CC", 0.0, 100.0, 0.1, 1.0)

    def test_sequence_runner_calls_on_done_when_get_device_fails(self) -> None:
        import threading
        from rs_kel2050.sequence import SequenceRunner

        done_msgs: list[str] = []
        done_evt = threading.Event()

        def fail_get_device():
            raise RuntimeError("Device disconnected")

        runner = SequenceRunner(
            get_device=fail_get_device,
            on_progress=lambda *_args: None,
            on_done=lambda msg: (done_msgs.append(msg), done_evt.set()),
        )
        runner.start([{"mode": "CC", "value": 1.0, "duration": 1.0}], repeats=1, dwell=0.2, safe_stop=True)
        self.assertTrue(done_evt.wait(timeout=2.0))
        self.assertEqual(len(done_msgs), 1)
        self.assertIn("Sequence Error", done_msgs[0])


if __name__ == "__main__":
    unittest.main()
