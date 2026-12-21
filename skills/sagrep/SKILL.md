---
name: sagrep
description: >-
  Lint and validate source code with sagrep (AST engine rules, Raw engine rules,
  and annotations), configure sag-config.json and sgconfig.yml, interpret JSON
  findings and exit codes, and debug unexpected results.
---

# sagrep

## Overview

`sagrep` is a lint and validation tool for source code (AST engine rules via `ast-grep`, Raw engine
rules, and YAML/Comment annotations) that also supports one-off AST or raw searches. Run `sagrep`
with `--json` to get compact, machine-readable findings and decide what to fix.

## When to use

Use this skill when linting source code with `sagrep`, running one-off AST or raw searches,
interpreting JSON reports and exit codes, debugging unexpected results, generating HTML reports, or
configuring `sag-config.json` and `sgconfig.yml`.

## Choose a mode

- **Scan (configured linting):** Omit Direct Run flags to evaluate reusable AST rules, Raw rules, and
  YAML/Comment Annotations across configured source roots.
- **Direct Run (one-off search):** Evaluate one command-line condition without loading rule YAML,
  processing annotations, applying `occurs`, or writing `.gen/`. Prefer **AST** (`--ast`) for code structure. Use **Raw** (`--raw`) for text and regex searches.

`sagrep` and `python -m sagrep` use the same CLI. Scan and Run AST mode require the separate
`ast-grep` executable; Run Raw mode uses `sagrep` alone. Both modes automatically exclude matches and
report locations inside `.rules/` directories before counting or reporting, even for explicit
targets or `--gitignore=0`.

Shared options across Scan and Direct Run:

- `-j` or `--json` (`-j=pretty` for indented) emits JSON on stdout; `--output=FILE` writes the report to a file.
- `--find` filters candidate source files; see [Find selection](references/find-selection.md).

## Scan

Check the selected `sag-config.json`, `sgconfig.yml`, and source roots before running Scan. Assuming
an existing `project/` setup, run from its parent directory:

```sh
sagrep --config=project/ --json
sagrep --config=project/ --rule-id='^no-print$' --json
```

- **Rules and cache:** Normal Scan generates native AST rules (usually under `.gen/`). Edit authored
  `.rules/*.yml` files, never `.gen/`.
- **Missing setup:** Noninteractive Scan fails if required configuration is missing instead of
  prompting; resolve setup before retrying.
- **Scan options:** For `--ignore-config`, `--rule-yml`, `--rule-id`, `--no-rules-generation`,
  `--no-annotations`, `--gitignore`, `--separate`, and `--strictness`, see [Additional
  options](references/additional-options.md).

## Direct Run

Run AST mode is the default choice: it matches code structure, so strings and comments never produce
false hits. Bare `--run` means `--run=ast`.

Sample `example.py` in the current directory:

```python
def greet(name):
    print(name)


greet("Needle")
greet("world")
```

### Run AST mode (preferred)

```sh
sagrep --ast --pattern='print($A)' example.py --json
sagrep --ast --pattern='$FUNC("world")' . --json
sagrep --ast --lang=Python --kind=call example.py --json
```

- The first finds `print(name)`. The second searches the current directory for calls with the
  argument `"world"`. The third finds Python call nodes by kind.
- Use `-p, --pattern` for a structural pattern or `-k, --kind` for a node kind.
  Use `--selector=KIND` with a pattern to select the node inside its context.
- `-l, --lang` is an AST option and defaults to `auto`. Set it explicitly for
  kind searches on ast-grep releases that lack `run --kind`.
- Single-quote patterns so the shell does not expand `$A` / `$$$ARGS`.

### Run Raw mode

Use for comments, strings, config or data files, and non-code text.

```sh
sagrep --raw --pattern=Needle example.py --json
sagrep --raw --regex='(?i)\bneedle\b' example.py --json

# Extended regex
sagrep --raw --regex='host\s*=\s*\K"[^"]+"' config.ini --json
sagrep --raw --regex='\b(?:color){e<=1:[0-9a-z]}\b' notes.txt --json
```

- Requires exactly one of `--pattern` (literal, case-sensitive) or `--regex` (Python's third-party
  `regex` package, not stdlib `re`). Supports inline flags (`(?ims)`) plus extended features:
  variable-length lookbehind, Unicode properties (`\p{...}`), `\K`, recursion (`(?R)`), possessive
  quantifiers (`++`, `*+`), and fuzzy matching (`{i<=N}`, `{d<=N}`, `{s<=N}`, `{e<=N}`; restrict the
  edit class such as `{e<=1:[A-Za-z]}` to avoid matching spaces/punctuation).
- `--lang`, `--kind`, and `--selector` are invalid, and `/pattern/i` annotation delimiters are
  treated as literal regex characters.

### Targets and options

- Positional targets are literal cwd-relative paths (no CLI globs) and replace `scan_paths`; with
  neither, cwd is searched. Use `--pattern=-val` for leading-hyphen patterns and `--` before
  leading-hyphen target paths.
- `sag-config.json` is read only with explicit `--config`.
- Scan-only options (`--rule-yml`, `--rule-id`, `--strictness`, `--separate`) are rejected.

Direct Run findings use `info` severity and exit `0` (zero matches also exits `0`). Invalid CLI
option combinations or invalid `--regex` syntax exit `2`; runtime errors (such as missing targets or
an unsupported AST language) exit `1`.

## Read the result

Use `--json` and parse stdout while keeping stderr separate:

| Exit | Condition | How to distinguish |
| --- | --- | --- |
| `0` | Passed report (`fix_required: 0`, may contain warnings/info/hints), or `--dry-run` preview | Valid JSON report has `"result": "passed"`. |
| `1` | Failed report (`fix_required > 0`), or execution/configuration error | Check whether stdout has a valid JSON report (`"result": "failed"`) vs an error on stderr. |
| `2` | Invalid CLI arguments | Usage error on stderr; no JSON report. |

The Run Raw mode `Needle` command above emits (Run AST mode findings have the same shape, with the
pattern in `search_hint` and the matched node in `matched_text`):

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

- **Positions:** Lines and columns are one-based. `byte_offset` counts original source bytes,
  including LF (`1`) or CRLF (`2`) newline bytes (`42` above assumes UTF-8 with LF).
- **Locations and nulls:** `location.kind` is `"match"` for matched source or `"origin"` for a
  directive reporting a missing required value or message. An ordinary rule satisfied at zero
  matches (`occurs: {eq: 0}`) has `location: null` and empty `matched_text`/`source_excerpt`. Null
  `rule_id`, `language`, or `search_hint` values are normal for Direct Run or message findings.
- **Optional fields:** Active filters add top-level `filters_hint` (`files` for
  `--find`/`find_opts`; `rules` for rule filename/ID filters). Configured `meta.title` adds
  top-level `meta`. Numbered `occurs` matches add `found_hint.occurs` (`{"pos": 1, "total": 2}`),
  and dynamic or message annotations add `annotation` (directive name). `json_output` settings in
  `sag-config.json` can omit `filters_hint`, `search_hint`, `found_hint`, `matched_text`, or
  `source_excerpt`, so treat optional keys defensively.
- **Counts:** `summary.findings` is the retained finding count. `summary.files` counts distinct
  non-null `location.path` values; findings located inside `.rules/` are excluded before
  aggregation, while non-`.rules` YAML origins (such as a custom `rules_dir`) are included and
  `location: null` adds `0`.

## Debug

Keep the JSON report on stdout separate from diagnostics on stderr by running with
`--verbose=2 --json` (or `--verbose=3 --log-output=none` for resolved settings). When findings are
unexpected, check selected rule IDs, candidate files, scope, condition, and `occurs` count in that
order (Direct Run: candidate files and the condition only). For step-by-step triage, see [Debug
sagrep execution](references/debug.md) and [Diagnostic
controls](references/additional-options.md#diagnostic-controls).

## HTML reports

Convert JSON output from Scan or Direct Run into an interactive HTML report with `sagrep-report`,
for example `sagrep --config=project/ --json | sagrep-report`. For file input and options, see [HTML
reports](references/html-reports.md).

## Project configuration

`sag-config.json` defines source roots, rule paths, filters, output limits, and the native
`sgconfig.yml` path. Inspect existing settings first, preserve unrelated values, and never edit
generated `.gen/` rules directly. For JSON keys, path bases, setup, reuse, and config debugging, see
[Project configuration](references/configuration.md).

## Related skill

To author or modify AST rules, Raw rules, YAML extensions, or Annotations, use the `sagrep-rule` SKILL.
