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
    "temperature_c": 27.5
  }
}
```

Required fields are schema version, pond and registered device identity, sequence ID, timezone-aware observation timestamp, sensor vendor/model/interface, and exactly one dissolved-oxygen measurement. Serial number and temperature are optional. DO units accepted are mg/L and ug/L; values are normalized to mg/L and constrained to 0–30 mg/L. Temperature is constrained to -5–60 °C. Quality is GOOD, UNCERTAIN, BAD, or UNSPECIFIED. BAD observations enter the existing invalid/fault path; UNCERTAIN and UNSPECIFIED remain visible as quality flags and are not represented as verified measurements.

Device credentials determine the authoritative device and pond association. A canonical observation naming a device outside the resolved pond is rejected. A sensor identity already recorded against a device cannot silently change; conflicting vendor/model/serial/interface metadata returns a conflict response. Sequence IDs are idempotent per device.

## Modbus adapter boundary

`normalize_modbus_registers` accepts already-decoded 16-bit register values. It performs no serial, TCP, or RS-485 I/O. Register addresses, scaling, byte order, signedness, function code, and any multi-register layout must be taken from the exact instrument's manufacturer documentation and configured by a gateway. The adapter currently supports an unsigned 16-bit DO register with a configured mg/L scale and an optional signed two's-complement 16-bit temperature register. This is a narrow adapter contract, not a claim that all Modbus probes share a map.

## Calibration evidence

A calibration record stores the method, reference instrument identifier, uncertainty, temperature, expiry, and evidence reference when supplied. New records are always `RECORDED_UNVERIFIED`. They do not become verified merely because an operator submitted them. Synthetic seed calibrations are marked `SYNTHETIC`. A future controlled verification workflow must define who may verify, what evidence is required, and how revocation or expiry affects historical readings before any record can be marked VERIFIED.

## Release boundary

This is a software contract and adapter test surface. It does not prove electrical compatibility, sensor accuracy, probe installation, temperature compensation inside a physical probe, ingress protection, field calibration, or pond suitability. No aerator actuation is enabled by this contract. Bench tests with a selected instrument and its official register map, followed by a supervised pond pilot, remain mandatory.
