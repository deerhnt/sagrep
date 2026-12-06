# Text-Search Rules

Ordinary Text checks read file contents, including comments. They need no language, and are
different from dynamic Annotation's syntax-aware scope. Scan still needs the native `ast-grep`
executable; Run Text mode does not. Use `engine: text`; the former `method` key is unsupported and has
no alias.

## Complete project

Create `text-demo` with `sag-config.json`, `sgconfig.yml`, `.rules/checks.yml`, and
`source/notes.txt`.

`sag-config.json`:

```json
{"env_path": ".", "scan_paths": ["source"], "no_annotations": true}
```

`sgconfig.yml`:

```yaml
ruleDirs: [.gen]
```

`source/notes.txt`:

```text
TOKEN
token
a.b axb
```

`.rules/checks.yml`:

```yaml
base:
  files: [source/*.txt]
---
id: token-literal
engine: text
message: Review the uppercase token.
severity: info
pattern: TOKEN
---
id: token-regex
engine: text
message: Review token spellings.
severity: warning
regex: '(?i)token'
---
id: required-marker
engine: text
message: Required marker is missing.
severity: error
pattern: REQUIRED
occurs: {eq: 0}
```

From the containing directory:

```sh
sagrep --config=text-demo/ --json
```

Expect four findings in one located file and exit 1: one literal `TOKEN`, two case-insensitive token
matches, and one locationless missing-marker finding. Adding `REQUIRED` to the selected source
removes the absence finding. Replacing both token lines with `other` removes the three token
findings.

## Condition expansion matters

Top-level `pattern` adds a literal, case-sensitive search. Top-level `regex` adds **both** a literal
search for the raw expression and a regex search. These are independent conditions; even overlapping
matches count separately. Supplying both keys expands each in mapping order. For example,
`regex: TOKEN` against one `TOKEN` counts two results, while `regex: '(?i)token'` against the sample
above counts two because its raw spelling does not occur literally.

This expansion belongs to ordinary YAML Text rules. Run Text mode (`--run=text`) with `--regex`
executes only its regex condition. Annotation `fire(regex)` also does not add a raw-literal
condition.

Use single-quoted YAML for backslash-heavy regexes: `regex: '\ba\.b\b'`. Equivalent regex text
inside a JSON string requires doubled backslashes: `"\\ba\\.b\\b"`. Rule definitions still belong in
YAML, not `sag-config.json`. Ordinary Text regex uses Python's `regex` package; inline `(?i)`,
`(?m)`, and `(?s)` select case-insensitive, multiline, and dot-all matching. Annotation regex uses
Python `re`; native AST regex is a third engine.

Do not add `language`, `languages`, `component`, or Annotation `dispatch` to a Text rule. Do not
nest its condition under native `rule`. Unknown or invalid expressions should be fixed at their
authored source, not in `.gen/`.

## Scope and counts

Use `files` and optional `file_extensions` for candidate selection. Common rule paths resolve
relative to the native config. Source-local rule paths resolve relative to the directory containing
that rule's `.rules/`. Omitting `files` gives Common rules the configured scan targets; avoid
`files: []` on a Common Text rule, which falls back to a recursive glob from the `sgconfig.yml`
directory and can reach files outside the scan targets. Omitting `files` or setting it to `[]` gives
source-local rules their owner directory and its descendants. `base` may supply files and
extensions. Text rules do not inherit a Base language. Do not put `engine` on Base. `files` globs
use ast-grep-style matching, so `source/*.txt` can also match `source/nested/a.txt`; use exact paths
for particular files. Text rules do not use `ignores`; narrow `files` or filter candidates with
`--find` instead.

Gitignore is enabled by default. Use `--gitignore=0` only when ignored files should be checked. Rule
filtering selects authored filenames/IDs separately from source selection.

Counts aggregate over the rule's selected files and all expanded conditions, not per file. Write
`occurs` as the condition that should produce a finding. `occurs: {eq: 1}` accepts one result;
`eq: 2` rejects it unless another result exists. `gt`, `gte`, `lt`, `lte`, `eq`, and `ne`
comparisons combine with AND. Without an explicit zero condition, no matches means no findings. An
accepted zero yields one finding with null location and empty matched text/excerpt; it adds no file
to `summary.files`.

For count-based checks, verify two selected files, a nonmatching input, and the raw-literal/regex
expansion separately. Result splitting does not apply to ordinary Text rules. For full `base`,
`file_extensions`, `files` rebasing, and `occurs` (`operator: or` / `found_hint`) rules, see [YAML
extensions](yaml-extensions.md).
