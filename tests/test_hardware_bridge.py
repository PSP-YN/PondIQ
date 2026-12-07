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


if __name__ == "__main__":
    unittest.main()
