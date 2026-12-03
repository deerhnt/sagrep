# Rule Examples

Start with the [AST](../engines/ast/), [text](../engines/text/), [inheritance](inheritance/), and
[composition](composition/) examples for rule syntax and shared settings. The projects below show more
specific AST rules. Run each command from the sagrep project directory with
ast-grep installed.

| Project | What it checks | Findings | Files |
| --- | --- | ---: | ---: |
| [lint](lint/) | Language-specific source checks | 45 | 6 |
| [markers](markers/) | Custom documentation and scope markers | 19 | 5 |
| [metavariables](metavariables/) | Reuse of a captured PHP variable | 1 | 1 |

```console
sagrep --config examples/rules/lint/ --json
sagrep --config examples/rules/markers/ --json
sagrep --config examples/rules/metavariables/ --json
sagrep --config examples/rules/markers/ --rule-filter '^scope-comment-' --json
```

The lint command exits 1 because its report includes errors. Marker and
metavariable commands are PASSED/exit 0 because they contain only info/hint or
warning findings. The filtered marker command
reports six findings in one PHP file. The `@scope` text in
[scope_test.php](markers/source/scope/scope_test.php) is a custom marker matched
by an [AST rule](markers/.rules/scope/scope-comment.yml), not a sagrep Annotation.
