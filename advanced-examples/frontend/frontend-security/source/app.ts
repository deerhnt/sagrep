// Vulnerable: plaintext non-localhost HTTP endpoint
const API_BASE = "http://api.example.com/v1";

// Safe: localhost development URL and HTTPS endpoint (nonmatching)
const LOCAL_URL = "http://localhost:3000/health";
const SECURE_URL = "https://cdn.example.com/app.js";

export function renderProfile(container: HTMLElement, bioHtml: string, displayName: string): void {
  // Vulnerable: DOM HTML injection sink
  container.innerHTML = bioHtml;

  // Safe: textContent assignment (nonmatching)
  const label = document.createElement("span");
  label.textContent = displayName;
  container.appendChild(label);
}

export function scheduleLegacyRefresh(expr: string): void {
  // Vulnerable: dynamic code evaluation via eval and string setTimeout
  eval(expr);
  setTimeout("location.reload()", 5000);

  // Safe: function callback timer (nonmatching)
  setTimeout(() => {
    console.info("refresh tick", API_BASE, LOCAL_URL, SECURE_URL);
  }, 1000);
}

export function syncSession(jwtToken: string, iframe: Window): void {
  // Vulnerable: persisting token in Web Storage
  localStorage.setItem("auth_token", jwtToken);

  // Safe: non-sensitive UI preference in Web Storage (nonmatching)
  localStorage.setItem("theme", "dark");

  // Vulnerable: wildcard postMessage targetOrigin
  iframe.postMessage({ type: "sync" }, "*");

  // Safe: explicit targetOrigin (nonmatching)
  iframe.postMessage({ type: "ping" }, "https://app.example.com");
}

// Vulnerable: message listener without origin verification
window.addEventListener("message", (event) => {
  console.info("received", event.data);
});

// Safe: message listener checking event.origin (nonmatching)
window.addEventListener("message", (event) => {
  if (event.origin !== "https://app.example.com") {
    return;
  }
  console.info("verified", event.data);
});
