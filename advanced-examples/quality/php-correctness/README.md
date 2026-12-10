# PHP correctness policy

## Goal

This project demonstrates PHP-specific runtime and type-safety problems in an
invoice batch processor (strictly PHP language semantics — no SQL or web/HTML
rules):

- missing `declare(strict_types=1);`;
- loose equality (`==` / `!=`) triggering PHP type juggling;
- error suppression with `@`;
- a swallowed exception in an empty `catch` block;
- hidden shared state via `global`;
- dynamic symbol-table injection via `extract()`;
- non-strict 2-argument `in_array($needle, $haystack)`.

## Rules

| Rule ID | Route | Severity | Check |
| --- | --- | --- | --- |
| `php-correctness-strict-types-required` | Raw (`occurs: {eq: 0}`) | `error` | Requires `declare(strict_types=1);` |
| `php-correctness-loose-equality` | PHP AST | `error` | Prohibits `$LEFT == $RIGHT` and `$LEFT != $RIGHT` |
| `php-correctness-error-suppression` | PHP AST | `error` | Prohibits `@` (`error_suppression_expression`) |
| `php-correctness-empty-catch` | Raw | `error` | Prohibits empty `catch (...) {}` blocks |
| `php-correctness-global-keyword` | PHP AST | `warning` | Flags `global` declarations |
| `php-correctness-extract-call` | PHP AST | `error` | Prohibits `extract(...)` |
| `php-correctness-in-array-non-strict` | PHP AST | `warning` | Flags 2-argument `in_array($NEEDLE, $HAYSTACK)` without strict `true` |

## Bad case

`bad_invoice_processor.php` omits `strict_types`, suppresses file-read warnings
with `@`, compares with `==`, discards `JsonException`, mutates/reads global
state with `global`, unpacks untrusted keys with `extract()`, and checks
statuses with non-strict `in_array()`.

Run:

```sh
sagrep --config advanced-examples/quality/php-correctness/ --json
```

Expected: **7 findings** (`5 error`, `2 warning`) in 1 file, exit status `1`.

## Good case

`good_invoice_processor.php` declares `strict_types=1`, injects currency rates
via constructor, checks readability and `=== false`, rethrows `JsonException`
with context, accesses array keys explicitly, and passes `true` to `in_array()`.

Run:

```sh
sagrep --config advanced-examples/quality/php-correctness/passing.json --json
```

Expected: **0 findings**, exit status `0`.
