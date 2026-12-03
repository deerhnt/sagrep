# Verbose Output

[Documentation](../README.md) / Configuration

Use `--verbose` to see how sagrep selected files, evaluated rules, and produced findings. Diagnostics go to stderr; the normal text or JSON report goes to stdout or the file chosen with `--write`. Verbose output does not change the report or the exit status for findings.

## Choose a level

| Option | Purpose | Examples of information |
| --- | --- | --- |
| `--verbose` or `--verbose=1` | Get a concise overview. | Settings path, stage counts, skipped stages, final finding and file counts. |
| `--verbose=2` | Investigate a selection or matching decision. | Level 1 plus rule and file selection, directive origins, match counts, condition decisions, command and environment context. |
| `--verbose=3` | Inspect system details. | Levels 1 and 2 plus resolved settings, detailed directive records, detailed findings, and raw native streams. |

The levels are cumulative, subject to severity filtering. Level 3 output is verbose and for troubleshooting only (not a stable API format). Start at level 1 and increase it when you need more detail. `--verbose` accepts only levels 1, 2, and 3; it is a CLI option, not a JSON setting.

## Trace a direct Text search

Install sagrep and run the following from the repository root. The [sample file](../../examples/engines/text/source/regex/first.txt) contains the whole words `TOKEN` and `token`. The regex ignores case with `(?i)` and uses `\b` to skip partial matches such as `TOKEN42`. Direct Text does not require ast-grep.

```console
$ sagrep --run=text --run-regex='(?i)\btoken\b' examples/engines/text/source/regex/first.txt --verbose=1 --json
$ sagrep --run=text --run-regex='(?i)\btoken\b' examples/engines/text/source/regex/first.txt --verbose=2 --json
$ sagrep --run=text --run-regex='(?i)\btoken\b' examples/engines/text/source/regex/first.txt --verbose=3 --log-output=none --json
```

Each command reports two info findings in one file and exits 0. Level 1 shows stage counts, such as `Stage direct.text -> matches=2`. Level 2 also identifies the selected file and the search command. Level 3 adds the full direct settings; there is no native ast-grep output for a direct Text search. The exact log timestamps and paths depend on the environment.

When redirecting output, keep the two streams separate. For example, in a PowerShell or POSIX shell, this writes or replaces both files in the current directory:

```console
$ sagrep --run=text --run-regex='(?i)\btoken\b' examples/engines/text/source/regex/first.txt --verbose=2 --json > report.json 2> diagnostics.log
```

`report.json` contains the two-finding JSON report; `diagnostics.log` contains the diagnostic records. Choose different filenames if those files already exist.

## Investigate Scan and annotations

Message-only annotations (`doc`, `info`, `warning`, `todo`, and `error`) need no verbose option to appear in the report. Verbose summaries include the `annotation.messages` preparation count; level 2 links message findings to their YAML/Comment origins through `output.annotation`. Messages do not contribute to dynamic match counts. See [Annotations](../annotations/overview.md#output-a-message).

With ast-grep installed, run the [Comment Annotation sample](../../examples/annotations/comments/scan/source/sample.js) from the repository root:

```console
$ sagrep --config=examples/annotations/comments/scan/ --verbose=1 --log-output=none --json
$ sagrep --config=examples/annotations/comments/scan/ --verbose=2 --log-output=none --json
$ sagrep --config=examples/annotations/comments/scan/ --verbose=3 --log-output=none --json
```

Each command returns five warning/info findings in one file and exits 0. Scan generates rules in `examples/annotations/comments/scan/.gen/`. Level 1 shows aggregate progress. Level 2 adds decisions for individual directives, including their source, language, directive name, and match count. Use these records to check whether a directive was detected and whether its condition accepted the count. Level 3 adds detailed parsed directive and evaluation records; the example suppresses raw native streams so that those records are easier to find.

These are excerpts from the sample commands above. Timestamps vary, and the examples omit unrelated log lines.

**Level 1: stage totals**

```text
2026-11-02 02:12:33,267 [INFO] sagrep: Stage comment_selection -> candidates=1
2026-11-02 02:12:33,400 [INFO] sagrep: Stage comment_dynamic -> groups=4, matches=3
2026-11-02 02:12:33,400 [INFO] sagrep: Stage output.routes -> ast=1, text=0, annotation=4
2026-11-02 02:12:33,400 [INFO] sagrep: Stage output -> findings=5, files=1
```

The sample evaluated four Comment dynamic groups. Three produced match findings. The `require` directive found no matches and produced one finding at its declaration. The AST finding brings the total to five in one file.

**Level 2: individual directives**

```text
2026-11-02 02:12:33,935 [DEBUG] sagrep: Detail comment_dynamic -> source=examples/annotations/comments/scan/source/sample.js:0-15 language=JavaScript byte_offset=0 directive=fire matches=1
2026-11-02 02:12:33,935 [DEBUG] sagrep: Detail comment_dynamic -> source=examples/annotations/comments/scan/source/sample.js:16-42 language=JavaScript byte_offset=16 directive=require matches=0
```

Here `fire` found one match. `require` found none, which triggers a finding because the requirement was not met. The source suffix records the marker's byte range; the output report identifies the finding's match or origin location separately.

### Read the report and diagnostics together

Run the same Scan with level 2 diagnostics and the default text report:

```console
$ sagrep --config=examples/annotations/comments/scan/ --verbose=2
```

The command exits `0`. This is the complete stdout report:

```text
Result: PASSED (0 errors, 4 warnings)

Summary: 5 findings in 1 file
  Error: 0 / Warning: 4 / Info: 1 / Hint: 0

---
[Warning] sample-emit
  Emit call selected by apply
  at examples/annotations/comments/scan/source/sample.js:7:9

  7 | emit("TOKEN");

[Warning] Annotation (@fire / class)
  Found text "TOKEN" in "Example" class.
  at examples/annotations/comments/scan/source/sample.js:7:15

  7 | emit("TOKEN");

[Info] Annotation (@require / class)
  Required text "MISSING" was not found in "Example" class.
  declared at examples/annotations/comments/scan/source/sample.js:2:1

  - | MISSING

[Warning] Annotation (@deny / class)
  Disallowed text "TOKEN" was found in "Example" class.
  at examples/annotations/comments/scan/source/sample.js:7:15

  7 | emit("TOKEN");

[Warning] Annotation (@fire / global)
  Found text "OUTSIDE" in "examples/annotations/comments/scan/source/sample.js".
  at examples/annotations/comments/scan/source/sample.js:12:18

  12 | const outside = "OUTSIDE";


Completed.
```

On stderr, look for the configuration line to confirm which settings file was used. The timestamp is omitted below:

```text
[INFO] sagrep: Detail configuration -> settings_path=examples/annotations/comments/scan/sag-config.json
```

Level 3 includes full annotation inputs and retains the records from levels 1 and 2.

Structured source and selection paths are generally relative to the invocation directory and use forward slashes. A source location may include a byte range or a YAML declaration suffix.

## Control diagnostic output

Use `--verbose=3` in scripts that previously used `--debug`.

`--log-level` sets the minimum severity: `DEBUG`, `INFO`, `WARNING`, `ERROR`, or `CRITICAL`. With verbose enabled, the default is `DEBUG`; without verbose, it is `WARNING`. A higher threshold can hide records from any verbose level. Setting `--log-level=DEBUG` alone does not select a verbose level.

`--log-output` selects raw ast-grep streams: `none`, `stdout`, `stderr`, or `all`. Its default is `none` at levels 1 and 2 and `all` at level 3. Explicit selection overrides that default. Raw streams are DEBUG records, so they also need a severity threshold that permits DEBUG. `--log-output=none` does not hide required execution errors.

For example, to inspect level 3 details and native stderr for the Scan sample:

```console
$ sagrep --config=examples/annotations/comments/scan/ --verbose=3 --log-output=stderr --json
```

Native inspection at level 1 provides summaries; levels 2 and 3 provide entity details. Native AST output does not necessarily explain every exclusion. Direct Text logs measured candidate and selected file counts; an AST root count is not necessarily a count of candidate files.

For output formats, settings, and exit codes, see [CLI Options](cli.md). For the sample's rule and directive behavior, see [Annotations](../annotations/overview.md).
