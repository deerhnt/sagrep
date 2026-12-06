# YAML Extensions

`sagrep` extends authored YAML in `.rules/*.yml` with document-level and rule-level directives that
reduce repetition, compose scopes, count matches, and wire reusable AST components. Native
`ast-grep` structural matching stays inside `rule`; `sagrep` strips or converts its own extensions
when generating `.gen/`.

## Overview of extensions

| Extension | Placement | Purpose |
| --- | --- | --- |
| `base` | Standalone YAML document | File-local defaults (`language`, `languages`, `files`, `file_extensions`) for following documents in the same file. |
| `engine` | Rule key (`ast` default, or `text`) | Select AST Search vs ordinary Text Search. |
| `languages` | `base`, AST rule, or `dispatch` | Expand one compatible AST rule into per-language variants (`<id>-js`, `<id>-py`, ...), or run `dispatch` across grammars. |
| `file_extensions` | `base` or rule key | Compose extension filters onto directory `files` scopes independently of `language`. |
| `files` coordinates & `=` | `base`, rule, or `dispatch` | Rebase relative scopes from `sgconfig.yml` (Common) or owning source root (Scan), or keep verbatim with leading `=`. |
| `occurs` | AST or Text rule key | Filter findings by aggregate match count (`gt`, `gte`, `lt`, `lte`, `eq`, `ne`, `operator`), including `{eq: 0}` absence checks. |
| `component: true` | AST rule key | Register an inactive reusable AST rule (by `id` and filename-stem `{group}`) until selected by `apply`. |
| `dispatch` | Standalone YAML document (Scan rule file only) | Apply AST components (`apply`) or declare YAML Annotations (`fire`, `require`, `deny`, message directives). |

## Runnable multi-extension example

Create `ext-demo/` with `sag-config.json`
(`{"env_path": ".", "scan_paths": ["src"], "no_annotations": true}`), `sgconfig.yml`
(`ruleDirs: [.gen]`), `src/app.js` (`emit(1);\nemit(2);\n`), `src/app.py` (`emit(1)\n`),
`src/notes.txt` (`emit(1)\n`), and `.rules/checks.yml`:

```yaml
base:
  languages: [JavaScript, Python]
  files: [src/]
  file_extensions: [js, .py]
---
id: check-emit
severity: warning
message: Review emit calls.
rule:
  pattern: emit($A)
occurs:
  gte: 1
  lte: 2
---
id: missing-init
engine: text
severity: error
message: Missing INIT marker in code files.
pattern: INIT_MARKER
occurs:
  eq: 0
```

Running `sagrep --config=ext-demo/ --json` from the parent directory exits `1` and reports **4
findings in 2 files**:

- `check-emit` expands into `check-emit-js` (`2` warnings in `src/app.js`) and `check-emit-py` (`1`
  warning in `src/app.py`), excluding `src/notes.txt`. Each expanded variant evaluates `occurs` on
  its own match count.
- `missing-init` (`engine: text`) inherits `files` and `file_extensions` while ignoring
  `base.languages`, and emits `1` locationless `error` finding (`location: null`) because
  `INIT_MARKER` matched `0` times.

## `base` defaults and inheritance

`base` must be the **only** top-level key in its YAML document (separated from adjacent documents by
`---`). It is valid in both Common and Scan rule files.

| Allowed `base` key | Value contract | Inheritance and override behavior |
| --- | --- | --- |
| `language` | Non-empty string | Inherited by AST rules, components, and `dispatch`; ignored by `engine: text`. |
| `languages` | Non-empty list of strings | Same as `language`; if both appear in `base`, `language` precedes `languages` with duplicates removed. |
| `files` | Non-empty list of strings (`[]` is invalid in `base`) | Inherited unless replaced on the rule or `dispatch` (an explicit `files: []` on a rule/dispatch clears inherited `files`). |
| `file_extensions` | Non-empty list of strings | Inherited by AST rules, components, Text rules, and `dispatch` (`dispatch` cannot declare `file_extensions` directly). |

- **File-local and non-merging:** `base` applies only to later documents in the **same physical YAML
  file**. A subsequent `base` replaces the entire snapshot (omitted keys do **not** carry over from
  an earlier `base`); `base: {}` resets all defaults.
- **Invalid keys:** `engine` (or any rule key outside the four above) inside `base` fails loading.
  Conversely, a shared `base` may declare `languages`, and a following `engine: text` rule remains
  valid as long as the Text rule itself does not declare `language` or `languages`.
- **Language override:** Declaring either `language` or `languages` on a rule or `dispatch` replaces
  the entire inherited language list.

## `languages` expansion

On an AST rule or component, `languages: [...]` (even a single-element list) expands into one native
AST rule per deduplicated language, rewriting `id` to `<id>-<suffix>` and `languages` to singular
`language`:

| Authored language (case-insensitive) | Generated ID suffix |
| --- | --- |
| `JavaScript` | `js` |
| `TypeScript` | `ts` |
| `Python` | `py` |
| `Rust` | `rs` |
| `Go` / `golang` | `go` |
| `CSharp` / `c#` | `cs` |
| `Cpp` / `c++` | `cpp` |
| `Ruby` | `rb` |
| `Kotlin` | `kt` |
| `Bash` / `shell` | `sh` |
| `Elixir` | `ex` |
| `Solidity` | `sol` |
| Any other language (`Php`, `Tsx`, `Html`, `Css`, `Java`, ...) | Lowercased name (`php`, `tsx`, `html`, `css`, `java`, ...) |

- A rule with singular `language: Python` (including when overriding `base.languages`) keeps its
  unsuffixed `id`.
- `--rule-filter` matching the authored `id` (such as `^check-emit$`) selects all generated
  variants; matching `^check-emit-py$` selects only that variant.
- `languages` and `file_extensions` are **not** paired by index. Use `languages` only when the AST
  `rule` pattern and node kinds are valid in every language.

## `file_extensions` composition

`file_extensions` accepts a non-empty list of extension strings (such as `[js, .py, tar.gz]`; scalar
strings are invalid). Each item trims whitespace and at most one leading `.`, preserves case, and
deduplicates in first-seen order. Empty strings, `.`/`..`, path separators (`/`, `\`), and glob
characters (`*?[]{}`) are rejected—put globs in `files`, not `file_extensions`.

| `files` input (with `file_extensions: [html, css]`) | Composed scope (before path rebasing) |
| --- | --- |
| Omitted or `[]` | `**/*.{html,css}` (or `**/*.html` for one extension) |
| `src/` or `src/**/*` | `src/**/*.{html,css}` (recursive) |
| `src/*` | `src/*.{html,css}` (`*` can still match nested paths under native glob rules) |
| Path/glob already ending in an extension (`src/index.htm`, `*.xhtml`) | Kept unchanged |

Directory prefixes containing glob characters (such as `src/*/views`) are rejected when
`file_extensions` is active. Native AST output removes `file_extensions` after writing `files`; Text
and dynamic routes expand one Python glob per extension automatically.

## `files` and `ignores` path coordinates

| Pattern form | Resolution rule |
| --- | --- |
| Relative path in a **Common** rule (`env_path/.rules/`) | Resolved relative to the `sgconfig.yml` directory. Omitted `files` searches configured `scan_paths`. |
| Relative path in a **Scan** rule (`<scan_root>/.rules/`) | Resolved relative to `<scan_root>/` (for example `./sub/a.py` -> `<scan_root>/sub/a.py`). Omitted or `[]` `files` scopes to `<scan_root>/`. |
| Bare filename / extension glob without `/` (`*.py`, `app.js`) | Preserved as-is without directory rebasing. |
| Leading `=` (`=src/**/*.py`) | Strips `=` and keeps the pattern verbatim in the `sgconfig.yml` coordinate without Scan-root rebasing. |
| Absolute path | Normalized relative to the `sgconfig.yml` directory. |

Explicit nonempty `files` lists select among the configured Scan targets and cannot add a target
outside that set. `files` globs use ast-grep-style matching for both engines, so `src/*.js` can
match `src/nested/app.js`; use exact paths when only particular files should match.

For Common rules, omit `files` to use the Scan targets and avoid `files: []`. Without
`file_extensions`, an empty list matches no files for a Common AST rule, and a Common Text rule
falls back to a recursive glob from the `sgconfig.yml` directory that can reach files outside the
Scan targets. YAML Text rules do not use `ignores`; narrow `files` or filter candidates with
`--find` instead.

Source matches and report origins inside any `.rules/` directory are excluded before `occurs`
counting and report aggregation.

## `occurs` match-count conditions

`occurs` counts total matches per `rule_id` across all selected files, not per file. Write the
condition that should produce a finding: `gt: 2` reports a violation from the third match, and
`eq: 0` reports a missing required pattern. For per-file, class, or method counts, use Comment
Annotations (`@fire`, `@require`, `@deny`) or a single-file YAML `dispatch` (see
[Annotations](annotations.md)).

Single-condition pattern (report only when 2 or more matches exist):

```yaml
occurs:
  gte: 2
```

Multi-condition pattern (`and` by default, or `or` to accept any comparison):

```yaml
occurs:
  operator: and   # optional: 'and' (default) or 'or'
  gte: 1
  lte: 3
```

- **Comparisons:** At least one of `gt`, `gte`, `lt`, `lte`, `eq`, `ne` with a non-negative integer
  (`bool` and negative values are rejected). Empty blocks, unknown keys, and invalid `operator`
  values fail validation.
- **Counting inputs:** AST rules count after `.rules/` exclusion and `separate` splitting (when
  `rule` uses `regex` / `metadata.find`). Text rules count all expanded conditions (note that YAML
  Text `regex` runs both a raw-literal search and a regex search). Multi-language AST variants count
  per generated variant (`<id>-js`, `<id>-py`).
- **Report output:** Accepted positive counts retain the matched findings and add
  `found_hint: {"occurs": {"pos": 1, "total": N}}` in JSON (`(1/N)` in text). Rejected counts emit
  zero findings. When `0` matches occur and `occurs` accepts `0` (such as `{eq: 0}`), `sagrep` emits
  **one** finding with `location: null`, empty `matched_text`/`source_excerpt`, and no `found_hint`.
  The raw count and condition appear in the finding message (for example
  `Found 2 matches; Condition: == 2`), and exit status follows severity, so a locationless `error`
  finding still exits `1`.

## `component: true` and `dispatch`

- **Components (`component: true`):** Valid on AST rules only (rejected on `engine: text`).
  Components are validated and registered by both their unique `id` and their rule-file stem group
  `{stem}` (same-stem files merge component entries), but generate native rules under `.gen/comps/`
  **only** when selected by `apply`.
- **`dispatch` document:** Must be the sole top-level key in its YAML document and is valid **only
  in source-local Scan rule files** (rejected in Common rules; top-level `apply` or dynamic
  directives outside `dispatch` are also rejected). Requires at least one directive, using either
  repeatable direct directive keys or `items` (never mixed in the same `dispatch`):

  ```yaml
  dispatch:
    language: Python
    files: [./app.py]
    items:
      - apply: no-print
      - apply: '{security-checks}'
      - fire: DEPRECATED
  ```

- **Language and scope rules:** `dispatch` requires `language`/`languages` (explicit or inherited
  from `base`) whenever it contains `apply` or dynamic directives; message-only `dispatch` can omit
  language. For `apply`, **YAML `dispatch`** replaces the component's `files`/`file_extensions` with
  the union of YAML `dispatch` scopes, whereas **Comment `@apply`** targets the whole commented file
  intersected with the component's own `files`/`file_extensions`. Selected components always keep
  their own AST `language`, `ignores`, `rule`, and `occurs`. In YAML, quote a braced group selector
  such as `apply: '{security-checks}'`; unquoted braces parse as a mapping. For dynamic and message
  directives in `dispatch`, see [Annotations](annotations.md).
