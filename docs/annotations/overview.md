# Annotations

[Documentation](../README.md) / Annotations

Declare lint requirements beside source code or in YAML for selected files. Annotations can check whether a value appears in code, select reusable AST rules, or include a message in the report. Both routes run during **Scan**. Follow the installation steps in [Getting Started](../getting-started.md#install).

| Choose | Where to write it | What is searched |
| --- | --- | --- |
| YAML Annotation | `dispatch` in a Scan `.rules/*.yml` file | Selected whole files, parsed using the declared language. |
| Comment Annotation | `@...` in a recognized source comment | The resolved code scope for dynamic directives; the whole file for `@apply`. |
| Ordinary Raw rule | A YAML rule with `engine: raw` | File text, including comments; see [Rule Filters and Counts](../rules/filters-and-counts.md). |

Dynamic Annotation directives (`fire`, `require`, `deny`) search for literal text or a regex within parsed source. Sagrep excludes comments and qualifying Python docstrings. Ordinary strings remain searchable. The Raw engine searches the full file text, including comments. In an annotation, `emit($A)` matches those exact characters. Use `apply` to run a selected AST component for structural matching.

For example, to require a `validate` reference inside one method, put `// @require: validate` inside that method. To check selected files without changing the source, use `require: validate` in a YAML dispatch. If the check needs to distinguish a call to `validate()` from other references to the same name, define a named AST component for the call and select it with `apply`. See [Workflows and engines](../workflows/overview.md) for how these routes join the Scan report.

```mermaid
flowchart LR
    YAML["YAML dispatch"] --> FILE["Selected whole files"]
    COMMENT["Comment directive"] --> SCOPE["Resolved code scope"]
    FILE --> DYNAMIC["Dynamic text checks"]
    SCOPE --> DYNAMIC
    YAML --> APPLY["Apply AST component"]
    COMMENT --> APPLY
    DYNAMIC --> REPORT["Scan report"]
    APPLY --> REPORT
```

Use this page for shared directive meanings and options. Follow a route guide for complete setup and step-by-step input changes:

- [YAML Annotations](yaml.md): centrally selected files, dispatch, Base inheritance, and aggregate counts.
- [Comment Annotations](comments.md): source comments, method/class scope, discovery, and whole-file component selection.

Repository commands run from the **sagrep repository root**. Error findings exit 1; see [Reports](../reports/output.md) to distinguish a nonempty report from an execution error.

## Choose a directive

| Intention | Directive | What causes a finding |
| --- | --- | --- |
| Highlight relevant content | `fire` | One or more matches, unless an explicit count changes the condition. |
| Require a match | `require` | By default, one finding at the directive if nothing matches. |
| Forbid a match | `deny` | By default, one finding per forbidden match. |
| Reuse an AST rule | `apply` | Findings from the selected AST component. |
| Include a note | `doc`, `info` | The declaration itself; severity info. |
| Request manual work/review | `warning`, `todo` | The declaration itself; severity warning. |
| Suppress file validation | `ignore` | Comment only. Disables all checks (`@ignore all` / `@ignore ALL`) or listed rule IDs (`@ignore rule-a, rule-b`) for the file. |
| Include an error-level message | `error` | The declaration itself; severity error. |

Start with the default behavior. Add a count option only when the allowed number of occurrences is part of the requirement. A message is useful for manual work that cannot be inferred from a source match.

In comments, write `@name(options): value`. In YAML, write `name(options): value` under dispatch. Message/apply directives do not accept nonempty dynamic options. The selected route determines the language and scope.

## Output a message

Use `@doc` or `@info` to report information, `@warning` or `@todo` for a warning, and `@error` for an error-severity finding. These directives simply output their values; they do not search for text or evaluate a count.

```javascript
// @doc: Page introduction, test.html
// @info: Review this report.
// @warning: Check this example manually.
// @error: Replace this example before release.
// @todo: Complete this example.
```

Messages appear in the normal report with an origin location. `doc` and `info` both use severity `info`. An information-only report is PASSED and exits 0. Only error findings cause FAILED/exit 1. No verbose flag is needed. Values can be quoted using the existing Comment syntax; `/sample/i` and `(?i)sample` remain message text. Nonempty parentheses options are not supported.

YAML supports the same names in `dispatch`, without `@`:

```yaml
dispatch:
  items:
    - doc: Page introduction, test.html
    - info: Review this report.
    - warning: Check this example manually.
    - error: Replace this example before release.
    - todo: Complete this example.
```

A message-only dispatch needs no language. Its finding uses the YAML declaration as its origin, so a declaration under `.rules` is omitted from the report. To report YAML messages, configure a different `rules_dir` and place the declarations there. A mixed dispatch with search or apply keeps their language requirements. `--no-annotations` disables Comment Annotations. YAML messages remain eligible.

From the repository root, with sagrep and ast-grep installed, try the [message samples](../../examples/annotations/messages/README.md):

```console
$ sagrep --config=examples/annotations/messages/ --json=pretty
$ sagrep --config=examples/annotations/messages/ --no-annotations --json
```

The first returns 105 findings in 21 files and exits 1. Five Comment messages come from each source sample (20 languages plus SCSS). The second returns zero findings and exits 0. Both Scan commands prepare the sample's `.gen/`. Dynamic/message Annotation findings include `annotation`, the directive name; ordinary AST/apply findings do not. Message results have null rule ID/language/search hint and empty matched text and source excerpt. The text presentation includes a message block such as:

```text
[Info] Document(@doc)
  Sample documentation.
  declared at examples/annotations/messages/source/javascript.js:1:1
```

## Dynamic directives

`require` and `deny` state what the code should contain, not when to report. `fire` reports matches without requiring or forbidding them.

| Directive | Reports by default when | Finding location |
| --- | --- | --- |
| `fire` | At least one match is found. | One finding per match. |
| `require` | No match is found. | One finding at the directive. |
| `deny` | At least one forbidden match is found. | One finding per match. |

An unmet requirement is a finding, not an execution error. An explicit count option specifies **when to report**, replacing the default in the table. Multiple count options combine with AND. When the count condition is met, zero matches produce one finding at the directive; a positive count produces one finding per match. Default severity is `warning` for `fire` and `error` for `require`/`deny`. An explicit severity option overrides the default.

If a scope contains exactly two `TOKEN` matches:

| Comment declaration | Outcome |
| --- | --- |
| `@fire: TOKEN` | Two match findings. |
| `@require: TOKEN` | No finding: a match satisfies the requirement. |
| `@deny: TOKEN` | Two findings, one at each forbidden match. |
| `@fire(>=2, warning): TOKEN` | Two warning findings. |
| `@fire(<2): TOKEN` | No finding: the explicit count condition rejects two. |
| `@require(>=1): TOKEN` | Two match findings: `>=1` says to report when at least one match is found, not when fewer are found. |
| `@require(<2): TOKEN` | No finding: this condition reports when fewer than two matches are found. |

The same keys work without `@` in YAML, for example `fire(>=2, warning): TOKEN`. Keep one directive per declaration when you want independent counts and messages.

| Count syntax | Triggers a finding when count is... |
| --- | --- |
| `=n`, `==n` | Equal to `n` |
| `!=n` | Not equal to `n` |
| `<n`, `<=n` | Less than / at most `n` |
| `>n`, `>=n`, `n=>` | Greater than / at least `n` |
| `n-m` | Between `n` and `m` inclusive (`n <= m`) |

Count options always state **when to report** (so `@require(>=1)` reports when 1+ matches exist). Invalid, duplicate, or reversed count options fail. Message directives (`doc`, `info`, `warning`, `todo`, `error`) take no options and require nonblank text.

Explicit count options appear in reported YAML and Comment findings. For example, `deny(=0): TOKEN` can report at the declaration with `Count condition: =0 (actual: 0)`. The JSON report records the options and actual total under `found_hint.occurs`. [Output and exit codes](../reports/output.md) Use `--verbose=2` to see the evaluated count for a declaration whose condition rejects the count and produces no finding.

```text
@fire(1-5, warning): sample
@fire(regex): (?i)sample
@fire: /sample/i
@fire: "/sample/i"
```

The second and third forms match `sample` case-insensitively. The last Comment form searches for the literal text `/sample/i`; quoting has different semantics in YAML, where the decoded `/sample/i` selects a regex. Inline flags alone do not select regex mode. Annotation regex uses Python `re`.

YAML dynamic directives count matches across selected files for each directive and language. Comment directives use a resolved method or class scope when supported, otherwise the whole file. Dynamic matching excludes comments and qualifying Python docstrings; ordinary Raw Search follows its own rules.

Dynamic result messages state which source scope was searched. YAML messages name the selected directory (or list distinct directories for a zero-match result with multiple scopes). Comment messages name the resolved file, class, or method. Raw titles show `yaml` for YAML dynamic findings and the scope kind (`global`, `class`, or `method`) for Comment dynamic findings. Custom and message-only Annotation messages remain unchanged.

Options such as `<5`, `>=2`, and the inclusive `1-5` range control counts; `info`, `warning`, and `error` set severity. For example, `@fire(regex, <5): (?i)sample` selects regex mode and accepts fewer than five matches. A quoted Comment value without `regex` stays literal, so `@fire: "/text/"` looks for the slashes as well.

## Apply components

`@apply: sample-emit` selects the component with that rule ID for the whole source file. `@apply: {easy-php}` selects components from YAML files with the filename stem `easy-php`; same-stem groups are merged. Duplicates are removed by component ID in first-seen order, and `@apply` accepts no options.

YAML uses `dispatch` for dynamic directives and `apply`; it is placed in a Scan rule file. See [YAML Annotations](yaml.md) for a complete dispatch and [Rule Filters and Counts](../rules/filters-and-counts.md) for rule locations and `base` defaults.

The sample's [component](../../examples/annotations/yaml/scan/source/.rules/components.yml) is an AST rule:

```yaml
id: sample-emit
component: true
language: JavaScript
message: Emit call selected by apply
severity: warning
rule: {pattern: 'emit($A)'}
```

Its YAML dispatch selects this component by ID for `calls.js`. A Comment `@apply` similarly selects components for the whole source file, even when the marker is inside a method.

For a central selection, write the selector in a Scan dispatch:

```yaml
dispatch:
  language: JavaScript
  files: [./calls.js]
  items:
    - apply: sample-emit
```

The selected component keeps its own AST language, condition, severity, message, ignores, and `occurs`, regardless of the dispatch's `language`. Defining a component alone does not run it. `apply` uses the authored rule ID; braced selection uses the YAML filename stem, not a directory or source file. For example, `@apply: {components}` selects registered component entries from `components.yml`, including same-stem groups from other selected locations. It does not select ordinary non-component rules from those files.

Each YAML dispatch applies its file scope to the components it selects. If a component is selected by several dispatches, it runs in their combined scopes.

An unknown selector is an execution error, not an empty search result. Components are AST rules; ordinary Raw rules cannot be selected with `apply`.

## Read findings and investigate missing results

Dynamic matches contain the matched source text. An accepted zero count has no match to show, so its finding points to the directive's **origin**, the YAML key or Comment marker. The report omits origins under `.rules`. Dynamic and message findings have no authored rule ID. Use an exact selector such as `--rule-id=@deny` to focus on a directive type. For findings from an Apply binding, select the component's rule ID. See [rule and annotation selectors](../search/filtering.md#select-rules-and-annotations).

| Symptom | What to inspect |
| --- | --- |
| A Comment directive is not discovered | Comment processing is enabled, the source root includes the file, and its extension has Annotation support. |
| A dynamic directive finds fewer matches than a Raw search | Comments/docstrings are excluded; Comment scope may be a method or class rather than the whole file. |
| A regex is treated literally | Use `regex` in options or `/.../flags`. Inline flags alone do not select regex mode. |
| Matches exist but there is no finding | Check the directive's default and explicit count condition. |
| YAML dispatch fails to load | Put it in a Scan rule file, provide a language for search/apply, and keep `dispatch` as the only top-level key in its YAML document. |
| More detail is needed | Add `--verbose=2`; level 3 includes system details and raw native output. |

See [Verbose Output](../configuration/verbose.md) for executed investigation examples and [Output and Exit Codes](../reports/output.md#json-report) for the full public report shape.
