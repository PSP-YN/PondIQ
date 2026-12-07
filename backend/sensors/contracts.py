"""Canonical observation contracts and pure gateway adapters.

This module deliberately does not open serial ports or claim that a device is calibrated.
It normalizes decoded measurements from vendor gateways into PondIQ's canonical envelope.
"""

from __future__ import annotations

import math
import struct
from datetime import datetime
from typing import Any, Mapping


class ObservationError(ValueError):
    """A gateway observation violates the PondIQ sensor contract."""


def _finite_number(value: Any, field: str, *, minimum: float, maximum: float) -> float:
    if isinstance(value, bool):
        raise ObservationError(f"{field} must be numeric")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ObservationError(f"{field} must be numeric") from exc
    if not math.isfinite(number) or not minimum <= number <= maximum:
        raise ObservationError(f"{field} must be finite and between {minimum:g} and {maximum:g}")
    return number


def _timestamp(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ObservationError("observed_at must be an ISO-8601 timestamp with timezone")
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ObservationError("observed_at must be a valid ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ObservationError("observed_at must include a timezone")
    return value.strip()


def normalize_observation_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Normalize the versioned PondIQ gateway envelope to backend ingestion fields."""
    if not isinstance(payload, Mapping):
        raise ObservationError("observation payload must be an object")
    if str(payload.get("schema_version", "")) != "1.0":
        raise ObservationError("schema_version must be '1.0'")
    for key in ("pond_id", "device_id"):
        if not str(payload.get(key) or "").strip():
            raise ObservationError(f"{key} is required")
    sequence_id = str(payload.get("sequence_id") or payload.get("message_id") or "").strip()
    if not sequence_id or len(sequence_id) > 128:
        raise ObservationError("sequence_id or message_id must contain 1–128 characters")
    sensor = payload.get("sensor")
    if not isinstance(sensor, Mapping):
        raise ObservationError("sensor metadata object is required")
    for key in ("vendor", "model", "interface"):
        if not str(sensor.get(key) or "").strip():
            raise ObservationError(f"sensor.{key} is required")
    measurements = payload.get("measurements")
    if not isinstance(measurements, list):
        raise ObservationError("measurements must be an array")
    do_items = [item for item in measurements if isinstance(item, Mapping) and item.get("parameter") == "dissolved_oxygen"]
    if len(do_items) != 1:
        raise ObservationError("exactly one dissolved_oxygen measurement is required")
    do_item = do_items[0]
    unit = str(do_item.get("unit") or "").strip().lower().replace("µ", "u").replace(" ", "")
    if unit in ("mg/l", "mgl-1"):
        value = _finite_number(do_item.get("value"), "dissolved_oxygen.value", minimum=0, maximum=50)
        do_mg_l = value
    elif unit in ("ug/l", "ugl-1"):
        value = _finite_number(do_item.get("value"), "dissolved_oxygen.value", minimum=0, maximum=50000)
        do_mg_l = value / 1000.0
    else:
        raise ObservationError("dissolved_oxygen.unit must be mg/L or ug/L")
    if not math.isfinite(do_mg_l) or not 0 <= do_mg_l <= 50:
        raise ObservationError("normalized dissolved oxygen must be between 0 and 50 mg/L")
    environment = payload.get("environment") or {}
    if not isinstance(environment, Mapping):
        raise ObservationError("environment must be an object")
    temp_c = environment.get("temperature_c")
    if temp_c is not None:
        temp_c = _finite_number(temp_c, "environment.temperature_c", minimum=-5, maximum=60)
    salinity_ppt = environment.get("salinity_ppt")
    if salinity_ppt is not None:
        salinity_ppt = _finite_number(salinity_ppt, "environment.salinity_ppt", minimum=0, maximum=70)
    quality = str(do_item.get("quality") or "UNSPECIFIED").upper()
    if quality not in {"GOOD", "UNCERTAIN", "BAD", "UNSPECIFIED"}:
        raise ObservationError("measurement quality must be GOOD, UNCERTAIN, BAD or UNSPECIFIED")
    normalized = {
        "pond_id": str(payload["pond_id"]).strip(),
        "device_id": str(payload["device_id"]).strip(),
        "sequence_id": sequence_id,
        "observed_at": _timestamp(payload.get("observed_at")),
        "source": str(payload.get("source") or "SENSOR_GATEWAY")[:64],
        "do_mg_l": do_mg_l,
        "temp_c": temp_c,
        "salinity_ppt": salinity_ppt,
        "unit": "mg/L",
        "sensor_vendor": str(sensor["vendor"]).strip()[:100],
        "sensor_model": str(sensor["model"]).strip()[:100],
        "sensor_serial": str(sensor.get("serial_number") or "").strip()[:100] or None,
        "sensor_interface": str(sensor["interface"]).strip()[:64],
        "sensor_quality": quality,
    }
    if quality == "BAD":
        normalized["fault_injected"] = True
    return normalized


def normalize_modbus_registers(
    registers: Mapping[int, int],
    *,
    pond_id: str,
    device_id: str,
    sequence_id: str,
    observed_at: str,
    sensor_vendor: str,
    sensor_model: str,
    sensor_serial: str,
    do_register: int,
    do_scale: float = 0.01,
    temperature_register: int | None = None,
    temperature_scale: float = 0.01,
    interface: str = "MODBUS_RTU",
) -> dict[str, Any]:
    """Adapt already-decoded Modbus holding registers; no transport I/O is performed.

    The register address, scale and signedness must come from the specific sensor's
    manufacturer register map. Temperature uses signed 16-bit two's-complement.
    """
    if do_register not in registers:
        raise ObservationError(f"required DO register {do_register} is missing")
    raw_do = registers[do_register]
    if isinstance(raw_do, bool) or not isinstance(raw_do, int) or not 0 <= raw_do <= 65535:
        raise ObservationError("DO register must be an unsigned 16-bit integer")
    do_scale_value = _finite_number(do_scale, "do_scale", minimum=0.000001, maximum=1000)
    do_value = raw_do * do_scale_value
    measurements = [{"parameter": "dissolved_oxygen", "value": do_value, "unit": "mg/L", "quality": "UNSPECIFIED"}]
    environment: dict[str, Any] = {}
    if temperature_register is not None:
        if temperature_register not in registers:
            raise ObservationError(f"temperature register {temperature_register} is missing")
        raw_temp = registers[temperature_register]
        if isinstance(raw_temp, bool) or not isinstance(raw_temp, int) or not 0 <= raw_temp <= 65535:
            raise ObservationError("temperature register must be an unsigned 16-bit integer")
        signed_temp = raw_temp - 65536 if raw_temp >= 32768 else raw_temp
        environment["temperature_c"] = signed_temp * _finite_number(
            temperature_scale, "temperature_scale", minimum=0.000001, maximum=1000
        )
    envelope = {
        "schema_version": "1.0",
        "pond_id": pond_id,
        "device_id": device_id,
        "sequence_id": sequence_id,
        "observed_at": observed_at,
        "source": "MODBUS_GATEWAY",
        "sensor": {"vendor": sensor_vendor, "model": sensor_model, "serial_number": sensor_serial, "interface": interface},
        "measurements": measurements,
        "environment": environment,
    }
    return normalize_observation_payload(envelope)


def _decode_float32_register_pair(registers: Mapping[int, int], address: int, field: str) -> float:
    """Decode a big-endian IEEE-754 float from two consecutive Modbus registers."""
    if address not in registers or address + 1 not in registers:
        raise ObservationError(f"{field} requires registers {address} and {address + 1}")
    high, low = registers[address], registers[address + 1]
    for register in (high, low):
        if isinstance(register, bool) or not isinstance(register, int) or not 0 <= register <= 65535:
            raise ObservationError(f"{field} registers must be unsigned 16-bit integers")
    value = struct.unpack(">f", struct.pack(">HH", high, low))[0]
    if not math.isfinite(value):
        raise ObservationError(f"{field} decoded to a non-finite float")
    return value


def normalize_ysi_odo_rtu_registers(
    input_registers: Mapping[int, int],
    *,
    pond_id: str,
    device_id: str,
    sequence_id: str,
    observed_at: str,
    sensor_serial: str | None = None,
    slave_address: int = 1,
    salinity_ppt: float,
) -> dict[str, Any]:
    """Decode YSI ODO RTU input registers using the manufacturer's published map.

    Read function: Modbus function code 0x04 (Read Input Registers).
    Zero-based addresses: DO mg/L = 0x0002–0x0003; temperature °C = 0x0006–0x0007.
    Each pair is a big-endian IEEE-754 float. No transport I/O is performed here.
    """
    if isinstance(slave_address, bool) or not isinstance(slave_address, int) or not 1 <= slave_address <= 247:
        raise ObservationError("slave_address must be between 1 and 247")
    do_mg_l = _decode_float32_register_pair(input_registers, 0x0002, "YSI ODO dissolved oxygen")
    temperature_c = _decode_float32_register_pair(input_registers, 0x0006, "YSI ODO temperature")
    # YSI ODO/T mg/L compensation is specified for -5..50 °C.
    if not -5 <= temperature_c <= 50:
        raise ObservationError("YSI ODO/T temperature is outside the -5..50 °C dissolved-oxygen compensation range")
    salinity = _finite_number(salinity_ppt, "salinity_ppt", minimum=0, maximum=70)
    envelope = {
        "schema_version": "1.0",
        "pond_id": pond_id,
        "device_id": device_id,
        "sequence_id": sequence_id,
        "observed_at": observed_at,
        "source": "YSI_ODO_RTU_MODBUS_INPUT_REGISTERS",
        "sensor": {
            "vendor": "YSI (Xylem)",
            "model": "ODO RTU",
            "serial_number": sensor_serial,
            "interface": "MODBUS_RTU_RS485",
        },
        "measurements": [{
            "parameter": "dissolved_oxygen",
            "value": do_mg_l,
            "unit": "mg/L",
            "quality": "UNSPECIFIED",
        }],
        "environment": {"temperature_c": temperature_c, "salinity_ppt": salinity},
    }
    normalized = normalize_observation_payload(envelope)
    normalized["source"] = "YSI_ODO_RTU_MODBUS_INPUT_REGISTERS"
    normalized["modbus_slave_address"] = slave_address
    normalized["modbus_function_code"] = 4
    return normalized
