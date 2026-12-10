# Frontend JS / TS Security (DOM & Web APIs)

## Goal

Detect browser-side JavaScript and TypeScript security issues across DOM rendering, cross-origin messaging, Web Storage, and transport security:

- dynamic code evaluation (`eval`, `new Function`, string-argument `setTimeout`/`setInterval`);
- DOM HTML injection sinks (`innerHTML`, `outerHTML`, `document.write`, `insertAdjacentHTML`);
- wildcard `postMessage(..., "*")` and `message` listeners without `event.origin` checks;
- authentication tokens stored in `localStorage` or `sessionStorage`;
- plaintext non-localhost `http://` URLs;
- missing `Content-Security-Policy` declaration.

## Rules

| Rule ID | Engine | Severity | Check |
| --- | --- | --- | --- |
| `frontend-js-no-code-eval` | AST (`TypeScript`, `JavaScript`) | `error` | Prohibits `eval()`, `new Function()`, and string-argument `setTimeout`/`setInterval` (`-ts` / `-js`) |
| `frontend-js-dom-xss` | AST (`TypeScript`, `JavaScript`) | `error` | Prohibits `innerHTML`, `outerHTML`, `document.write`, and `insertAdjacentHTML` (`-ts` / `-js`) |
| `frontend-js-wildcard-postmessage` | AST (`TypeScript`, `JavaScript`) | `warning` | Flags `postMessage(..., "*")` (`-ts` / `-js`) |
| `frontend-js-unchecked-message-origin` | AST (`TypeScript`, `JavaScript`) | `warning` | Flags `addEventListener("message", ...)` handlers that do not check `.origin` (`-ts` / `-js`) |
| `frontend-js-web-storage-token` | AST (`TypeScript`, `JavaScript`) | `warning` | Flags `localStorage.setItem` / `sessionStorage.setItem` for keys matching `auth`/`token`/`jwt` (`-ts` / `-js`) |
| `frontend-js-plaintext-http` | Raw | `warning` | Flags `http://` URLs excluding `localhost` and `127.0.0.1` |
| `frontend-js-require-csp` | Raw (`occurs: {eq: 0}`) | `warning` | Requires a `Content-Security-Policy` declaration |

Safe patterns in `source/app.ts` (`textContent`, callback `setTimeout`, `localStorage.setItem("theme", ...)`, explicit `postMessage` origin, origin-checked `message` listener, `http://localhost:3000`, `https://...`) confirm no false positives.

## Run

```sh
sagrep --config advanced-examples/frontend/frontend-security/ --json
```

Expected: **19 findings** (`9 error`, `10 warning`) in 3 files (`source/app.ts`, `source/legacy_widget.js`, `source/index.html`), exit status `1`.
