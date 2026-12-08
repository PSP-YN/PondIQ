# PondIQ — User Guide

This guide explains what each person does in the live Operations App. It describes the current prototype, not features that are planned but unavailable.

**Open the app:** https://pondiq.vercel.app/app/

## 1. First-time farm owner: create the farm

1. Open the Operations App.
2. Select **New to PondIQ? Create a farm account**.
3. Enter your name, a unique username, a password of at least 12 characters, and confirm the password.
4. Enter the farm/hatchery name, village or location, district and farm type.
5. Select **Create account and farm**.

PondIQ creates your user account and a separate farm, gives you the farm administrator role, and signs you in. You do not need a pre-existing username or shared password.

**Important:** Self-service sign-up creates a new farm. It does not join an existing farm. Existing-farm staff accounts are created by that farm's administrator in **Farm Access**.

## 2. Set up the first pond

After your first sign-in, the app opens **Ponds & Control** and displays the first-pond setup form.

Enter:
- Pond code, e.g. P-01
- Pond name
- Fish species
- Seed batch code, if known
- Stocking count
- Current biomass in kg
- Water volume in m³
- Aerator rated power in kW, if known

Select **Save first pond**. The app saves the pond and takes you to **Devices & Calibration** next.

Use actual farm details. Do not enter simulated dissolved-oxygen readings as field measurements.

## 3. Connect a monitoring device

In **Devices & Calibration**:

1. Under **Register Authorised Edge Device**, select the target pond.
2. Enter a unique hardware ID, protocol and firmware version.
3. Select **Register Device & Issue API Key**.
4. Copy the generated key immediately. It is shown once.
5. Store it in the device's protected configuration. Do not put it in source code, screenshots, chat messages or logs.
6. Configure the gateway to send telemetry to the PondIQ API using the X-Device-Key header.

The telemetry endpoint and payload format are documented in docs/engineering/api-reference.md, under **Telemetry ingestion**. A device must send a reading before PondIQ can display live measurements. A registered device is not automatically a connected or healthy device.

After a reading arrives, return to **Ponds & Control** and confirm the reading is attached to the correct pond and has a recent timestamp.

If a key is exposed, use **Rotate key**. The old key stops working. Use **Revoke** if the device should no longer send data.

## 4. Add staff to an existing farm

The farm administrator opens **Farm Access**:

1. Enter the staff member's username and display name.
2. Set a temporary password of at least 12 characters.
3. Choose the farm role.
4. Select **Create user & grant access**.
5. Give the staff member their username and temporary password securely.

The staff member then opens the Operations App and signs in. Their access is limited to the farm membership and role assigned by the administrator.

Available staff roles:
- **Manager** — day-to-day operations, alerts, handovers, device visibility and reports.
- **Operator** — pond monitoring, readings, alert response and shift handovers.
- **Technician** — device health and calibration work.
- **Integrator** — equipment telemetry and the Edge API workflow.
- **Owner** — read-only farm status and reports.
- **Farm Owner / Admin** — co-administrator for this farm; can manage the farm, ponds, devices and staff.
- **System Admin** — elevated platform administration; only an existing system administrator can grant this role. Do not assign it to ordinary farm staff.

The farm creator starts with the **Farm Owner / Admin** (farm_admin) role. Farm administrators can create additional farm administrators, but cannot grant System Admin privileges.

## 5. Daily workflow by role

### Farm Owner / Admin
- Check the pond dashboard and critical alerts.
- Register ponds and monitoring devices.
- Create staff accounts and assign farm roles in **Farm Access**.
- Review reports and audit history.
- Rotate or revoke device credentials when required.

### Hatchery Manager
- Review all pond statuses at the start of the shift.
- Open **Alerts & Verification** and prioritise critical issues.
- Acknowledge an alert so responsibility is recorded.
- Record the corrective action taken.
- Verify recovery only after a suitable new measurement confirms it.
- Review **Shift Handover** and export reports when needed.

### Pond Operator
- Open **Ponds & Control** and select the pond being checked.
- Record manual field readings when authorised.
- Review new alerts and acknowledge the ones assigned to you.
- Record the action taken and add notes.
- Check follow-up measurements and complete recovery verification when the condition is back within the accepted range.
- Submit a **Shift Handover** with unresolved issues and priority ponds before leaving.

### Technician
- Open **Devices & Calibration**.
- Check device status, last heartbeat and sensor identity.
- Record calibration evidence using a reference instrument and method.
- Treat a record marked RECORDED_UNVERIFIED as unverified; it is not proof of a completed or independently approved calibration.
- Escalate devices with stale heartbeats, faults or questionable measurements.

### Equipment Integrator
- Register or receive the device identity and one-time device key from the farm administrator.
- Configure the gateway to send the documented telemetry payload with X-Device-Key.
- Confirm the API accepts the reading and binds it to the registered pond.
- Use **Edge API Sandbox** for authorised integration testing, not as a substitute for a physical sensor.

### Farm Owner (read-only)
- Review **Ponds & Control** for farm status.
- Use **Reports & Audit** to inspect historical activity and export available data.
- Ask the administrator to make operational changes; this role is read-only.

## 6. How an alert should be handled

Use the same sequence for every incident:

1. **Detect:** PondIQ shows a warning, critical condition or device fault.
2. **Acknowledge:** An authorised operator or manager accepts responsibility.
3. **Respond:** Carry out the appropriate farm procedure and record the action in the app.
4. **Re-measure:** Wait for a valid follow-up reading from the field device or enter an authorised manual measurement.
5. **Verify:** Confirm the reading shows recovery before closing the incident.
6. **Handover:** If the issue remains open, include it in the next shift handover.

Do not mark an incident recovered just because an aerator command was sent.

## 7. What the status indicators mean

- **Normal / Warning / Critical / Fault** describe the current software assessment of the accepted data.
- **Device Online** depends on a recent device heartbeat; it does not certify sensor accuracy.
- **Calibration recorded** is not the same as independently verified calibration.
- **Aerator command ON** is a software command state. It is not proof that the physical motor or relay operated.
- **Simulator** readings are synthetic and must remain labelled as simulated.

## 8. Account and security notes

- Use a unique password of at least 12 characters.
- Email/mobile verification and self-service password recovery are not implemented yet.
- Do not share one login between staff; create an individual account for each person.
- Do not use demo accounts for real farm information.
- Keep device keys private. Rotate a key immediately if it may have been exposed.
- Sign out on shared devices.
