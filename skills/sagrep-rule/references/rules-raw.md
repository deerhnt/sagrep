# Raw-Search Rules

Ordinary Raw checks search file contents including comments and require no language. Use
`engine: raw` (the former `method` key is unsupported). Scan still needs `ast-grep`; Direct Run
(`--run=raw`) does not.

```yaml
base:
  files: [source/*.txt]
---
id: token-literal
engine: raw
message: Review the uppercase token.
severity: info
pattern: TOKEN
---
id: token-regex
engine: raw
message: Review token spellings.
severity: warning
regex: '(?i)token'
---
id: required-marker
engine: raw
message: Required marker is missing.
severity: error
pattern: REQUIRED
occurs: {eq: 0}
```

When `REQUIRED` is absent, `required-marker` emits one locationless `error` (`location: null`)
without adding a file to `summary.files`.

## Condition expansion and regex engine

- **Literal + regex expansion:** Top-level `pattern` runs a case-sensitive literal search. Top-level
  `regex` runs **both** a literal search for the raw expression and a regex search; both count
  independently toward `occurs` (for example, `regex: TOKEN` matches one `TOKEN` twice). Supplying
  both keys expands each in mapping order.
- **Direct Run / Annotations differ:** `--run=raw --regex` and Annotation `fire(regex)` execute only
  the regex condition without the extra raw-literal search.
- **Regex engine:** Raw rules use Python's third-party `regex` package (not stdlib `re`), supporting
  inline flags (`(?i)`, `(?m)`, `(?s)`) plus extended features: variable-length lookbehind
  (`(?<=return\s+)`), Unicode properties (`\p{Lu}`, `\p{Greek}+`), match reset (`\K`), recursion
  (`(?R)`), possessive quantifiers (`++`, `*+`), and fuzzy matching (`{i,d,s,e}`). Single-quote
  backslash-heavy expressions in YAML (`regex: '\ba\.b\b'`). Annotation regex uses Python `re`;
  native AST regex uses Rust `regex`.

### Fuzzy matching (`i`, `d`, `s`, `e`)

Python `regex` fuzzy constraints limit insertions (`i`), deletions (`d`), substitutions (`s`), or
total edits (`e`). Always restrict the edit character class (e.g. `:[a-z]`, `:[0-9a-z]`) on `i`,
`s`, and `e` so fuzzy edits do not consume adjacent spaces or punctuation:

```yaml
base:
  files: [source/notes.txt]
---
id: fuzzy-insertion
engine: raw
regex: '\b(?:color){i<=1:[a-z]}\b'      # matches color, colour
---
id: fuzzy-deletion
engine: raw
regex: '\b(?:color){d<=1}\b'             # matches color, colr
---
id: fuzzy-substitution
engine: raw
regex: '\b(?:color){s<=1:[0-9a-z]}\b'    # matches color, col0r
---
id: fuzzy-any-error
engine: raw
regex: '\b(?:color){e<=1:[0-9a-z]}\b'    # matches color, colour, colr, col0r
```

## Restrictions and scope

- **Rejected keys:** Do not declare `language`, `languages`, `component`, `dispatch`, or native
  `rule` on a Raw rule (`base.languages` is safely ignored).
- **No `ignores`:** Raw rules do not support `ignores`; narrow `files` or filter candidates with
  `--find`.
- **Scope & gitignore:** Gitignore is enabled by default (`--gitignore=0` disables it). Result
  splitting (`--separate`) does not apply to Raw rules. For `base`, `files` coordinates (including
  avoiding `files: []` on Common Raw rules), `file_extensions`, and `occurs`, see [YAML
  extensions](yaml-extensions.md).
