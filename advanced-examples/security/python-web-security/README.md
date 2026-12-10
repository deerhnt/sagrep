# Python Web Security (Flask / FastAPI)

## Goal

Detect common Python web API vulnerabilities using ordinary AST and Raw rules:

- f-string SQL injection (`cursor.execute(f"...")`);
- server-side template injection (`render_template_string`);
- command injection (`subprocess.*(..., shell=True)`);
- disabled TLS verification (`requests.*(..., verify=False)`);
- production debug mode (`app.run(..., debug=True)`) and unsafe HTML marking (`mark_safe`);
- unsafe `yaml.load()` without `SafeLoader` and wildcard CORS;
- missing security response headers.

## Rules

| Rule ID | Engine | Severity | Check |
| --- | --- | --- | --- |
| `python-web-fstring-sql` | AST (`Python`) | `error` | Prohibits interpolated f-strings in `cursor.execute(...)` |
| `python-web-no-render-template-string` | AST (`Python`) | `error` | Prohibits `render_template_string(...)` |
| `python-web-subprocess-shell-true` | AST (`Python`) | `error` | Prohibits `subprocess.*(..., shell=True)` |
| `python-web-requests-verify-false` | AST (`Python`) | `error` | Prohibits `requests.*(..., verify=False)` |
| `python-web-debug-mode` | AST (`Python`) | `warning` | Flags `app.run(..., debug=True)` |
| `python-web-mark-safe` | AST (`Python`) | `warning` | Flags `mark_safe(...)` |
| `python-web-unsafe-yaml-load` | Raw | `error` | Flags `yaml.load(` without `SafeLoader` |
| `python-web-wildcard-cors` | Raw | `warning` | Flags `allow_origins=["*"]` or unrestricted `CORS(app)` |
| `python-web-require-security-headers` | Raw (`occurs: {eq: 0}`) | `warning` | Requires `Strict-Transport-Security` header configuration |

Safe patterns in `source/app.py` (parameterized `cursor.execute`, `shell=False`, `verify=True`, `yaml.SafeLoader`) confirm no false positives.

## Run

```sh
sagrep --config advanced-examples/security/python-web-security/ --json
```

Expected: **14 findings** (`9 error`, `5 warning`) in 2 files (`source/app.py`, `source/fastapi_app.py`), exit status `1`.
