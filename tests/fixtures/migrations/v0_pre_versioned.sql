
CREATE TABLE IF NOT EXISTS farms (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    location TEXT NOT NULL,
    district TEXT NOT NULL,
    hatchery_type TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    display_name TEXT NOT NULL,
    role TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ponds (
    id TEXT PRIMARY KEY,
    farm_id TEXT NOT NULL REFERENCES farms(id) ON DELETE CASCADE,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    species TEXT NOT NULL,
    seed_batch_code TEXT NOT NULL,
    stocking_count INTEGER NOT NULL,
    biomass_kg REAL NOT NULL,
    volume_m3 REAL NOT NULL,
    on_threshold REAL NOT NULL DEFAULT 4.0,
    off_threshold REAL NOT NULL DEFAULT 5.2,
    mode TEXT NOT NULL DEFAULT 'AUTO',
    aerator_commanded INTEGER NOT NULL DEFAULT 0,
    aerator_feedback TEXT NOT NULL DEFAULT 'CONFIRMED_OFF',
    aerator_kw REAL NOT NULL DEFAULT 1.5,
    runtime_hours REAL NOT NULL DEFAULT 0.0,
    energy_kwh REAL NOT NULL DEFAULT 0.0,
    current_do REAL,
    current_temp REAL,
    current_ph REAL,
    current_tds REAL,
    current_risk TEXT NOT NULL DEFAULT 'Normal',
    fault_active INTEGER NOT NULL DEFAULT 0,
    fault_reason TEXT,
    last_reading_at TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS devices (
    id TEXT PRIMARY KEY,
    pond_id TEXT NOT NULL REFERENCES ponds(id) ON DELETE CASCADE,
    hardware_id TEXT UNIQUE NOT NULL,
    device_type TEXT NOT NULL,
    protocol TEXT NOT NULL,
    firmware_version TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'ONLINE',
    last_heartbeat TEXT,
    api_key TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS calibrations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    pond_id TEXT NOT NULL REFERENCES ponds(id) ON DELETE CASCADE,
    parameter TEXT NOT NULL,
    offset_value REAL NOT NULL,
    reference_value REAL NOT NULL,
    measured_value REAL NOT NULL,
    performed_by TEXT NOT NULL,
    notes TEXT,
    calibrated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS readings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pond_id TEXT NOT NULL REFERENCES ponds(id) ON DELETE CASCADE,
    device_id TEXT,
    do_mg_l REAL,
    temp_c REAL,
    ph REAL,
    tds_ppm REAL,
    ec_us_cm REAL,
    valid INTEGER NOT NULL,
    validation_reason TEXT,
    risk_status TEXT NOT NULL,
    aerator_commanded INTEGER NOT NULL,
    aerator_feedback TEXT NOT NULL,
    source TEXT NOT NULL,
    recorded_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_readings_pond_time ON readings(pond_id, recorded_at DESC);

CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pond_id TEXT NOT NULL REFERENCES ponds(id) ON DELETE CASCADE,
    severity TEXT NOT NULL,
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'OPEN',
    do_at_trigger REAL,
    triggered_at TEXT NOT NULL,
    acknowledged_by TEXT,
    acknowledged_at TEXT,
    ack_note TEXT,
    resolved_by TEXT,
    resolved_at TEXT,
    recovery_do REAL,
    recovery_note TEXT
);

CREATE INDEX IF NOT EXISTS idx_alerts_status ON alerts(status, triggered_at DESC);

CREATE TABLE IF NOT EXISTS commands (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pond_id TEXT NOT NULL REFERENCES ponds(id) ON DELETE CASCADE,
    requested_by TEXT NOT NULL,
    mode TEXT NOT NULL,
    target_state INTEGER NOT NULL,
    feedback_state TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL,
    confirmed_at TEXT
);

CREATE TABLE IF NOT EXISTS shift_handovers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    farm_id TEXT NOT NULL REFERENCES farms(id) ON DELETE CASCADE,
    shift_name TEXT NOT NULL,
    outgoing_user TEXT NOT NULL,
    incoming_user TEXT NOT NULL,
    priority_ponds TEXT NOT NULL,
    summary TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type TEXT NOT NULL,
    pond_id TEXT,
    actor_name TEXT NOT NULL,
    actor_role TEXT NOT NULL,
    summary TEXT NOT NULL,
    details_json TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_time ON audit_logs(created_at DESC);

-- Frozen pre-registry fixture from commit 842a721. All identities and credentials
-- below are synthetic test data; this database has no schema_migrations table.
INSERT INTO farms (id, name, location, district, hatchery_type, created_at)
VALUES ('farm-mysuru-01', 'Legacy Fixture Farm', 'Test Site', 'Mysuru', 'Freshwater', '2026-12-01T00:00:00Z');

INSERT INTO users (id, username, display_name, role, password_hash, active, created_at)
VALUES ('usr-legacy-fixture', 'legacy-fixture', 'Legacy Fixture User', 'admin', 'not-a-real-password-hash', 1, '2026-12-01T00:00:00Z');

INSERT INTO ponds (id, farm_id, code, name, species, seed_batch_code, stocking_count, biomass_kg, volume_m3,
                   aerator_feedback, current_do, updated_at)
VALUES ('pond-legacy-fixture', 'farm-mysuru-01', 'LEG-01', 'Legacy Fixture Pond', 'Catla', 'LEGACY-BATCH',
        1000, 120.0, 80.0, 'CONFIRMED_ON', 3.2, '2026-12-01T00:00:00Z');

INSERT INTO devices (id, pond_id, hardware_id, device_type, protocol, firmware_version, status, api_key, created_at)
VALUES ('dev-esp32-01', 'pond-legacy-fixture', 'LEGACY-ESP32-01', 'ESP32', 'MQTT', 'legacy-fw', 'ONLINE',
        'fixture-only-legacy-device-key', '2026-12-01T00:00:00Z');

INSERT INTO calibrations (device_id, pond_id, parameter, offset_value, reference_value, measured_value, performed_by, notes, calibrated_at)
VALUES ('dev-esp32-01', 'pond-legacy-fixture', 'DO (mg/L)', 0.1, 8.0, 7.9, 'Legacy Technician',
        'Synthetic historical calibration fixture', '2026-12-01T00:00:00Z');

INSERT INTO readings (pond_id, device_id, do_mg_l, temp_c, ph, tds_ppm, ec_us_cm, valid, validation_reason,
                      risk_status, aerator_commanded, aerator_feedback, source, recorded_at)
VALUES ('pond-legacy-fixture', 'dev-esp32-01', 3.2, 27.0, 7.2, 300.0, 600.0, 1, NULL,
        'Critical', 1, 'CONFIRMED_ON', 'EDGE_ESP32', '2026-12-01T00:00:00Z');

INSERT INTO commands (pond_id, requested_by, mode, target_state, feedback_state, reason, created_at, confirmed_at)
VALUES ('pond-legacy-fixture', 'Legacy Operator', 'AUTO', 1, 'CONFIRMED_ON', 'Legacy demo command',
        '2026-12-01T00:00:00Z', '2026-12-01T00:00:01Z');

INSERT INTO audit_logs (event_type, pond_id, actor_name, actor_role, summary, details_json, created_at)
VALUES ('LEGACY_FIXTURE_EVENT', 'pond-legacy-fixture', 'Legacy Operator', 'admin', 'Pre-registry audit fixture', '{}',
        '2026-12-01T00:00:00Z');

INSERT INTO sessions (token, user_id, created_at)
VALUES ('legacy-session-digest-fixture', 'usr-legacy-fixture', '2026-12-01T00:00:00Z');

PRAGMA user_version = 0;
