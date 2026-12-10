# Server-Side JS / TS Security (Node.js / Express)

## Goal

Detect server-side Node.js and Express security issues without mixing browser DOM rules:

- dynamic code evaluation (`eval`, `new Function`);
- OS command injection (`child_process.exec`);
- template-literal SQL injection (`db.query(\`...${...}\`)`);
- unverified JWT decoding (`jwt.decode`);
- insecure cookie, TLS, and CORS settings;
- missing `helmet()` middleware registration.

## Rules

| Rule ID | Engine | Severity | Check |
| --- | --- | --- | --- |
| `server-js-no-eval` | AST (`TypeScript`, `JavaScript`) | `error` | Prohibits `eval(...)` (`-ts` / `-js`) |
| `server-js-no-new-function` | AST (`TypeScript`, `JavaScript`) | `error` | Prohibits `new Function(...)` (`-ts` / `-js`) |
| `server-js-no-child-process-exec` | AST (`TypeScript`, `JavaScript`) | `error` | Prohibits `child_process.exec(...)` (`-ts` / `-js`) |
| `server-js-template-sql` | AST (`TypeScript`, `JavaScript`) | `error` | Prohibits `$DB.query(...)` with interpolated template literals (`-ts` / `-js`) |
| `server-js-unverified-jwt-decode` | AST (`TypeScript`, `JavaScript`) | `error` | Prohibits `jwt.decode(...)` (`-ts` / `-js`) |
| `server-js-cookie-httponly-false` | Raw | `error` | Flags `httpOnly: false` |
| `server-js-cookie-secure-false` | Raw | `warning` | Flags `secure: false` |
| `server-js-tls-reject-unauthorized-false` | Raw | `error` | Flags `rejectUnauthorized: false` |
| `server-js-wildcard-cors` | Raw | `warning` | Flags `origin: "*"` |
| `server-js-require-helmet` | Raw (`occurs: {eq: 0}`) | `warning` | Requires `helmet()` middleware registration |

Safe code in `source/server.ts` (parameterized `db.query`, static template literal `db.query(\`SELECT 1\`)`, `jwt.verify`, `httpOnly: true, secure: true`, `rejectUnauthorized: true`) confirms no false positives.

## Run

```sh
sagrep --config advanced-examples/security/server-js-ts-security/ --json
```

Expected: **19 findings** (`14 error`, `5 warning`) in 2 files (`source/server.ts`, `source/legacy_worker.js`), exit status `1`.
