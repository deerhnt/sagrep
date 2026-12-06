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
| `-p, --pattern PATTERN` | Structural AST pattern | Literal condition; exclusive with --regex |
| `--regex EXPRESSION` | Rejected | Regex condition; exclusive with --pattern |
| `-l, --lang LANG` | Optional language; auto detects from file extension | Rejected |
| `--selector KIND` | Select a node inside the pattern context | Rejected |
| `-k, --kind KIND` | Match a node kind | Rejected |

Empty conditions are errors. There is no `--run regex` engine or compatibility
alias. Shared settings/output/diagnostic/gitignore options remain available.
Protected `--no-rules-generation` and `--no-annotations` flags are accepted with
no direct-search effect. Direct Run skips managed YAML, generation, Annotation,
and occurrence evaluation. Source files are never rewritten.

Repeated `--find` predicates replace JSON `find_opts` and select files once.
Run AST mode consumes xargs batches; Run Text mode searches selected files in-process
without ast-grep or xargs. Both modes accept `find_bin_path` and
`ast_grep_bin_path` from explicit JSON settings. See [Find Execution](find_execution.md).

`--separate {0,1}` is Scan-only and is rejected by both Direct Run engines,
including dry run. JSON `separate` remains ignored. Run AST mode output retains
native node result units without managed splitting.

Run AST mode requires a pattern or kind. A selector requires a pattern. Kind queries with explicit language use an inline rule. Text uses the Python regex engine.

JSON settings are read only with explicit `--config`. CLI targets replace JSON
`scan_paths`; otherwise nonempty configured targets apply, then cwd is the
fallback. CLI targets are cwd-relative literal paths; configured targets are
settings-file-relative. Missing explicit targets are errors. Brackets in target
paths are literal. Auto delegates language detection to ast-grep.

Direct output shares the normal report schema. IDs are null; Text language is
`raw`. Text regex hints set `regex: true`. AST hints use the pattern or the kind. Coordinates retain original bytes and
one-based public line/column positions.

Direct matches use `info`, so successful direct reports are PASSED/exit 0,
including nonempty reports. Exit 1 means an
execution/configuration/I/O failure; use stderr to distinguish errors. Syntax,
invalid combinations, and invalid Text regex exit 2. Dry run validates arguments/settings/paths
and Text regex syntax, but does not validate native pattern/language syntax,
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
python -m sagrep --run text --pattern Needle tests/testdata/run/notes.txt --json
```

### text-literal-dot

A dot remains literal. Exit 0; 1 finding(s), 1 file(s).

<!-- run-example text-literal-dot exit=0 findings=1 files=1 -->
```console
python -m sagrep --run text --pattern a.b tests/testdata/run/notes.txt --json
```

### text-dash

Use equals for a condition starting with a hyphen. Exit 0; 1 finding(s), 1 file(s).

<!-- run-example text-dash exit=0 findings=1 files=1 -->
```console
python -m sagrep --run text --pattern=-flag tests/testdata/run/notes.txt --json
```

## Regex Text

### text-regex-dot

A dot is a regex wildcard. Exit 0; 2 finding(s), 1 file(s).

<!-- run-example text-regex-dot exit=0 findings=2 files=1 -->
```console
python -m sagrep --run text --regex a.b tests/testdata/run/notes.txt --json
```

### text-regex-case

Ignore case with an inline modifier. Exit 0; 2 finding(s), 1 file(s).

<!-- run-example text-regex-case exit=0 findings=2 files=1 -->
```console
python -m sagrep --run text --regex '(?i)needle' tests/testdata/run/notes.txt --json
```

### text-regex-lines

Match complete lines with case and multiline modifiers. Exit 0; 2 finding(s), 1 file(s).

<!-- run-example text-regex-lines exit=0 findings=2 files=1 -->
```console
python -m sagrep --run text --regex '(?im)^needle$' tests/testdata/run/notes.txt --json
```

### text-regex-dotall

Match across newlines with dot-all. Exit 0; 1 finding(s), 1 file(s).

<!-- run-example text-regex-dotall exit=0 findings=1 files=1 -->
```console
python -m sagrep --run text --regex '(?s)start.*end' tests/testdata/run/notes.txt --json
```

### text-regex-zero

Text supports a zero-width look-ahead match. Exit 0; 1 finding(s), 1 file(s).

<!-- run-example text-regex-zero exit=0 findings=1 files=1 -->
```console
python -m sagrep --run text --regex '(?=needle)' tests/testdata/run/notes.txt --json
```

### text-comments

Text includes the JavaScript comment as ordinary source text. Exit 0; 3 finding(s), 1 file(s).

<!-- run-example text-comments exit=0 findings=3 files=1 -->
```console
python -m sagrep --run text --regex 'foo\([0-9]+\)' tests/testdata/run/sample.js --json
```

## Paths and settings

### text-roots

Search two literal files in one invocation. Exit 0; 2 finding(s), 2 file(s).

<!-- run-example text-roots exit=0 findings=2 files=2 -->
```console
python -m sagrep --run text --pattern Needle tests/testdata/run/notes.txt tests/testdata/run/data.json --json
```

### text-directory

Recursively search a literal directory containing spaces and brackets. Exit 0; 1 finding(s), 1 file(s).

<!-- run-example text-directory exit=0 findings=1 files=1 -->
```console
python -m sagrep --json --run text --pattern foo -- 'tests/testdata/run/space [1]'
```

### text-config

Resolve configured targets relative to the settings file. Exit 0; 4 finding(s), 1 file(s).

<!-- run-example text-config exit=0 findings=4 files=1 -->
```console
python -m sagrep --run text --pattern foo --config tests/testdata/run/sag-config.json --json
```

### ast-path

Use a literal filename containing spaces, brackets, and a hyphen. Exit 0; 1 finding(s), 1 file(s).

<!-- run-example ast-path exit=0 findings=1 files=1 -->
```console
python -m sagrep --json --run ast --lang JavaScript --pattern 'foo($A)' -- 'tests/testdata/run/space [1]/-sample.js'
```

### ast-config

Use configuration-relative targets for AST search. Exit 0; 3 finding(s), 1 file(s).

<!-- run-example ast-config exit=0 findings=3 files=1 -->
```console
python -m sagrep --run ast --lang JavaScript --pattern 'foo($A)' --config tests/testdata/run/sag-config.json --json
```

### ast-config-override

CLI paths replace configured targets. Exit 0; 2 finding(s), 1 file(s).

<!-- run-example ast-config-override exit=0 findings=2 files=1 -->
```console
python -m sagrep --run ast --lang Python --pattern 'greet($A)' --config tests/testdata/run/sag-config.json tests/testdata/run/sample.py --json
```

### ast-no-gitignore

Disable gitignore filtering explicitly. Exit 0; 3 finding(s), 1 file(s).

<!-- run-example ast-no-gitignore exit=0 findings=3 files=1 -->
```console
python -m sagrep --run ast --lang JavaScript --pattern 'foo($A)' tests/testdata/run/sample.js --gitignore=0 --json
```

## No matches

### text-empty

No finding is a successful empty report. Exit 0; 0 finding(s), 0 file(s).

<!-- run-example text-empty exit=0 findings=0 files=0 -->
```console
python -m sagrep --run text --pattern absent-token tests/testdata/run/notes.txt --json
```

### ast-empty

An absent AST pattern returns no findings. Exit 0; 0 finding(s), 0 file(s).

<!-- run-example ast-empty exit=0 findings=0 files=0 -->
```console
python -m sagrep --run ast --lang JavaScript --pattern 'absent($A)' tests/testdata/run/sample.js --json
```

## Output and diagnostics

### text-default-output

Omit format to get the default human-readable report. Exit 0; 1 finding(s), 1 file(s).

<!-- run-example text-default-output exit=0 findings=1 files=1 -->
```console
python -m sagrep --run text --pattern Needle tests/testdata/run/notes.txt
```

### text-verbose

Level 2 shows operational decisions on stderr while stdout stays JSON.
Exit 0; 2 finding(s), 1 file(s).

<!-- run-example text-verbose exit=0 findings=2 files=1 -->
```console
python -m sagrep --run text --regex '(?i)needle' tests/testdata/run/notes.txt --verbose=2 --log-output none --json
```

### text-pretty-write

Write pretty JSON; the parent directory already exists. Exit 0; 1 finding(s), 1 file(s).

<!-- run-example text-pretty-write exit=0 findings=1 files=1 -->
```console
python -m sagrep --run text --pattern Needle tests/testdata/run/notes.txt --json=pretty --write reports/run-reference-report.json
```

### text-system-verbose

Level 3 shows full direct settings without inventing native inspection or raw
ast-grep output for Text Search. Exit 0; 2 finding(s), 1 file(s).

<!-- run-example text-system-verbose exit=0 findings=2 files=1 -->
```console
python -m sagrep --run text --regex '(?i)needle' tests/testdata/run/notes.txt --verbose=3 --json
```

### ast-summary-verbose

Level 1 shows measured counts and native summary inspection without internal
model dumps. Exit 0; 3 finding(s), 1 file(s).

<!-- run-example ast-summary-verbose exit=0 findings=3 files=1 -->
```console
python -m sagrep --run ast --lang JavaScript --pattern 'foo($A)' tests/testdata/run/sample.js --verbose=1 --json
```

## AST patterns

### ast-calls

Match calls structurally; the comment is excluded. Exit 0; 3 finding(s), 1 file(s).

<!-- run-example ast-calls exit=0 findings=3 files=1 -->
```console
python -m sagrep --run ast --lang JavaScript --pattern 'foo($A)' tests/testdata/run/sample.js --json
```

### ast-console

Match a member call with one metavariable. Exit 0; 1 finding(s), 1 file(s).

<!-- run-example ast-console exit=0 findings=1 files=1 -->
```console
python -m sagrep --run ast --lang JavaScript --pattern 'console.log($A)' tests/testdata/run/sample.js --json
```

### ast-python

Search Python without settings or generated rules. Exit 0; 1 finding(s), 1 file(s).

<!-- run-example ast-python exit=0 findings=1 files=1 -->
```console
python -m sagrep --run ast --lang Python --pattern 'print($A)' tests/testdata/run/sample.py --json
```

### ast-json

Native Json selection is independent of the Annotation language catalog. Exit 0; 1 finding(s), 1 file(s).

<!-- run-example ast-json exit=0 findings=1 files=1 -->
```console
python -m sagrep --run ast --pattern '"Needle"' tests/testdata/run/data.json --json
```

### ast-quoted-pattern

Match a quoted string argument. Exit 0; 1 finding, 1 file.

<!-- run-example ast-quoted-pattern exit=0 findings=1 files=1 -->
```console
python -m sagrep --run ast --lang JavaScript --pattern 'foo("Needle")' tests/testdata/run/sample.js --json
```

## Dry run

### text-preview

Preview a regex Text command without matching. Exit 0; command preview, no report.

<!-- run-example text-preview exit=0 findings=- files=- -->
```console
python -m sagrep --run text --regex '(?im)^needle$' tests/testdata/run/notes.txt --dry-run --json
```

### ast-preview

Preview a kind search without executing ast-grep. Exit 0; command preview, no report.

<!-- run-example ast-preview exit=0 findings=- files=- -->
```console
python -m sagrep --run ast --lang JavaScript --kind call_expression tests/testdata/run/sample.js --dry-run --json
```

## Errors

### invalid-mode

Regex is a condition option, not a third engine. Exit 2; expected error on stderr.

<!-- run-example invalid-mode exit=2 findings=- files=- -->
```console
python -m sagrep --run regex --pattern needle tests/testdata/run/notes.txt --json
```

### invalid-text-both

Text rejects simultaneous literal and regex conditions. Exit 2; expected error on stderr.

<!-- run-example invalid-text-both exit=2 findings=- files=- -->
```console
python -m sagrep --run text --pattern needle --regex needle tests/testdata/run/notes.txt --json
```

### invalid-ast-missing-pattern

Run AST mode rejects the Text-only regex option. Exit 2; expected error on stderr.

<!-- run-example invalid-ast-missing-pattern exit=2 findings=- files=- -->
```console
python -m sagrep --run ast --lang JavaScript --regex foo tests/testdata/run/sample.js --json
```

### invalid-text-regex

Text validates regex syntax before reading targets. Exit 2; expected error on stderr.

<!-- run-example invalid-text-regex exit=2 findings=- files=- -->
```console
python -m sagrep --run text --regex '[' tests/testdata/run/notes.txt --json
```

### invalid-ast-regex

Run AST mode rejects the regex option even with a pattern. Exit 2; expected error on stderr.

<!-- run-example invalid-ast-regex exit=2 findings=- files=- -->
```console
python -m sagrep --run ast --lang JavaScript --pattern 'foo($A)' --regex '[' tests/testdata/run/sample.js --json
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
