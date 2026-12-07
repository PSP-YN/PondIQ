/**
 * Public, non-secret runtime configuration for PondIQ browser clients.
 * Set apiBaseUrl to the HTTPS origin of the separately hosted API.
 * The local full-stack development server rewrites this to same-origin only
 * when serving this file from a loopback host.
 */
window.PONDIQ_CONFIG = Object.freeze({
  apiBaseUrl: "https://pondiq-api-gg5w.onrender.com",
});
