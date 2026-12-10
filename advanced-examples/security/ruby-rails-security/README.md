# Ruby on Rails Security

## Goal

Detect common Ruby on Rails security issues across controllers, views, and production configuration:

- dynamic code/command execution and unsafe deserialization (`eval`, `instance_eval`, `class_eval`, `send`/`public_send` with `params`, `system`, `exec`, `Marshal.load`, `YAML.load`);
- unrestricted mass assignment (`params.permit!`);
- disabled CSRF protection (`skip_before_action :verify_authenticity_token`) and TLS verification (`OpenSSL::SSL::VERIFY_NONE`);
- interpolated SQL queries (`where("...#{...}...")`), unescaped HTML output (`.html_safe`, `raw(...)`), and `config.force_ssl = false`;
- missing mandatory defenses (`protect_from_forgery`, `config.force_ssl = true`).

## Rules

| Rule ID | Engine | Severity | Check |
| --- | --- | --- | --- |
| `rails-no-code-command-exec` | AST (`Ruby`) | `error` | Prohibits `eval`, `instance_eval`, `class_eval`, `send`/`public_send` with `params`, `system`, `exec`, `Marshal.load`, `YAML.load` |
| `rails-no-mass-assignment-permit-all` | AST (`Ruby`) | `error` | Prohibits `params.permit!` |
| `rails-no-skip-csrf` | AST (`Ruby`) | `error` | Prohibits `skip_before_action :verify_authenticity_token` |
| `rails-no-openssl-verify-none` | AST (`Ruby`) | `error` | Prohibits `OpenSSL::SSL::VERIFY_NONE` |
| `rails-sql-interpolation` | Raw | `error` | Flags interpolated strings in `where`, `find_by_sql`, and `execute` |
| `rails-unsafe-html-output` | Raw | `warning` | Flags `.html_safe` and `raw(` in Ruby and ERB files |
| `rails-insecure-force-ssl` | Raw | `warning` | Flags `config.force_ssl = false` |
| `rails-require-protect-from-forgery` | Raw (`occurs: {eq: 0}`) | `error` | Requires `protect_from_forgery` |
| `rails-require-force-ssl-true` | Raw (`occurs: {eq: 0}`) | `warning` | Requires `config.force_ssl = true` |

Safe patterns (`User.where("active = ?", true)`, `YAML.safe_load`, auto-escaped `<%= @user.name %>`) confirm no false positives.

## Run

```sh
sagrep --config advanced-examples/security/ruby-rails-security/ --json
```

Expected: **15 findings** (`11 error`, `4 warning`) in 3 files, exit status `1`.
