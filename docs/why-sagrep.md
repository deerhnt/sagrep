# Linting examples for code review

**sagrep checks code in many languages against your team's rules.** If reviewers keep asking for the same thing, define the requirement once and run sagrep on each change. The report says which check found a problem and includes the source or declaration location when available.

## Check multiple languages together

Check a mixed-language project in one Scan and review findings together instead of running a separate workflow for each language. Annotations support `Bash`, `C`, `C++`, `C#`, `CSS`/`SCSS`, `Elixir`, `Go`, `HTML`, `Java`, `JavaScript`, `Kotlin`, `Lua`, `PHP`, `Python`, `Ruby`, `Rust`, `Scala`, `Swift`, `TypeScript`, and `TSX`. See [annotation languages](languages.md#annotation-language-names-and-extensions) for extensions and scope differences.

You can also share an AST rule when its pattern is valid in each language. For example, the [inheritance sample](../examples/rules/inheritance/.rules/a_inheritance.yml) uses one `emit($A)` rule for `JavaScript` and `Python`:

```yaml
base:
  languages: [JavaScript, Python]
  files: [./source/selected/]
  file_extensions: [js, .py]
---
id: base-shared-ast
message: Check inherited call.
rule:
  pattern: emit($A)
```

The [sample command and report](rules/yaml_extend.md#share-settings-across-rules-and-languages) show findings in both languages. Use separate rules when syntax or node kinds differ. AST matching uses the languages supported by the installed ast-grep, which are not limited to the annotation catalog; text rules search text files without selecting a language.

## How sagrep uses ast-grep

sagrep delegates structural matches to [ast-grep](https://ast-grep.github.io/). For example, the pattern `emit($A)` matches calls with one argument. A YAML Text rule that searches for `emit` can also match mentions in comments and strings.

The YAML settings apply at different levels. Use `occurs` when a rule needs a total across its selected files, such as reporting a required call that never appears. Use `base` to share files, extensions, or languages among subsequent rules in one YAML file. Use `component: true` with `apply` when a named AST rule should run only where an annotation selects it. A dynamic Comment Annotation can express a requirement scoped to a single method.

During [Scan](search/scan.md), sagrep handles the project workflow:

1. **Select files and prepare checks.** Project settings determine which files and rule directories to use. sagrep prepares native AST rules for ast-grep and loads the YAML Text rules and annotation declarations.
2. **Evaluate checks.** sagrep uses the AST matches returned by ast-grep, searches file contents for Text rules, and evaluates annotations in their declared scope. Match-count conditions can report a violation even when the AST matcher returns zero results.
3. **Combine findings and set the exit status.** Each finding has a severity and, when available, a source or declaration location. An error finding makes Scan exit with status `1`. [Report format and exit codes](reports/output.md)

Use [Direct Run](search/run.md) to try a single AST or Text condition from the command line. Direct AST uses ast-grep for structural matching. The results can help you refine a pattern before saving it as a YAML rule for repeated use.

| Your review rule | What sagrep adds | Section |
| --- | --- | --- |
| "Don't leave debug prints." | Scan runs a saved AST rule and reports each `print(...)` match | [Catch a bad pattern](#catch-a-bad-pattern-in-code) |
| "This file must call `validate()`." / "At most two `emit()` calls." | **Match-count conditions** (`occurs`) | [Count matches](#check-how-many-required-calls-and-call-limits) |
| "Use the same rule in many files or languages." | **Rule reuse** (`apply`, `languages`, ...) | [Reuse a rule](#reuse-one-rule-in-many-places) |
| "*This method* must call `validate()`." | **Annotations** | [Annotations](#write-the-requirement-next-to-the-code) |

Run the examples from the sagrep repository root. [Installation guide](getting-started.md#install)

## Catch a bad pattern in code

**Why it's useful:** it flags real code only, never the same text inside a comment or a string.

Suppose you want to catch debug prints before review:

```python
print("debug")
```

The saved rule looks for `print($A)`, meaning "a call to `print` with one argument". Run it:

```console
$ sagrep --config=examples/basics/ast/
```

```text
Result: PASSED (0 errors, 1 warning)

Summary: 1 finding in 1 file
  Error: 0 / Warning: 1 / Info: 0 / Hint: 0

---
[Warning] no-debug-print
  Remove debug logging
  at examples/basics/ast/source/example.py:1:1

  1 | print("debug")


Completed.
```

[Python file](../examples/basics/ast/source/example.py) · [ast-grep rule](../examples/basics/ast/.rules/check.yml)

## Check "how many": required calls and call limits

**Why it's useful:** a normal search only says "here is a match." But many review rules are about numbers: "this call **must exist**" or "**no more than** twice." That is hard to express with a plain search, because "nothing found" produces no result to report.

sagrep adds a rule setting called **`occurs`**. It means **"only report when the number of matches is ..."**. sagrep totals the matches across all files the rule covers, then decides.

**Example 1: "at most two `emit` calls."** The sample rule in [`check.yml`](../examples/extends/occurs/.rules/check.yml) matches `emit($A)` and adds this setting:

```yaml
occurs:
  gt: 2
```

The sample file has exactly two matching calls, so the rule produces no findings:

```console
$ sagrep --config=examples/extends/occurs/ --rule-filter='^occurs-more-than-two$'
```

The command exits `0`:

```text
Result: PASSED (0 errors)

Filtered: 1 rules

Summary: 0 findings in 0 files
  Error: 0 / Warning: 0 / Info: 0 / Hint: 0

---
No findings.


Completed.
```

**Example 2: "At least one call matching `missing($A)` must exist."** The sample rule has this setting:

```yaml
occurs:
  eq: 0
```

No calls in the sample match the pattern. The rule produces one error with the count `0`:

```console
$ sagrep --config=examples/extends/occurs/ --rule-filter='^occurs-none$'
```

The command exits `1`:

```text
Result: FAILED (1 error to fix)

Filtered: 1 rules

Summary: 1 finding in 0 files
  Error: 1 / Warning: 0 / Info: 0 / Hint: 0

---
[Error] occurs-none
  The required call to missing was not found. (Found 0 matches; Condition: == 0)

  - | missing($A)


Completed.
```

[Sample rules](../examples/extends/occurs/.rules/check.yml) · [Match counts with `occurs`](rules/occurs.md)

## Reuse one rule in many places

**Why it's useful:** reuse one rule across files or languages.

- **`component` and `apply`**: save a rule under a name with `component: true`. It does nothing until a file asks for it, for example with the comment `// @apply: sample-emit`.
- **`languages`**: run one rule in several programming languages (when the pattern is valid in each).
- **`file_extensions`**: limit a directory scope to files such as `.js` and `.py`.
- **`base`**: set shared defaults (language, files) once for the rules that follow in the same file.

Try `apply`. The sample rule is saved as a component, and the JavaScript file requests it:

```console
$ sagrep --config=examples/annotations/comments/common/ --rule-filter='^sample-emit$'
```

This produces one warning at `emit("TOKEN")`:

```text
Result: PASSED (0 errors, 1 warning)

Filtered: 1 rules

Summary: 1 finding in 1 file
  Error: 0 / Warning: 1 / Info: 0 / Hint: 0

---
[Warning] sample-emit
  Emit call selected by apply
  at examples/annotations/comments/common/source/sample.js:12:9

  12 | emit("TOKEN");


Completed.
```

[JavaScript file](../examples/annotations/comments/common/source/sample.js) · [Shared rule](../examples/annotations/comments/common/.rules/components.yml) · [Shared YAML settings](rules/yaml_extend.md)

## Check a file without editing it

**Why it's useful:** you can declare the same requirement in YAML, so the source code stays untouched and one declaration can cover several files. This is called a **YAML Annotation**.

The sample says "`example.py` must contain `validate` ". It does not, so sagrep reports an error at the YAML declaration:

```console
$ sagrep --config=examples/basics/yaml/
```

The command exits `1`. The report points to the directive in the YAML file:

```text
Result: FAILED (1 error to fix)

Summary: 1 finding in 1 file
  Error: 1 / Warning: 0 / Info: 0 / Hint: 0

---
[Error] Annotation (@require / yaml)
  Required text "validate" was not found in path "source/".
  declared at examples/basics/yaml/source/.checks/check.yml:5:7

  - | validate


Completed.
```

[YAML Annotation](../examples/basics/yaml/source/.checks/check.yml) · [Python file](../examples/basics/yaml/source/example.py) · [YAML Annotations](annotations/yaml.md)

## Write the requirement next to the code

**Why it's useful:** the requirement sits where a reader will see it, and it is checked only inside that part of the code. A match somewhere else does not satisfy it.

A **Comment Annotation** is a special comment in your source code, written as `@name: value`. `@require: text` means **"this part of the code must contain `text` "**. The "part" is the enclosing method, or the class, or the whole file if there is no method or class.

In the sample, `@require: method-missing` sits inside the method `run()`. That method does not contain the text, so sagrep reports an error at the comment. The sample also has a requirement written for the class. Here is the complete source:

```javascript
// @fire: TOKEN
// @require(info): MISSING
// @deny(warning): TOKEN
// @apply: sample-emit
class Example {
    /*
     * @fire: method-value
     * @require: method-missing
     * @deny: method-value
     */
    run() {
        emit("TOKEN");

        return "method-value marker";
    }
}

// @fire: OUTSIDE
const outside = "OUTSIDE";
```

```console
$ sagrep --config=examples/annotations/comments/common/ --rule-filter=@require
```

The command exits `1`. The full report shows the class and method findings:

```text
Result: FAILED (1 error to fix)

Summary: 2 findings in 1 file
  Error: 1 / Warning: 0 / Info: 1 / Hint: 0

---
[Info] Annotation (@require / class)
  Required text "MISSING" was not found in "Example" class.
  declared at examples/annotations/comments/common/source/sample.js:2:1

  - | MISSING

[Error] Annotation (@require / method)
  Required text "method-missing" was not found in "run" method.
  declared at examples/annotations/comments/common/source/sample.js:6:5

  - | method-missing


Completed.
```

[JavaScript file](../examples/annotations/comments/common/source/sample.js) · [Comment Annotations](annotations/comments.md)

## Search without any setup (Direct Run)

Use **Direct Run** for a one-off AST or Text search with a condition supplied on the command line.

```console
$ sagrep --run=text --run-pattern=Needle examples/extends/string_search/data/first.txt
```

The report points to line 1. Regular expressions work too.

```text
Result: PASSED (0 errors)

Summary: 1 finding in 1 file
  Error: 0 / Warning: 0 / Info: 1 / Hint: 0

---
[Info]
  Triggered - Needle
  at examples/extends/string_search/data/first.txt:1:1

  1 | Needle and token


Completed.
```

[Sample file](../examples/extends/string_search/data/first.txt) · [Direct Run examples](search/run.md#literal-text-search)

## Use the results in review and CI

**Why it's useful:** the same linting results can be read in a terminal or processed by automation.

- **Terminal**: a readable report with rule name, message, and location.
- **CI**: `--json` for a machine-readable report. Error findings and execution errors produce exit code `1`. Warnings and info findings pass.
- **Browser**: `sagrep --json | sagrep-report` creates a filterable HTML report.

[Report format and exit codes](reports/output.md)
