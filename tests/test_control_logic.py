import unittest

from backend.control_logic import (
    AERATOR_OFF_THRESHOLD,
    AERATOR_ON_THRESHOLD,
    classify_risk,
    evaluate_pond_control,
    validate_reading,
)


class TestControlAndSafetyLogic(unittest.TestCase):
    def test_hysteresis_thresholds(self):
        # Below ON threshold -> Request ON
        low = evaluate_pond_control(do_mg_l=3.99, previous_aerator_on=False)
        self.assertTrue(low.aerator_command)
        self.assertEqual(low.risk_status, "Warning")

        # Inside hysteresis band (4.0 .. 5.2 inclusive) -> Hold previous state
        hold_off = evaluate_pond_control(do_mg_l=4.0, previous_aerator_on=False)
        self.assertFalse(hold_off.aerator_command)

        hold_on = evaluate_pond_control(do_mg_l=5.2, previous_aerator_on=True)
        self.assertTrue(hold_on.aerator_command)

        mid_on = evaluate_pond_control(do_mg_l=4.6, previous_aerator_on=True)
        self.assertTrue(mid_on.aerator_command)
        self.assertEqual(mid_on.risk_status, "Normal")

        # Above OFF threshold -> Request OFF
        high = evaluate_pond_control(do_mg_l=5.21, previous_aerator_on=True)
        self.assertFalse(high.aerator_command)
        self.assertEqual(high.risk_status, "Normal")

    def test_risk_classification_distinct_from_control(self):
        self.assertEqual(classify_risk(2.99, True), "Critical")
        self.assertEqual(classify_risk(3.0, True), "Warning")
        self.assertEqual(classify_risk(4.49, True), "Warning")
        self.assertEqual(classify_risk(4.5, True), "Normal")
        self.assertEqual(classify_risk(5.0, False), "Fault")
        self.assertEqual(classify_risk(None, True), "Fault")

        # DO=4.2 is Normal/Warning (<4.5) in UI while holding aerator state in control
        self.assertEqual(AERATOR_ON_THRESHOLD, 4.0)
        self.assertEqual(AERATOR_OFF_THRESHOLD, 5.2)

    def test_fault_interlock_inhibits_auto_off_and_holds_previous_state(self):
        # Fault injected while aerator was ON -> MUST hold ON
        fault_hold_on = evaluate_pond_control(
            do_mg_l=None,
            previous_aerator_on=True,
            mode="AUTO",
            fault_injected=True,
        )
        self.assertEqual(fault_hold_on.risk_status, "Fault")
        self.assertTrue(fault_hold_on.aerator_command)
        self.assertTrue(fault_hold_on.interlock_active)
        self.assertFalse(fault_hold_on.validation.valid)

        # Out-of-range DO while aerator was ON -> MUST hold ON
        oor_hold_on = evaluate_pond_control(
            do_mg_l=28.5,
            previous_aerator_on=True,
            mode="AUTO",
        )
        self.assertEqual(oor_hold_on.risk_status, "Fault")
        self.assertTrue(oor_hold_on.aerator_command)
        self.assertTrue(oor_hold_on.interlock_active)

        # Fault while aerator was OFF -> holds OFF
        fault_hold_off = evaluate_pond_control(
            do_mg_l=None,
            previous_aerator_on=False,
            mode="AUTO",
            fault_injected=True,
        )
        self.assertFalse(fault_hold_off.aerator_command)

    def test_contextual_validation_bounds(self):
        res = validate_reading(do_mg_l=5.5, temp_c=60.0, ph=2.0, tds_ppm=-5)
        self.assertFalse(res.valid)
        self.assertIn("TEMP_OUT_OF_RANGE", res.flags)
        self.assertIn("PH_OUT_OF_RANGE", res.flags)
        self.assertIn("TDS_OUT_OF_RANGE", res.flags)

    def test_manual_mode_override(self):
        res = evaluate_pond_control(
            do_mg_l=6.5,
            previous_aerator_on=False,
            mode="MANUAL",
            manual_aerator_on=True,
        )
        self.assertEqual(res.mode, "MANUAL")
        self.assertTrue(res.aerator_command)


if __name__ == "__main__":
    unittest.main()
