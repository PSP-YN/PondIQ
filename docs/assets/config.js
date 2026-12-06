/**
 * Public, non-secret runtime configuration for PondIQ browser clients.
 * Set apiBaseUrl to the HTTPS origin of the separately hosted API.
 * Keep it empty for same-origin/local deployments.
 */
window.PONDIQ_CONFIG = Object.freeze({
  apiBaseUrl: "https://pondiq-api-gg5w.onrender.com",
});
