import unittest

class PondController:
    def __init__(self, do_on=4.0, do_off=5.2):
        self.do_on = do_on
        self.do_off = do_off
        self.aerator_on = False
        self.sensor_fault = False

    def update(self, dissolved_oxygen, valid=True):
        if not valid or dissolved_oxygen is None:
            self.sensor_fault = True
            # Fail-safe demo behaviour: hold current state; never auto-OFF on bad data.
            return self.aerator_on, "SENSOR_FAULT"
        self.sensor_fault = False
        if dissolved_oxygen < self.do_on:
            self.aerator_on = True
        elif dissolved_oxygen > self.do_off:
            self.aerator_on = False
        return self.aerator_on, "OK"


class TestPondController(unittest.TestCase):
    def test_low_do_turns_aerator_on(self):
        c = PondController()
        state, status = c.update(3.7)
        self.assertTrue(state)
        self.assertEqual(status, "OK")

    def test_hysteresis_holds_state_between_setpoints(self):
        c = PondController()
        c.update(3.7)
        state, _ = c.update(4.8)
        self.assertTrue(state)

    def test_recovery_above_off_setpoint_turns_aerator_off(self):
        c = PondController()
        c.update(3.7)
        state, _ = c.update(5.5)
        self.assertFalse(state)

    def test_invalid_sensor_never_issues_automatic_off(self):
        c = PondController()
        c.update(3.7)
        state, status = c.update(None, valid=False)
        self.assertTrue(state)
        self.assertEqual(status, "SENSOR_FAULT")

    def test_invalid_sensor_does_not_switch_idle_aerator_on_implicitly(self):
        c = PondController()
        state, status = c.update(None, valid=False)
        self.assertFalse(state)
        self.assertEqual(status, "SENSOR_FAULT")


if __name__ == "__main__":
    unittest.main()
