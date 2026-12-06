# CLI Options

[Documentation](../README.md) / Configuration

Lint and validate source code with AST rules, text-search rules, and annotations.

Use Scan for configured YAML rules and annotations. Use Direct Run for one AST or Text condition without generating rules or processing annotations. Direct Run reads JSON settings only when `--config` is explicit.

Use this page to look up option names and valid combinations. For steps and examples, start with [Scan Setup](../workflows/scan.md), [Rule Filters and Counts](../rules/filters-and-counts.md), or [Direct Run](../workflows/run.md). Report fields and exit statuses have their own [guide](../reports/output.md).

## Invocation forms

```console
$ sagrep --config=examples/engines/ast/
$ sagrep --run --pattern='emit($A)' examples/engines/ast/source/calls.js
$ sagrep --run=text --pattern=TODO examples/basics/text/source/example.txt
```

Run these examples from the sagrep repository root after installation; Scan and Run AST mode need ast-grep, while Run Text mode works without it. The first returns 29 Scan findings, the second three Run AST mode findings, and the third one Run Text mode finding. Without `--run`, the command is Scan. Options select behavior; the report format does not select the search engine.

## Check the sagrep version

```console
$ sagrep --version
$ sagrep -v
```

Each prints sagrep's release, currently:

```text
sagrep 0.9.0
```

Version output goes to stdout and exits 0. It needs no project configuration or ast-grep executable. `-v` means version; use `--verbose` for diagnostics. Use `--` before a literal search target named `-v` or `--version`.

## Options

| Option | Use |
| --- | --- |
| `--version`, `-v` | Print sagrep version and exit 0 without loading settings or searching. |
| `--config`, `-c` | Settings file or directory; Scan defaults to `sag-config.json`. |
| `--ignore-config` | Scan with defaults and CLI overrides; never load/create JSON. Native `sgconfig.yml` remains required. Cannot combine with `--config` or `--run`. |
| `--run` / `--run=ast` / `--run=text` | Select Direct Run. Bare `--run` selects AST. Omit for Scan. |
| `-p, --pattern` | Direct Run only. Structural AST pattern or literal Text condition. |
| `-l, --lang` | `--run=ast` only. A language name or `auto` (default), which infers the language from each file extension. |
| `--selector` | `--run=ast` only. Select a node kind inside the pattern context. Requires `--pattern`. |
| `-k, --kind` | `--run=ast` only. Match a node kind, optionally combined with `--pattern`. |
| `--regex` | For `--run=text` only. A regex condition instead of `--pattern`. |
| `PATH ...` | Literal Direct Run targets. Use `--` before a path beginning with `-`. |
| [`--rule-filter`](../search/filtering.md#rule-filter) | Scan rule-ID or filename regex selection, or exact `@name` annotation selection. |
| [`--find`](../search/filtering.md#find) | Repeatable source-file predicate in Scan and Direct Run. |
| `--strictness` | Native AST strictness (Scan only). |
| `--no-ignore` | Native ast-grep `--no-ignore` (Scan only; separate from `--gitignore`). |
| `--separate=0` / `--separate=1` | Scan AST separation before counting; default from JSON, otherwise 1. |
| `--no-rules-generation` | Validate and reuse previously generated rules without rewriting them. |
| `--no-annotations` | Disable Comment Annotation processing. |
| `--gitignore[=BOOL]` | Enable/disable gitignore filtering (default on; accepts `1`/`0`, `true`/`false`, `yes`/`no`, `on`/`off`). |
| `--json[=pretty\|compact]` | JSON report; bare flag uses compact JSON. Omit for text. |
| `--color` | Enable colored text output (overrides JSON `color`). |
| `--write=PATH` | Write a UTF-8 report instead of printing it. The parent must exist. |
| `--verbose[=1,2,3]` | Diagnostics: summary, investigation, or system detail. Bare flag selects 1. |
| `--log-level` | Minimum diagnostic severity: `DEBUG`, `INFO`, `WARNING`, `ERROR`, or `CRITICAL`. |
| `--log-output` | Raw native streams: `none`, `stdout`, `stderr`, or `all`. |
| `--dry-run` | Validate and preview without executing the search or writing a report. |
| `--help`, `-h` | Display CLI help. |

## Option combinations

| Workflow | Required condition | Other condition options |
| --- | --- | --- |
| Scan | A valid Scan project; omit `--run` | Conditions come from YAML and enabled annotations. |
| Run AST mode | `--run` or `--run=ast`, and at least one of `--pattern` or `--kind` | `--lang` selects a language. |
| Run Text mode | `--run=text` and exactly one of `--pattern` / `--regex` | `--lang` is invalid. |

`--rule-filter`, `--strictness`, `--no-ignore`, `--separate`, and `--ignore-config` are Scan-only. `--find` is available in all search modes. Run Text mode requires exactly one nonempty pattern or regex. Text regex uses Python `regex`. Run AST mode rejects `--regex`.

Scan forwards only `--strictness` and `--no-ignore` to ast-grep; other native options (such as `--rule` or `--inline-rules`) are rejected. Direct Run forwards no native options.

| Combination | Result |
| --- | --- |
| `--json=pretty` | Indented JSON report. |
| `--json` / `--json=compact` | Compact JSON report. |
| `--write=report.json` without `--json` | Text written to that filename; extensions do not choose formats. |
| `--no-annotations` during Scan | Comment processing is disabled; YAML annotations still run. |
| `--verbose=2 --json` | JSON report on stdout, diagnostics on stderr. |
| `--log-output=none` | Raw native stream logging is disabled; execution errors are still reported. |

Bare `--json` leaves the following positional target unchanged.

## File predicates and previews

See [Filter Source Files and Scan Rules](../search/filtering.md) for supported `--find` predicates, `--rule-filter` syntax, and JSON defaults.

Dry run does not search files or execute ast-grep; native AST pattern and language syntax are therefore not validated by a native execution. The printed command is a preview and is not guaranteed to be portable across shells. Configured executable paths are shown without checking their availability. For Run Text mode with find, `find-command => sagrep --run=text ...` describes the in-process sequence; it is not a runnable shell pipeline.

For example, run this from the repository root after installation:

```console
$ sagrep --run=text --pattern=TODO examples/basics/text/source/example.txt --dry-run
```

The command exits 0 and prints a search preview. Its resolved target path depends on the checkout location. A successful preview does not establish that an AST pattern, native executable, YAML rule, or generated-rule cache is valid.
