# Vendor-neutral sensor gateway contract

PondIQ accepts a canonical, versioned observation envelope from a gateway. The backend does not assume a universal register map or probe protocol.

## Canonical JSON envelope

```json
{
  "schema_version": "1.0",
  "pond_id": "pond-01",
  "device_id": "dev-registered-id",
  "sequence_id": "gateway-sequence-00042",
  "observed_at": "2026-12-06T10:00:00Z",
  "source": "SENSOR_GATEWAY",
  "sensor": {
    "vendor": "Manufacturer",
    "model": "Probe model",
    "serial_number": "probe-serial",
    "interface": "MODBUS_RTU"
  },
  "measurements": [
    {
      "parameter": "dissolved_oxygen",
      "value": 5.25,
      "unit": "mg/L",
      "quality": "GOOD"
    }
  ],
  "environment": {
    "temperature_c": 27.5,
    "salinity_ppt": 0.0
  }
}
```

Required fields are schema version, pond and registered device identity, sequence ID, timezone-aware observation timestamp, sensor vendor/model/interface, and exactly one dissolved-oxygen measurement. Serial number, temperature, and salinity are optional in the vendor-neutral contract. When supplied, salinity is stored in ppt and validated as finite within 0–70 ppt. DO units accepted are mg/L and ug/L; values are normalized to mg/L and constrained to 0–50 mg/L. Temperature is constrained to -5–60 °C by the generic contract; instrument-specific profiles may enforce narrower compensation ranges. Quality is GOOD, UNCERTAIN, BAD, or UNSPECIFIED. BAD observations enter the existing invalid/fault path; UNCERTAIN and UNSPECIFIED remain visible as quality flags and are not represented as verified measurements.

Device credentials determine the authoritative device and pond association. A canonical observation naming a device outside the resolved pond is rejected. A sensor identity already recorded against a device cannot silently change; conflicting vendor/model/serial/interface metadata returns a conflict response. Sequence IDs are idempotent per device.

## Modbus adapter boundary

`normalize_modbus_registers` accepts already-decoded 16-bit register values. It performs no serial, TCP, or RS-485 I/O. Register addresses, scaling, byte order, signedness, function code, and any multi-register layout must be taken from the exact instrument's manufacturer documentation and configured by a gateway. The adapter currently supports an unsigned 16-bit DO register with a configured mg/L scale and an optional signed two's-complement 16-bit temperature register. This is a narrow adapter contract, not a claim that all Modbus probes share a map.

## Calibration evidence

A calibration record stores the method, reference instrument identifier, uncertainty, temperature, expiry, and evidence reference when supplied. New records are always `RECORDED_UNVERIFIED`. They do not become verified merely because an operator submitted them. Synthetic seed calibrations are marked `SYNTHETIC`. A future controlled verification workflow must define who may verify, what evidence is required, and how revocation or expiry affects historical readings before any record can be marked VERIFIED.

## Release boundary

This is a software contract and adapter test surface. It does not prove electrical compatibility, sensor accuracy, probe installation, temperature compensation inside a physical probe, ingress protection, field calibration, or pond suitability. No aerator actuation is enabled by this contract. Bench tests with a selected instrument and its official register map, followed by a supervised pond pilot, remain mandatory.


## Manufacturer-specific profile: YSI ODO RTU

PondIQ now includes a pure decoder for the YSI ODO RTU profile, based on the manufacturer's user manual and specification sheet. It decodes DO Float32 from input registers 0x0002–0x0003 and temperature Float32 from 0x0006–0x0007, using the documented big-endian representation. It explicitly identifies function code 0x04 (Read Input Registers), rather than treating these as holding registers. For ODO/T variants that require user-supplied salinity, the serial gateway also reads the configured Float32 salinity from holding registers 0x0400–0x0401 using function code 0x03, compares it with the site-confirmed environment setting, and refuses to send a sample on mismatch. It does not write sensor configuration. The profile enforces the manufacturer-stated -5..50 °C DO compensation range and persists the verified salinity context with each reading.

A separate read-only Linux serial gateway prototype is available at tools/run_ysi_odo_gateway.py. It uses the manufacturer's documented default 9600 baud, 8 data bits, even parity, one stop bit, and slave address 1. Gateway dependencies are isolated in requirements-gateway.txt and must not be installed into the hosted API runtime. The gateway has a bounded local SQLite outbox and uses device-scoped API authentication. See docs/hardware/ysi-odo-rtu-gateway.md for setup and commissioning requirements.

This is an instrument-specific integration profile and software prototype. Its decoder and mocked gateway tests do not establish physical bus compatibility, calibration, measurement accuracy, or field readiness. The probe has not been purchased or connected.
