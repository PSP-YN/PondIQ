/**
 * PondIQ Shared Control Logic, Charting & API Client
 * Mirrors backend/control_logic.py thresholds and safety policies.
 */

const PONDIQ_API_BASE_URL = String(window.PONDIQ_CONFIG?.apiBaseUrl || "").trim().replace(/\/+$/, "");

function pondiqApiUrl(path) {
  if (typeof path !== "string" || !path.startsWith("/") || path.startsWith("//")) {
    throw new TypeError("PondIQ API paths must be absolute paths.");
  }
  return `${PONDIQ_API_BASE_URL}${path}`;
}

const PONDIQ_CONSTANTS = {
  AERATOR_ON_THRESHOLD: 4.0,
  AERATOR_OFF_THRESHOLD: 5.2,
  RISK_CRITICAL_THRESHOLD: 3.0,
  RISK_NORMAL_THRESHOLD: 4.5,
  DO_MIN_VALID: 0.0,
  DO_MAX_VALID: 20.0,
  TEMP_MIN_VALID: 5.0,
  TEMP_MAX_VALID: 45.0,
  PH_MIN_VALID: 4.0,
  PH_MAX_VALID: 10.5,
  TDS_MIN_VALID: 0.0,
  TDS_MAX_VALID: 5000.0,
};

function validateReading({
  do_mg_l,
  temp_c = null,
  ph = null,
  tds_ppm = null,
  fault_injected = false,
  stale_seconds = 0,
  max_stale_seconds = 180,
}) {
  const flags = [];
  if (fault_injected) flags.push("FAULT_INJECTED");
  if (Number(stale_seconds) > Number(max_stale_seconds)) flags.push("SENSOR_STALE");

  if (do_mg_l === null || do_mg_l === undefined || Number.isNaN(Number(do_mg_l))) {
    flags.push("DO_MISSING");
  } else {
    const d = Number(do_mg_l);
    if (d < PONDIQ_CONSTANTS.DO_MIN_VALID || d > PONDIQ_CONSTANTS.DO_MAX_VALID) {
      flags.push("DO_OUT_OF_RANGE");
    }
  }

  if (temp_c !== null && temp_c !== undefined) {
    const t = Number(temp_c);
    if (Number.isNaN(t) || t < PONDIQ_CONSTANTS.TEMP_MIN_VALID || t > PONDIQ_CONSTANTS.TEMP_MAX_VALID) {
      flags.push("TEMP_OUT_OF_RANGE");
    }
  }

  if (ph !== null && ph !== undefined) {
    const p = Number(ph);
    if (Number.isNaN(p) || p < PONDIQ_CONSTANTS.PH_MIN_VALID || p > PONDIQ_CONSTANTS.PH_MAX_VALID) {
      flags.push("PH_OUT_OF_RANGE");
    }
  }

  if (tds_ppm !== null && tds_ppm !== undefined) {
    const tds = Number(tds_ppm);
    if (Number.isNaN(tds) || tds < PONDIQ_CONSTANTS.TDS_MIN_VALID || tds > PONDIQ_CONSTANTS.TDS_MAX_VALID) {
      flags.push("TDS_OUT_OF_RANGE");
    }
  }

  return {
    valid: flags.length === 0,
    reason: flags.length ? flags.join(", ") : null,
    flags,
  };
}

function classifyRisk(do_mg_l, sensorValid = true) {
  if (!sensorValid || do_mg_l === null || do_mg_l === undefined || Number.isNaN(Number(do_mg_l))) {
    return "Fault";
  }
  const d = Number(do_mg_l);
  if (d < PONDIQ_CONSTANTS.DO_MIN_VALID || d > PONDIQ_CONSTANTS.DO_MAX_VALID) {
    return "Fault";
  }
  if (d < PONDIQ_CONSTANTS.RISK_CRITICAL_THRESHOLD) return "Critical";
  if (d < PONDIQ_CONSTANTS.RISK_NORMAL_THRESHOLD) return "Warning";
  return "Normal";
}

function evaluatePondControl({
  do_mg_l,
  previous_aerator_on,
  mode = "AUTO",
  manual_aerator_on = null,
  on_threshold = PONDIQ_CONSTANTS.AERATOR_ON_THRESHOLD,
  off_threshold = PONDIQ_CONSTANTS.AERATOR_OFF_THRESHOLD,
  temp_c = null,
  ph = null,
  tds_ppm = null,
  fault_injected = false,
  stale_seconds = 0,
}) {
  const normalizedMode = String(mode).toUpperCase() === "MANUAL" ? "MANUAL" : "AUTO";
  let validation = validateReading({ do_mg_l, temp_c, ph, tds_ppm, fault_injected, stale_seconds });
  const onValue = Number(on_threshold);
  const offValue = Number(off_threshold);
  const thresholdsValid = Number.isFinite(onValue) && Number.isFinite(offValue)
    && onValue >= PONDIQ_CONSTANTS.DO_MIN_VALID
    && onValue < offValue
    && offValue <= PONDIQ_CONSTANTS.DO_MAX_VALID;
  if (!thresholdsValid) {
    const flags = [...validation.flags, "CONTROL_THRESHOLDS_INVALID"];
    validation = { valid: false, reason: flags.join(", "), flags };
  }
  const risk_status = classifyRisk(do_mg_l, validation.valid);

  if (normalizedMode === "MANUAL") {
    const target = manual_aerator_on === null ? Boolean(previous_aerator_on) : Boolean(manual_aerator_on);
    return {
      risk_status,
      aerator_command: target,
      decision_reason: `MANUAL override: aerator ${target ? "ON" : "OFF"}${
        !validation.valid ? ` (sensor fault active: ${validation.reason})` : ""
      }`,
      interlock_active: !validation.valid,
      mode: "MANUAL",
      validation,
    };
  }

  if (!validation.valid || do_mg_l === null || do_mg_l === undefined) {
    return {
      risk_status: "Fault",
      aerator_command: Boolean(previous_aerator_on),
      decision_reason: `Sensor fault (${validation.reason}): inhibiting auto-OFF and holding previous aerator state (${
        previous_aerator_on ? "ON" : "OFF"
      })`,
      interlock_active: true,
      mode: "AUTO",
      validation,
    };
  }

  const d = Number(do_mg_l);
  if (d < onValue) {
    return {
      risk_status,
      aerator_command: true,
      decision_reason: `DO ${d.toFixed(2)} mg/L < ${onValue.toFixed(1)} mg/L ON threshold -> Request Aerator ON`,
      interlock_active: false,
      mode: "AUTO",
      validation,
    };
  }
  if (d > offValue) {
    return {
      risk_status,
      aerator_command: false,
      decision_reason: `DO ${d.toFixed(2)} mg/L > ${offValue.toFixed(1)} mg/L OFF threshold -> Request Aerator OFF`,
      interlock_active: false,
      mode: "AUTO",
      validation,
    };
  }
  return {
    risk_status,
    aerator_command: Boolean(previous_aerator_on),
    decision_reason: `DO ${d.toFixed(2)} mg/L inside hysteresis band (${onValue.toFixed(
      1
    )}–${offValue.toFixed(1)} mg/L) -> Hold ${previous_aerator_on ? "ON" : "OFF"}`,
    interlock_active: false,
    mode: "AUTO",
    validation,
  };
}

function riskBadgeClass(risk) {
  switch (risk) {
    case "Critical":
      return "badge-critical";
    case "Warning":
      return "badge-warning";
    case "Fault":
      return "badge-fault";
    default:
      return "badge-normal";
  }
}

function initThemeToggle(buttonId = "theme-toggle") {
  const saved = localStorage.getItem("pondiq_theme") || "light";
  document.documentElement.setAttribute("data-theme", saved);
  const btn = document.getElementById(buttonId);
  if (!btn) return;
  const updateLabel = (t) => {
    btn.textContent = t === "light" ? "Dark Control Room" : "Daylight Mode";
  };
  updateLabel(saved);
  btn.addEventListener("click", () => {
    const curr = document.documentElement.getAttribute("data-theme") || "dark";
    const next = curr === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem("pondiq_theme", next);
    updateLabel(next);
  });
}

function showToast(message, type = "info") {
  let stack = document.getElementById("toast-stack");
  if (!stack) {
    stack = document.createElement("div");
    stack.id = "toast-stack";
    stack.className = "toast-stack";
    document.body.appendChild(stack);
  }
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = message;
  stack.appendChild(el);
  setTimeout(() => {
    el.remove();
  }, 4200);
}

function formatTimeShort(iso) {
  if (!iso) return "—";
  try {
    const d = new Date(iso);
    return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  } catch {
    return iso;
  }
}

/**
 * Renders an SVG dissolved-oxygen trend chart with hysteresis band and critical threshold.
 */
function renderDOChart(container, readings, onThreshold = 4.0, offThreshold = 5.2) {
  if (!container) return;
  const width = 680;
  const height = 220;
  const pad = { top: 18, right: 18, bottom: 28, left: 40 };
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;
  const maxDO = 9.0;
  const minDO = 0.0;

  const yFor = (val) => pad.top + plotH - ((Math.max(minDO, Math.min(maxDO, val)) - minDO) / (maxDO - minDO)) * plotH;
  const list = readings && readings.length ? readings : [];
  const xFor = (i) =>
    list.length <= 1 ? pad.left + plotW / 2 : pad.left + (i / (list.length - 1)) * plotW;

  const yCritical = yFor(3.0);
  const yOn = yFor(onThreshold);
  const yOff = yFor(offThreshold);
  const yBottom = yFor(0.0);

  let aeratorRects = "";
  let linePoints = [];
  let faultMarkers = "";
  let outOfOrderMarkers = "";
  let dots = "";

  list.forEach((r, idx) => {
    const x = xFor(idx);
    if (r.quality_status === "OUT_OF_ORDER") {
      outOfOrderMarkers += `<line x1="${x.toFixed(1)}" y1="${pad.top}" x2="${x.toFixed(1)}" y2="${pad.top + plotH}" stroke="#94a3b8" stroke-dasharray="2 4" stroke-width="1.5"><title>Out-of-order observation — excluded from pond state</title></line>`;
      return;
    }
    if (r.aerator_commanded && list.length > 1) {
      const segW = plotW / (list.length - 1);
      aeratorRects += `<rect x="${(x - segW / 2).toFixed(1)}" y="${pad.top}" width="${segW.toFixed(
        1
      )}" height="${plotH}" fill="rgba(20,184,166,0.08)" />`;
    }
    if (r.do_mg_l !== null && r.do_mg_l !== undefined && Number.isFinite(Number(r.do_mg_l)) && r.valid !== 0) {
      const y = yFor(Number(r.do_mg_l));
      linePoints.push(`${x.toFixed(1)},${y.toFixed(1)}`);
      const riskLabel = ["Critical", "Warning", "Normal", "Fault"].includes(r.risk_status)
        ? r.risk_status : "Unknown";
      const color =
        riskLabel === "Critical"
          ? "#ef4444"
          : riskLabel === "Warning"
          ? "#f59e0b"
          : "#10b981";
      dots += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="3.6" fill="${color}" stroke="#07131a" stroke-width="1.2">
        <title>DO: ${Number(r.do_mg_l).toFixed(2)} mg/L (${riskLabel})</title>
      </circle>`;
    } else {
      faultMarkers += `<line x1="${x.toFixed(1)}" y1="${pad.top}" x2="${x.toFixed(1)}" y2="${
        pad.top + plotH
      }" stroke="#a855f7" stroke-dasharray="3 3" stroke-width="1.4" />
      <circle cx="${x.toFixed(1)}" cy="${pad.top + 10}" r="4.5" fill="#a855f7"><title>Sensor Fault</title></circle>`;
    }
  });

  const yTicks = [0, 2, 4, 6, 8];
  const gridHtml = yTicks
    .map((v) => {
      const y = yFor(v).toFixed(1);
      return `<line x1="${pad.left}" y1="${y}" x2="${width - pad.right}" y2="${y}" stroke="rgba(148,197,219,0.12)" />
              <text x="${pad.left - 8}" y="${Number(y) + 4}" text-anchor="end" font-size="10.5" fill="#7fa0b2">${v}</text>`;
    })
    .join("");

  container.innerHTML = `
    <svg viewBox="0 0 ${width} ${height}" style="width:100%;height:auto;display:block;">
      ${gridHtml}
      <rect x="${pad.left}" y="${yOff.toFixed(1)}" width="${plotW}" height="${(yOn - yOff).toFixed(
    1
  )}" fill="rgba(56,189,248,0.10)" />
      <rect x="${pad.left}" y="${yCritical.toFixed(1)}" width="${plotW}" height="${(
    yBottom - yCritical
  ).toFixed(1)}" fill="rgba(239,68,68,0.08)" />
      ${aeratorRects}
      <line x1="${pad.left}" y1="${yOff.toFixed(1)}" x2="${width - pad.right}" y2="${yOff.toFixed(
    1
  )}" stroke="#38bdf8" stroke-dasharray="4 4" stroke-width="1.1" />
      <line x1="${pad.left}" y1="${yOn.toFixed(1)}" x2="${width - pad.right}" y2="${yOn.toFixed(
    1
  )}" stroke="#f59e0b" stroke-dasharray="4 4" stroke-width="1.1" />
      <line x1="${pad.left}" y1="${yCritical.toFixed(1)}" x2="${width - pad.right}" y2="${yCritical.toFixed(
    1
  )}" stroke="#ef4444" stroke-dasharray="2 3" stroke-width="1.1" />
      <text x="${width - pad.right - 4}" y="${yOff - 4}" text-anchor="end" font-size="9.5" fill="#38bdf8">OFF ${offThreshold.toFixed(
    1
  )} mg/L</text>
      <text x="${width - pad.right - 4}" y="${yOn - 4}" text-anchor="end" font-size="9.5" fill="#f59e0b">ON ${onThreshold.toFixed(
    1
  )} mg/L</text>
      <text x="${pad.left + 4}" y="${yCritical - 4}" text-anchor="start" font-size="9.5" fill="#ef4444">Critical &lt; 3.0</text>
      ${
        linePoints.length > 1
          ? `<polyline fill="none" stroke="#2dd4bf" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round" points="${linePoints.join(
              " "
            )}" />`
          : ""
      }
      ${faultMarkers}
      ${outOfOrderMarkers}
      ${dots}
      ${outOfOrderMarkers ? `<text x="${pad.left + 4}" y="${pad.top + 11}" font-size="9.5" fill="#94a3b8">Grey marker: out-of-order · excluded</text>` : ""}
      <text x="${pad.left}" y="${height - 6}" font-size="10" fill="#7fa0b2">Older</text>
      <text x="${width - pad.right}" y="${height - 6}" text-anchor="end" font-size="10" fill="#7fa0b2">Latest (${
    list.length
  } pts)</text>
    </svg>
  `;
}

async function checkBackendAvailable() {
  try {
    const res = await fetch(pondiqApiUrl("/api/health"), { cache: "no-store" });
    return res.ok;
  } catch {
    return false;
  }
}
