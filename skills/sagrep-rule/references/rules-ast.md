# AST Rules

Authored AST rules live in `.rules/*.yml` and compile to native `ast-grep` YAML under `.gen/`.
Pure `ast-grep` rule syntax (`pattern`, `kind`, `regex`, relational/composite rules) is covered in
[ast-grep rules](ast-grep-rules.md); this page focuses on writing and operating AST rules in
`sagrep`.

## Rule shape and key points

```yaml
id: no-print
language: Python
severity: warning
message: Replace debug output.
files: [source/*.py]
rule:
  pattern: print($A)
```

| Field | Role |
| --- | --- |
| `id` | Globally unique across all selected rule files (checked before `--rule-filter`). |
| `language` | Tree-sitter grammar (`Python`, `JavaScript`, `TypeScript`, `Tsx`, `Php`, `Java`, ...); `files` alone does not pick one. |
| `severity` | `error`, `warning`, `info`, or `hint`; only `error` exits `1`. |
| `message` | Review or fix guidance. |
| `files` / `ignores` | Scope filters; see [YAML extensions](yaml-extensions.md) for path bases. |
| `rule` | Native `ast-grep` condition (`constraints` is a sibling of `rule`). |

Key points for `sagrep` AST rules:

- **Default engine:** `engine: ast` is optional. Do not mix `rule` with top-level Raw `pattern` or
  `regex`.
- **Key placement:** Native `ast-grep` keys stay under `rule` (with `constraints` as a sibling);
  `sagrep` extensions (`base`, `languages`, `file_extensions`, `occurs`, `component`) stay at the
  document or rule top level.
- **Structure, not text:** Comments and string literals never match AST `pattern` rules. Do not
  translate a text regex into an AST pattern by adding `$` variables.
- **Prototype first:** Verify a structural pattern on a real file with
  `sagrep --run --pattern='print($A)' source/app.py --json` before saving it under `.rules/`.
- **Share defaults per file:** Separate multiple rules with `---` and use a `base` document for
  shared `language`/`languages`, `files`, and `file_extensions` (see [YAML
  extensions](yaml-extensions.md)).

## Common AST rule examples

### 1. Multiple rules sharing `base` defaults

```yaml
base:
  language: Python
  files: [source/**/*.py]
---
id: no-debug-print
severity: warning
message: Remove debug print calls.
rule:
  pattern: print($$$ARGS)
---
id: no-eval-or-exec
severity: error
message: Avoid dynamic code execution with eval() or exec().
rule:
  any:
    - pattern: eval($$$ARGS)
    - pattern: exec($$$ARGS)
```

### 2. Filter captured arguments with `constraints`

```yaml
id: no-dynamic-eval
language: Python
severity: error
message: Do not pass non-literal expressions to eval().
files: [source/**/*.py]
rule:
  pattern: eval($EXPR)
constraints:
  EXPR:
    not:
      kind: string
```

`eval(user_input)` matches; `eval("1 + 1")` does not. `constraints` keys omit `$`.

### 3. Restrict by enclosing context (`inside` + `stopBy: end`)

```yaml
id: no-top-level-print
language: Python
severity: warning
message: Avoid print() calls outside functions.
files: [source/**/*.py]
rule:
  all:
    - pattern: print($$$ARGS)
    - not:
        inside:
          kind: function_definition
          stopBy: end
```

```yaml
id: no-async-use-effect
language: Tsx
severity: error
message: Do not pass an async callback directly to useEffect().
files: [source/**/*.tsx]
rule:
  pattern: useEffect(async ($$$PARAMS) => $BODY, $$$DEPS)
```

### 4. Aggregate count gates with `occurs`

```yaml
# Require a single startup registration across the selected scope
id: react-create-root-singleton
language: Tsx
severity: error
message: Call createRoot() exactly once in the application entry.
files: [source/**/*.tsx]
rule:
  pattern: createRoot($$$ARGS)
occurs:
  ne: 1
---
# Require a mandatory shutdown hook (emits location: null when absent)
id: python-sigterm-required
language: Python
severity: error
message: Register a signal.SIGTERM handler for graceful shutdown.
files: [source/**/*.py]
rule:
  pattern: signal.signal(signal.SIGTERM, $$$ARGS)
occurs:
  eq: 0
```

For more production patterns (size guards, ratchets, thresholds), see [Practical
recipes](recipes.md).

## Scan-specific behavior

- **Result separation:** Scan splits multi-match regex AST nodes into individual pattern occurrences
  before `occurs` counting (`separate: true` by default; override with `--separate=0` or JSON
  `separate`). Direct Run does not apply separation or `occurs` and rejects `--separate`.
- **Rule filtering:** `--rule-filter='^no-print$'` matches rule IDs;
  `--rule-filter='file:^checks\.yml$;^no-print$'` combines filename (with extension) and ID
  categories. Alternatives inside a category are ORed; both categories apply.
- **Regeneration:** Run ordinary Scan after editing `.rules/` so `.gen/` updates.
  `--no-rules-generation` validates the cache and fails on mismatch instead of regenerating.

## Reusable components

Add `component: true` to keep an AST rule inactive until selected by `apply` (see
[Apply](annotations.md#apply)):

```yaml
id: no-print
component: true
language: Python
severity: warning
message: Replace debug output.
rule: {pattern: 'print($A)'}
```

Components register under both their `id` and their filename-stem group `{stem}` (same-stem files
merge). Ordinary Raw rules cannot be components.
