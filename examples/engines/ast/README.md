# AST Rules

Run from the `sagrep` project directory with ast-grep installed:

```console
sagrep --config examples/engines/ast/ --json
sagrep --config examples/engines/ast/ --rule-filter '^ast-inside$' --json
```

The full project reports 29 findings in three source files; the filtered rule
reports one hint finding. The full report includes error-level accepted absences
and exits 1 (FAILED); the filtered report exits 0 (PASSED).
[patterns.yml](.rules/patterns.yml) contains
the authored rules and [source](source/) contains the inputs. Generated native
rules go to `.gen/`; edit the authored YAML instead.
