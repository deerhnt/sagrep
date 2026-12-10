# PHP Web Security (OWASP)

## Goal

Detect common PHP web application vulnerabilities and missing defenses in a single scan:

- remote code execution (`eval`, OS shell execution, dynamic request-driven `include`/`require`);
- unsafe deserialization (`unserialize`);
- weak password/digest hashing (`md5`, `sha1`);
- SQL variable interpolation and unescaped request output (`echo $_GET[...]`);
- missing mandatory defenses (`htmlspecialchars()`, `password_hash()`).

## Rules

| Rule ID | Engine | Severity | Check |
| --- | --- | --- | --- |
| `php-no-eval` | AST (`Php`) | `error` | Prohibits `eval(...)` |
| `php-no-unserialize` | AST (`Php`) | `error` | Prohibits `unserialize(...)` |
| `php-no-shell-exec` | AST (`Php`) | `error` | Prohibits `exec`, `shell_exec`, `system`, `passthru` |
| `php-weak-hash` | AST (`Php`) | `warning` | Flags `md5(...)` and `sha1(...)` |
| `php-dynamic-include` | AST (`Php`) | `error` | Prohibits `include`/`require` using `$_GET`, `$_POST`, or `$_REQUEST` |
| `php-sql-interpolation` | Raw | `error` | Flags `$var` interpolation inside `->query("...")` |
| `php-unescaped-echo` | Raw | `error` | Flags direct `echo $_GET[...]` / `$_POST[...]` / `$_REQUEST[...]` |
| `php-require-htmlspecialchars` | Raw (`occurs: {eq: 0}`) | `warning` | Requires `htmlspecialchars(` in the scanned PHP sources |
| `php-require-password-hash` | Raw (`occurs: {eq: 0}`) | `error` | Requires `password_hash(` in the scanned PHP sources |

Safe patterns in `source/app.php` (prepared statements, `hash('sha256', ...)`, static `require_once`, static `echo`, and commented `eval`) are included to confirm no false positives.

## Run

```sh
sagrep --config advanced-examples/security/php-web-security/ --json
```

Expected: **14 findings** (`11 error`, `3 warning`) in 1 file, exit status `1`.
