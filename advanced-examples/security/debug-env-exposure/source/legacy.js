// Vulnerable: leftover local proxy URL and Swagger UI route
const DEV_GATEWAY_URL = "http://127.0.0.1:8081/proxy";
const DOCS_ENDPOINT = "/swagger";

export function traceRequest(req) {
  // Vulnerable: leftover JS debugger statement and console.debug
  debugger;
  console.debug("request path:", req.url, "docs:", DOCS_ENDPOINT);
}

export async function forwardLegacyWebhook(payload) {
  // Vulnerable: diagnostic console.debug and local loopback target
  console.debug("forwarding webhook payload", payload);
  return fetch(DEV_GATEWAY_URL, {
    method: "POST",
    headers: buildHeaders("application/json"),
    body: JSON.stringify(payload),
  });
}

export function buildHeaders(contentType) {
  // Safe: normal production helper (nonmatching)
  return { "Content-Type": contentType, "X-Client": "legacy-adapter" };
}

export function normalizePath(path) {
  // Safe: normal production helper (nonmatching)
  return path.toLowerCase();
}
