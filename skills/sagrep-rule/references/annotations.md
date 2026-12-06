# YAML and Comment Annotations

## Shared directive meanings

Dynamic directives search literal or regex text within syntax-aware source content. They do not
interpret AST metavariables. Comments and qualifying Python docstrings are excluded; ordinary string
values remain searchable. Use an AST component with `apply` when structure is the requirement.

| Directive | Default finding condition |
| --- | --- |
| `fire` | Report matches when the count is positive. |
| `require` | Report the declaration origin when the required value is absent. |
| `deny` | Report matches when the forbidden value is present. |
| `apply` | Report results of selected reusable AST components. |
| `doc`, `info` | Emit a literal info message at its declaration. |
| `warning`, `todo` | Emit a literal warning message at its declaration. |
| `error` | Emit a literal error-severity message at its declaration. |

An explicit count says when to report, not how many matches the code must contain to pass. To
require at least two matches, write `require(<2): TOKEN` so the check reports when there are fewer
than two. Multiple count options combine with AND. Supported forms include `<2`, `<=2`, `>2`, `>=2`,
`=2`, `!=2`, and the inclusive range `1-5`. Default severity is `warning` for `fire` and `error` for
`require`/`deny`; `info`, `warning`, and `error` override it. All warning findings, including
`warning`/`todo` messages, use JSON `warning` and text `Warning`.

## Regex and quotes

These Comment forms are equivalent case-insensitive regex checks:

```python
# @fire(regex): (?i)sample
# @fire: /sample/i
```

`@fire: (?i)sample` remains literal because inline flags alone do not choose regex mode. `/.../`
supports `i`, `m`, and `s` flags. Annotation regex uses Python `re`, distinct from ordinary Text's
`regex` package and native AST regex.

Comment quotes preserve literal intent unless the `regex` option is supplied:

```python
# @fire: "/text/"
value = "/text/"
```

This reports one literal `/text/` match, with the slashes included. In YAML, quotes are decoded
before directive interpretation: `fire: '/text/'` selects the regex `text`, which can match the
inner text of that same string. Do not copy Comment quoting assumptions into YAML.

## Project setup

Use sagrep and ast-grep installed in the execution environment. Create:

```text
annotation-demo/
  sag-config.json
  sgconfig.yml
  .rules/
  source/
    sample.py
    .rules/
      dispatch.yml
      components.yml
```

`sag-config.json`:

```json
{"env_path": ".", "scan_paths": ["source"], "no_annotations": false}
```

`sgconfig.yml`:

```yaml
ruleDirs: [.gen]
```

Run all commands below from the directory containing `annotation-demo`. The outer `.rules/` is
Common; `source/.rules/` is Scan. Keep `dispatch` in Scan rules. Scan writes generated native files
under `.gen/`; source input is not executed. Comment discovery requires a supported
extension/grammar; JSON is not an Annotation source language. Ordinary Text can still check JSON
text.

## YAML route

Save this as `source/sample.py`:

```python
print("TOKEN")
# TOKEN in a comment does not count.
```

Save this as `source/.rules/dispatch.yml`; leave `components.yml` absent for this first case:

```yaml
base:
  language: Python
  files: [./sample.py]
---
dispatch:
  items:
    - fire: TOKEN
    - require(info): MISSING
    - deny(warning): TOKEN
```

```sh
sagrep --config=annotation-demo/ --json
```

Expect **two** findings in `source/sample.py` and exit `0`: `fire` and `deny(warning)` each report a
warning at `TOKEN` in the Python source. Because `sagrep` excludes report locations inside
`.rules/`, the missing-value `origin` (a finding located at the directive declaration rather than at
matched source) for `require(info): MISSING` in `source/.rules/dispatch.yml` is omitted from the
report. If you need YAML missing-value or message `origin` findings to appear in reports, configure
a non-`.rules` `rules_dir` (for example `"rules_dir": ".checks"` in `sag-config.json` with
`source/.checks/dispatch.yml`), which adds that `info` origin finding (`3` findings total). Removing
`TOKEN` from `source/sample.py` removes both match findings.

`base` affects subsequent documents in the same physical file; a later Base replaces its defaults.
An explicit dispatch value overrides inheritance. `items` contains one directive per item; do not
mix it with direct directive keys in the same dispatch. A dispatch document contains only the
top-level `dispatch` key. Search/Apply dispatch requires language, directly or inherited;
`file_extensions` can be inherited from `base` but cannot be set directly on `dispatch` (see [YAML
extensions](yaml-extensions.md)).

YAML dynamic counts aggregate across selected files per directive and language, not per file. Local
`files: [./sample.py]` uses the owning source root. Omitted files inherit Base scope or use that
root; `files: []` clears inherited scope and selects the root. The language can parse a selected
file independently of its suffix. Add a second selected file to verify cross-file count
requirements.

## Comment route

Remove the copied dispatch for this independent case, so it does not add YAML findings. Save this as
`source/sample.py`:

```python
class Job:
    def good(self):
        # @require: validate
        validate()

    def bad(self):
        # @require: validate
        print("work")
```

```sh
sagrep --config=annotation-demo/ --json
sagrep --config=annotation-demo/ --no-annotations --json
```

The first returns one error-severity origin at the second marker (line 7), and exit 1. The second
returns no findings and exits 0. Adding `validate()` inside `bad` also removes the finding. A call
inside `good` cannot satisfy `bad`'s requirement. `--no-annotations` affects Comments only, not
YAML.

Use `@name(options): value`; the colon is required. Recognized comments follow the source language.
Dynamic scope can be an enclosing supported method, a following supported declaration, an enclosing
class, or the whole-file fallback. Do not assume every top-level function or object-literal method
has method scope. The marker text does not count as a dynamic match.

## Messages

For an independent message-only case, remove search/Apply dispatch and component inputs from the
copied project. Save this source:

```python
# @doc: Module overview.
# @info: Check the report.
# @warning: Review manually.
# @todo: Complete validation.
# @error: Replace this example.
```

Each declaration yields one message: two info, two warning, one error. All locations are Comment
origins. Rule ID, language, and search hint are null; matched text and excerpt are empty.
Dynamic/message findings include optional `annotation` metadata; ordinary AST/apply findings do not.
A report containing only `@info` is PASSED and exits 0. These messages require no verbose switch and
execute no search.

The YAML equivalent (placed in a non-`.rules` `rules_dir` such as `source/.checks/dispatch.yml` so
its `origin` locations are not excluded by the built-in `.rules/` filter) is:

```yaml
dispatch:
  items:
    - doc: Module overview.
    - info: Check the report.
    - warning: Review manually.
    - todo: Complete validation.
    - error: Replace this example.
```

A message-only dispatch needs no language or matched target file and emits once per declaration when
outside `.rules/`. Run with `--no-annotations` to isolate these five YAML messages when the Comment
sample is also present. Without that switch, both routes contribute ten findings. Message values
must be nonempty strings; `/sample/i` and `(?i)sample` remain literal messages. Nonempty parentheses
options are invalid for messages and Apply.

## Apply

For an independent component case, replace the dispatch and source with the following inputs. Save
`source/.rules/components.yml`:

```yaml
id: no-print
component: true
language: Python
severity: warning
message: Replace debug output.
rule: {pattern: 'print($A)'}
```

Save `source/sample.py`:

```python
# @apply: no-print
print("work")
```

With no dispatch, Scan returns one warning match at the print call. Changing the marker to
`# @apply: {components}` selects the same component by filename stem and gives the same result.
Same-stem groups from different rule files merge; braces do not select an exact physical file.
Unknown selectors fail execution instead of producing a successful empty report.

Comment Apply targets the whole source file even when its marker sits inside a method. The
component's own scopes can further restrict it. It is separate from the Comment dynamic method
scope.

To use YAML instead, remove the Comment marker and save:

```yaml
dispatch:
  language: Python
  files: [./sample.py]
  apply: no-print
```

This also returns one component warning. A bare selector uses the rule ID; `apply: '{components}'`
(quote it; unquoted braces parse as a YAML mapping) uses the filename-stem group. A component does
not run merely because it is declared, and ordinary Text rules cannot be selected by Apply. Keep
component definition details in [AST rules](rules-ast.md#components).
