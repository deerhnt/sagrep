# Raw Rules

[Documentation](../README.md) / Rule authoring

The Raw engine searches literal text and regular expressions in file contents without parsing syntax. Use Raw rules for documentation, configuration, logs, and source tokens that should also match inside comments. Save rules when you want reusable scopes, messages, severity, and count conditions. For one-off searches, use the Raw engine in [Direct Run](../workflows/run.md#literal-raw-search).

Use `severity: info`, `severity: warning`, `severity: error`, or `severity: hint`. Reports retain JSON `warning` and display text `Warning`; `hint` stays distinct from `info`. Error findings alone cause report failure.

## Write Raw rules

Set `engine: raw` and put `pattern` (case-sensitive literal text) or `regex` at the top level. Raw rules do not accept `language` or `languages`. An omitted `engine` selects the AST engine, where the condition belongs under `rule`. See [AST rules](ast.md).

Follow the [sagrep installation guide](../getting-started.md#install) to run this example. Create `raw-demo` with the following four files. Scan creates `.gen/` when it runs.

```text
raw-demo/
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
id: raw-token-literal
engine: raw
severity: info
message: Review the uppercase token.
pattern: TOKEN
---
id: raw-token-case
engine: raw
severity: warning
message: Review either spelling of token.
regex: '(?i)token'
---
id: raw-dot-regex
engine: raw
severity: warning
message: Review a three-character expression.
regex: '\ba.b\b'
---
id: raw-license-missing
engine: raw
severity: error
message: License marker is missing.
pattern: SPDX-License-Identifier
occurs:
  eq: 0
```

Each `---` separates YAML documents. The Base supplies file defaults to all four rules in this file. Raw `pattern` is a literal value at the top level; AST rules instead put `pattern` under `rule`. Do not supply `language` or `languages` on a Raw rule, even when searching source files.

The [shared YAML guide](yaml_extend.md#select-files-with-files) explains where file paths start and how a rule overrides an inherited scope.

From the directory **containing** `raw-demo`, run:

```console
$ sagrep --config=raw-demo/ --json=pretty
```

This returns **six findings in one file** and exits 1:

| Rule | Findings | Why |
| --- | --- | --- |
| `raw-token-literal` | 1 | Only uppercase `TOKEN` matches. |
| `raw-token-case` | 2 | `(?i)` also accepts lowercase `token`. |
| `raw-dot-regex` | 2 | Between word boundaries, dot matches both `.` and `x`: `a.b` and `axb`. |
| `raw-license-missing` | 1 | The required marker is absent; the finding has no matched location. |

The missing-marker finding does not add a second file to the summary. Its message explains the problem even though there is no text to highlight.

## Literal and regex conditions

Use `pattern` when punctuation should be treated literally. For example, changing the dot rule from `regex: '\ba.b\b'` to `pattern: a.b` reduces that rule's findings from two to one. To retain regex mode but match a literal dot, write `regex: 'a\.b'`. Quote backslash-heavy YAML regexes with single quotes so YAML does not interpret the backslashes as double-quoted escape sequences.

Raw regex uses Python's `regex` package. Common inline flags are `(?i)` for case-insensitive matching, `(?m)` for line anchors, and `(?s)` for dot across newlines. Direct examples with multiline input are in [Direct Run](../workflows/run.md#regex-raw-search).

YAML Raw conditions have explicit expansion rules. `pattern` adds a literal search. `regex` adds a literal search for its raw spelling **and** a regex search. With both fields, all three conditions contribute findings:

```yaml
id: combined-token
engine: raw
files: [source/*.txt]
pattern: TOKEN
regex: '(?i)token'
```

This rule produces three findings on `notes.txt`: `pattern` finds uppercase `TOKEN`, the regex finds uppercase and lowercase, and the raw literal spelling `(?i)token` is absent. Overlapping results from the conditions are retained.

For a bare `regex: a.b`, the raw literal spelling also occurs, so that rule returns **three** findings here: literal `a.b`, regex `a.b`, and regex `axb`. This behavior is part of the YAML Raw contract and also affects `occurs` counts. The tutorial's `\ba.b\b` expression has no raw literal occurrence and returns only its two regex matches. The Raw engine in Direct Run's `--regex` executes one regex condition and does not add this literal search.

## Extended regex features

Because the Raw engine uses Python's third-party [`regex`](https://pypi.org/project/regex/) package rather than the standard-library `re` module, both YAML Raw rules (`regex:`) and Direct Run (`--raw --regex`) support extended regular expression features not available in `re`.

| Feature | Pattern | Example match | Use case |
| --- | --- | --- | --- |
| Variable-length lookbehind | `(?<=return\s+)\w+\(` | `compute(` in `return   compute(x)` | Match tokens preceded by variable whitespace or prefixes without including the prefix. |
| Unicode properties | `\p{Lu}\p{Ll}+` | `Café` in `Café API naïve` | Match Unicode categories or scripts (such as `\p{Greek}+` or `\p{Cyrillic}+`). |
| Match start reset (`\K`) | `host\s*=\s*\K"[^"]+"` | `"db.internal"` in `host = "db.internal"` | Report only the value span while requiring a preceding key. |
| Recursive patterns | `\((?:[^()]++\|(?R))*\)` | `(a, inner(b, c))` in `call(a, inner(b, c))` | Match balanced nested delimiters such as function argument lists. |
| Fuzzy matching | `\b(?:authentication){e<=1:[A-Za-z]}\b` | `authntication`, `authentication` | Find typos or near-matches within an edit-distance limit in docs or comments. |
| Possessive quantifiers | `"(?:[^"\\]++\|\\.)*"` | `"a\"b"` in `const s = "a\"b";` | Avoid catastrophic backtracking on long or unterminated quoted strings. |

### Fuzzy matching edit types (`i`, `d`, `s`, `e`)

Fuzzy constraints in `regex` can limit insertions (`i`), deletions (`d`), substitutions (`s`), or total edits (`e`). Given the input `color colour colr col0r`:

| Constraint | Type | Pattern | Matches |
| --- | --- | --- | --- |
| `i<=1` | Insertion (extra character) | `\b(?:color){i<=1:[a-z]}\b` | `color`, `colour` |
| `d<=1` | Deletion (missing character) | `\b(?:color){d<=1}\b` | `color`, `colr` |
| `s<=1` | Substitution (replaced character) | `\b(?:color){s<=1:[0-9a-z]}\b` | `color`, `col0r` |
| `e<=1` | Any error (`i`, `d`, or `s`) | `\b(?:color){e<=1:[0-9a-z]}\b` | `color`, `colour`, `colr`, `col0r` |

Restricting the edit character class (such as `:[a-z]` or `:[0-9a-z]`) keeps insertions and substitutions from consuming surrounding spaces or punctuation.

### Direct Run CLI examples

All of the patterns above work directly with `--raw --regex`:

```console
# Variable-length lookbehind, Unicode properties, \K, recursion, and possessive quantifiers
$ sagrep --raw --regex='(?<=return\s+)\w+\(' examples/engines/raw-extended/source/code.js
$ sagrep --raw --regex='\p{Lu}\p{Ll}+' examples/engines/raw-extended/source/notes.txt
$ sagrep --raw --regex='host\s*=\s*\K"[^"]+"' examples/engines/raw-extended/source/config.ini
$ sagrep --raw --regex='\((?:[^()]++|(?R))*\)' examples/engines/raw-extended/source/code.js
$ sagrep --raw --regex='"(?:[^"\\]++|\\.)*"' examples/engines/raw-extended/source/code.js

# Fuzzy matching: insertion (i), deletion (d), substitution (s), and any edit (e)
$ sagrep --raw --regex='\b(?:color){i<=1:[a-z]}\b' examples/engines/raw-extended/source/notes.txt
$ sagrep --raw --regex='\b(?:color){d<=1}\b' examples/engines/raw-extended/source/notes.txt
$ sagrep --raw --regex='\b(?:color){s<=1:[0-9a-z]}\b' examples/engines/raw-extended/source/notes.txt
$ sagrep --raw --regex='\b(?:color){e<=1:[0-9a-z]}\b' examples/engines/raw-extended/source/notes.txt
$ sagrep --raw --regex='\b(?:authentication){e<=1:[A-Za-z]}\b' examples/engines/raw-extended/source/notes.txt
```

### YAML Raw rule examples

The same expressions work in YAML Raw rules (wrap them in single quotes so YAML preserves backslashes):

```yaml
base:
  files: [source/code.js]
---
id: ext-variable-lookbehind
engine: raw
severity: info
message: Function call directly after return with variable whitespace.
regex: '(?<=return\s+)\w+\('
---
id: ext-recursive-parens
engine: raw
severity: info
message: Balanced nested parenthesized argument list.
regex: '\((?:[^()]++|(?R))*\)'
---
id: ext-match-reset-host
engine: raw
severity: error
message: Avoid hardcoded host literals.
files: [source/config.ini]
regex: 'host\s*=\s*\K"[^"]+"'
---
id: fuzzy-insertion
engine: raw
severity: info
message: Match color with at most one inserted letter.
files: [source/notes.txt]
regex: '\b(?:color){i<=1:[a-z]}\b'
---
id: fuzzy-deletion
engine: raw
severity: info
message: Match color with at most one deleted letter.
files: [source/notes.txt]
regex: '\b(?:color){d<=1}\b'
---
id: fuzzy-substitution
engine: raw
severity: info
message: Match color with at most one substituted character.
files: [source/notes.txt]
regex: '\b(?:color){s<=1:[0-9a-z]}\b'
---
id: fuzzy-any-error
engine: raw
severity: warning
message: Match color with at most one edit of any type.
files: [source/notes.txt]
regex: '\b(?:color){e<=1:[0-9a-z]}\b'
```

For a complete runnable project with all extended and fuzzy rules, see [examples/engines/raw-extended/](../../examples/engines/raw-extended/README.md).

Note that extended `regex` syntax applies only to the Raw engine. AST rules use ast-grep's regex engine, and dynamic Annotations use Python's standard `re` module.

## Scope and count changes

Use `files` to select the file contents to search, `file_extensions` to restrict a directory scope by extension, and `base` to share defaults. See [Shared YAML settings](yaml_extend.md) for path resolution, glob behavior, and how filters affect the result.

Place `occurs` beside `pattern` or `regex` to check the total across the selected files. A rule can report a missing value when the total is zero. See [Match counts with `occurs`](occurs.md#raw-example-count-a-token-across-files) for a two-file Raw example and the count settings.

## Add raw-search rules to an existing AST project

Use ordinary Raw Search for log files, documentation, configuration text, or tokens that should also match inside comments. No programming language is required. Unlike dynamic Annotation directives, it does not mask code comments.

This is a small multi-document rule file for the AST walkthrough's `src/` layout:

```yaml
base:
  files: [src/**/*.py]
---
id: find-emit-raw
engine: raw
message: Review literal emit text.
severity: info
pattern: emit
---
id: find-numeric-call-raw
engine: raw
message: Review a call with a numeric argument.
regex: 'emit\([0-9]+\)'
---
id: require-license-raw
engine: raw
message: License marker is missing.
pattern: SPDX-License-Identifier
occurs:
  eq: 0
```

Save it in `ast-demo/.rules/raw.yml` from [AST Rules](ast.md), then run from the directory containing `ast-demo`:

```console
$ sagrep --config=ast-demo/ --rule-filter='^find-.*-raw$|^require-license-raw$' --json
```

With that guide's unchanged sources, the report has five findings in one file: three literal `emit` matches, one `emit(2)` regex match in `demo.py`, and one locationless license-marker absence. It exits 1. The absence finding has no matched file, so it does not add another file to the summary.

Raw rules use Python's `regex` package; inline modifiers such as `(?i)` enable case-insensitive matching. Native AST regex uses ast-grep's engine; dynamic Annotation regex uses Python `re`. Do not assume patterns are interchangeable. Use YAML single quotes for regexes with backslashes, as above, to avoid YAML double-quoted escape processing. Setting both `pattern` and `regex` combines their matches rather than making the regex a filter on the literal result.
