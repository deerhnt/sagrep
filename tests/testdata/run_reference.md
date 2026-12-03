# Direct Run: Specification and Executable Examples

Run these commands from the `sagrep` project root with the package installed in
its Python environment. AST examples require ast-grep on PATH. Text examples do
not require ast-grep. Sample finding/file counts were previously checked against
`tests/testdata/run` on Windows, Python 3.11.0, ast-grep 0.42.1.
Exit expectations below follow the current severity-based output contract.

## Contract

| Option | AST search | Text search |
| --- | --- | --- |
| `--run` | `ast` | `text` |
| `--run-pattern EXPRESSION` | Required structural AST pattern | Literal condition; exclusive with run-regex |
| `--run-regex EXPRESSION` | Optional filter on matched AST node text | Regex condition; exclusive with run-pattern |
| `--run-lang LANGUAGE` | Required native language | Rejected |

Empty conditions are errors. There is no `--run regex` engine or compatibility
alias. Shared settings/output/diagnostic/gitignore options remain available.
Protected `--no-rules-generation` and `--no-annotations` flags are accepted with
no direct-search effect. Direct Run skips managed YAML, generation, Annotation,
and occurrence evaluation. Source files are never rewritten.

Repeated `--find` predicates replace JSON `find_opts` and select files once.
Direct AST consumes xargs batches; Direct Text searches selected files in-process
without ast-grep or xargs. Both modes accept `find_bin_path` and
`ast_grep_bin_path` from explicit JSON settings. See [Find Execution](find_execution.md).

`--separate {0,1}` is Scan-only and is rejected by both Direct Run engines,
including dry run. JSON `separate` remains ignored. Direct AST output retains
native node result units without managed splitting.

AST regex uses an owned inline native rule, without a temporary file or managed
RuleEntry. The AST pattern must supply a positive node kind; a wildcard-only `$A`
pattern is insufficient for this native regex rule. The regex tests the matched
node's complete text and succeeds on a substring unless anchored. Findings retain
the whole AST node span. AST uses Rust regex: look-around and backreferences are
not supported. Text uses the project's Python `regex` engine, including its
look-around, inline flags, multiline, dot-all, and zero-width behavior. Do not
assume identical dialects or identical file selection.

JSON settings are read only with explicit `--config`. CLI targets replace JSON
`scan_paths`; otherwise nonempty configured targets apply, then cwd is the
fallback. CLI targets are cwd-relative literal paths; configured targets are
settings-file-relative. Missing explicit targets are errors. Brackets in target
paths are literal, not CLI globs. Both native AST forms isolate unrelated native
project configuration by explicitly selecting the OS null device as config.

Direct output shares the normal report schema. IDs are null; Text language is
`raw`. A regex search hint contains the regex with `regex: true`; for AST it is a
representative hint and omits the structural pattern. AST pattern-only hints
contain that pattern with `regex: false`. Coordinates retain original bytes and
one-based public line/column positions.

Direct matches use `info`, so successful direct reports are PASSED/exit 0,
including nonempty reports. Exit 1 means an
execution/configuration/I/O failure; use stderr to distinguish errors. Syntax,
invalid combinations, and invalid Text regex exit 2. AST regex validity is checked
by native execution and errors exit 1. Dry run validates arguments/settings/paths
and Text regex syntax, but does not validate native regex/pattern/language syntax,
match sources, enumerate directories, run processes, generate rules, or write
reports. Output format does not change preview text. Native previews use the
existing shell-style display quoting; they are descriptive and not a guarantee
of copy/paste compatibility with every shell. The sample commands below use
single quotes that work in PowerShell and POSIX shells.

## Fixtures and verification

| Fixture | Purpose |
| --- | --- |
| `sample.js` | Three real foo calls, one console call, one commented foo call |
| `sample.py` | One print call and two greet calls |
| `notes.txt` | Case, literal dots, regex, multiline, zero-width, and hyphen values |
| `data.json` | Text and native Json searching |
| `space [1]/-sample.js` | Literal special-character target paths |
| `sag-config.json` | Relative target roots and unlimited excerpt settings |

The output example writes `reports/run-reference-report.json`; its parent
exists in the project. Automated example tests execute the exact commands in an
isolated project-layout copy, verify the stated status/counts, and check source
snapshots. Inline comments before each command carry those checked expectations.

## Literal Text

### text-literal

Case-sensitive literal search. Exit 0; 1 finding(s), 1 file(s).

<!-- run-example text-literal exit=0 findings=1 files=1 -->
```console
python -m sagrep --run text --run-pattern Needle tests/testdata/run/notes.txt --json
```

### text-literal-dot

A dot remains literal. Exit 0; 1 finding(s), 1 file(s).

<!-- run-example text-literal-dot exit=0 findings=1 files=1 -->
```console
python -m sagrep --run text --run-pattern a.b tests/testdata/run/notes.txt --json
```

### text-dash

Use equals for a condition starting with a hyphen. Exit 0; 1 finding(s), 1 file(s).

<!-- run-example text-dash exit=0 findings=1 files=1 -->
```console
python -m sagrep --run text --run-pattern=-flag tests/testdata/run/notes.txt --json
```

## Regex Text

### text-regex-dot

A dot is a regex wildcard. Exit 0; 2 finding(s), 1 file(s).

<!-- run-example text-regex-dot exit=0 findings=2 files=1 -->
```console
python -m sagrep --run text --run-regex a.b tests/testdata/run/notes.txt --json
```

### text-regex-case

Ignore case with an inline modifier. Exit 0; 2 finding(s), 1 file(s).

<!-- run-example text-regex-case exit=0 findings=2 files=1 -->
```console
python -m sagrep --run text --run-regex '(?i)needle' tests/testdata/run/notes.txt --json
```

### text-regex-lines

Match complete lines with case and multiline modifiers. Exit 0; 2 finding(s), 1 file(s).

<!-- run-example text-regex-lines exit=0 findings=2 files=1 -->
```console
python -m sagrep --run text --run-regex '(?im)^needle$' tests/testdata/run/notes.txt --json
```

### text-regex-dotall

Match across newlines with dot-all. Exit 0; 1 finding(s), 1 file(s).

<!-- run-example text-regex-dotall exit=0 findings=1 files=1 -->
```console
python -m sagrep --run text --run-regex '(?s)start.*end' tests/testdata/run/notes.txt --json
```

### text-regex-zero

Text supports a zero-width look-ahead match. Exit 0; 1 finding(s), 1 file(s).

<!-- run-example text-regex-zero exit=0 findings=1 files=1 -->
```console
python -m sagrep --run text --run-regex '(?=needle)' tests/testdata/run/notes.txt --json
```

### text-comments

Text includes the JavaScript comment as ordinary source text. Exit 0; 3 finding(s), 1 file(s).

<!-- run-example text-comments exit=0 findings=3 files=1 -->
```console
python -m sagrep --run text --run-regex 'foo\([0-9]+\)' tests/testdata/run/sample.js --json
```

## Paths and settings

### text-roots

Search two literal files in one invocation. Exit 0; 2 finding(s), 2 file(s).

<!-- run-example text-roots exit=0 findings=2 files=2 -->
```console
python -m sagrep --run text --run-pattern Needle tests/testdata/run/notes.txt tests/testdata/run/data.json --json
```

### text-directory

Recursively search a literal directory containing spaces and brackets. Exit 0; 1 finding(s), 1 file(s).

<!-- run-example text-directory exit=0 findings=1 files=1 -->
```console
python -m sagrep --json --run text --run-pattern foo -- 'tests/testdata/run/space [1]'
```

### text-config

Resolve configured targets relative to the settings file. Exit 0; 4 finding(s), 1 file(s).

<!-- run-example text-config exit=0 findings=4 files=1 -->
```console
python -m sagrep --run text --run-pattern foo --config tests/testdata/run/sag-config.json --json
```

### ast-path

Use a literal filename containing spaces, brackets, and a hyphen. Exit 0; 1 finding(s), 1 file(s).

<!-- run-example ast-path exit=0 findings=1 files=1 -->
```console
python -m sagrep --json --run ast --run-lang JavaScript --run-pattern 'foo($A)' -- 'tests/testdata/run/space [1]/-sample.js'
```

### ast-config

Use configuration-relative targets for AST search. Exit 0; 3 finding(s), 1 file(s).

<!-- run-example ast-config exit=0 findings=3 files=1 -->
```console
python -m sagrep --run ast --run-lang JavaScript --run-pattern 'foo($A)' --config tests/testdata/run/sag-config.json --json
```

### ast-config-override

CLI paths replace configured targets. Exit 0; 2 finding(s), 1 file(s).

<!-- run-example ast-config-override exit=0 findings=2 files=1 -->
```console
python -m sagrep --run ast --run-lang Python --run-pattern 'greet($A)' --config tests/testdata/run/sag-config.json tests/testdata/run/sample.py --json
```

### ast-no-gitignore

Disable gitignore filtering explicitly. Exit 0; 3 finding(s), 1 file(s).

<!-- run-example ast-no-gitignore exit=0 findings=3 files=1 -->
```console
python -m sagrep --run ast --run-lang JavaScript --run-pattern 'foo($A)' tests/testdata/run/sample.js --gitignore=0 --json
```

## No matches

### text-empty

No finding is a successful empty report. Exit 0; 0 finding(s), 0 file(s).

<!-- run-example text-empty exit=0 findings=0 files=0 -->
```console
python -m sagrep --run text --run-pattern absent-token tests/testdata/run/notes.txt --json
```

### ast-empty

An absent AST pattern returns no findings. Exit 0; 0 finding(s), 0 file(s).

<!-- run-example ast-empty exit=0 findings=0 files=0 -->
```console
python -m sagrep --run ast --run-lang JavaScript --run-pattern 'absent($A)' tests/testdata/run/sample.js --json
```

## Output and diagnostics

### text-default-output

Omit format to get the default human-readable report. Exit 0; 1 finding(s), 1 file(s).

<!-- run-example text-default-output exit=0 findings=1 files=1 -->
```console
python -m sagrep --run text --run-pattern Needle tests/testdata/run/notes.txt
```

### text-verbose

Level 2 shows operational decisions on stderr while stdout stays JSON.
Exit 0; 2 finding(s), 1 file(s).

<!-- run-example text-verbose exit=0 findings=2 files=1 -->
```console
python -m sagrep --run text --run-regex '(?i)needle' tests/testdata/run/notes.txt --verbose=2 --log-output none --json
```

### text-pretty-write

Write pretty JSON; the parent directory already exists. Exit 0; 1 finding(s), 1 file(s).

<!-- run-example text-pretty-write exit=0 findings=1 files=1 -->
```console
python -m sagrep --run text --run-pattern Needle tests/testdata/run/notes.txt --json=pretty --write reports/run-reference-report.json
```

### ast-regex-verbose

Level 3 includes complete effective settings and native entity inspection.
This example suppresses raw native streams; the public report is unchanged.
Exit 0; 2 finding(s), 1 file(s).

<!-- run-example ast-regex-verbose exit=0 findings=2 files=1 -->
```console
python -m sagrep --run ast --run-lang JavaScript --run-pattern 'foo($A)' --run-regex '^foo\([0-9]+\)$' tests/testdata/run/sample.js --verbose=3 --log-output none --json
```

### text-system-verbose

Level 3 shows full direct settings without inventing native inspection or raw
ast-grep output for Text Search. Exit 0; 2 finding(s), 1 file(s).

<!-- run-example text-system-verbose exit=0 findings=2 files=1 -->
```console
python -m sagrep --run text --run-regex '(?i)needle' tests/testdata/run/notes.txt --verbose=3 --json
```

### ast-summary-verbose

Level 1 shows measured counts and native summary inspection without internal
model dumps. Exit 0; 3 finding(s), 1 file(s).

<!-- run-example ast-summary-verbose exit=0 findings=3 files=1 -->
```console
python -m sagrep --run ast --run-lang JavaScript --run-pattern 'foo($A)' tests/testdata/run/sample.js --verbose=1 --json
```

## AST patterns

### ast-calls

Match calls structurally; the comment is excluded. Exit 0; 3 finding(s), 1 file(s).

<!-- run-example ast-calls exit=0 findings=3 files=1 -->
```console
python -m sagrep --run ast --run-lang JavaScript --run-pattern 'foo($A)' tests/testdata/run/sample.js --json
```

### ast-console

Match a member call with one metavariable. Exit 0; 1 finding(s), 1 file(s).

<!-- run-example ast-console exit=0 findings=1 files=1 -->
```console
python -m sagrep --run ast --run-lang JavaScript --run-pattern 'console.log($A)' tests/testdata/run/sample.js --json
```

### ast-python

Search Python without settings or generated rules. Exit 0; 1 finding(s), 1 file(s).

<!-- run-example ast-python exit=0 findings=1 files=1 -->
```console
python -m sagrep --run ast --run-lang Python --run-pattern 'print($A)' tests/testdata/run/sample.py --json
```

### ast-json

Native Json selection is independent of the Annotation language catalog. Exit 0; 1 finding(s), 1 file(s).

<!-- run-example ast-json exit=0 findings=1 files=1 -->
```console
python -m sagrep --run ast --run-lang Json --run-pattern '"Needle"' tests/testdata/run/data.json --json
```

## AST regex filters

### ast-regex-numbers

Keep only calls whose complete node text has a numeric argument. Exit 0; 2 finding(s), 1 file(s).

<!-- run-example ast-regex-numbers exit=0 findings=2 files=1 -->
```console
python -m sagrep --run ast --run-lang JavaScript --run-pattern 'foo($A)' --run-regex '^foo\([0-9]+\)$' tests/testdata/run/sample.js --json
```

### ast-regex-one

Refine a structural match to foo(20). Exit 0; 1 finding(s), 1 file(s).

<!-- run-example ast-regex-one exit=0 findings=1 files=1 -->
```console
python -m sagrep --run ast --run-lang JavaScript --run-pattern 'foo($A)' --run-regex '^foo\(20\)$' tests/testdata/run/sample.js --json
```

### ast-regex-case

Native Rust regex supports inline case handling. Exit 0; 1 finding(s), 1 file(s).

<!-- run-example ast-regex-case exit=0 findings=1 files=1 -->
```console
python -m sagrep --run ast --run-lang JavaScript --run-pattern 'foo($A)' --run-regex '(?i)needle' tests/testdata/run/sample.js --json
```

### ast-python-regex

Refine Python call nodes with a text regex. Exit 0; 1 finding(s), 1 file(s).

<!-- run-example ast-python-regex exit=0 findings=1 files=1 -->
```console
python -m sagrep --run ast --run-lang Python --run-pattern 'greet($A)' --run-regex world tests/testdata/run/sample.py --json
```

### ast-quoted-pattern

Match a quoted string argument and filter its node text with quoted regex text. Exit 0; 1 finding(s), 1 file(s).

<!-- run-example ast-quoted-pattern exit=0 findings=1 files=1 -->
```console
python -m sagrep --run ast --run-lang JavaScript --run-pattern 'foo("Needle")' --run-regex '"Needle"' tests/testdata/run/sample.js --json
```

## Dry run

### text-preview

Preview a regex Text command without matching. Exit 0; command preview, no report.

<!-- run-example text-preview exit=0 findings=- files=- -->
```console
python -m sagrep --run text --run-regex '(?im)^needle$' tests/testdata/run/notes.txt --dry-run --json
```

### ast-preview

Preview the owned inline AST rule without running native search. Exit 0; command preview, no report.

<!-- run-example ast-preview exit=0 findings=- files=- -->
```console
python -m sagrep --run ast --run-lang JavaScript --run-pattern 'foo($A)' --run-regex '^foo\([0-9]+\)$' tests/testdata/run/sample.js --dry-run --json
```

## Errors

### invalid-mode

Regex is a condition option, not a third engine. Exit 2; expected error on stderr.

<!-- run-example invalid-mode exit=2 findings=- files=- -->
```console
python -m sagrep --run regex --run-pattern needle tests/testdata/run/notes.txt --json
```

### invalid-text-both

Text rejects simultaneous literal and regex conditions. Exit 2; expected error on stderr.

<!-- run-example invalid-text-both exit=2 findings=- files=- -->
```console
python -m sagrep --run text --run-pattern needle --run-regex needle tests/testdata/run/notes.txt --json
```

### invalid-ast-missing-pattern

AST regex still requires a structural pattern. Exit 2; expected error on stderr.

<!-- run-example invalid-ast-missing-pattern exit=2 findings=- files=- -->
```console
python -m sagrep --run ast --run-lang JavaScript --run-regex foo tests/testdata/run/sample.js --json
```

### invalid-text-regex

Text validates regex syntax before reading targets. Exit 2; expected error on stderr.

<!-- run-example invalid-text-regex exit=2 findings=- files=- -->
```console
python -m sagrep --run text --run-regex '[' tests/testdata/run/notes.txt --json
```

### invalid-ast-regex

Native AST regex syntax errors return an execution error. Exit 1; expected error on stderr.

<!-- run-example invalid-ast-regex exit=1 findings=- files=- -->
```console
python -m sagrep --run ast --run-lang JavaScript --run-pattern 'foo($A)' --run-regex '[' tests/testdata/run/sample.js --json
```

### invalid-ast-lookahead

Rust regex does not support Text-style look-around. Exit 1; expected error on stderr.

<!-- run-example invalid-ast-lookahead exit=1 findings=- files=- -->
```console
python -m sagrep --run ast --run-lang JavaScript --run-pattern 'foo($A)' --run-regex '(?=foo)' tests/testdata/run/sample.js --json
```

### invalid-ast-broad-pattern

A wildcard-only AST pattern supplies no positive node kind for native regex rules. Exit 1; expected error on stderr.

<!-- run-example invalid-ast-broad-pattern exit=1 findings=- files=- -->
```console
python -m sagrep --run ast --run-lang JavaScript --run-pattern '$A' --run-regex foo tests/testdata/run/sample.js --json
```

## Verification result

On 2026-10-27 the full suite passed: **2,945 tests**, with the existing Tree-sitter
DeprecationWarning. It includes all 40 command examples, a check that every
console example has executable expectations, source snapshots, and regression
coverage for isolation from malformed native project configuration. Quoted AST
and Json examples were additionally executed directly through PowerShell.

## Related reference

See [CLI and JSON settings](cli_configuration.md), [output reports](output_formats.md),
and [language definitions](language_definitions.md). Other native versions and
platforms remain unverified; the existing Tree-sitter warning is separate.
