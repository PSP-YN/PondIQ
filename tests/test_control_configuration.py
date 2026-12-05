import unittest

from backend.control_logic import evaluate_pond_control


class TestControllerConfigurationHardening(unittest.TestCase):
    def test_reversed_hysteresis_thresholds_fail_safe_in_auto(self):
        result = evaluate_pond_control(
            do_mg_l=7.0,
            previous_aerator_on=True,
            on_threshold=5.5,
            off_threshold=4.5,
        )
        self.assertFalse(result.validation.valid)
        self.assertIn("CONTROL_THRESHOLDS_INVALID", result.validation.flags)
        self.assertTrue(result.interlock_active)
        self.assertTrue(result.aerator_command)
        self.assertEqual(result.risk_status, "Fault")

    def test_non_finite_threshold_fails_safe_in_auto(self):
        result = evaluate_pond_control(
            do_mg_l=8.0,
            previous_aerator_on=False,
            on_threshold=float("nan"),
            off_threshold=5.2,
        )
        self.assertFalse(result.validation.valid)
        self.assertIn("CONTROL_THRESHOLDS_INVALID", result.validation.flags)
        self.assertTrue(result.interlock_active)
        self.assertFalse(result.aerator_command)

    def test_thresholds_outside_supported_validation_range_fail_safe(self):
        result = evaluate_pond_control(
            do_mg_l=8.0,
            previous_aerator_on=True,
            on_threshold=4.0,
            off_threshold=25.0,
        )
        self.assertFalse(result.validation.valid)
        self.assertIn("CONTROL_THRESHOLDS_INVALID", result.validation.flags)
        self.assertTrue(result.aerator_command)

    def test_valid_custom_thresholds_still_apply_hysteresis(self):
        result = evaluate_pond_control(
            do_mg_l=4.8,
            previous_aerator_on=True,
            on_threshold=3.8,
            off_threshold=5.4,
        )
        self.assertTrue(result.validation.valid)
        self.assertTrue(result.aerator_command)
        self.assertFalse(result.interlock_active)


if __name__ == "__main__":
    unittest.main()
