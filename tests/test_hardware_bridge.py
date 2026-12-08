"""Regression tests for the local ESP32 emulator bridge wire protocol."""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

BRIDGE_PATH = Path(__file__).resolve().parents[1] / "hardware" / "esp-emulator" / "bridge.py"
spec = importlib.util.spec_from_file_location("pondiq_hardware_bridge", BRIDGE_PATH)
bridge = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(bridge)


class FakeSocket:
    def __init__(self):
        self.sent = b""
        self.timeout = None

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def settimeout(self, value):
        self.timeout = value

    def sendall(self, payload):
        self.sent += payload

    def recv(self, _size):
        return b"ok millivolts=1650 position=50"


class HardwareBridgeProtocolTests(unittest.TestCase):
    def test_emulator_commands_are_terminated_with_a_real_newline(self):
        fake = FakeSocket()
        with patch.object(bridge.socket, "create_connection", return_value=fake):
            response = bridge.emulator_command("part do_sensor state")
        self.assertEqual(response, "ok millivolts=1650 position=50")
        self.assertEqual(fake.sent, b"part do_sensor state\n")

    def test_command_rejects_embedded_newlines(self):
        with self.assertRaises(ValueError):
            bridge.emulator_command("part do_sensor state\npart aerator_led state")

    def test_fault_action_waits_for_firmware_sample_before_returning_status(self):
        firmware_state = {"sensor_fault": True, "aerator_on": True}

        def advance_firmware(seconds):
            # The next one-second firmware sample applies the now-valid high DO
            # reading and clears the previous ON command after the fault clears.
            if seconds >= 1.0:
                firmware_state.update(sensor_fault=False, aerator_on=False)

        with patch.object(bridge, "emulator_command", return_value="ok") as command, \
             patch.object(bridge.time, "sleep", side_effect=advance_firmware) as sleep, \
             patch.object(bridge, "status", side_effect=lambda: dict(firmware_state)) as status:
            result = bridge.act({"action": "fault"})

        self.assertEqual(command.call_count, 2)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [0.4, 1.2])
        self.assertEqual(result["status"], {"sensor_fault": False, "aerator_on": False})
        status.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
