# AST Rules

## Complete first check

Create this project in a temporary or user-selected directory:

```text
check-demo/
  sag-config.json
  sgconfig.yml
  .rules/checks.yml
  source/example.py
```

`sag-config.json`:

```json
{"env_path": ".", "scan_paths": ["source"], "no_annotations": true}
```

`sgconfig.yml`:

```yaml
ruleDirs: [.gen]
```

`.rules/checks.yml`:

```yaml
id: no-print
language: Python
severity: warning
message: Replace debug output.
files: [source/*.py]
rule:
  pattern: print($A)
```

`source/example.py`:

```python
print("hello")
log("hello")
# print("comment only")
```

From the directory containing `check-demo`, with sagrep and ast-grep installed:

```sh
sagrep --config=check-demo/ --json
```

Expect one warning finding from `no-print` at `print("hello")`, and exit 0 (PASSED). The comment and
`log` call do not match. Replacing `print` with `log` produces zero findings and exit 0. No Python
application code is executed. Scan writes converted native rules under `check-demo/.gen/`.

Each rule is one YAML document with these fields:

| Field | How to choose it |
| --- | --- |
| `id` | Unique name for reports and `--rule-filter`; shared across all selected rule files. |
| `language` | Grammar used to parse the code (`Python`, `JavaScript`, `Php`); a `files` glob alone does not select one. |
| `severity` | `error`, `warning`, `info`, or `hint`; only `error` findings make the run exit `1`. |
| `message` | What the reader should review or fix. |
| `files` | Restricts the rule's targets; see [YAML extensions](yaml-extensions.md) for path bases. |
| `rule` | The native ast-grep condition. The AST `pattern` goes inside this object. |

`engine: ast` is optional because AST is the default. Add `engine: text` only for an ordinary Text
rule, whose `pattern` is top-level; do not mix the two layouts.

## Structural conditions

`$A` matches one AST node; `print($$$ARGS)` accepts zero or more arguments. Reusing a name (such as
`$A == $A`) requires both nodes to match the same code. Use valid syntax for the selected language.
For example, this alternative rule is for JavaScript source, not Python:

```yaml
id: no-console-log
language: JavaScript
severity: warning
message: Replace console output.
files: [source/*.js]
rule:
  pattern: console.log($A)
```

`console.log("hello");` matches; `logger.log("hello");` does not. To refine the Python rule to a
numeric argument, use:

```yaml
id: no-numeric-print
language: Python
severity: warning
message: Review numeric debug output.
files: [source/*.py]
rule:
  pattern: print($A)
constraints:
  A:
    regex: '^\d+$'
```

`print(42)` matches; `print("hello")` does not. `constraints` keys omit `$`, and a constraint
filters the captured node rather than the whole call. For larger conditions use native rule objects,
such as `all`, `any`, `not`, `inside`, and `has`; check the native reference for each operator's
contract. A `not` needs a positive condition such as `pattern` or `kind` beside it, and `inside`
usually needs `stopBy: end` to look beyond the immediate parent. This Python condition matches
`print` calls outside any function:

```yaml
rule:
  all:
    - pattern: print($A)
    - not:
        inside:
          kind: function_definition
          stopBy: end
```

Do not translate a text regex into a structural pattern by adding `$` variables.

The native sources are [pattern syntax](https://ast-grep.github.io/guide/pattern-syntax.html), [rule
configuration](https://ast-grep.github.io/reference/yaml.html), and [atomic
rules](https://ast-grep.github.io/guide/rule-config/atomic-rule.html). Native conditions go under
`rule`; sagrep extensions (`base`, `languages`, `file_extensions`, `occurs`, `component`) stay at
the document or rule top level—see [YAML extensions](yaml-extensions.md) for their full
specification.

## Layout, defaults, and selection

The Common `.rules/` directory is under `env_path`. Scan rule directories are discovered under
source roots. With the layout above, Common rule `files` is native-config-relative;
`source/.rules/checks.yml` can instead use `files: [./example.py]` relative to its owning source
root. `ignores` excludes native AST paths. Keep path bases explicit when relocating a rule.

Separate rules with `---`. A `base` document supplies defaults to later documents in that physical
YAML file; a later `base` replaces the defaults. An explicit per-rule value overrides the inherited
value. For example:

```yaml
base:
  language: Python
  files: [source/*.py]
---
id: no-print
severity: warning
message: Replace debug output.
rule: {pattern: 'print($A)'}
---
id: review-eval
severity: error
message: Review dynamic evaluation.
rule: {pattern: 'eval($A)'}
```

Use `--rule-filter='^no-print$'` for an ID, or `--rule-filter='file:^checks\.yml$;^no-print$'` for
filename and ID categories. Alternatives inside a category are ORed; both categories apply.
Duplicate IDs are rejected before ID filtering. Filename matching includes the extension.

## Counts and generated output

Write `occurs` as the condition that should produce a finding: `gt: 2` allows at most two matches
and reports a violation at three. `occurs: {eq: 2}` accepts the rule's aggregate only when it counts
two matches, then reports the accepted matches. Supported comparisons are `gt`, `gte`, `lt`, `lte`,
`eq`, and `ne`; multiple comparisons combine with AND, or with OR when `operator: or` is set.
Explicit `occurs: {eq: 0}` can produce one locationless absence finding.

Scan normally separates splittable AST node results into pattern occurrences before counting.
`--separate=0` disables that step; JSON `separate` supplies the default. It does not change ordinary
Text or Annotation matching. Do not assume one native result always equals one counted occurrence.
Direct Run does not apply managed separation or `occurs` and rejects `--separate`.

After changing authored conditions or generated-scope settings, run ordinary Scan to regenerate.
`--no-rules-generation` validates reusable output and does not silently repair it. Keep `.rules/` as
the maintained input.

## Components

Add `component: true` to an AST rule to make it reusable and inactive until selected by `apply`.
Components may live in Common or Scan rule directories. The component retains its language and
native condition.

```yaml
id: no-print
component: true
language: Python
severity: warning
message: Replace debug output.
rule: {pattern: 'print($A)'}
```

A file named `checks.yml` contributes its component entries to the `checks` filename-stem group;
same-stem groups merge. Selection uses a component ID or braced group, not a source path. See
[Apply](annotations.md#apply) for executable YAML/Comment selectors and scope differences. Ordinary
Text rules are not components.
