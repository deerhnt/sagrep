# Practical sagrep projects

These projects are larger, narrative examples for advanced sagrep usage.
Each directory is a self-contained project with:

- a bad input and a passing profile;
- authored rules under `.rules/`;
- a detailed explanation of the rule design;
- commands that produce the documented OK/NG behavior; and
- an automated test in `tests/test_public_site_examples.py`.

## Patterns examples

| Project | Demonstrated feature |
| --- | --- |
| [size-guard](patterns/size-guard/) | AST span limits for Python, JavaScript, and PHP classes and methods |
| [required-comments](patterns/required-comments/) | Required file-level comments with aggregate `occurs: {eq: 0}` checks |
| [annotation-python](patterns/annotation-python/) | Python file-sync and archive library using Comment (`@require`/`@deny`/`@fire`/`@apply`/`@todo`) and YAML `dispatch` annotations |
| [occurs-works](patterns/occurs-works/) | Copy-ready `occurs` gates for Python, TypeScript/React, PHP, and SCSS (ratchets, singletons, required hooks, windows) |
| [todo-workflow](patterns/todo-workflow/) | Ticketed TODO raw rules combined with `@todo` review messages |

## Frontend examples

| Project | Demonstrated feature |
| --- | --- |
| [css-policy](frontend/css-policy/) | Inline style prohibition and lowercase HTML/stylesheet class naming |
| [tailwind-css](frontend/tailwind-css/) | Tailwind HTML allow-list, dense non-utility styles, and `@apply` layout example |
| [frontend-quality](frontend/frontend-quality/) | React/TSX, test-suite, and CSS/SCSS quality checks for one order screen |
| [frontend-security](frontend/frontend-security/) | Browser JS / TS security checks (DOM XSS, `eval`/string timers, `postMessage`, Web Storage tokens, plaintext HTTP, required CSP) |

## Quality examples

| Project | Demonstrated feature |
| --- | --- |
| [python-correctness](quality/python-correctness/) | Runtime and type-safety checks in a CSV importer |
| [java-lifecycle](quality/java-lifecycle/) | Spring-style service injection, failure, and executor lifecycle checks |
| [php-correctness](quality/php-correctness/) | PHP runtime and type-safety checks (`strict_types`, loose equality, `@`, empty `catch`, `global`, `extract`, non-strict `in_array`) |

## Security examples (`security/`)

Standalone single-source security projects demonstrating vulnerability detection, server hardening, and required defenses (`occurs: {eq: 0}`):

| Project | Domain | Demonstrated checks |
| --- | --- | --- |
| [php-web-security](security/php-web-security/) | PHP Web (OWASP) | `eval`, `unserialize`, shell exec, dynamic include, SQL interpolation, unescaped `echo`, weak hashes, required `htmlspecialchars`/`password_hash` |
| [nginx-hardening](security/nginx-hardening/) | Nginx (`*.conf`) | `autoindex on`, legacy TLS, `server_tokens on`, wildcard CORS, required HSTS/nosniff/CSP/`server_tokens off` |
| [apache-hardening](security/apache-hardening/) | Apache (`*.conf`, `.htaccess`) | `Options +Indexes`, `TraceEnable On`, `ServerTokens`/`ServerSignature`, `AllowOverride All`, legacy `SSLProtocol`, required hardening headers |
| [server-js-ts-security](security/server-js-ts-security/) | Node.js / Express | `eval`, `new Function`, `child_process.exec`, template-literal SQL, `jwt.decode`, cookie/TLS/CORS flags, required `helmet()` |
| [python-web-security](security/python-web-security/) | Python Web (Flask / FastAPI) | f-string SQL, SSTI, `shell=True`, `verify=False`, `debug=True`, `mark_safe`, unsafe `yaml.load`, wildcard CORS, required security headers |
| [ruby-rails-security](security/ruby-rails-security/) | Ruby on Rails | Code/command exec, `params.permit!`, CSRF skip, `VERIFY_NONE`, SQL interpolation, `.html_safe`/`raw()`, `force_ssl = false`, required defenses |
| [debug-env-exposure](security/debug-env-exposure/) | Cross-cutting | Python/JS/TS/PHP debug statements, debug flags, local URLs & diagnostic endpoints, auth bypass flags, required production env guard |

Run a security example:

```sh
sagrep --config advanced-examples/security/php-web-security/ --json
```

Run a bad example:

```sh
sagrep --config advanced-examples/patterns/size-guard/ --json
```

Run its passing profile:

```sh
sagrep --config advanced-examples/patterns/size-guard/passing.json --json
```

The sample directories are intentionally separate from the package's basic
examples. They demonstrate production-like patterns in runnable projects.

