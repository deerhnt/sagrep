# Match counts with `occurs`

[Documentation](../README.md) / Rule authoring

Use `occurs` in a saved [AST rule](ast.md) or [Text rule](text.md) when the number of matches determines whether to report a finding. Put it at the top level of the authored rule beside `id` and `message`. The AST pattern stays under `rule`; a Text `pattern` or `regex` stays at the top level.

`occurs` evaluates one total across the files that the rule selects. Two matches in one file and one in another give a total of three. Write the condition that should produce a finding. For example, to allow at most two calls, use `gt: 2` to report the violation. Without `occurs`, positive matches are reported normally and a count of zero produces no finding.

## Comparison operators

| YAML key | Meaning |
| --- | --- |
| `eq` | Equal to |
| `ne` | Different from |
| `gt` | Greater than |
| `gte` | Greater than or equal to |
| `lt` | Less than |
| `lte` | Less than or equal to |

Comparisons in one `occurs` block must all pass by default. This accepts one or two matches:

```yaml
occurs:
  gte: 1
  lte: 2
```

Set `operator: or` to accept the count when either comparison passes. This setting from the [AST count sample](../../examples/extends/occurs/.rules/check.yml) accepts exactly two or more than ten matches:

```yaml
occurs:
  operator: or
  gt: 10
  eq: 2
```

Bounds must be non-negative integers (not booleans). Empty blocks, unknown keys, or invalid `operator` values fail validation.

## How counts affect findings

The middle column shows the comparison to put under `occurs`.

| Matches found | Count condition | What the report shows |
| --- | --- | --- |
| 2 | No `occurs` | Two findings, one at each match. |
| 2 | `eq: 2` | The condition accepts both matches. The report shows two findings, numbered `(1/2)` and `(2/2)`. |
| 2 | `eq: 1` | The count fails the condition. Neither match appears as a finding. |
| 0 | No `occurs` | No findings from this rule. |
| 0 | `eq: 0` | The count passes. The report shows one finding without a source location. |

For an AST or Text rule with `occurs`, the text report numbers its matches in report order as `(position/total)`. For example, two matches appear under `occurs-either (1/2)` and `occurs-either (2/2)`. The total is the actual number of matches for the rule across the scan. JSON keeps the original `rule_id` and provides the same values in `found_hint.occurs`. Zero-match findings are not numbered and omit `found_hint`.

Read the raw count in the finding message, such as `Found 2 matches`. The `Summary` counts the findings that remain after evaluation. A zero-match finding contributes one finding and zero files to that summary. The exit status depends on the resulting severities: a run with Error findings exits `1`, even if those findings have no match location. See [Output and exit codes](../reports/output.md#exit-status-and-automation).

File selection changes what contributes to the count. By default (`--separate=1`), AST results are split into individual pattern occurrences before counting; `--separate=0` counts each AST node once. For Text rules, each match from [literal and regex expansion](text.md#literal-and-regex-conditions) counts toward the total, including duplicate or equal-span conditions. See [rule selection and separation](filters-and-counts.md#separation-and-file-ignore-behavior). For a requirement scoped to one method, use a [Comment Annotation](../annotations/comments.md) such as `@require: validate` inside the method.

## AST example: require a call and set a call limit

The [count sample](../../examples/extends/occurs/.rules/check.yml) contains both complete rules. They are separate YAML documents:

```yaml
id: occurs-more-than-two
language: JavaScript
message: More than two emit calls were found.
rule:
  pattern: emit($A)
occurs:
  gt: 2
---
id: occurs-none
language: JavaScript
message: The required call to missing was not found.
rule:
  pattern: missing($A)
occurs:
  eq: 0
```

The [sample source](../../examples/extends/occurs/source/sample.js) has two `emit` calls and no `missing` call. Run each rule independently from the sagrep project directory:

```console
$ sagrep --config=examples/extends/occurs/ --rule-filter='^occurs-more-than-two$'
$ sagrep --config=examples/extends/occurs/ --rule-filter='^occurs-none$'
```

| Selected rule | Matches | Result |
| --- | --- | --- |
| `occurs-more-than-two` | Two calls | The limit is respected. No findings, exit `0`. |
| `occurs-none` | Zero calls | The required call is absent. One error without a match location, exit `1`. |

**Call limit.** The engine finds two calls, and `gt: 2` rejects that count. The report still says `Filtered: 1 rules` because the filter selected one rule. The rule produced no findings, so the command exits `0`:

```text
Result: PASSED (0 errors)

Filtered: 1 rules

Summary: 0 findings in 0 files
  Error: 0 / Warning: 0 / Info: 0 / Hint: 0

---
No findings.


Completed.
```

**Required call.** No call matches `missing($A)`, so `eq: 0` accepts the count and produces an Error. The message includes the count and condition. The line `- | missing($A)` shows the pattern that was expected. There is no source line to point to, so the summary shows one finding in zero files. The command exits `1`:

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

## Text example: count a token across files

The [Text count sample](../../examples/engines/text/.sag/.rules/occurs.yml) shares two input files through `base`. Each file contains one `TOKEN`:

```yaml
base:
  files:
    - source/first.txt
    - source/second.txt
---
id: string-occurs-eq
message: Check match count.
engine: text
pattern: TOKEN
occurs:
  eq: 2
```

From the sagrep project directory, run the selected rule:

```console
$ sagrep --config=examples/engines/text/ --rule-filter='^string-occurs-eq$'
```

The total is two, so the rule reports both matches. Both are errors, so the command exits `1`:

```text
Result: FAILED (2 errors to fix)

Filtered: 1 rules

Summary: 2 findings in 2 files
  Error: 2 / Warning: 0 / Info: 0 / Hint: 0

---
[Error] string-occurs-eq (1/2)
  Check match count. (Found 2 matches; Condition: == 2)
  at examples/engines/text/source/first.txt:1:1

  1 | TOKEN a.b aXb

[Error] string-occurs-eq (2/2)
  Check match count. (Found 2 matches; Condition: == 2)
  at examples/engines/text/source/second.txt:1:1

  1 | TOKEN


Completed.
```

The suffixes `(1/2)` and `(2/2)` are the first and second match in the same two-match total. Each location points to a different file, so the summary shows two findings in two files.

To see how the report changes when the condition fails, make a copy of the sample. Remove `TOKEN` from `source/second.txt` and rerun the same rule against the copy. The first file still contains one match, but `eq: 2` rejects the new total. The rule is still selected, and the report now has zero findings and exit status `0`:

```text
Result: PASSED (0 errors)

Filtered: 1 rules

Summary: 0 findings in 0 files
  Error: 0 / Warning: 0 / Info: 0 / Hint: 0

---
No findings.


Completed.
```

The [Text rule walkthrough](text.md#write-text-rules) also shows a zero-count check for a missing license marker. Adding the marker to any selected file makes the count positive and clears that finding.
