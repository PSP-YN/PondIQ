"""PondIQ Layer 3: Deterministic control, validation, and safety interlock logic.

All thresholds and policies match the PondIQ specification:
- Hysteresis control:
    * DO < 4.0 mg/L -> Request aerator ON
    * 4.0 <= DO <= 5.2 mg/L -> Hold previous aerator state
    * DO > 5.2 mg/L -> Request aerator OFF
- UI Risk classification:
    * Faulty/invalid reading -> "Fault"
    * DO < 3.0 mg/L -> "Critical"
    * 3.0 <= DO < 4.5 mg/L -> "Warning"
    * DO >= 4.5 mg/L -> "Normal"
- Sensor fault safety policy:
    * When a sensor fault is active, inhibit automatic OFF commands and hold
      the previous aerator command until operator/technician intervention.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from typing import Optional

# Control thresholds (demonstration defaults, mg/L)
AERATOR_ON_THRESHOLD = 4.0
AERATOR_OFF_THRESHOLD = 5.2

# UI Risk classification thresholds (mg/L)
RISK_CRITICAL_THRESHOLD = 3.0
RISK_NORMAL_THRESHOLD = 4.5

# Physical plausibility bounds for water-quality validation
DO_MIN_VALID = 0.0
DO_MAX_VALID = 20.0
TEMP_MIN_VALID = 5.0
TEMP_MAX_VALID = 45.0
PH_MIN_VALID = 4.0
PH_MAX_VALID = 10.5
TDS_MIN_VALID = 0.0
TDS_MAX_VALID = 5000.0


@dataclass(frozen=True)
class ValidationResult:
    valid: bool
    reason: Optional[str] = None
    flags: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {
            "valid": self.valid,
            "reason": self.reason,
            "flags": list(self.flags),
        }


@dataclass(frozen=True)
class ControlDecision:
    risk_status: str          # "Normal" | "Warning" | "Critical" | "Fault"
    aerator_command: bool     # True = ON, False = OFF
    decision_reason: str
    interlock_active: bool
    mode: str                 # "AUTO" | "MANUAL"
    validation: ValidationResult

    def to_dict(self) -> dict:
        data = asdict(self)
        data["validation"] = self.validation.to_dict()
        return data


def validate_reading(
    do_mg_l: Optional[float],
    temp_c: Optional[float] = None,
    ph: Optional[float] = None,
    tds_ppm: Optional[float] = None,
    fault_injected: bool = False,
    stale_seconds: float = 0.0,
    max_stale_seconds: float = 180.0,
) -> ValidationResult:
    """Validate incoming pond water-quality readings for sensor faults."""
    flags: list[str] = []

    if fault_injected:
        flags.append("FAULT_INJECTED")

    if do_mg_l is None:
        flags.append("DO_MISSING")
    else:
        try:
            do_val = float(do_mg_l)
            if do_val != do_val:  # NaN check
                flags.append("DO_NAN")
            elif do_val < DO_MIN_VALID or do_val > DO_MAX_VALID:
                flags.append("DO_OUT_OF_RANGE")
        except (TypeError, ValueError):
            flags.append("DO_INVALID_TYPE")

    if temp_c is not None:
        try:
            t_val = float(temp_c)
            if t_val != t_val or t_val < TEMP_MIN_VALID or t_val > TEMP_MAX_VALID:
                flags.append("TEMP_OUT_OF_RANGE")
        except (TypeError, ValueError):
            flags.append("TEMP_INVALID_TYPE")

    if ph is not None:
        try:
            ph_val = float(ph)
            if ph_val != ph_val or ph_val < PH_MIN_VALID or ph_val > PH_MAX_VALID:
                flags.append("PH_OUT_OF_RANGE")
        except (TypeError, ValueError):
            flags.append("PH_INVALID_TYPE")

    if tds_ppm is not None:
        try:
            tds_val = float(tds_ppm)
            if tds_val != tds_val or tds_val < TDS_MIN_VALID or tds_val > TDS_MAX_VALID:
                flags.append("TDS_OUT_OF_RANGE")
        except (TypeError, ValueError):
            flags.append("TDS_INVALID_TYPE")

    if stale_seconds > max_stale_seconds:
        flags.append("SENSOR_STALE")

    if flags:
        return ValidationResult(
            valid=False,
            reason=", ".join(flags),
            flags=tuple(flags),
        )

    return ValidationResult(valid=True, reason=None, flags=())


def classify_risk(
    do_mg_l: Optional[float],
    sensor_valid: bool = True,
) -> str:
    """Classify UI risk level independently from hysteresis thresholds."""
    if not sensor_valid or do_mg_l is None:
        return "Fault"
    do_val = float(do_mg_l)
    if do_val < DO_MIN_VALID or do_val > DO_MAX_VALID or do_val != do_val:
        return "Fault"
    if do_val < RISK_CRITICAL_THRESHOLD:
        return "Critical"
    if do_val < RISK_NORMAL_THRESHOLD:
        return "Warning"
    return "Normal"


def evaluate_pond_control(
    do_mg_l: Optional[float],
    previous_aerator_on: bool,
    mode: str = "AUTO",
    manual_aerator_on: Optional[bool] = None,
    on_threshold: float = AERATOR_ON_THRESHOLD,
    off_threshold: float = AERATOR_OFF_THRESHOLD,
    temp_c: Optional[float] = None,
    ph: Optional[float] = None,
    tds_ppm: Optional[float] = None,
    fault_injected: bool = False,
    stale_seconds: float = 0.0,
) -> ControlDecision:
    """Evaluate hysteresis control, risk status, and fault interlock policy."""
    normalized_mode = "MANUAL" if str(mode).upper() == "MANUAL" else "AUTO"
    validation = validate_reading(
        do_mg_l=do_mg_l,
        temp_c=temp_c,
        ph=ph,
        tds_ppm=tds_ppm,
        fault_injected=fault_injected,
        stale_seconds=stale_seconds,
    )
    # Reject unsafe or malformed controller configuration before applying AUTO rules.
    # A reversed/overlapping hysteresis band can cause ambiguous switching behavior.
    try:
        on_threshold = float(on_threshold)
        off_threshold = float(off_threshold)
        thresholds_valid = (
            math.isfinite(on_threshold)
            and math.isfinite(off_threshold)
            and DO_MIN_VALID <= on_threshold < off_threshold <= DO_MAX_VALID
        )
    except (TypeError, ValueError, OverflowError):
        thresholds_valid = False

    if not thresholds_valid:
        flags = validation.flags + ("CONTROL_THRESHOLDS_INVALID",)
        validation = ValidationResult(
            valid=False,
            reason=", ".join(flags),
            flags=flags,
        )

    risk = classify_risk(do_mg_l, sensor_valid=validation.valid)

    # Manual mode allows direct operator override regardless of DO thresholds
    if normalized_mode == "MANUAL":
        target = previous_aerator_on if manual_aerator_on is None else bool(manual_aerator_on)
        reason = (
            f"MANUAL override: aerator {'ON' if target else 'OFF'}"
            + (f" (sensor fault active: {validation.reason})" if not validation.valid else "")
        )
        return ControlDecision(
            risk_status=risk,
            aerator_command=target,
            decision_reason=reason,
            interlock_active=not validation.valid,
            mode="MANUAL",
            validation=validation,
        )

    # AUTO mode with invalid sensor: inhibit automatic OFF and hold previous state
    if not validation.valid or do_mg_l is None:
        return ControlDecision(
            risk_status="Fault",
            aerator_command=bool(previous_aerator_on),
            decision_reason=(
                f"Sensor fault ({validation.reason}): inhibiting auto-OFF and holding "
                f"previous aerator state ({'ON' if previous_aerator_on else 'OFF'})"
            ),
            interlock_active=True,
            mode="AUTO",
            validation=validation,
        )

    do_val = float(do_mg_l)
    if do_val < on_threshold:
        return ControlDecision(
            risk_status=risk,
            aerator_command=True,
            decision_reason=f"DO {do_val:.2f} mg/L < {on_threshold:.1f} mg/L ON threshold -> Request Aerator ON",
            interlock_active=False,
            mode="AUTO",
            validation=validation,
        )

    if do_val > off_threshold:
        return ControlDecision(
            risk_status=risk,
            aerator_command=False,
            decision_reason=f"DO {do_val:.2f} mg/L > {off_threshold:.1f} mg/L OFF threshold -> Request Aerator OFF",
            interlock_active=False,
            mode="AUTO",
            validation=validation,
        )

    return ControlDecision(
        risk_status=risk,
        aerator_command=bool(previous_aerator_on),
        decision_reason=(
            f"DO {do_val:.2f} mg/L inside hysteresis band ({on_threshold:.1f}–{off_threshold:.1f} mg/L) "
            f"-> Hold {'ON' if previous_aerator_on else 'OFF'}"
        ),
        interlock_active=False,
        mode="AUTO",
        validation=validation,
    )
