# PondIQ Farmer and Farm Administrator Guide

## 1. Create a farm account

1. Open the PondIQ Operations App.
2. Select **New to PondIQ? Create a farm account**.
3. Enter your full name.
4. Choose a username that is not already registered.
5. Create a password with at least 12 characters and confirm it.
6. Enter the farm or hatchery name, village/location, district and farm type.
7. Select **Create account and farm**.

PondIQ creates a separate farm, the first farm-owner administrator account and its farm membership. The application signs the new user in after registration.

The username is globally unique in the current account model. Passwords are stored as password hashes; the original password is not stored in plaintext.

## 2. Register the first pond

A new farm starts with no ponds. The first signed-in farm administrator is prompted to add one.

Enter:
- Pond code, such as P-01
- Pond name
- Fish species
- Seed batch code, if known
- Current stocking count
- Current biomass in kilograms
- Water volume in cubic metres
- Aerator rated power in kilowatts, if known

Use actual farm information. Do not enter simulated or estimated dissolved-oxygen readings as if they were field measurements. Pond creation sets the initial monitoring state; it does not prove that a sensor or aerator is physically connected.

## 3. Connect monitoring equipment

1. Open **Devices & Calibration**.
2. Register a device against the correct pond.
3. Configure the device with the generated device credential and the documented telemetry endpoint.
4. Send a test telemetry packet.
5. Confirm the device appears against the intended pond and that readings show their source, quality and calibration status.

If physical equipment is not installed, use the simulator and keep the data clearly identified as simulated. A simulator is not a field measurement.

## 4. Operate the farm

- **Ponds & Control:** review pond status and current accepted readings.
- **Alerts & Verification:** acknowledge alerts, record corrective actions and verify recovery.
- **Shift Handover:** document unresolved issues for the next operator.
- **Devices & Calibration:** inspect device health and calibration evidence.
- **Reports & Audit:** review history and export reports.
- **Farm Access:** create staff accounts and assign farm-level roles.

Aerator command state is software state. It must not be described as confirmed physical operation unless independent hardware feedback verifies it.

## 5. Farm roles

- **Farm Owner / Admin (farm_admin):** manages farm users, devices, ponds and farm operations.
- **Hatchery Manager (manager):** manages day-to-day pond operations, readings, alerts and reports.
- **Pond Operator (operator):** records readings, acknowledges alerts and completes handovers.
- **Technician (technician):** handles device checks, calibration and fault records.
- **Equipment Integrator (integrator):** sends device telemetry and manages device credentials.
- **Farm Owner (owner):** reviews farm status and reports.
- **System Admin (admin):** elevated administrative role for platform operations.

Access is enforced against the active farm membership. A user's access to one farm must not grant access to another farm's records.

## 6. Sign-in and demo accounts

For a newly registered farm, sign in with the username and password chosen during signup. There is no universal password for real farmer accounts.

Seeded development/demo databases contain sample accounts. In that demo environment only, the sample password is pondiq123; the demo usernames include farm_admin, manager, operator, owner, technician, admin and integrator. Do not use demo credentials for real farm data.

## 7. Current account limitations

- Email or phone verification is not yet part of self-service registration.
- Self-service password reset is not yet available. Keep the account password safe.
- Farm registration and first-pond creation are supported; a farm administrator must still configure devices and verify that live telemetry is reaching the correct pond.
- Do not use the simulator as evidence of live farm conditions.
