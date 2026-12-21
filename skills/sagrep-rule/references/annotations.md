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
| `ignore` | Comment only. Suppress all checks (`@ignore all` / `ALL`) or listed rule IDs for the file. |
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
supports `i`, `m`, and `s` flags. Annotation regex uses Python `re`, distinct from ordinary Raw's
`regex` package and native AST regex.

Comment quotes preserve literal intent unless the `regex` option is supplied:

```python
# @fire: "/text/"
value = "/text/"
```

This reports one literal `/text/` match, with the slashes included. In YAML, quotes are decoded
before directive interpretation: `fire: '/text/'` selects the regex `text`, which can match the
inner text of that same string. Do not copy Comment quoting assumptions into YAML.

## YAML route

Place `dispatch` in a source-local Scan rule file (such as `source/.rules/dispatch.yml`; invalid in
Common rules).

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

- **`.rules/` origin exclusion:** `sagrep` excludes report `origin` locations inside any `.rules/`
  directory. Above, `fire` and `deny(warning)` report matches in `source/sample.py`, while
  `require(info): MISSING`'s origin in `source/.rules/dispatch.yml` is omitted unless `rules_dir`
  uses a non-`.rules` name (such as `.checks`).
- **Structure & scope:** `dispatch` must be the sole top-level key; do not mix `items` with direct
  directive keys. Search/Apply `dispatch` requires `language`/`languages` (direct or from `base`);
  `file_extensions` can be inherited from `base` but not set directly on `dispatch`.
- **Counting:** YAML dynamic counts aggregate across all selected files per directive and language.
  `--no-annotations` disables Comment annotations only, not YAML `dispatch`.

## Comment route

```python
class Job:
    def good(self):
        # @require: validate
        validate()

    def bad(self):
        # @require: validate
        print("work")
```

Only `bad`'s marker reports an error (exit `1`); `validate()` inside `good` does not satisfy `bad`'s
method scope.

- **Syntax:** `@name(options): value` (colon is required except for `@ignore`, where it is optional).
  Recognized comments follow the source language; JSON is not an Annotation source language.
- **Scope:** Enclosing supported method → following supported declaration → enclosing class →
  whole-file fallback. Do not assume every top-level function or object-literal method has method
  scope. The marker text itself does not count as a match.

## Messages

Comment form (always emitted at the comment origin):

```python
# @doc: Module overview.
# @info: Check the report.
# @warning: Review manually.
# @todo: Complete validation.
# @error: Replace this example.
```

YAML form (requires a non-`.rules` `rules_dir` such as `.checks` so origins appear in reports):

```yaml
dispatch:
  items:
    - doc: Module overview.
    - info: Check the report.
    - warning: Review manually.
    - todo: Complete validation.
    - error: Replace this example.
```

Message-only `dispatch` needs no language or target file. Message values must be nonempty strings
(`/sample/i` and `(?i)sample` stay literal). Nonempty parentheses options are invalid for messages,
`apply`, and `ignore`. Report entries have null `rule_id`, `language`, and `search_hint`, and empty
`matched_text`/`source_excerpt`.

## Ignore

Suppress lint validation for an entire source file from a Comment Annotation (Comment route only;
not supported in YAML `dispatch`):

```python
# @ignore all
# @ignore ALL
# @ignore no-debug-print, no-todo-marker
```

- **Targets:** `all` (case-insensitive: `all`, `ALL`, `All`) suppresses all AST rules, Raw rules,
  Comment Annotations, and YAML Annotations for the file. A comma-separated list of rule IDs
  suppresses matching AST rules (including `languages`-expanded base IDs), Raw rules, and `@apply`
  components for the file. An optional colon (`@ignore: rule-a, rule-b`) is accepted.
- **Validation & merging:** Multiple `@ignore` comments in one file merge by union (`all` wins).
  Empty targets, mixing `all` with rule IDs, whitespace/braces in a target token, and option
  parentheses fail validation.
- **Pipeline behavior:** Applies to the whole file regardless of comment position. Ignored matches
  are removed before `occurs` counting and work with `--no-rules-generation`. Passing
  `--no-annotations` disables Comment Annotations, including `@ignore`. `--rule-id=@ignore` is
  rejected as a CLI usage error.

## Apply

Select `component: true` AST rules by `id` or filename-stem group `{stem}` (same-stem files merge;
unknown selectors fail execution; Raw rules cannot be selected).

- **Comment `@apply`:** Targets the whole commented file intersected with the component's own
  `files`/`file_extensions` (independent of Comment dynamic method scope).

  ```python
  # @apply: no-print
  # @apply: {components}
  ```

- **YAML `dispatch` `apply`:** Replaces the component's `files`/`file_extensions` with the union of
  YAML `dispatch` scopes. Quote braced group selectors so YAML does not parse them as mappings.

  ```yaml
  dispatch:
    language: Python
    files: [./sample.py]
    apply: '{components}'
  ```

See [AST rules](rules-ast.md#reusable-components) for component declarations.
