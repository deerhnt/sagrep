# Practical Rule Recipes

Production-tested patterns distilled from `advanced-examples/`. Use these recipes alongside the
syntax references in [AST rules](rules-ast.md), [Raw rules](rules-raw.md), [YAML
extensions](yaml-extensions.md), and [Annotations](annotations.md).

## `occurs` quality gates

`occurs` aggregates matches per `rule_id` across all selected files. Scope each profile to one
service, package, or component bundle so unrelated apps do not share counts.

| Gate pattern | `occurs` | Purpose | Examples |
| --- | --- | --- | --- |
| Debt ratchet | `gt: N` | Cap legacy suppressions or overrides at current inventory | `# type: ignore`, `@ts-ignore`, `@phpstan-ignore`, `!important`, Sass `@import` |
| Abuse threshold | `gte: N` | Trigger review when an escape hatch accumulates | `typing.cast`, `as any`, `useEffect`, hardcoded hex colors |
| Singleton registration | `ne: 1` | Require exactly one app- or process-wide setup | `logging.basicConfig`, `createRoot`, `new QueryClient`, `session_start`, `@layer` order |
| Required safety / coverage | `eq: 0` / `lt: N` | Enforce mandatory hooks or multi-file declarations | `signal.SIGTERM`, `hash_equals`, `:focus-visible`, `declare(strict_types=1);` |
| Performance window | `operator: or` (`eq: 0` + `gt: N`) | Require at least one definition while capping upper bound | `@font-face` count between 1 and 4 |

```yaml
# Debt ratchet: allow up to 2 existing suppressions, fail on the 3rd
id: python-type-ignore-ratchet
engine: raw
severity: warning
message: "More than two `# type: ignore` suppressions remain. Fix one before adding another."
files: ['source/**/*.py']
regex: '#\s*type:\s*ignore\b'
occurs:
  gt: 2
---
# Singleton registration: require exactly one root setup
id: react-create-root-singleton
language: Tsx
severity: error
message: "Call createRoot() exactly once in the application entry."
rule:
  pattern: createRoot($$$ARGS)
occurs:
  ne: 1
---
# Window: require 1..4 occurrences
id: scss-font-face-window
engine: raw
severity: warning
message: "Keep `@font-face` declarations between 1 and 4."
files: ['source/**/*.scss']
regex: '(?m)^\s*@font-face\s*\{'
occurs:
  eq: 0
  gt: 4
  operator: or
```

When validating ratchets or windows, test a passing fixture that retains an allowed positive count
(for example, 2 matches for `gt: 2` or 2 `@font-face` blocks for a 1–4 window), not only 0 matches.

## AST + `regex` size guards

To limit method or class length without matching comments or string literals, select the structural
node with `kind` (plus `inside` to restrict to class methods) and count line breaks with native AST
`regex`. `N` line breaks equals at least `N + 1` physical lines:

```yaml
id: size-guard-long-method-py
language: Python
severity: warning
message: Method spans at least 12 lines. Extract focused collaborators.
rule:
  all:
    - kind: function_definition
    - inside:
        kind: class_definition
        stopBy: end
  regex: '(?:[^\r\n]*(?:\r?\n)){11,}'
---
id: size-guard-fat-controller-py
language: Python
severity: warning
message: Class spans at least 28 lines. Split this controller by use case.
rule:
  kind: class_definition
  regex: '(?:[^\r\n]*(?:\r?\n)){27,}'
```

Tuning guidelines:

1. Start at `severity: warning` and inspect real findings before tightening.
2. Exclude generated files or framework adapters via `files` or `ignores`.
3. Adjust thresholds based on review friction rather than an abstract line number.

## Choosing AST vs. Raw in practice

Prefer AST rules for structural code patterns (function calls, control flow, exception blocks,
instantiations) because comments and strings never trigger false positives. Choose `engine: raw`
even on source files when the requirement targets text that AST rules cannot express cleanly:

- **Comments and file headers:** Required top-level `# Owner:` / `// Owner:` headers, or comment
  conventions such as ticketed `TODO(PROJ-123):` markers.
- **Suppression directives:** `# type: ignore`, `# pragma: no cover`, `@ts-ignore`,
  `@phpstan-ignore`.
- **HTML/JSX attribute omissions:** Missing `alt` on `<img>` or missing `rel` on
  `target="_blank"` links.
- **Line-oriented or stylesheet rules:** CSS/SCSS naming, `!important`, hardcoded hex colors,
  `@layer`, `@font-face`, and Tailwind utility allow-lists.

## Raw rule regex idioms

Ordinary Raw rules use Python's `regex` package. Always single-quote backslash-heavy expressions in
YAML, and remember that top-level `regex` runs both a raw-literal search and a regex search (escaped
or anchored patterns normally have zero raw-literal hits).

### Negative lookahead for missing requirements

```yaml
# Ticketed TODO: flag bare TODO: without (PROJ-123)
id: todo-requires-ticket
engine: raw
severity: warning
message: Add a tracked issue such as `TODO(PROJ-123):`.
files: ['source/**/*.py', 'source/**/*.js', 'source/**/*.php']
regex: '\bTODO(?!\([A-Z]+-\d+\))\s*:'
---
# JSX/HTML: flag <img> missing an alt attribute
id: react-require-img-alt
engine: raw
severity: error
message: Every `<img>` element must include an `alt` attribute.
files: ['source/**/*.tsx']
regex: '<img\b(?![^>]*\balt\s*=)[^>]*>'
---
# Python: flag `Any` outside import lines
id: python-explicit-any
engine: raw
severity: warning
message: Avoid `Any` in production type annotations.
files: ['source/**/*.py']
regex: '(?m)^(?!\s*from\b).*\bAny\b'
```

### File-top anchors with shebang or opening tag

```yaml
# Python: allow optional shebang before `# Owner:`
id: required-owner-py
engine: raw
severity: error
message: Python file is missing a top-level `# Owner:` comment.
files: ['source/**/*.py']
regex: '^(?:#![^\r\n]*\r?\n)?\s*#\s*Owner:\s*\S+'
occurs:
  eq: 0
---
# PHP: require `// Owner:` immediately after `<?php`
id: required-owner-php
engine: raw
severity: error
message: PHP file is missing a top-level `// Owner:` comment.
files: ['source/**/*.php']
regex: '^<\?php[ \t]*\r?\n\s*//\s*Owner:\s*\S+'
occurs:
  eq: 0
```

### Multi-line block density checks

Use `(?ms)` with a lookahead repetition to detect blocks exceeding a property or declaration count:

```yaml
# Flag non-utility CSS classes with 3 or more common style declarations
id: dense-custom-css-class
engine: raw
severity: warning
message: Split dense custom CSS classes or prefer focused utilities.
files: ['source/**/*.css']
regex: '(?ms)^[ \t]*\.[a-z][\w-]*[^{]*\{(?=(?:[^}]*(?:^|;)[ \t]*(?:color|background(?:-color)?|margin(?:-[a-z]+)?|padding(?:-[a-z]+)?|display|position)\s*:){3,})[^}]*\}'
```

## Common components with per-module `dispatch`

Keep reusable AST safety checks as `component: true` rules in Common `.rules/`, then wire them per
module in a source-local `source/.rules/dispatch.yml` by switching `base` per target file and
combining `apply` with syntax-aware dynamic directives (`deny`, `fire`, `require`):

Common `.rules/python-safety-components.yml`:

```yaml
id: py-no-shell-true
component: true
language: Python
severity: error
message: Avoid shell=True in subprocess calls.
rule:
  pattern: subprocess.$FN($$$ARGS, shell=True)
---
id: py-no-eval-exec
component: true
language: Python
severity: error
message: Avoid eval() and exec() on dynamic input.
rule:
  any:
    - pattern: eval($$$ARGS)
    - pattern: exec($$$ARGS)
```

Scan `source/.rules/dispatch.yml`:

```yaml
base:
  language: Python
  files: [./archive/extractor.py]
---
dispatch:
  items:
    - apply: py-no-shell-true
    - deny(error): extractall(
    - fire(warning): pickle.loads
    - deny(error): /os\.system\s*\(/
---
base:
  language: Python
  files: [./config/loader.py]
---
dispatch:
  items:
    - apply: py-no-eval-exec
    - deny(error): /yaml\.load\s*\([^,)]+\)/
    - deny(error): /hashlib\.(?:md5|sha1)\s*\(/
---
base:
  language: Python
  files: [./sync/http_client.py, ./sync/file_writer.py]
---
dispatch:
  items:
    - require(error, <2): encoding=
    - deny(warning): /http:\/\/(?!localhost)/
```

This layout keeps structural AST rules centralized and inactive until opted in, while allowing each
module to enforce its own security and policy checks without scattering comments in source files.
