---
name: sagrep
description: >-
  Lint and search source code with sagrep (a lint tool for AST rules, text rules,
  and annotations), configure sag-config.json and sgconfig.yml, interpret JSON
  findings and exit codes, and debug unexpected results.
---

# sagrep

## Overview

`sagrep` is a lint tool for custom project rules (AST rules via `ast-grep`, text
rules, and YAML/Comment annotations) that also supports one-off AST or text
searches. Run `sagrep` with `--json` to get compact, machine-readable findings
and decide what to fix.

## When to use

Use this skill when linting source code with `sagrep`, running one-off AST or
text searches, interpreting JSON reports and exit codes, debugging unexpected
results, generating HTML reports, or configuring `sag-config.json` and
`sgconfig.yml`.

## Choose a mode

- **Scan (configured linting):** Omit `--run` to evaluate reusable AST rules,
  Text rules, and YAML/Comment Annotations across configured source roots.
- **Direct Run (one-off search):** Pass `--run=text` (**Direct Text**) or
  `--run=ast` (**Direct AST**) to evaluate one command-line condition without
  loading rule YAML, processing annotations, applying `occurs`, or writing
  `.gen/`.

`sagrep` and `python -m sagrep` use the same CLI. Scan and Direct AST require
the separate `ast-grep` executable; Direct Text uses `sagrep` alone. Both modes
automatically exclude matches and report locations inside `.rules/` directories
before counting or reporting, even for explicit targets or `--gitignore=0`.

Shared options across Scan and Direct Run:

- `--json` emits compact JSON on stdout (prefer this for structured output).
  `--write=PATH` sets only the UTF-8 output path (still pass `--json` for
  `.json` filenames, and ensure the parent directory exists).
- `--dry-run` prints a command preview (not a JSON report, even with `--json`)
  without searching or writing files. Run the actual command to verify candidate
  files, matches, and counts.
- `--find` filters candidate source files in both modes; see
  [Find selection](references/find-selection.md).

## Scan

Check the selected `sag-config.json`, `sgconfig.yml`, and source roots before
running Scan. Assuming an existing `project/` setup, run from its parent
directory:

```sh
sagrep --config=project/ --json
sagrep --config=project/ --rule-filter='^no-print$' --json
```

- **Rules and cache:** Normal Scan generates native AST rules (usually under
  `.gen/`). Edit authored `.rules/*.yml` files, never `.gen/`.
- **Missing setup:** Noninteractive Scan fails if required configuration is
  missing instead of prompting; resolve setup before retrying.
- **Scan options:** For `--ignore-config`, `--rule-filter`,
  `--no-rules-generation`, `--no-annotations`, `--gitignore`, `--separate`, and
  `--strictness`, see [Additional options](references/additional-options.md).

## Direct Run

Use `example.py` in the current directory to verify Direct Text and Direct AST:

```python
def greet(name):
    print(name)


greet("Needle")
greet("world")
```

```sh
sagrep --run=text --run-pattern=Needle example.py --json
sagrep --run=ast --run-lang=Python --run-pattern='print($A)' example.py --json
sagrep --run=ast --run-lang=Python --run-pattern='greet($A)' --run-regex=world example.py --json
```

Each command returns one `info` finding and exits `0` (`Needle`, `print(name)`,
and `greet("world")` respectively); replacing `Needle` with `absent-token`
returns zero findings and exits `0`.

- **Direct Text (`--run=text`):** Requires exactly one of `--run-pattern`
  (literal, case-sensitive) or `--run-regex` (Python `regex`, supports inline
  flags such as `(?im)`). `--run-lang` is invalid, and `/pattern/i` annotation
  delimiters are treated as literal regex characters.
- **Direct AST (`--run=ast`):** Requires both `--run-lang` and `--run-pattern`
  (single-quote `$A` / `$$$ARGS` against shell expansion). Optional
  `--run-regex` refines the matched AST node's text using native Rust regex
  (no look-around or backreferences; requires a concrete node kind, not
  wildcard-only `$A`).
- **Targets and `--config`:** Positional targets are literal cwd-relative paths
  (no CLI globs). Direct Run reads `sag-config.json` only with explicit
  `--config`; CLI targets replace `scan_paths`, and omitting both searches cwd.
  Use `--run-pattern=-val` for leading-hyphen patterns and `--` before
  leading-hyphen target paths.

## Read the result

Use `--json` and parse stdout while keeping stderr separate:

| Exit | Condition | How to distinguish |
| --- | --- | --- |
| `0` | Passed report (`fix_required: 0`, may contain warnings/info/hints), or `--dry-run` preview | Valid JSON report has `"result": "passed"`. |
| `1` | Failed report (`fix_required > 0`), or execution/configuration error | Check whether stdout has a valid JSON report (`"result": "failed"`) vs an error on stderr. |
| `2` | Invalid CLI arguments | Usage error on stderr; no JSON report. |

The literal `Needle` command above emits:

```json
{
  "result": "passed",
  "fix_required": 0,
  "warnings": 0,
  "summary": {"findings": 1, "files": 1, "by_severity": {"error": 0, "warning": 0, "info": 1, "hint": 0}},
  "findings": [{
    "rule_id": null,
    "language": "raw",
    "severity": "info",
    "message": "Triggered - Needle",
    "search_hint": {"expression": "Needle", "regex": false},
    "location": {"kind": "match", "path": "example.py", "line": 5, "column": 8, "byte_offset": 42},
    "matched_text": "Needle",
    "source_excerpt": "greet(\"Needle\")"
  }]
}
```

- **Positions:** Lines and columns are one-based. `byte_offset` counts original
  source bytes, including LF (`1`) or CRLF (`2`) newline bytes (`42` above
  assumes UTF-8 with LF).
- **Locations and nulls:** `location.kind` is `"match"` for matched source or
  `"origin"` for a directive reporting a missing required value or message. An
  ordinary rule satisfied at zero matches (`occurs: {eq: 0}`) has
  `location: null` and empty `matched_text`/`source_excerpt`. Null `rule_id`,
  `language`, or `search_hint` values are normal for Direct Run or message
  findings.
- **Optional report and finding fields:** Active filters add top-level
  `filters_hint` (`files` for `--find`/`find_opts`; `rules` for rule filename/ID
  filters). Configured `meta.title` adds top-level `meta`. Numbered `occurs`
  matches add `found_hint.occurs` (`{"pos": 1, "total": 2}`), and dynamic or
  message annotations add `annotation` (directive name). `json_output` settings
  in `sag-config.json` can omit `filters_hint`, `search_hint`, `found_hint`,
  `matched_text`, or `source_excerpt`, so treat optional keys defensively.
- **Counts:** `summary.findings` is the retained finding count. `summary.files`
  counts distinct non-null `location.path` values; findings located inside
  `.rules/` are excluded before aggregation, while non-`.rules` YAML origins
  (such as a custom `rules_dir`) are included and `location: null` adds `0`.

## Debug

Keep the JSON report on stdout separate from diagnostics on stderr by running
with `--verbose=2 --json` (or `--verbose=3 --log-output=none` for resolved
settings). When findings are unexpected, check selected rule IDs, candidate
files, scope, condition, and `occurs` count in that order. For step-by-step
triage, see [Debug sagrep execution](references/debug.md) and
[Diagnostic controls](references/additional-options.md#diagnostic-controls).

## HTML reports

Convert JSON output from Scan or Direct Run into an interactive HTML report with `sagrep-report`.
For pipe usage, file input, and options, see [HTML reports](references/html-reports.md).

## Project configuration

`sag-config.json` defines source roots, rule paths, filters, output limits, and the native `sgconfig.yml` path.
Inspect existing settings first, preserve unrelated values, and never edit generated `.gen/` rules directly.
For JSON keys, path bases, setup, reuse, and config debugging, see [Project configuration](references/configuration.md).

## Related skill

To author or modify AST rules, Text rules, YAML extensions, or Annotations, use the **sagrep-rule** skill.
