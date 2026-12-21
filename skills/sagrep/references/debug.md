# Debug sagrep execution

Rerun the failing command with the same working directory, mode, configuration, and targets. Add
`--verbose=2 --json` to capture check results on stdout and execution diagnostics on stderr. Keep
the two streams separate. For example, replace `project/` with the directory used for Scan.

```sh
sagrep --config=project/ --verbose=2 --json 2>diagnostics.log
```

1. If the shell cannot launch `sagrep`, check `sagrep --version` or `python -m sagrep --version` in
   the active Python environment. If argument parsing fails, read the usage error first. Verbose
   logging starts after parsing.
2. Read the exit status and stderr, then check whether stdout contains a JSON report. Exit `2` means
   invalid usage. Exit `1` can mean error findings in a completed report or an execution failure.
   Use the report and the error message to distinguish them. Scan also validates forwarded ast-grep
   arguments during execution, so an unsupported native argument can exit `1`. Exit `0` can include
   warnings or zero findings.
3. Find the first stage that reports an error, skips work unexpectedly, or selects the wrong input.
   Level 2 shows selection, commands, and match decisions. Trace the original target before
   narrowing it for reproduction.
4. Use `--verbose=1` for a stage overview or `--verbose=3 --log-output=none` for full settings and
   internal details. If a native command fails, use `--verbose=3 --log-output=stderr` to include raw
   ast-grep stderr. A minimum log level above `DEBUG` can hide those records.

## Common symptoms

| Symptom | Check |
| --- | --- |
| Zero findings | Candidate files first: `--find` selection (`filters_hint.files`; `--dry-run` shows the search root), `.gitignore` (try `--gitignore=0`), and the `.rules/` exclusion. Then the condition: Run AST mode `--lang` and pattern, Run Raw mode `--pattern` is case-sensitive. |
| Scan rule never fires | `--rule-yml`, `--rule-id`, or JSON `filter` selecting the rule, and a stale `.gen/` when using `--no-rules-generation`. |
| Exit `1` with no JSON report | stderr: `--config` path, missing setup, `ast-grep` / `find` executable paths. |

For file predicate errors, see [Find selection](find-selection.md). For JSON discovery, path bases,
and native config linkage, see [Project configuration](configuration.md#debug-configuration). For
`--verbose`, `--log-output`, and `--log-level`, see [Diagnostic
controls](additional-options.md#diagnostic-controls).
