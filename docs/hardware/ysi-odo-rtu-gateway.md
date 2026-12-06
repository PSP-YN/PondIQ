# YSI ODO RTU read-only gateway prototype

**Status:** software prototype with manufacturer-specific decoding and mocked transport tests. No physical probe has been connected or field-validated.

## Manufacturer-backed profile

The initial integration profile targets the **YSI ODO RTU ODO/T** dissolved-oxygen and temperature assembly.

Manufacturer references:

- https://www.ysi.com/odortu
- https://www.ysi.com/File%20Library/Documents/Manuals/YSI-ODO-RTU-User-Manual.pdf
- https://www.ysi.com/File%20Library/Documents/Specification%20Sheets/ODO-RTU-Specification-Sheet.pdf

The manufacturer's specification sheet identifies optical luminescence DO measurement, Modbus/RS-485, 10–16 V DC supply, 15 mA maximum current, and a 0–50 mg/L DO range. It specifies 0–20 mg/L accuracy as ±0.1 mg/L or ±1% of reading, whichever is greater, and temperature accuracy of ±0.2 °C. The probe's mg/L compensation range is stated as -5 to 50 °C.

The manufacturer's manual specifies default serial settings of 9600 baud, even parity, one stop bit, and slave address 1. Its Appendix A identifies the DO and temperature values as IEEE-754 Float input-register pairs:

| Parameter | Zero-based input registers | Function code | Type |
|---|---:|---:|---|
| Dissolved oxygen (mg/L) | 0x0002–0x0003 | 0x04 | IEEE-754 Float32 |
| Water temperature (°C) | 0x0006–0x0007 | 0x04 | IEEE-754 Float32 |

For the ODO/T variant without an integral conductivity sensor, the manual requires a user-supplied salinity value for mg/L compensation. Its user salinity value is exposed in holding registers 0x0400–0x0401 as a Float32 value (function code 0x03); the factory/default value may be 0.0 ppt. The gateway reads this register pair and compares it to the farm/site-confirmed PONDIQ_YSI_SALINITY_PPT value with a 0.01 ppt tolerance. It refuses to send a DO sample when the register is unreadable or does not match. The gateway never writes this setting. A configured zero is not an assumption: it is valid only after the site salinity has actually been confirmed and the probe has been configured accordingly.

The manual states that values are big-endian byte ordered. The decoder interprets each consecutive register pair high-word first. This interpretation must still be bench-confirmed against a physical probe before field use.

The manual also documents wiring colors (red power, green ground, white Modbus A, black Modbus B) and a 10–16 V power requirement in its wiring/power sections. Follow the current manual and exact probe label; do not infer pinout from cable color alone when the assembly differs.

## Gateway separation

This gateway runs on a Linux host with a supported USB-to-RS-485 adapter. It is separate from the PondIQ hosted API and separate from the ESP32 potentiometer simulator. It is deliberately read-only: it sends Modbus function code 0x04 requests and contains no register writes, calibration commands, relay commands, or aerator control.

Install the gateway dependencies in an isolated virtual environment, not in the hosted API environment:

    python3 -m venv .venv-gateway
    . .venv-gateway/bin/activate
    python -m pip install -r requirements-gateway.txt

PyModbus is pinned to 3.8.6 because the gateway uses its documented synchronous ModbusSerialClient and read_input_registers(..., slave=...) interface.

Set environment variables in a protected file or service manager. Never commit the real device key:

    export PONDIQ_API_URL='https://pondiq-api-gg5w.onrender.com'
    export PONDIQ_DEVICE_KEY='the-one-time-device-key-stored-securely'
    export PONDIQ_POND_ID='registered-pond-id-or-code'
    export PONDIQ_DEVICE_ID='registered-device-id'
    export PONDIQ_SENSOR_SERIAL='serial-number-printed-on-probe'
    export PONDIQ_YSI_SALINITY_PPT='site-confirmed-salinity-in-ppt'
    export PONDIQ_MODBUS_PORT='/dev/ttyUSB0'
    export PONDIQ_MODBUS_SLAVE='1'
    export PONDIQ_POLL_INTERVAL_SECONDS='30'
    export PONDIQ_GATEWAY_OUTBOX="$HOME/.local/state/pondiq-gateway/outbox.sqlite3"

The serial settings are fixed to the YSI manual's defaults in this first profile. Do not change baud, parity, or stop bits without checking the actual probe configuration.

Inspect serial-port ownership before running:

    ls -l /dev/ttyUSB0

Grant the dedicated service account only the required serial-device access. Do not run the gateway as root merely to bypass permissions.

Run a single read-and-submit cycle first:

    .venv-gateway/bin/python tools/run_ysi_odo_gateway.py

After validating the response and the registered device/pond mapping, continuous polling can be started explicitly:

    .venv-gateway/bin/python tools/run_ysi_odo_gateway.py --loop

The default polling interval is 30 seconds (minimum 5 seconds). The gateway first reads and verifies the ODO/T salinity setting from holding registers 0x0400–0x0401, then reads six contiguous input registers beginning at 0x0002, extracts DO and temperature, and submits a canonical observation using the device-scoped X-Device-Key header. The verified salinity context is stored with each reading. The YSI ODO/T mg/L compensation specification is -5..50 °C; samples outside that temperature range are rejected by this profile even though the probe temperature element may have a wider measurement range.

## Delivery and failure behavior

A local SQLite outbox persists observations before attempting API delivery. It uses WAL mode, full synchronous commits, a 0700 parent directory and a 0600 database file. The device key is not stored in the outbox. The same sequence ID is retained for retries, allowing the API's per-device idempotency constraint to reject duplicate delivery safely.

The queue is bounded at 10,000 pending observations. When full, the gateway refuses to discard old observations and reports an error. Backlog retention is local to the gateway; disk-full handling, backup/restore, monitoring, service supervision, and long-duration power-loss tests remain release gates.

## Quality and calibration boundary

The YSI register map does not provide an independent per-reading GOOD/UNCERTAIN/BAD quality field in the values used by this profile. The gateway therefore sends UNSPECIFIED. PondIQ must not interpret this as a verified sensor-quality flag. Calibration status remains governed by PondIQ's separate calibration evidence workflow; factory calibration or a successful Modbus read is not evidence of a current field calibration.

The gateway does not write calibration values. Follow the manufacturer procedure using the appropriate barometric pressure and reference method, and record the evidence in PondIQ. A Winkler-titrated water sample is specified by the manufacturer for mg/L calibration. Do not improvise calibration writes.

## Commissioning checklist

- Confirm exact ODO/T model, hardware revision, serial number, cable length, connector, and supply requirements.
- Verify the actual A/B pinout and cable wiring from the supplied documentation.
- Use a suitable isolated, protected DC supply and RS-485 interface; check grounding and surge exposure.
- Verify Modbus serial settings and slave address without issuing write commands.
- Compare raw input-register values with the manufacturer's software or an independent Modbus client.
- Compare DO and temperature against a recently verified reference instrument under stable conditions.
- Test probe removal, bus timeout, CRC/Modbus exception, malformed float, out-of-range measurement, API outage, queue restart, and duplicate delivery.
- Verify timestamp freshness, calibration status, sensor identity, and operator alert workflow in PondIQ.
- Conduct a supervised pond pilot before relying on the readings for farm operations.

No real-world pond use, automatic aerator control, or safety-critical decisions are authorized by this prototype.
