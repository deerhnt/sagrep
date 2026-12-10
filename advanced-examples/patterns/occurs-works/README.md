# Copy-ready `occurs` quality gates

## Goal

This project collects 22 copy-ready `occurs` rules across Python, TypeScript/React,
PHP, and SCSS. Every rule targets standard library APIs, language syntax, or widely
used tool directives so each YAML file can be copied directly into a real repository
without renaming project-specific helpers.

Four aggregate patterns are demonstrated:

- **Debt ratchet (`gt: N`)**: cap suppressions or legacy directives at the current
  inventory (`# type: ignore`, `@ts-ignore`, `@phpstan-ignore`, `!important`, Sass `@import`).
- **Abuse threshold (`gte: N`)**: flag overuse once a pattern reaches a review trigger
  (`typing.cast`, `as any`, `useEffect`, hardcoded hex colors).
- **Singleton registration (`ne: 1`)**: require exactly one process- or app-wide setup
  (`logging.basicConfig`, `createRoot`, `new QueryClient`, `session_start`, `@layer` order).
- **Required safety / coverage / window (`eq: 0`, `lt: N`, `operator: or`)**: enforce
  mandatory hooks (`SIGTERM`, `session_regenerate_id`, `hash_equals`, `:focus-visible`,
  `prefers-reduced-motion`), multi-file `declare(strict_types=1);` coverage, and a
  1-4 `@font-face` performance window.

`occurs` aggregates matches across all selected files per rule. Scope each profile to
one service, package, or component bundle so unrelated apps do not share counts.

## Project layout

```text
.rules/
  python-quality-gates.yml
  typescript-react-gates.yml
  php-security-and-lifecycle.yml
  scss-design-system-gates.yml
source/
  bad/
    bad_worker.py
    bad_dashboard.tsx
    bad_auth_controller.php
    bad_token_verifier.php
    bad_design_system.scss
  good/
    good_worker.py
    good_dashboard.tsx
    good_auth_controller.php
    good_token_verifier.php
    good_design_system.scss
```

## Python (`python-quality-gates.yml`)

| Rule ID | `occurs` | Target | Real-world use |
| --- | --- | --- | --- |
| `python-type-ignore-ratchet` | `gt: 2` | `# type: ignore` | Stop type-suppression debt from growing during mypy/pyright rollout |
| `python-no-cover-ratchet` | `gt: 1` | `# pragma: no cover` | Cap test-coverage exclusions |
| `python-typing-cast-threshold` | `gte: 3` | `cast(...)` | Trigger type redesign when casts accumulate |
| `python-logging-basicconfig-singleton` | `ne: 1` | `logging.basicConfig(...)` | Prevent missing or conflicting global logging setup |
| `python-sigterm-handler-required` | `eq: 0` | `signal.signal(signal.SIGTERM, ...)` | Require graceful worker shutdown |

## TypeScript / React (`typescript-react-gates.yml`)

| Rule ID | `occurs` | Target | Real-world use |
| --- | --- | --- | --- |
| `ts-ignore-ratchet` | `gt: 1` | `@ts-ignore` | Prevent new `@ts-ignore` comments |
| `ts-as-any-threshold` | `gte: 3` | `as any` | Flag excessive type-safety escapes |
| `react-create-root-singleton` | `ne: 1` | `createRoot(...)` | Keep one React 18 root per app entry |
| `react-use-effect-threshold` | `gte: 4` | `useEffect(...)` | Detect effect-heavy feature modules |
| `react-query-client-singleton` | `ne: 1` | `new QueryClient(...)` | Avoid splitting TanStack Query cache state |

## PHP (`php-security-and-lifecycle.yml`)

| Rule ID | `occurs` | Target | Real-world use |
| --- | --- | --- | --- |
| `php-phpstan-ignore-ratchet` | `gt: 2` | `@phpstan-ignore*` | Ratchet PHPStan baseline suppressions |
| `php-session-start-singleton` | `ne: 1` | `session_start()` | Prevent duplicate session starts and header warnings |
| `php-session-regenerate-required` | `eq: 0` | `session_regenerate_id(...)` | Require session-fixation defense in auth flows |
| `php-hash-equals-required` | `eq: 0` | `hash_equals(...)` | Require constant-time token comparison |
| `php-strict-types-coverage` | `lt: 2` | `declare(strict_types=1);` | Detect missing strict-types declarations across a 2-file module |

## SCSS (`scss-design-system-gates.yml`)

| Rule ID | `occurs` | Target | Real-world use |
| --- | --- | --- | --- |
| `scss-important-ratchet` | `gt: 1` | `!important` | Prevent specificity escalation while keeping approved utility overrides |
| `scss-legacy-import-ratchet` | `gt: 1` | `@import "..."` | Ratchet deprecated Sass `@import` during `@use` migration |
| `scss-hardcoded-hex-threshold` | `gte: 5` | `#rgb` / `#rrggbb` | Enforce design-token variables once raw colors pile up |
| `scss-layer-order-singleton` | `ne: 1` | `@layer a, b, ...;` | Keep a single source of truth for CSS cascade layer order |
| `scss-focus-visible-required` | `eq: 0` | `:focus-visible` | Require keyboard focus styling |
| `scss-reduced-motion-required` | `eq: 0` | `prefers-reduced-motion` | Require motion-reduction support |
| `scss-font-face-window` | `eq: 0` or `gt: 4` | `@font-face {` | Require webfont definitions while capping payload bloat |

## Running the profiles

Bad profile:

```sh
sagrep --config advanced-examples/patterns/occurs-works/ --json
```

Expected: **50 findings in 4 files** (all 22 rules fire: 11 Python, 13 TypeScript/React,
8 PHP, 18 SCSS).

Passing profile:

```sh
sagrep --config advanced-examples/patterns/occurs-works/passing.json --json
```

Expected: **0 findings**. The passing fixtures intentionally retain allowed positive
counts (`# type: ignore` ×2, `@ts-ignore` ×1, `@phpstan-ignore` ×2, `!important` ×1,
`@import` ×1, `@font-face` ×2) to prove that ratchets and windows permit budgeted debt.