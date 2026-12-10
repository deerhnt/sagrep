# Frontend quality policy

## Goal

This project provides 15 copy-ready rules for a React/TypeScript/CSS/SCSS
frontend, split by concern:

- `.rules/react-tsx-rules.yml`: React 18 migration, async `useEffect` bugs, XSS
  prevention, stable list keys, and accessibility.
- `.rules/test-suite-rules.yml`: CI-safe Jest/Vitest suites (no `.only`/`fit`,
  no raw `setTimeout`, and a skipped-test ratchet).
- `.rules/stylesheet-rules.yml`: predictable CSS/SCSS specificity, animation
  performance, layering discipline, and keyboard focus preservation.

## Project layout

```text
.rules/
  react-tsx-rules.yml
  test-suite-rules.yml
  stylesheet-rules.yml
source/
  bad/
    bad_order_screen.tsx
    bad_order_screen.test.ts
    bad_order_screen.css
    bad_order_screen.scss
  good/
    good_order_screen.tsx
    good_order_screen.test.ts
    good_order_screen.css
    good_order_screen.scss
```

## React / TSX rules (`react-tsx-rules.yml`)

| Rule ID | Engine | What it catches |
| --- | --- | --- |
| `frontend-quality-react-no-reactdom-render` | TSX AST | Obsolete `ReactDOM.render(...)` |
| `frontend-quality-react-no-async-use-effect` | TSX AST | `useEffect(async () => ...)` returning a Promise instead of cleanup |
| `frontend-quality-react-no-dangerously-set-inner-html` | Raw | `dangerouslySetInnerHTML` XSS surface |
| `frontend-quality-react-no-index-key` | Raw | `key={index}` / `key={idx}` / `key={i}` |
| `frontend-quality-react-no-unsafe-target-blank` | Raw | `target="_blank"` without `rel` |
| `frontend-quality-react-require-img-alt` | Raw | `<img>` missing `alt` |

## Test suite rules (`test-suite-rules.yml`)

| Rule ID | Engine | What it catches |
| --- | --- | --- |
| `frontend-quality-test-no-only` | TypeScript AST | `describe.only` / `it.only` / `test.only` |
| `frontend-quality-test-no-focused-alias` | TypeScript AST | `fit(...)` / `fdescribe(...)` |
| `frontend-quality-test-no-set-timeout` | TypeScript AST | Raw `setTimeout(...)` causing flaky tests |
| `frontend-quality-test-skip-ratchet` | TypeScript AST (`occurs: gt 1`) | Skipped tests exceeding the 1-skip allowance |

## Stylesheet rules (`stylesheet-rules.yml`)

| Rule ID | Engine | What it catches |
| --- | --- | --- |
| `frontend-quality-css-no-important` | Raw | `!important` overrides |
| `frontend-quality-css-no-transition-all` | Raw | `transition: all` |
| `frontend-quality-css-no-outline-none` | Raw | `outline: none` / `outline: 0` |
| `frontend-quality-css-no-extreme-z-index` | Raw | 4-digit `z-index` literals (`1000+`) |
| `frontend-quality-css-no-id-selector` | Raw | ID selectors (`#id {`) inflating specificity |

## Results

Bad profile:

```sh
sagrep --config advanced-examples/frontend/frontend-quality/ --json
```

Expected: **16 findings in 4 files** (all 15 rules fire; `frontend-quality-test-skip-ratchet`
reports both skipped tests once the count exceeds 1).

Passing profile:

```sh
sagrep --config advanced-examples/frontend/frontend-quality/passing.json --json
```

Expected: **0 findings**. The passing test file keeps one tracked `it.skip(...)`
to demonstrate that the ratchet permits budgeted skips while blocking growth.