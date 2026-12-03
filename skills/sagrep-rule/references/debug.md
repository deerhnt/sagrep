# Debug rules and annotations

Reproduce the issue with a Scan against the same configuration and source
roots. Start at level 2 to see rule selection, file selection, directive
locations, and match decisions. Replace the project and rule ID below with the
ones under investigation.

```sh
sagrep --config=project/ --verbose=2 --json
sagrep --config=project/ --rule-filter='^no-print$' --verbose=2 --json
```

Run the first command before isolating a rule. A rule-only filter excludes
standalone annotations. Use an annotation selector such as
`--rule-filter=@require` to investigate a directive instead.

| Symptom | What to trace |
| --- | --- |
| Rule is absent | Check the authored file, rule ID, discovery location, filters, and generated-rule reuse. |
| File or directive is absent | Check candidate files, `files` and `ignores`, gitignore, the directive's language and location, and `--no-annotations` for Comment directives. |
| Rule runs with no matches | Compare a known matching and nonmatching input in the same scope. For AST rules, check the language and structural pattern. For Text and dynamic annotations, check regex mode and scope. |
| Matches appear in diagnostics with no finding | Check the observed count against `occurs` or the annotation condition. For Scan AST, check whether `separate` changes the count. |

For native AST failures, escalate to `--verbose=3 --log-output=stderr`. For
annotation association or scope, use `--verbose=3 --log-output=none` to inspect
internal details without raw native streams. After changing a rule, run the
actual Scan on both matching and nonmatching examples. A Direct Run can isolate
a pattern, while Scan verifies the authored rule's scope and count behavior.
