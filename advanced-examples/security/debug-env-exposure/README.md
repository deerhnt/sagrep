# Debug & Environment Exposure (Cross-Cutting)

## Goal

Catch leftover debug/test statements, debug flags, local URLs, diagnostic endpoints, and auth bypass toggles before production release across Python, TypeScript/JavaScript, PHP, and configuration files.

## Rules

| Rule ID | Engine | Severity | Check |
| --- | --- | --- | --- |
| `debug-py-debugger` | AST (`Python`) | `error` | Prohibits `breakpoint()` and `pdb.set_trace()` |
| `debug-py-app-debug` | AST (`Python`) | `warning` | Flags `app.run(..., debug=True)` |
| `debug-js-debugger` | AST (`JavaScript`, `TypeScript`) | `error` | Prohibits `debugger` statements (`-js` / `-ts`) |
| `debug-js-console-debug` | AST (`JavaScript`, `TypeScript`) | `warning` | Flags `console.debug(...)` (`-js` / `-ts`) |
| `debug-php-phpinfo` | AST (`Php`) | `error` | Prohibits `phpinfo()` |
| `debug-php-dump` | AST (`Php`) | `warning` | Flags `var_dump(...)` and `print_r(...)` |
| `debug-config-flags` | Raw | `error` | Flags `DEBUG=True`, `APP_DEBUG=true`, `NODE_ENV=development`, `display_errors = On` |
| `debug-local-urls-and-endpoints` | Raw | `warning` | Flags `http://localhost`, `http://127.0.0.1`, `0.0.0.0`, `/__debug__/`, `/debug/`, `/graphiql`, `/swagger` |
| `debug-auth-bypass` | Raw | `error` | Flags `bypass_auth` and `disable_auth` |
| `debug-require-prod-env` | Raw (`occurs: {eq: 0}`) | `warning` | Requires `APP_ENV=production` or `NODE_ENV=production` |

## Run

```sh
sagrep --config advanced-examples/security/debug-env-exposure/ --json
```

Expected: **45 findings** (`20 error`, `25 warning`) in 7 files, exit status `1`.
