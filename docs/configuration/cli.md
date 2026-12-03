# CLI Options

[Documentation](../README.md) / Configuration

Lint and validate source code with AST rules, text-search rules, and annotations.

Use Scan for configured YAML rules and annotations. Use Direct Run for one AST or Text condition without generating rules or processing annotations. Direct Run reads JSON settings only when `--config` is explicit.

Use this page to look up option names and valid combinations. For steps and examples, start with [Scan Setup](../search/scan.md), [Rule Filters and Counts](../rules/filters-and-counts.md), or [Direct Run](../search/run.md). Report fields and exit statuses have their own [guide](../reports/output.md).

## Invocation forms

```console
$ sagrep --config=examples/engines/ast/
$ sagrep --run=ast --run-lang=JavaScript --run-pattern='emit($A)' examples/engines/ast/source/calls.js
$ sagrep --run=text --run-pattern=TODO examples/basics/text/source/example.txt
```

Run these examples from the sagrep repository root after installation; Scan and Direct AST need ast-grep, while Direct Text works without it. The first returns 29 Scan findings, the second three Direct AST findings, and the third one Direct Text finding. Without `--run`, the command is Scan. Options select behavior; the report format does not select the search engine.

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
| `--run=ast` / `--run=text` | Select Direct AST or Direct Text (Direct Run); omit for Scan. |
| `--run-pattern` | Required AST pattern or literal Text condition. |
| `--run-regex` | Optional AST node-text filter, or a Text regex instead of `--run-pattern`. |
| `--run-lang` | Required native language for Direct AST; not valid for Direct Text. |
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
| Direct AST | `--run=ast`, `--run-lang`, and `--run-pattern` | `--run-regex` can refine the matched AST node. |
| Direct Text | `--run=text` and exactly one of `--run-pattern` / `--run-regex` | `--run-lang` is invalid. |

`--rule-filter`, `--strictness`, `--no-ignore`, `--separate`, and `--ignore-config` are Scan-only. `--find` is available in all search modes. Direct Text requires exactly one nonempty pattern or regex. Direct AST requires both a pattern and language; its optional regex filters the matched node text. Text regex uses Python `regex`; AST uses ast-grep's native regex syntax.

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

Dry run does not search files or execute ast-grep; native AST pattern, language, and regex syntax are therefore not validated by a native execution. The printed command is a preview and is not guaranteed to be portable across shells. Configured executable paths are shown without checking their availability. For Direct Text with find, `find-command => sagrep --run=text ...` describes the in-process sequence; it is not a runnable shell pipeline.

For example, run this from the repository root after installation:

```console
$ sagrep --run=text --run-pattern=TODO examples/basics/text/source/example.txt --dry-run
```

The command exits 0 and prints a search preview. Its resolved target path depends on the checkout location. A successful preview does not establish that an AST pattern, native executable, YAML rule, or generated-rule cache is valid.
