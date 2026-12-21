# Output and Exit Codes

[Documentation](../README.md) / Reports

Every search produces one public report, whether it contains AST matches, Raw matches, Annotation origins, or messages. Choose readable text for manual review and JSON for scripts. Diagnostics are a separate stderr stream; they are not JSON findings. Examples here run from the sagrep repository root after installation.

Text is the default. Use `--json` or `--json=compact` for compact JSON, or `--json=pretty` for JSON indented by two spaces. These options work for stdout and files. Reports use UTF-8 and LF line endings on both Linux and Windows. Path separators are displayed as `/`; literal filename characters follow the host filesystem. Use `--color` to color `FAILED` red and `PASSED` green, and to color Error titles red, Warning titles bright yellow, and Info titles cyan. Source excerpt lines, including line numbers and `|`, are gray. It is off by default and does not affect JSON output.

Set `meta.title` in `sag-config.json` to add context to a report:

```json
{"meta": {"title": "AST validation"}}
```

Text reports show the title above `Result:`. JSON reports include it in `meta`. A blank title is omitted, and `meta` is omitted when empty. Try both formats with the [report metadata configuration example](../../examples/configuration/report-metadata/README.md).

## SARIF report

Use `--sarif` to write SARIF 2.1.0 from a configured Scan or a Direct Run.

```sh
sagrep --config=examples/basics/raw --sarif --output=report.sarif
sagrep --raw --pattern=TODO --sarif examples/basics/raw/source/example.txt
```

With no output file, the report goes to stdout. Diagnostics go to stderr. Scan findings retain their severity mapping (`error`, `warning`, or `note`). Direct Run matches are informational and use `level: "none"`. An error finding produces a report and exit code `1`. A search with zero findings produces a report with an empty `results` array and exits `0`.

Source locations identify the start of a match or annotation in Unicode code points. Relative artifact URIs use the working directory where sagrep was invoked. Open the report with a SARIF-capable consumer. Use the JSON report with `sagrep-report`.

## JSON report

To browse a saved JSON report, convert it with [`sagrep-report`](html-reports.md).

Run this from the repository root after installation:

```console
$ sagrep --ast --pattern='print($A)' examples/basics/ast/source/example.py --json
```

The JSON report contains status, counts, `summary`, and `findings`. This is the complete result for the [sample input](../../examples/basics/ast/source/example.py), formatted for reading:

```json
{
  "result": "passed",
  "fix_required": 0,
  "warnings": 0,
  "summary": {"findings": 1, "files": 1, "by_severity": {"error": 0, "warning": 0, "info": 1, "hint": 0}},
  "findings": [{
    "rule_id": null,
    "language": "Python",
    "severity": "info",
    "message": "Triggered - print($A)",
    "search_hint": {"expression": "print($A)", "regex": false},
    "location": {"kind": "match", "path": "examples/basics/ast/source/example.py", "line": 1, "column": 1, "byte_offset": 0},
    "matched_text": "print(\"debug\")",
    "source_excerpt": "print(\"debug\")"
  }]
}
```

A location can identify a `match` or an annotation `origin`; locations and rule IDs can be null. Displayed lines and columns are one-based. `--output` chooses a destination, not the format; use `--json` even for a `.json` filename.

### Save a Scan report as JSON

Run this from the sagrep project directory with ast-grep on `PATH`:

```console
$ sagrep --config=examples/basics/ast/ --json=pretty --output=report.json
```

The Scan exits `0` and saves the complete report below to `report.json`. The `no-debug-print` warning appears in both `warnings` and the severity breakdown. Its finding includes the rule ID, the search expression, and the match location. See the [field reference](#field-reference) for each value.

```json
{
  "result": "passed",
  "fix_required": 0,
  "warnings": 1,
  "summary": {
    "findings": 1,
    "files": 1,
    "by_severity": {
      "error": 0,
      "warning": 1,
      "info": 0,
      "hint": 0
    }
  },
  "findings": [
    {
      "rule_id": "no-debug-print",
      "language": "Python",
      "severity": "warning",
      "message": "Remove debug logging",
      "search_hint": {
        "expression": "print($A)",
        "regex": false
      },
      "location": {
        "kind": "match",
        "path": "examples/basics/ast/source/example.py",
        "line": 1,
        "column": 1,
        "byte_offset": 0
      },
      "matched_text": "print(\"debug\")",
      "source_excerpt": "print(\"debug\")"
    }
  ]
}
```

## Field reference

| Field | Meaning |
| --- | --- |
| `meta` (optional) | Object containing a nonblank `title` from the loaded JSON configuration. |
| `result` | `failed` when errors exist; otherwise `passed`. |
| `fix_required` | Error count, including zero. |
| `warnings` | Warning count, always present including zero. |
| `filters_hint` (optional) | `files` counts selected source files when find predicates are active. `rules` counts executable AST and Raw rules when a filename pattern or rule-ID regex is active. Annotation-only selection without a filename pattern omits `rules`. Zero counts are retained. Set `json_output.filters_hint` to `false` to omit the object. See [Scan rule selection](../search/filtering.md#scan-rule-selection). |
| `summary.findings` | Number of findings retained in this report, including origin/message findings. |
| `summary.files` | Number of distinct non-null located files; a locationless finding adds no file. |
| `summary.by_severity` | All four counts: `error`, `warning`, `info`, and `hint`. |
| `findings[].rule_id` | Authored rule identity when available; dynamic/message directives and direct searches can have null IDs. |
| `language` | Search language when known; direct Raw uses `raw`, message annotations use null. |
| `severity` | Reported importance; errors cause report failure and exit 1. `hint` stays distinct from `info`. |
| `message` | Human-readable explanation, including occurrence information when applicable. |
| `search_hint` (optional) | Search expression and whether it is regex; null for messages. Omit with `json_output.search_hint: false`. |
| `found_hint` (optional) | Numbered AST/Raw matches use `{"occurs":{"pos":1,"total":2}}`; annotations with explicit counts also include `conditions` (and `total: 0` on zero matches). Omit with `json_output.found_hint: false`. |
| `location` | Match/origin path, line, column, and byte offset, or null when no location exists. |
| `matched_text` (optional) | Matched text, or empty string when there is no match. Omit with `json_output.matched_text: false`. |
| `source_excerpt` (optional) | Display context, subject to configured output limits. Omit with `json_output.source_excerpt: false`. |
| `annotation` (optional) | Directive name on dynamic/message annotations; absent on ordinary AST/apply findings. |

Setting any `json_output` switch to `false` in `sag-config.json` omits that key rather than setting it to `null`. See [JSON Configuration](../configuration/config.md#paths-and-settings).

For consumers of older reports, rename `warning_count` to `warnings`, `summary.finding_count` to `summary.findings`, and `summary.file_count` to `summary.files`. The old keys are not emitted.

Use named fields rather than depending on an ordering of different rules. Limits can truncate text/excerpts without reducing `findings`. Paths are reported relative to the invocation context where possible. Lines and columns are one-based; byte offsets describe source bytes and need not equal character positions in Unicode text. Original line endings also count: CRLF uses two bytes per newline, while LF uses one, so equivalent text can have different byte offsets with the same line and column.

### Warning severity

All finding routes use `warning` in JSON and `Warning` in text:

| Declaration | JSON `severity` |
| --- | --- |
| Dynamic `fire(warning)`, `require(warning)`, or `deny(warning)` in YAML or comments | `warning` |
| Message `warning` or `todo` in YAML or comments | `warning` |
| Native AST or ordinary Raw rule with `severity: warning` | `warning` |

Rule generation and reports preserve `severity: warning` without translation. Use `@warning` for Comment messages and `warning` for YAML messages; there is no old-name alias. `info`, `error`, and `hint` retain their names. Only error findings cause a successful search to exit 1. Diagnostic log levels such as `WARNING` are unchanged.

Dynamic Annotation defaults are `warning` for `fire` and `error` for `require` and `deny`. Explicit severity options override the default.

## Text presentation and limits

The report starts with the result, followed by any active filter counts, the finding summary, and all severity counts. With no active filters:

```text
Result: PASSED (0 errors)

Summary: 1 finding in 1 file
  Error: 0 / Warning: 0 / Info: 1 / Hint: 0

---
[Info]
  Triggered - TODO
  at examples/basics/raw/source/example.txt:1:1

  1 | TODO: handle errors


Completed.
```

Errors use `FAILED (1 error to fix)` or `FAILED (N errors to fix)`. Nonzero warnings append `, 1 warning` or `, N warnings` inside the parentheses. PASSED uses `0 errors`; only FAILED includes repair wording. There is one blank line between `Result` and `Summary`. Summary uses singular/plural finding/file grammar. Empty reports keep the same three headers and use `No findings.` instead of finding blocks. A blank line precedes the `---` separator. No blank line follows the separator or separates adjacent finding blocks. Text output ends with two blank lines and `Completed.`.

Finding headers preserve rule IDs and Annotation/Document/Message labels. Dynamic Annotation headers append `/ yaml`, `/ global`, `/ class`, or `/ method` to show the resolved search scope. With explicit count conditions, each YAML or Comment Annotation finding shows a line such as `Count condition: =2 (actual: 2)` or `Count condition: =0 (actual: 0)`. Conditions separated by `and` must all accept the same count. Findings using implicit defaults omit the count line. Positive matches also show their position in the header, for example `[Info] Annotation (@deny / yaml) (2/5)`. Messages occupy one physical line: trailing whitespace is trimmed, CRLF is normalized to LF, and newlines appear as visible `\n`. JSON keeps normal JSON escaping of original newlines, including original CRLF as `\r\n`. The location line starts with `declared at` when it points to the annotation, or `at` when it points to a match. Declaration locations have no numbered source excerpt and still use `"kind": "origin"` in JSON. Without a location, omit the location line and numbered source excerpt.

Text code excerpts remove common indentation and retain original line numbers. `output_excerpt_lines_max` defaults to 5: longer excerpts show the first three and last two source lines with a standalone `...` between them. The marker does not count toward the cap. Configure a positive integer in `sag-config.json` for Scan or explicitly configured Direct Run; there is no CLI option.

`output_text_max` and `output_lines_max` remain character limits (default 255; nonpositive means unlimited). JSON shortening is unchanged and the new source-line cap applies only to text. Select retained source lines before character shortening; they share the `output_lines_max` character budget, excluding line-number prefixes and the omission marker. Original tail line numbers remain intact. Limits never change finding/file/severity counts.

### Colored text output

Use `--color` to distinguish Error, Warning, and Info findings in a text report. This example selects the JavaScript message annotations and requires GNU `find` on PATH:

```console
$ sagrep --config=examples/annotations/messages/ --find=name=javascript.js --color
```

![Colored scan showing one Error, two Warnings, and two Info findings](../assets/sagrep-color-severities.png)

The scan exits `1` because it reports one error. Color applies to text output.

## Locations and missing values

Three result shapes have different meanings:

| Result | Location | How to interpret it |
| --- | --- | --- |
| A real match | `kind: match` at the source | Review the highlighted code/text. |
| A dynamic Annotation accepted with zero matches | `kind: origin` at the YAML key or Comment marker | The requirement was declared here; there is no matching source span. |
| An ordinary rule accepted with zero matches | Null location | The aggregate condition was satisfied without a matching source file. |

Message annotations also use `origin`. Their empty matched text is expected: the declaration requested a message, not a search. A YAML missing-value finding can make the YAML file appear in `files`; a locationless count finding cannot.

For an ordinary rule accepted at zero, the following fields look like this (other finding fields are omitted here):

```json
{
  "location": null,
  "matched_text": "",
  "source_excerpt": ""
}
```

Do not interpret this shape as a malformed match. Review the rule's `message` and count condition. For a message annotation, also expect `rule_id`, `language`, and `search_hint` to be null; its `origin` locates the declaration instead of pretending that the message text was found in executable code.

Try a locationless absence using the included Raw sample:

```console
$ sagrep --config=examples/engines/raw/ --rule-id='^string-zero$' --json
```

It returns one finding and zero files. Compare the YAML Annotation sample:

```console
$ sagrep --config=examples/annotations/yaml/scan/ --json
```

It returns five findings in two files. The missing-value declaration is in `.rules/dispatch.yml`, so its origin is excluded from findings, totals, and exit status. See [YAML Annotations](../annotations/yaml.md).

## Exit status and automation

```mermaid
flowchart TD
    RUN["Run sagrep"] --> ARGS{"Arguments valid?"}
    ARGS -->|No| TWO["Exit 2"]
    ARGS -->|Yes| EXEC{"Execution succeeds?"}
    EXEC -->|No| ONE["Exit 1: execution error"]
    EXEC -->|Yes| ERRORS{"Error findings?"}
    ERRORS -->|Yes| FAILED["Exit 1: FAILED report"]
    ERRORS -->|No| PASSED["Exit 0: PASSED report or dry-run preview"]
```

| Exit | Meaning | What to inspect |
| --- | --- | --- |
| 0 | PASSED report (no errors), or a successful dry-run preview | Review any warning/info/hint findings. |
| 1 | FAILED report (one or more errors), or an execution error | Parse a successful report; inspect stderr for execution errors. |
| 2 | Invalid CLI arguments | CLI usage and the argument error. |

Warning/info/hint-only reports are PASSED and exit 0; an error-only report is FAILED and exits 1. Do not treat every status 1 as a valid finding report. If execution failed, stderr supplies the error context. Verbose diagnostics also use stderr, so nonempty stderr by itself is not proof of failure when diagnostics were requested.

For automation, capture the exit status, report stream/file, and stderr separately. Confirm that a valid report was produced before interpreting its findings. Use JSON `result`, `fix_required`, `warnings`, and `summary.by_severity` for the report's status and counts.

Message-only annotations also produce findings, including `doc`/`info` at info severity. They use an origin location and no search hint. They require no verbose option; a report containing only informational messages exits 0. See [message annotations](../annotations/overview.md#output-a-message).

Diagnostics go to stderr. Verbose levels include lower levels; level 3 includes system details and defaults to all raw native streams, while levels 1 and 2 default to none. `--log-output` overrides that selection. Reports with errors exit 1; successful reports without errors exit 0. Execution errors also exit 1 with error details on stderr; argument errors exit 2. See [Getting Started](../getting-started.md) for a text report example.

## Migrate older JSON consumers

Request JSON explicitly with `--json`. Read findings from `findings`, counts from `summary`, and positions from the nullable `location` field. Replace `items` with `findings`, `summary.total` or `summary.finding_count` with `summary.findings`, `summary.file_count` with `summary.files`, and `warning_count` with `warnings`. The former `text` and `lines` fields are now `matched_text` and `source_excerpt`. The `chars` and `summary.rules` fields were removed. Use `--json=pretty` in place of `--format json --pretty`, and omit `--format text` to use the default text output.

## Save and inspect a report

Run this from the repository root; it creates or replaces `report.json` there:

```console
$ sagrep --ast --pattern='print($A)' examples/basics/ast/source/example.py --json=pretty --output=report.json
```

The command exits 0 and writes a PASSED pretty JSON report with one info finding; it does not print a second report to stdout. To avoid overwriting an existing report, choose a different output path whose parent directory exists. To check the saved counts:

```console
$ python -c 'import json; from pathlib import Path; print(json.loads(Path("report.json").read_text(encoding="utf-8"))["summary"])'
```

```text
{'findings': 1, 'files': 1, 'by_severity': {'error': 0, 'warning': 0, 'info': 1, 'hint': 0}}
```

Use `--verbose=1` for stage summaries, `--verbose=2` for selection and matching decisions, and `--verbose=3` for system details. For example, the command below still returns the same finding as the AST engine search; its diagnostics go to stderr and its JSON report goes to stdout:

```console
$ sagrep --ast --pattern='print($A)' examples/basics/ast/source/example.py --verbose=2 --log-output=none --json
```

`--log-output=none` suppresses raw native streams; it does not suppress required execution errors. To inspect detailed internal context, use `--verbose=3`, and consider `--log-output=none` if raw native output is not needed.

See [Verbose Output](../configuration/verbose.md) for examples of all three levels and guidance on investigating Scan, annotations, and direct searches.
