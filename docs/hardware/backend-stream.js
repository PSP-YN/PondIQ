(() => {
  "use strict";
  const byId = (id) => document.getElementById(id);
  const loginButton = byId("stream-login");
  if (!loginButton) return;

  const API_BASE = String(window.PONDIQ_CONFIG?.apiBaseUrl || "").trim().replace(/\/+$/, "");
  const state = { token: null, farmId: null, user: null, pondId: null, timer: null, inFlight: false, sequence: 0 };
  const status = (message, kind = "muted") => {
    const el = byId("stream-status");
    el.textContent = message;
    el.dataset.state = kind;
  };
  const api = async (path, options = {}) => {
    if (!state.token) throw new Error("Sign in first.");
    const headers = { "Content-Type": "application/json", Authorization: `Bearer ${state.token}` };
    if (state.farmId) headers["X-Farm-ID"] = state.farmId;
    const response = await fetch(`${API_BASE}${path}`, { ...options, headers, cache: "no-store" });
    const type = response.headers.get("Content-Type") || "";
    const body = type.includes("application/json") ? await response.json() : await response.text();
    if (!response.ok) throw new Error(body?.error || `PondIQ API returned HTTP ${response.status}`);
    return body;
  };
  const localBridgeAvailable = () => window.location.protocol === "http:" && ["127.0.0.1", "localhost"].includes(window.location.hostname);

  function stopStream() {
    if (state.timer) clearInterval(state.timer);
    state.timer = null;
    byId("stream-start").disabled = !state.token || !state.pondId;
    byId("stream-stop").disabled = true;
  }

  function clearSession() {
    stopStream();
    state.token = null;
    state.farmId = null;
    state.user = null;
    state.pondId = null;
    byId("stream-pond").replaceChildren(new Option("Sign in to load ponds", ""));
    byId("stream-pond").disabled = true;
    byId("stream-start").disabled = true;
    byId("stream-password").value = "";
    status("Signed out. The browser has discarded its in-memory token.");
    byId("stream-login").textContent = "Sign in";
  }

  async function signIn() {
    const username = byId("stream-username").value.trim();
    const password = byId("stream-password").value;
    if (!username || !password) throw new Error("Enter your assigned username and password.");
    const response = await fetch(`${API_BASE}/api/auth/login`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }), cache: "no-store",
    });
    const body = await response.json().catch(() => ({}));
    if (!response.ok || !body.token || !body.user) throw new Error(body.error || "Sign-in failed.");
    state.token = body.token;
    state.user = body.user;
    state.farmId = Array.isArray(body.user.farm_ids) && body.user.farm_ids.length === 1 ? body.user.farm_ids[0] : null;
    if (!state.farmId) {
      clearSession();
      throw new Error("This demo stream requires one unambiguous farm membership. Sign in through the Operations App to select a farm first.");
    }
    const overview = await api("/api/overview");
    const select = byId("stream-pond");
    select.replaceChildren(...overview.ponds.map((pond) => new Option(`${pond.code} · ${pond.name}`, pond.id)));
    state.pondId = select.value;
    select.disabled = false;
    byId("stream-password").value = "";
    byId("stream-login").textContent = "Sign out";
    byId("stream-start").disabled = !state.pondId;
    status(`Signed in as ${state.user.display_name} (${state.user.role}). Farm-scoped telemetry access is ready.`, "success");
  }

  async function sendSample() {
    if (state.inFlight || !state.token || !state.pondId) return;
    state.inFlight = true;
    try {
      const bridgeResponse = await fetch("http://127.0.0.1:8766/api/status", { cache: "no-store" });
      if (!bridgeResponse.ok) throw new Error("Local ESP32 emulator bridge is unavailable.");
      const hardware = await bridgeResponse.json();
      if (!hardware.connected || !Number.isFinite(Number(hardware.do_mg_l))) throw new Error(hardware.error || "Emulator reading is incomplete.");
      const fault = Boolean(hardware.sensor_fault);
      const sequence = `espemu-${Date.now()}-${++state.sequence}`;
      const packet = {
        pond_id: state.pondId,
        do_mg_l: fault ? null : Number(hardware.do_mg_l),
        unit: "mg/L",
        source: "ESP32_EMULATOR_SIM",
        measurement_method: "SYNTHETIC_EMULATOR",
        observed_at: new Date().toISOString(),
        sequence_id: sequence,
        sensor_quality: fault ? "BAD" : "GOOD",
        temp_c: null,
        measurement_note: "SIMULATED — ESP32-S3 potentiometer input in Espressif esp-emu; not a calibrated DO probe.",
      };
      const result = await api("/api/telemetry", { method: "POST", body: JSON.stringify(packet) });
      const reading = result.reading || {};
      const quality = reading.quality_status || "accepted";
      status(`Sent ${fault ? "synthetic sensor-fault state" : `${Number(hardware.do_mg_l).toFixed(2)} mg/L`} to ${state.pondId}. API quality: ${quality}. No equipment command was sent.`, fault ? "warning" : "success");
    } catch (error) {
      if (/401|expired|Authentication/i.test(error.message)) clearSession();
      status(`Stream paused: ${error.message}`, "error");
      if (state.timer) stopStream();
    } finally {
      state.inFlight = false;
    }
  }

  loginButton.addEventListener("click", async () => {
    if (state.token) {
      try { await api("/api/auth/logout", { method: "POST", body: "{}" }); } catch (_) { /* local token is still discarded */ }
      clearSession();
      return;
    }
    loginButton.disabled = true;
    try { await signIn(); }
    catch (error) { status(error.message, "error"); clearSession(); }
    finally { loginButton.disabled = false; }
  });

  byId("stream-pond").addEventListener("change", () => {
    state.pondId = byId("stream-pond").value;
    byId("stream-start").disabled = !state.token || !state.pondId;
  });
  byId("stream-start").addEventListener("click", async () => {
    if (!localBridgeAvailable()) {
      status("The browser blocks HTTP loopback access from an HTTPS deployment. Open the local Hardware Lab at http://127.0.0.1:8080/hardware/ on the laptop.", "warning");
      return;
    }
    if (!state.token || !state.pondId) return;
    stopStream();
    byId("stream-start").disabled = true;
    byId("stream-stop").disabled = false;
    status("Starting synthetic emulator telemetry stream…");
    await sendSample();
    if (state.token) {
      state.timer = setInterval(sendSample, 15000);
      byId("stream-stop").disabled = false;
      byId("stream-start").disabled = true;
    }
  });
  byId("stream-stop").addEventListener("click", () => {
    stopStream();
    status("Stream stopped. Previously recorded synthetic readings remain visibly labelled in the selected farm.");
  });
  if (!localBridgeAvailable()) {
    byId("stream-login").disabled = true;
    byId("stream-start").disabled = true;
    status("Live emulator-to-API streaming is available only from the local loopback Hardware Lab. The hosted page supports preview only.", "warning");
  } else {
    status("Optional: sign in to a local demo farm to send clearly labelled synthetic emulator observations. No physical device is connected.");
  }
  window.addEventListener("pagehide", () => {
    stopStream();
    state.token = null;
  }, { once: true });
})();
