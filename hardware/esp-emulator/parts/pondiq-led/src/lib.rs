use esp_part::prelude::*;

#[derive(Default)]
struct PondIqLed { pin: Option<u32>, lit: bool }

impl Device for PondIqLed {
    const NAME: &'static str = "pondiq_led";
    fn configure(&mut self, config: &PartConfig) { self.pin = config.pins.get("A").copied(); }
    fn claims(&self) -> Vec<Claim> { Vec::new() }
    fn on_pins(&mut self, levels: u64, _now_ns: u64) {
        if let Some(pin) = self.pin { self.lit = (levels >> pin) & 1 == 1; }
    }
    fn state(&self) -> Option<State> { Some(State::new().set("lit", self.lit)) }
}
esp_part::export_part!(PondIqLed);

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn high_output_turns_indicator_on() {
        let mut led = PondIqLed::default();
        led.configure(&PartConfig { pins: [("A".to_string(), 18)].into(), ..Default::default() });
        led.on_pins(1u64 << 18, 1);
        assert_eq!(led.state().unwrap().get("lit"), Some("true"));
    }
    #[test]
    fn low_output_turns_indicator_off() {
        let mut led = PondIqLed::default();
        led.configure(&PartConfig { pins: [("A".to_string(), 18)].into(), ..Default::default() });
        led.on_pins(0, 1);
        assert_eq!(led.state().unwrap().get("lit"), Some("false"));
    }
}
