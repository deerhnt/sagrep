const LEGACY_TRACKER_URL = "http://legacy-api.example.com/events";

export function mountLegacyBanner(host, htmlSnippet, token, widgetId) {
  // Vulnerable: DOM XSS sinks in JS (document.write, outerHTML, insertAdjacentHTML)
  document.write('<div class="banner">' + htmlSnippet + "</div>");
  host.outerHTML = '<section class="legacy">' + htmlSnippet + "</section>";
  host.insertAdjacentHTML("beforeend", htmlSnippet);

  // Vulnerable: dynamic code evaluation from URL query and string setInterval
  const expr = new URLSearchParams(window.location.search).get("calc") || "0";
  const runner = new Function("ctx", "return " + expr);
  setInterval("window.refreshWidget('" + widgetId + "')", 10000);

  // Vulnerable: persisting JWT in sessionStorage and leaking over wildcard postMessage
  sessionStorage.setItem("session_jwt", token);
  window.parent.postMessage({ type: "auth", token }, "*");

  // Vulnerable: message listener without origin verification writing directly to innerHTML
  window.addEventListener("message", (event) => {
    host.innerHTML = event.data.html;
  });

  // Vulnerable: sending token over plaintext HTTP
  fetch(LEGACY_TRACKER_URL + "?token=" + encodeURIComponent(token));

  // Safe: non-sensitive storage key and callback timer (nonmatching)
  sessionStorage.setItem("locale", "en-US");
  setInterval(() => runner({ id: widgetId }), 10000);
}
