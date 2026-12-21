# Comment Annotations

[Documentation](../README.md) / [Annotation guide](overview.md)

Comment Annotation lets you declare lint requirements beside the relevant code. It can require a value inside a method, report forbidden content, enable an AST component for a file, or include a manual-review note. Direct Run does not process annotations. This page explains setup and scope; [Annotations](overview.md) owns the shared directive names, count options, regex syntax, and messages.

Follow the [sagrep installation guide](../getting-started.md#install). Repository commands below run from the **sagrep repository root**. Use a copy of a sample before changing its source.

## Enable discovery and prepare the project

Use comments when a requirement belongs beside a class, method, or file. The runnable project is [annotation_comment/scan](../../examples/annotations/comments/scan/). Its settings and native configuration use the same layout as the YAML project, but `sag-config.json` enables Comment processing:

```json
{
  "env_path": ".",
  "scan_paths": ["source"],
  "no_annotations": false
}
```

The project also needs `sgconfig.yml` containing `ruleDirs: [.gen]` and the AST component file `source/.rules/components.yml` for `@apply: sample-emit`. Use the linked project intact for this first example; a missing component selector is an error, not a successful no-match search.

## Run the JavaScript example

Save the following as `source/sample.js` in the sample layout:

```javascript
// @fire: TOKEN
// @require(info): MISSING
// @deny(warning): TOKEN
// @apply: sample-emit
class Example {
    run() {
        emit("TOKEN");
    }
}

// @fire: OUTSIDE
const outside = "OUTSIDE";
```

Run it:

```console
$ sagrep --config=examples/annotations/comments/scan/ --json=pretty
$ sagrep --config=examples/annotations/comments/scan/ --no-annotations --json
```

The first command was run against the checked-in sample. It produced **five findings in one file**. These are the actual JSON results for the three dynamic directives (the other two findings are the selected `emit` component and the `OUTSIDE` fire match):

| Directive | Actual result from the command | Meaning |
| --- | --- | --- |
| `@fire: TOKEN` | `matched_text: "TOKEN"`, location `match` at line 7 | The value was found; report its match. |
| `@require(info): MISSING` | `matched_text: ""`, location `origin` at line 2, severity `info` | The required value was missing; report the directive. |
| `@deny(warning): TOKEN` | `matched_text: "TOKEN"`, location `match` at line 7, severity `warning` | The forbidden value was found; report its match. |

The JSON messages include the resolved search scope: `Found raw "TOKEN" in "Example" class.`, `Required raw "MISSING" was not found in "Example" class.`, and `Disallowed raw "TOKEN" was found in "Example" class.` These markers precede the sample's `Example` class, so the resolver searches that class. A marker resolved to a method names that method instead. The text report header also shows the scope, for example `[Warning] Annotation (@fire / method)`. Use `@fire` to highlight matches, `@require` to flag a missing match, and `@deny` to flag forbidden matches. An explicit count option changes when the directive reports; see [Dynamic directives](overview.md#dynamic-directives).

The second command produces an empty report and exits 0. It disables Comment processing, not YAML annotations.

Write `@name(options): value`. The colon is required. `#` comments in Python use the same directives; the recognized comment syntax follows the language. The Annotation text itself is not a search hit. Comments and qualifying Python docstrings are excluded from dynamic matching; ordinary strings remain searchable.

Scope determines which matches a directive counts:

- A marker inside a supported class method uses that method.
- Otherwise, a following supported class/method declaration can provide scope.
- Otherwise, an enclosing supported class/type provides scope.
- If no supported narrower scope applies, the whole file is searched.

Generated messages name the scope actually searched. Whole-file findings show the relative source path; findings scoped to a class or method show the resolved declaration name. The Raw title adds the kind (`global`, `class`, or `method`). Authored custom messages stay unchanged, but their Raw title still shows the dynamic scope.

For example, a JavaScript method can require a call only within that method:

```javascript
class Page {
    render() {
        // @require: validate
        emit("page");
    }
    validate() {}
}
```

This produces a missing-value finding at the `@require` comment: the separate `validate` method does not satisfy the requirement inside `render`. Scope support depends on the language and declaration kind; do not assume all functions or object-literal methods establish a method scope. See [Languages and Examples](../languages.md#annotation-examples-by-language).

## See why method scope matters

The previous `Page` example reports missing `validate` even though another method has that name. The checked content is `render`, not the whole class. Adding `validate();` inside `render` removes that finding. Adding it only to a different method does not. This lets each method state its own requirement.

For a Python-only version of the sample project, replace `source/sample.js` with `source/sample.py` containing the following. Keep Comment processing enabled and keep the existing component definition; no `@apply` selects it:

```python
class Job:
    def good(self):
        # @require: validate
        validate()

    def bad(self):
        # @require: validate
        emit("work")
```

Run Scan against the copied project's configuration. The result is **one finding in one file**, at the second `@require` comment. The call in `good` satisfies that method's requirement; it cannot satisfy `bad`'s requirement. Adding `validate()` to `bad` produces an empty report and exit 0.

Scope is syntax-based, not determined by indentation alone. Markers before a declaration skip only comments and wrappers, not unrelated statements. Properties, inner classes, and JavaScript object-literal methods do not create scopes. Registered language scopes differ. When no supported method/class scope applies, matching falls back to the whole file. `@apply` always selects for the whole source file.

The [Comment count examples](../../examples/annotations/comments/README.md#count-conditions) show threshold, equality, range, and zero-count checks with expected findings and CLI commands.

## Literal values, regex, and excluded content

```javascript
// @fire: TOKEN
// @fire(regex): (?i)token
// @fire: /token/i
// @fire: "/token/i"
const label = "TOKEN";
```

The first finds uppercase `TOKEN`. The next two select case-insensitive regex matching. The last looks for the literal slashes and `i`, so it does not match the ordinary `TOKEN` string. Quoted Comment values preserve literal intent unless `regex` is explicitly selected. YAML scalar quoting behaves differently; see [YAML Annotations](yaml.md#file-scope-language-and-declaration-order).

The comment's own `TOKEN` does not count. Comments, marker expressions, and qualifying Python docstrings are excluded; ordinary string values are included. To search all raw file text, including comments, use a [Raw rule](../rules/raw.md) or [direct Raw search](../workflows/run.md).

## Combine matching directives, messages, and AST components

These directives have separate purposes even when written together:

```javascript
// @info: This file needs a manual accessibility review.
// @todo: Record the review result.
// @require: validate
// @apply: sample-emit
```

`@info` and `@todo` emit literal messages. `@require: validate` reports at the comment if `validate` is missing from the resolved scope. `@apply` selects a registered AST component for the file; define `sample-emit` as shown in [Apply components](overview.md#apply-components). Each declaration is evaluated independently.

## Suppress validation with `@ignore`

Use `@ignore` in a source comment to disable lint validation for the entire containing file:

```python
# @ignore all
# @ignore ALL
# @ignore no-debug-print, no-todo-marker
```

- **`@ignore all`** (case-insensitive: `all`, `ALL`, `All`) suppresses all AST rules, Raw rules, Comment Annotations, and YAML Annotations for that file.
- **`@ignore rule-id1, rule-id2`** suppresses the listed rule IDs (including `languages`-expanded base IDs and `@apply` component IDs) for that file. An optional colon (`@ignore: rule-id1, rule-id2`) is also accepted.
- Multiple `@ignore` comments in the same file merge by union (`all` takes precedence).
- Ignored matches are excluded before `occurs` counting and work with `--no-rules-generation`. Passing `--no-annotations` disables Comment Annotations, including `@ignore`.
- See the runnable [ignore example](../../examples/annotations/ignore/README.md).

If all you need is a message, no search pattern or AST component is required. `@doc`/`@info` use `info` severity, `@warning`/`@todo` use `warning`, and `@error` uses error. Only error findings cause FAILED/exit 1; successful reports with just warning/info/hint findings are PASSED/exit 0. The full [message sample](../../examples/annotations/messages/README.md) includes comments for every supported language and checked output counts.

## When a comment appears to be ignored

1. Check that the file is under a configured source root and has a recognized Annotation extension. A language for the AST engine in Direct Run does not register a new Comment language.
2. Check `no_annotations` and `--no-annotations`. The CLI flag disables this route, including Comment messages and apply selection.
3. Check the resolved scope and the count that triggers a finding. By default, `@require` stays silent if it finds a match, and `@deny` stays silent if it finds none.
4. Check whether the value appears only in excluded comments/docstrings.
5. Add `--verbose=2` for match counts and condition decisions; use level 3 for system details. See [Verbose Output](../configuration/verbose.md).

For components stored outside the Scan source directory, follow the [Common-component variant](../../examples/annotations/comments/README.md). Component location and the location of the source comment are separate choices.
