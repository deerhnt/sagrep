# Apache Hardening

## Goal

Audit production Apache HTTP Server (`httpd.conf` / VirtualHost / `.htaccess`) configurations for prohibited directives and missing hardening headers.

## Rules

| Rule ID | Engine | Severity | Check |
| --- | --- | --- | --- |
| `apache-no-indexes` | Raw | `warning` | Prohibits `Indexes` / `+Indexes` in `Options` (allows `-Indexes`) |
| `apache-no-trace-enable` | Raw | `error` | Prohibits `TraceEnable On` |
| `apache-no-server-tokens-verbose` | Raw | `warning` | Prohibits `ServerTokens Full` and `ServerTokens OS` |
| `apache-no-server-signature-on` | Raw | `warning` | Prohibits `ServerSignature On` |
| `apache-no-allow-override-all` | Raw | `warning` | Prohibits `AllowOverride All` |
| `apache-no-legacy-tls` | Raw | `error` | Prohibits enabled `SSLv3`, `TLSv1`, and `TLSv1.1` in `SSLProtocol` (allows `-SSLv3 -TLSv1 -TLSv1.1`) |
| `apache-require-server-tokens-prod` | Raw (`occurs: {eq: 0}`) | `warning` | Requires `ServerTokens Prod` |
| `apache-require-server-signature-off` | Raw (`occurs: {eq: 0}`) | `warning` | Requires `ServerSignature Off` |
| `apache-require-hsts` | Raw (`occurs: {eq: 0}`) | `error` | Requires `Header always set Strict-Transport-Security` |
| `apache-require-nosniff` | Raw (`occurs: {eq: 0}`) | `warning` | Requires `Header always set X-Content-Type-Options "nosniff"` |

Safe directives in `source/httpd.conf` (`Options -Indexes +FollowSymLinks`, `SSLProtocol all -SSLv3 -TLSv1 -TLSv1.1`) confirm no false positives.

## Run

```sh
sagrep --config advanced-examples/security/apache-hardening/ --json
```

Expected: **13 findings** (`4 error`, `9 warning`) in 2 files (`source/httpd.conf`, `source/.htaccess`), exit status `1`.
