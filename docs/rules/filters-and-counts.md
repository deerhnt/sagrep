# Rule Filters and Counts

[Documentation](../README.md) / Rule authoring

Scan runs reusable YAML rules. AST rules match code structure with ast-grep; Text rules match literal strings or regular expressions in files. Findings from both can appear in the same report.

Use this page for rule discovery and filters. For complete AST authoring instructions, including every setup file and three languages, read [AST Rules](ast.md). For `dispatch` and source comments, read [YAML and Comment Annotations](../annotations/overview.md).

For an independent Text project, use [Text Rules](text.md). For the setup files, optional JSON, and path bases, use [Scan Setup](../workflows/scan.md).

## Follow a Scan from inputs to findings

Start with configured source roots and authored YAML. The selected rules read their effective target files, produce matches, and apply occurrence conditions before the report is built. Consequently, “no findings” can mean no selected files, no matching code, or a count condition that rejected actual matches.

```mermaid
flowchart LR
    RULES["Select rules"] --> FILES["Select effective files"]
    FILES --> MATCH["Find matches"]
    MATCH --> COUNT{"Count condition accepts?"}
    COUNT -->|Yes| FINDINGS["Report findings"]
    COUNT -->|No| NONE["No findings for this rule"]
```

Keep those three decisions separate while investigating:

1. Select the rule file and rule ID you intend to run.
2. Confirm the source roots and the rule's effective file scope.
3. Check the matching condition, then the accepted count.

`--verbose=2` supplies selection and condition decisions. A successful `--dry-run` is a preview; it does not execute a native rule to prove a match.

## Understand the rule layout

| Rule or Annotation | Required shape | What its condition means |
| --- | --- | --- |
| AST | `id`, `language`, `rule: {pattern: ...}` | Code structure, with native AST placeholders. |
| Text | `id`, `engine: text`, top-level `pattern` or `regex` | Literal or regex file text. |
| YAML Annotation | `dispatch` with language and directives | Syntax-aware matching or AST component selection. |

Keep one ordinary rule per YAML document and separate documents with `---`. IDs must be unique across selected files, even before ID filtering. A Common rule lives under the configured environment's `.rules/`; a Scan rule lives in a discovered `.rules/` under the source roots and has an owning source scope. `dispatch` is supported only in Scan rule files. A component definition can be shared in either location, but `component: true` prevents it from running until selected by `apply`.

Use `env_path: "."`, `scan_paths: ["source"]`, and `ruleDirs: [.gen]` as in the linked samples when learning. Under that layout, `.rules/` is Common, `source/.rules/` is Scan, and `.gen/` contains generated native rules.

## Run the samples

From the repository root, with sagrep and ast-grep installed:

```console
$ sagrep --config=examples/engines/ast/ --json
$ sagrep --config=examples/engines/text/ --json
```

The [AST sample](../../examples/engines/ast/.rules/patterns.yml) returns 29 findings in three files; the [Text sample](../../examples/engines/text/.sag/.rules/search.yml) returns 87 findings in six files. Both exit 1. These samples generate rules in `examples/engines/ast/.gen/` and `examples/engines/text/.sag/.gen/` respectively. The reported counts were checked with the included sample files.

An AST rule such as this reports `emit(...)` calls when the selected files contain exactly three matches:

```yaml
id: ast-call-pattern
message: Check emit call.
engine: ast
language: JavaScript
files:
  - source/calls.js
rule:
  pattern: emit($A)
occurs:
  eq: 3
```

A Text rule can report a missing required string:

```yaml
id: string-zero
message: Required text missing.
engine: text
pattern: MISSING
occurs:
  eq: 0
```

These examples come from the linked sample files. `engine` defaults to `ast`; Text `pattern` adds a literal condition. YAML `regex` adds its raw literal spelling followed by a regex condition; both sets count even at the same position. Combining fields expands all conditions in field order. See [Text condition expansion](text.md#literal-and-regex-conditions). Text rules do not accept `language`, `languages`, or component/apply/dispatch forms.

## Files, rules, and counts

The Scan configuration selects source targets. A rule's `files` setting refines its scope, and `occurs` evaluates the resulting match count. See [Shared YAML settings](yaml_extend.md) for `files`, `file_extensions`, and `base`, and [Match counts with `occurs`](occurs.md) for count conditions.

## Select rule files and IDs

Use `--rule-filter='file:security;^security-'` to select YAML filenames and rule IDs by regex. Alternatives in each category are ORed; filename and ID categories both apply. Filename filtering happens before a file is loaded. See [Filter Source Files and Scan Rules](../search/filtering.md) for the full option syntax and how to combine it with `--find`.

For example, from the sagrep repository root:

```console
$ sagrep --config=examples/engines/ast/ --rule-filter='file:^patterns\.yml$;^ast-call-pattern$' --json
```

This loads `patterns.yml` and selects `ast-call-pattern`, returning three findings in one file. The filename regex includes the `.yml` extension. Changing only the ID to `^ast-inside$` returns one finding from the same file. Changing the filename expression to one that selects no file cannot be compensated by an ID match in that excluded file.

Use semicolons or commas to separate alternatives. Rule filters alone exclude standalone Annotation findings; add a selector such as `@fire` to include them. Filename filtering still limits which YAML declarations are loaded. Declared IDs across selected files are validated before ID filtering, so hiding a duplicate ID with an ID regex is not a way to make a duplicate declaration valid.

## Interpret occurrence conditions

`occurs` evaluates the total matches for a rule after file selection. See [Match counts with `occurs`](occurs.md) for comparisons, aggregation, and zero-match findings.

## Separation and file-ignore behavior

Scan AST results are separated before counting by default. `--separate=0` keeps native result units; `--separate=1` enables separation. This may change counts and `occurs` results. JSON `separate` sets the default; the CLI overrides it. This option does not affect Text, annotations, or Direct Run.

`.gitignore` is enabled by default for AST and Text search; `--gitignore=0` disables it. File selection differs between native AST and Text search, including some explicit targets, hidden paths, and `.ignore` handling. Do not assume the same file set for both engines.
