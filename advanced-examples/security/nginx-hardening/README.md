# Nginx Hardening

## Goal

Audit production Nginx reverse-proxy and HTTPS configurations for prohibited directives and missing hardening headers.

## Rules

| Rule ID | Engine | Severity | Check |
| --- | --- | --- | --- |
| `nginx-no-autoindex` | Raw | `warning` | Prohibits `autoindex on;` |
| `nginx-no-legacy-tls` | Raw | `error` | Prohibits `TLSv1` and `TLSv1.1` in `ssl_protocols` |
| `nginx-no-server-tokens-on` | Raw | `warning` | Prohibits `server_tokens on;` |
| `nginx-no-wildcard-cors` | Raw | `warning` | Prohibits `add_header Access-Control-Allow-Origin *` |
| `nginx-require-server-tokens-off` | Raw (`occurs: {eq: 0}`) | `warning` | Requires `server_tokens off;` |
| `nginx-require-hsts` | Raw (`occurs: {eq: 0}`) | `error` | Requires `Strict-Transport-Security` |
| `nginx-require-nosniff` | Raw (`occurs: {eq: 0}`) | `warning` | Requires `X-Content-Type-Options "nosniff"` |
| `nginx-require-csp` | Raw (`occurs: {eq: 0}`) | `warning` | Requires `Content-Security-Policy` |

Safe directives in `source/site.conf` (`autoindex off;`, `ssl_protocols TLSv1.2 TLSv1.3;`, explicit CORS origin) confirm no false positives.

## Run

```sh
sagrep --config advanced-examples/security/nginx-hardening/ --json
```

Expected: **11 findings** (`3 error`, `8 warning`) in 1 file, exit status `1`.
