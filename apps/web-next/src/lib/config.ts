declare global {
  interface Window {
    PORTLINE_CONFIG?: { API_URL?: string };
  }
}

/** API address from /config.js (runtime), else NEXT_PUBLIC_API_URL (build time). Empty string means demo mode. */
export function apiUrl(): string {
  const runtime = typeof window !== "undefined" ? window.PORTLINE_CONFIG?.API_URL : undefined;
  const v = (runtime ?? process.env.NEXT_PUBLIC_API_URL ?? "").trim();
  return v.replace(/\/$/, "");
}
