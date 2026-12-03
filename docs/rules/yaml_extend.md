# Shared YAML settings for AST and Text rules

[Documentation](../README.md) / Rule authoring

AST and Text rules share settings for naming checks, selecting files, counting matches, and reporting findings. The match condition depends on the engine: AST uses `rule`, and Text uses top-level `pattern` or `regex`.

| Shared setting | What it does |
| --- | --- |
| `id` | Names the rule in reports and rule filters. |
| `engine` | Chooses structural matching (`ast`, the default) or file text search (`text`). |
| `message` | Explains what the finding means or what to fix. |
| `severity` | Sets the finding level: `error`, `warning`, `info`, or `hint`. |
| [`files`](#select-files-with-files) | Restricts the paths the rule checks. |
| [`file_extensions`](#restrict-directory-scopes-with-file_extensions) | Expands directory scopes by extension. |
| [`base`](#share-defaults-with-base) | Shares file and extension settings with subsequent rules. |
| [`occurs`](#count-matches-with-occurs) | Reports findings only when the rule's total match count meets a condition. |

Put rule fields beside `id`. Write each rule as a separate YAML document, using `---` between documents. IDs must be nonempty strings and unique across the rule files loaded for the Scan, even when a rule ID filter would hide the duplicate. `base` is its own document and supplies defaults only for the fields described below.

Use `message` and `severity` to make the intended report explicit. An Error finding causes exit status `1`. Warnings, Info, and Hints can appear in a passing report. See [Output and exit codes](../reports/output.md#exit-status-and-automation).

AST rules also support native fields such as `ignores` and language selection, and can act as components. A YAML `dispatch` is an annotation declaration with its own rules for selecting files and checks. See [AST rules](ast.md), [Text rules](text.md), and [YAML Annotations](../annotations/yaml.md).

## Select files with `files`

Write `files` as a YAML list of strings. List exact paths or globs. A file only needs to match one entry in the list.

```yaml
files:
  - source/main.js
  - "source/generated/**/*.js"
```

The path base depends on the rule's location. The examples below assume the source targets include `source/` and the native configuration is at the project root.

| Rule location | Relative path base | Example |
| --- | --- | --- |
| Common rule in `.rules/check.yml` | Directory containing `sgconfig.yml` | `source/main.js` selects the file under `source/`. |
| Source-local Scan rule in `source/feature/.rules/check.yml` | Directory that owns the rule directory, here `source/feature/` | `./main.js` selects `source/feature/main.js`. `../main.js` selects `source/main.js` if it is among the Scan targets. |

A bare filename or extension glob such as `*.js` is kept as written. Use `./` to resolve a pattern from a source-local rule's owner. For example, a bare `*.js` can match JavaScript files elsewhere in the Scan targets, while `./*.js` in `source/feature/.rules/check.yml` stays under `source/feature/`. Absolute paths can also select a configured target. Prefix a relative pattern with `=` to keep it in the `sgconfig.yml` coordinate instead of resolving it from the rule owner. For example, `"=source/main.js"` keeps `source/main.js` as the pattern.

Explicit nonempty lists match files among the configured Scan targets. They cannot add a target outside that set. For these YAML scopes, sagrep uses ast-grep-style glob matching for both engines. In particular, `source/*.js` can match `source/nested/main.js`: the wildcard can cross a directory separator. Use exact paths when you need only particular files. See [Scan file selection](../search/filtering.md#find) for runtime filters and [separation and file-ignore behavior](filters-and-counts.md#separation-and-file-ignore-behavior) for Git ignore settings.

### When `files` is omitted or empty

- **Common rules:** Omit `files` to use the configured Scan targets, or omit it on an individual rule to inherit its `base` scope. Avoid using `files: []` to express the default. Without `file_extensions`, an empty list matches no files for a Common AST rule, while a Common Text rule falls back to a recursive glob starting at the directory containing `sgconfig.yml`. That Text glob can include files outside the configured Scan targets.
- **Source-local Scan rules:** With no inherited scope, omitting `files` uses the owning directory and its descendants. An explicit `files: []` replaces any inherited file list and uses the owner scope. Separately inherited `file_extensions` can still restrict that scope.
- **`base.files`:** Supply a nonempty list of nonblank strings when you set this field. Set an explicit `files` list on an individual rule to replace the inherited list.

For AST rules, `ignores` can exclude paths from the selected scope. YAML Text rules do not use `ignores`; use a narrower `files` list or a [file filter](../search/filtering.md#find).

## Restrict directory scopes with `file_extensions`

Use a nonempty list of extensions (for example `js`, `.py`, or `tar.gz`). Whitespace and one leading dot are trimmed, case is preserved, and duplicates are removed. Empty values, path separators (`/` or `\`), and glob characters (`*`, `?`, `[`, `]`) are rejected. For example, this selects JavaScript and Python files recursively under `source/`:

```yaml
files:
  - source/
file_extensions:
  - js
  - .py
```

For one extension, such as `js`, a scope of `source/` expands to `source/**/*.js`. A scope of `source/*` expands to `source/*.js`, which can still match nested paths under the native glob rules. Use a literal directory prefix for this expansion. To use a wildcard within the directory path, write the complete file glob with the extension included instead.

Paths and globs with explicit extensions, such as `source/config.json` or `source/*.txt`, are kept as written. Adding `file_extensions: [js]` does not remove a separately listed `source/config.json`.

## Share defaults with `base`

A `base` document sets defaults for later documents in the same YAML file (separated by `---`). It accepts only `language`, `languages`, `files` (nonempty list of nonblank strings), and `file_extensions`. A later `base` replaces the previous defaults completely. Any rule field overrides its default (including explicit `files: []`). Text rules inherit `files` and `file_extensions` and reject `language`/`languages`.

```yaml
base:
  files:
    - source/shared.js
---
id: check-call
language: JavaScript
rule:
  pattern: emit($A)
---
id: check-text
engine: text
files:
  - source/notes.txt
pattern: TODO
```

The AST rule inherits `source/shared.js`. The Text rule's explicit list replaces that inherited list and searches `source/notes.txt`.

### Share settings across rules and languages

For example, the [inheritance sample](../../examples/rules/inheritance/.rules/a_inheritance.yml) contains these documents (other sample rules are omitted):

```yaml
base:
  languages: [JavaScript, Python, JavaScript]
  files: [./source/selected/]
  file_extensions: [js, .py, js]
---
id: base-shared-ast
message: Check inherited call.
rule:
  pattern: emit($A)
```

The rule inherits the scope and languages. Repeated language and extension values are removed. From the sagrep project directory, with sagrep and ast-grep installed, run:

```console
$ sagrep --config=examples/rules/inheritance/ --rule-filter='^base-shared-ast$'
```

The command produces this text report:

```text
Result: PASSED (0 errors)

Filtered: 2 rules

Summary: 3 findings in 3 files
  Error: 0 / Warning: 0 / Info: 0 / Hint: 3

---
[Hint] base-shared-ast-js
  Check inherited call.
  at examples/rules/inheritance/source/selected/nested/deep.js:1:1

  1 | emit("TOKEN");

[Hint] base-shared-ast-js
  Check inherited call.
  at examples/rules/inheritance/source/selected/one.js:1:1

  1 | emit("TOKEN");

[Hint] base-shared-ast-py
  Check inherited call.
  at examples/rules/inheritance/source/selected/two.py:1:1

  1 | emit("TOKEN")


Completed.
```

The report contains three `emit("TOKEN")` findings in three files. The rule is expanded into `base-shared-ast-js` and `base-shared-ast-py`; these hint-only findings are PASSED and the command exits 0. Scan generates native rules in the sample's `.gen/` directory, so copy the sample first if you do not want to write there. Explicit rule fields override their Base defaults. Languages and extensions are independent, not paired by position. See [Select files with `files`](#select-files-with-files) for path resolution. Use separate rules when a pattern needs different syntax or node kinds in each language.

## Count matches with `occurs`

Add `occurs` to an AST or Text rule to evaluate the total matches across its selected files. For example, when a rule permits at most two matches, this condition reports a violation starting at three:

```yaml
occurs:
  gt: 2
```

One match in each of two files gives a total of two, so this rule produces no findings. Adding a third match makes it report all three locations. A condition such as `eq: 0` can also produce a single finding with no match location when a required pattern is absent.

The [`occurs` guide](occurs.md) lists the comparison operators and shows complete AST and Text rules, commands, and reports.
