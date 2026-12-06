import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class EspEmulatorProfileTests(unittest.TestCase):
    def test_physical_and_emulator_profiles_are_separate(self):
        ini = (ROOT / "platformio.ini").read_text()
        source = (ROOT / "src/main.cpp").read_text()
        self.assertIn("[env:esp32dev]", ini)
        self.assertIn("[env:esp32s3_emu]", ini)
        self.assertIn("-DPONDIQ_EMULATOR_S3", ini)
        self.assertIn("constexpr int DO_PIN = 34", source)
        self.assertIn("constexpr int DO_PIN = 4", source)

    def test_virtual_board_pin_map_matches_emulator_firmware(self):
        board = json.loads((ROOT / "hardware/esp-emulator/board.json").read_text())
        parts = board["parts"]
        self.assertEqual(parts["do_sensor"]["pins"]["W"], 4)
        self.assertEqual(parts["fault_button"]["pins"]["A"], 17)
        self.assertEqual(parts["mode_button"]["pins"]["A"], 16)
        self.assertEqual(parts["aerator_led"]["pins"]["A"], 18)

    def test_emulator_docs_disclose_original_esp32_adc_limit(self):
        readme = (ROOT / "hardware/esp-emulator/README.md").read_text()
        page = (ROOT / "docs/hardware/index.html").read_text()
        for content in (readme, page):
            self.assertIn("SAR ADC", content)
            self.assertIn("ESP32-S3", content)


if __name__ == "__main__":
    unittest.main()
