# Debug rules and annotations

Reproduce the issue with a Scan against the same configuration and source roots. Start at level 2 to
see rule selection, file selection, directive locations, and match decisions. Replace the project
and rule ID below with the ones under investigation.

```sh
sagrep --config=project/ --verbose=2 --json
sagrep --config=project/ --rule-id='^no-print$' --verbose=2 --json
```

Run the first command before isolating a rule. A named-rule regex with `--rule-id` selects named
findings. Use an exact selector such as `--rule-id=@require` to investigate a directive. At
level 2, a record such as `Detail comment_dynamic -> ... directive=require matches=0` shows that a
Comment directive was detected and what count its condition saw.

| Symptom | What to trace |
| --- | --- |
| Rule is absent | Check the authored file, rule ID, discovery location, filters, and generated-rule reuse. |
| File or directive is absent | Check candidate files, `files` and `ignores`, gitignore, the directive's language and location, and `--no-annotations` for Comment directives. |
| Rule runs with no matches | Compare a known matching and nonmatching input in the same scope. For AST rules, check the language and structural pattern. For Raw and dynamic annotations, check regex mode and scope. |
| Matches appear in diagnostics with no finding | Check the observed count against `occurs` or the annotation condition, and check `Stage association.ignore` / `Detail association.ignore` for file-level `@ignore` suppression. For Scan AST, check whether `separate` changes the count. |
| YAML message or `require` origin missing from the report | Origins inside any `.rules/` directory are excluded from reports; use a non-`.rules` `rules_dir` (such as `.checks`) to see them. |

For native AST failures, escalate to `--verbose=3 --log-output=stderr`. For annotation association
or scope, use `--verbose=3 --log-output=none` to inspect internal details without raw native
streams. After changing a rule, run the actual Scan on both matching and nonmatching examples. A
Direct Run can isolate a pattern, while Scan verifies the authored rule's scope and count behavior.

When adapting a rule, change one dimension at a time: start with a positive `pattern` against one
real file (for example `sagrep --ast --pattern='print($A)' FILE --json`), add a nonmatching snippet,
then constraints or relations, and add `occurs` last, because a rejected count hides otherwise
correct matches. If nothing is reported, compare the file selection at `--verbose=2` before changing
the condition.
