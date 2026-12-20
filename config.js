// ============================================================
// VASTRYLO STOREFRONT CONFIGURATION (NO CODING REQUIRED!)
// ============================================================
// These are PUBLIC values. Never put the database connection string
// or any secret in this file. The secret goes only in Netlify env vars.
//
// NEON_DATA_API_URL: Neon Console -> Data API -> URL
// NEON_AUTH_URL:     Neon Console -> Auth -> Base URL
// UPI_ID:            the UPI ID where advance bookings are received

window.SHOPVERSE_CONFIG = {
  NEON_DATA_API_URL: "https://ep-rough-fog-biempv4m.apirest.c-5.ap-southeast-1.aws.neon.tech/neondb/rest/v1",
  NEON_AUTH_URL: "https://ep-rough-fog-biempv4m.neonauth.c-5.ap-southeast-1.aws.neon.tech/neondb/auth",
  UPI_ID: "naimali@ptyes",
  UPI_NAME: "Vastrylo",
  TURNSTILE_SITE_KEY: "" // Optional: paste Cloudflare Turnstile site key when ready
};
