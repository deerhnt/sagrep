# AST Rules

[Documentation](../README.md) / Rule authoring

The AST engine matches code structure using ast-grep. For example, `emit($A)` finds calls with one argument even when spacing differs; it does not find the same text inside a comment. Save AST conditions in YAML to reuse them across a project, assign messages and severity, and combine their findings with findings from other rules and annotations. Sagrep also provides [extended directives](#configure-ast-rules-with-extended-directives) to share defaults, select files and languages, count matches, and reuse rules.

This guide builds a complete Scan project for **JavaScript, Python, and PHP**. For a one-off command without YAML, start with [Direct Run](../workflows/run.md#structural-ast-search). For Raw rules and count conditions, see [Rule Filters and Counts](filters-and-counts.md).

## 1. Prepare a project

Follow the [sagrep installation guide](../getting-started.md#install). Check `sagrep --help` and `ast-grep --version` in your terminal. Create the following files in a directory named `ast-demo`.

```text
ast-demo/
  sag-config.json
  sgconfig.yml
  .rules/
    calls.yml
  src/
    demo.js
    demo.py
    demo.php
```

`sag-config.json` selects the sources and rule environment:

```json
{
  "env_path": ".",
  "scan_paths": ["src"],
  "no_annotations": true
}
```

`env_path: "."` puts Common rules in `ast-demo/.rules/` and generated rules in `ast-demo/.gen/`. `scan_paths` selects the source directory. Relative JSON paths start at `sag-config.json`. `no_annotations` keeps this example focused on YAML rules; ordinary AST rules still run.

`sgconfig.yml` tells ast-grep to load the generated rules:

```yaml
ruleDirs: [.gen]
```

Keep the authored rules in `.rules/`; sagrep writes their native versions to `.gen/` during Scan. You do not need to create `.gen/` yourself or edit its files. The two configuration files serve different purposes: sagrep selects and converts rule definitions; ast-grep executes the generated AST rules.

## 2. Add source files

Save this as `src/demo.js`:

```javascript
emit("first");
emit(2);
emit("third", 3);
other("skip");
```

Save this as `src/demo.py`:

```python
emit("first")
emit(2)
emit("third", 3)
other("skip")
```

Save this as `src/demo.php`:

```php
<?php
emit("first");
emit(2);
emit("third", 3);
other("skip");
```

These files are search inputs. They do not need to execute: no `emit` function or language runtime is required to search them.

## 3. Write the YAML rules

Save the complete block below as `.rules/calls.yml`. Each `---` begins a new YAML document containing one rule. Use spaces for indentation.

```yaml
id: demo-js-emit
language: JavaScript
severity: warning
message: Review this emit call.
files: [src/demo.js]
rule:
  pattern: emit($$$ARGS)
---
id: demo-py-emit
language: Python
severity: warning
message: Review this emit call.
files: [src/demo.py]
rule:
  pattern: emit($$$ARGS)
---
id: demo-php-emit
language: Php
severity: warning
message: Review this emit call.
files: [src/demo.php]
rule:
  pattern: emit($$$ARGS)
```

| Field | How to choose it |
| --- | --- |
| `id` | A unique name for reports and `--rule-filter`. All selected rule files share one ID namespace. |
| `language` | The grammar for the code, such as `JavaScript`, `Python`, or `Php`. A file glob alone does not select a grammar. |
| `severity` | Set `info`, `warning`, or `error`; reports retain the value. |
| `message` | Explain what the reader should review. |
| `files` | Restrict the rule's targets. This Common rule resolves paths from the directory containing `sgconfig.yml`. [File scope rules](yaml_extend.md#select-files-with-files) |
| `rule` | The native ast-grep condition. Put AST `pattern` inside this object. |

Omit `engine` or set `engine: ast`. Put AST conditions such as `pattern` under `rule`. A [Raw rule](raw.md) instead uses `engine: raw` and puts `pattern` or `regex` at the top level. Native fields are described in the official [rule configuration reference](https://ast-grep.github.io/reference/yaml.html).

## 4. Execute and read the result

From the directory **containing** `ast-demo`, run:

```console
$ sagrep --config=ast-demo/ --json=pretty
```

The example returns **nine warning findings in three files** and exits 0. Each rule finds `emit("first")`, `emit(2)`, and `emit("third", 3)` in its own language. `other("skip")` is not matched. The JSON summary is:

```json
{"findings": 9, "files": 3, "by_severity": {"error": 0, "warning": 9, "info": 0, "hint": 0}}
```

Each finding includes its rule ID, language, message, severity, matched text, and location. The ordering of different rules is not needed to interpret the report. This report is PASSED with `fix_required: 0` and `warnings: 9`; stderr is empty. See [Reports and diagnostics](../reports/output.md#json-report).

Run just the Python rule, or write the complete report to a file:

```console
$ sagrep --config=ast-demo/ --rule-filter='^demo-py-emit$' --json
$ sagrep --config=ast-demo/ --json=pretty --output=ast-report.json
```

The first returns three findings in one file. The second writes nine findings to `ast-report.json` in the invocation directory instead of printing the report. Its parent directory must exist. Both commands exit 0.

## Three AST rule examples

The first walkthrough uses the same call name to show the language boundary. When writing a rule, choose a condition and message that explain the review task. Keep the existing `ast-demo` settings and add these three source files.

`src/debug.js` contains one console diagnostic and one ordinary logger call:

```javascript
console.log("debug detail");
logger.info("normal event");
```

`src/evaluate.py` contains a general expression evaluator and a differently named alternative:

```python
eval(expression)
literal_eval(expression)
```

`src/debug.php` contains a value dump and a different logging call:

```php
<?php
var_dump($value);
error_log($value);
```

Save `.rules/review.yml` with these three independent rules:

```yaml
id: review-js-console
language: JavaScript
severity: warning
message: Review console diagnostics before release.
files: [src/debug.js]
rule:
  pattern: console.log($$$ARGS)
---
id: review-python-eval
language: Python
severity: error
message: Review dynamic expression evaluation.
files: [src/evaluate.py]
rule:
  pattern: eval($A)
---
id: review-php-dump
language: Php
severity: warning
message: Review debug value dumps before release.
files: [src/debug.php]
rule:
  pattern: var_dump($$$ARGS)
```

From the directory containing `ast-demo`, run:

```console
$ sagrep --config=ast-demo/ --rule-filter='^review-' --json
```

This produces three findings in three files: `console.log("debug detail")`, `eval(expression)`, and `var_dump($value)`. The other calls do not match their respective rule. The filter prevents the earlier demo rules from adding results. These are review signals: matching a call alone does not establish whether its use is wrong, safe, or reachable at runtime.

Notice the three decisions in each rule: the language chooses the grammar, the pattern chooses syntax, and the message tells the reader what to review. You can keep the rules in one multi-document file or split them into separate files while retaining globally unique IDs. Do not put an AST placeholder into a Raw rule and expect structural matching.

## Build a more precise pattern

An AST pattern is code with placeholders. `$A` captures one named syntax node; `$$$ARGS` captures a sequence, including zero arguments. Reusing a named placeholder requires the corresponding nodes to match. Names use uppercase letters, digits, and underscores. See the official [pattern syntax guide](https://ast-grep.github.io/guide/pattern-syntax.html) and [pattern matching guide](https://ast-grep.github.io/guide/pattern-syntax.html#meta-variable).

In the project above, replace a rule's pattern with `emit($A)` to match the two one-argument calls. `emit($$$ARGS)` matches all three. Quote patterns in shell commands with single quotes so the shell does not expand `$A`.

To select only the numeric JavaScript call, replace the first rule with:

```yaml
id: demo-js-emit
language: JavaScript
severity: warning
message: Review numeric emit argument.
files: [src/demo.js]
rule:
  pattern: emit($A)
constraints:
  A:
    kind: number
```

Filtering to `^demo-js-emit$` now returns one finding: `emit(2)`. `constraints` uses the capture name without `$` and filters the captured node, rather than the whole call. Node kinds differ between languages; `number` here is a JavaScript kind. Use the official [playground](https://ast-grep.github.io/playground.html) to inspect your language's syntax tree and test a rule.

Combine conditions inside `rule` when a pattern alone is too broad:

```yaml
rule:
  all:
    - kind: call_expression
    - any:
        - pattern: emit($A)
        - pattern: other($A)
    - not:
        pattern: other("skip")
```

For `demo.js`, this condition selects the two one-argument `emit` calls. `all` requires every condition; `any` accepts an alternative; `not` excludes a condition. A relational condition such as `inside` restricts where a node appears. This existing JavaScript sample finds one `emit` call inside an `if`:

```yaml
rule:
  all:
    - pattern: emit($A)
    - inside:
        kind: if_statement
        stopBy: end
```

From the sagrep repository root, run that sample:

```console
$ sagrep --config=examples/engines/ast/ --rule-filter='^ast-inside$' --json
```

See the official [rule object reference](https://ast-grep.github.io/reference/rule.html) for `kind`, `regex`, logical conditions, and relations. `stopBy: end` lets the relation search beyond the immediate parent. Include a positive structural condition such as `pattern` or `kind` when excluding nodes with `not`.

## Configure AST rules with extended directives

Use `files` to restrict the rule's targets, `file_extensions` to expand directory scopes by extension, and `base` to share defaults. The [shared YAML guide](yaml_extend.md) explains how paths resolve and how AST and Raw rules inherit settings. `languages` expands a compatible AST pattern across languages. Put native ast-grep conditions under `rule`.

### Report missing or excess matches

Place `occurs` beside the AST rule's native `rule` field. It evaluates the total matches across the selected files and can report a missing required pattern. See [Match counts with `occurs`](occurs.md) for the full AST examples, comparison syntax, and reports.

### Run an AST rule where an annotation selects it

The [component sample](../../examples/annotations/comments/common/.rules/components.yml) defines a warning for calls to `emit`:

```yaml
id: sample-emit
component: true
language: JavaScript
message: Emit call selected by apply
severity: warning
rule:
  pattern: emit($A)
```

`component: true` registers the check for use by annotations. In the [Comment Annotation sample](../../examples/annotations/comments/common/source/sample.js), `// @apply: sample-emit` selects it for that JavaScript file. In YAML, use `apply: sample-emit` inside a `dispatch` that selects the intended files.

The [YAML dispatch sample](../../examples/annotations/yaml/scan/source/.rules/dispatch.yml) uses this selection and inherits `language: JavaScript` from its earlier `base` document:

```yaml
dispatch:
  files:
    - ./calls.js
  apply: sample-emit
```

Both forms select the same component by ID. Scope and validation rules:

- **YAML `apply`:** Dispatch `files` replace the component's authored `files`/`file_extensions`, and multiple dispatches union their scopes.
- **Comment `apply`:** Targets the comment's whole file, intersected with the component's original scope.
- **Component settings:** Dispatch `language` does not filter components; each component keeps its own `language`, `rule`, `severity`, `message`, `ignores`, and `occurs`.
- **Errors:** Unknown or malformed selectors fail validation.

[Run the component example](../why-sagrep.md#reuse-one-rule-in-many-places) to see the command and complete report. See [Apply components](../annotations/overview.md#apply-components) for the YAML and Comment Annotation forms.

## Native path spelling compatibility

By default, generated `files` and `ignores` keep their usual spelling. If compatibility with prefixed native paths is needed, add this JSON setting:

```json
{"legacy_path": true}
```

For example, `files: [src/**/*.js]` becomes `files: [src/**/*.js, ./src/**/*.js]` in generated YAML. The original rule file stays unchanged. `ignores` gains the same alternatives, so generated-file exclusions remain effective. This is one rule, not two searches.

Keep the flag false for unchanged output. It does not select another path base or change command arguments. Regenerate native rules after changing it; see [AST Path Compatibility](../search/ast-path-compatibility.md) for examples and regeneration steps.

## If a rule returns nothing

When adapting these rules, change one dimension at a time. First choose one real source file and a positive pattern. Add a second source snippet that should not match, such as the alternative logger calls above. Then add a constraint or relation and compare the retained matches. Add `occurs` last, because a rejected count can hide otherwise correct structural matches.

1. Confirm `--config` selects the intended settings, and `scan_paths` includes the source. For this walkthrough, all files are under `ast-demo`.
2. Check `.rules/calls.yml`, `sgconfig.yml` with `ruleDirs: [.gen]`, the rule's `files`, and the selected `language` together.
3. Try a simple positive `pattern` before adding constraints and counts.
4. Check `.gitignore`, `ignores`, and filters. A rejected `occurs` condition suppresses findings even when the AST pattern matched.
5. Run with `--verbose=2`; use level 3 for native commands and raw output. Regenerate after editing authored rules rather than reusing stale `.gen/`.

The official [Rule Essentials](https://ast-grep.github.io/guide/rule-config.html) introduces native rule authoring. sagrep adds configuration, Raw rules, annotations, occurrence filtering, and report conversion; do not copy those extensions into a command intended to run a native rule directly.
