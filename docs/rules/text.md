# Text Rules

[Documentation](../README.md) / Rule authoring

Text rules search literal strings and regular expressions in file contents. Use them for documentation, configuration, logs, and source tokens that should also match inside comments. Save rules when you want reusable scopes, messages, severity, and count conditions. For one-off searches, use [Direct Text](../search/run.md#literal-text-search).

Use `severity: info`, `severity: warning`, `severity: error`, or `severity: hint`. Reports retain JSON `warning` and display text `Warning`; `hint` stays distinct from `info`. Error findings alone cause report failure.

## Write Text rules

Select Text Search with `engine: text`; `engine: ast` or omission selects AST.

Install sagrep and ast-grep for Scan. Direct Text needs no ast-grep executable, but this page uses the Scan workflow. Create `text-demo` with the following four files; `.gen/` is created when the command runs:

```text
text-demo/
  sag-config.json
  sgconfig.yml
  .rules/
    checks.yml
  source/
    notes.txt
```

Save `sag-config.json`:

```json
{
  "env_path": ".",
  "scan_paths": ["source"],
  "no_annotations": true
}
```

Save `sgconfig.yml`:

```yaml
ruleDirs: [.gen]
```

Save `source/notes.txt` with exactly these three lines:

```text
TOKEN
token
a.b axb
```

Save the complete `.rules/checks.yml`:

```yaml
base:
  files: [source/*.txt]
---
id: text-token-literal
engine: text
severity: info
message: Review the uppercase token.
pattern: TOKEN
---
id: text-token-case
engine: text
severity: warning
message: Review either spelling of token.
regex: '(?i)token'
---
id: text-dot-regex
engine: text
severity: warning
message: Review a three-character expression.
regex: '\ba.b\b'
---
id: text-license-missing
engine: text
severity: error
message: License marker is missing.
pattern: SPDX-License-Identifier
occurs:
  eq: 0
```

Each `---` separates YAML documents. The Base supplies file defaults to all four rules in this file. Text `pattern` is a literal value at the top level; AST rules instead put `pattern` under `rule`. Do not supply `language` or `languages` on a Text rule, even when searching source files.

The [shared YAML guide](yaml_extend.md#select-files-with-files) explains where file paths start and how a rule overrides an inherited scope.

From the directory **containing** `text-demo`, run:

```console
$ sagrep --config=text-demo/ --json=pretty
```

This returns **six findings in one file** and exits 1:

| Rule | Findings | Why |
| --- | --- | --- |
| `text-token-literal` | 1 | Only uppercase `TOKEN` matches. |
| `text-token-case` | 2 | `(?i)` also accepts lowercase `token`. |
| `text-dot-regex` | 2 | Between word boundaries, dot matches both `.` and `x`: `a.b` and `axb`. |
| `text-license-missing` | 1 | The required marker is absent; the finding has no matched location. |

The missing-marker finding does not add a second file to the summary. Its message explains the problem even though there is no text to highlight.

## Literal and regex conditions

Use `pattern` when punctuation should be treated literally. For example, changing the dot rule from `regex: '\ba.b\b'` to `pattern: a.b` reduces that rule's findings from two to one. To retain regex mode but match a literal dot, write `regex: 'a\.b'`. Quote backslash-heavy YAML regexes with single quotes so YAML does not interpret the backslashes as double-quoted escape sequences.

Text regex uses Python's `regex` package. Common inline flags are `(?i)` for case-insensitive matching, `(?m)` for line anchors, and `(?s)` for dot across newlines. Direct examples with multiline input are in [Direct Run](../search/run.md#regex-text-search).

YAML Text conditions have explicit expansion rules. `pattern` adds a literal search. `regex` adds a literal search for its raw spelling **and** a regex search. With both fields, all three conditions contribute findings:

```yaml
id: combined-token
engine: text
files: [source/*.txt]
pattern: TOKEN
regex: '(?i)token'
```

This rule produces three findings on `notes.txt`: `pattern` finds uppercase `TOKEN`, the regex finds uppercase and lowercase, and the raw literal spelling `(?i)token` is absent. Overlapping results from the conditions are retained.

For a bare `regex: a.b`, the raw literal spelling also occurs, so that rule returns **three** findings here: literal `a.b`, regex `a.b`, and regex `axb`. This behavior is part of the YAML Text contract and also affects `occurs` counts. The tutorial's `\ba.b\b` expression has no raw literal occurrence and returns only its two regex matches. Direct Text's `--run-regex` executes one regex condition and does not add this literal search.

## Scope and count changes

Use `files` to select the file contents to search, `file_extensions` to restrict a directory scope by extension, and `base` to share defaults. See [Shared YAML settings](yaml_extend.md) for path resolution, glob behavior, and how filters affect the result.

Place `occurs` beside `pattern` or `regex` to check the total across the selected files. A rule can report a missing value when the total is zero. See [Match counts with `occurs`](occurs.md#text-example-count-a-token-across-files) for a two-file Text example and the count settings.

## Add text-search rules to an existing AST project

Use ordinary Text Search for log files, documentation, configuration text, or tokens that should also match inside comments. No programming language is required. Unlike dynamic Annotation directives, it does not mask code comments.

This is a small multi-document rule file for the AST walkthrough's `src/` layout:

```yaml
base:
  files: [src/**/*.py]
---
id: find-emit-text
engine: text
message: Review literal emit text.
severity: info
pattern: emit
---
id: find-numeric-call-text
engine: text
message: Review a call with a numeric argument.
regex: 'emit\([0-9]+\)'
---
id: require-license-text
engine: text
message: License marker is missing.
pattern: SPDX-License-Identifier
occurs:
  eq: 0
```

Save it in `ast-demo/.rules/text.yml` from [AST Rules](ast.md), then run from the directory containing `ast-demo`:

```console
$ sagrep --config=ast-demo/ --rule-filter='^find-.*-text$|^require-license-text$' --json
```

With that guide's unchanged sources, the report has five findings in one file: three literal `emit` matches, one `emit(2)` regex match in `demo.py`, and one locationless license-marker absence. It exits 1. The absence finding has no matched file, so it does not add another file to the summary.

Text rules use Python's `regex` package; inline modifiers such as `(?i)` enable case-insensitive matching. Native AST regex uses ast-grep's engine; dynamic Annotation regex uses Python `re`. Do not assume patterns are interchangeable. Use YAML single quotes for regexes with backslashes, as above, to avoid YAML double-quoted escape processing. Setting both `pattern` and `regex` combines their matches rather than making the regex a filter on the literal result.
