# Rule Inheritance

Run from the `sagrep` project directory with ast-grep installed:

```console
sagrep --config examples/rules/inheritance/ --json
sagrep --config examples/rules/inheritance/ --rule-filter '^base-shared-ast$' --json
```

The full project reports 29 findings in eight files; the filtered rule reports
three hint findings. The full report includes Text errors and exits 1 (FAILED);
the filtered AST report exits 0 (PASSED). The [authored rules](.rules/) demonstrate Base
inheritance and overrides against the [source files](source/).

Each invalid case keeps its configuration beside its rule:

```console
sagrep --config examples/rules/inheritance/invalid-base-engine/sag-config.json --json
sagrep --config examples/rules/inheritance/invalid-string-language/sag-config.json --json
sagrep --config examples/rules/inheritance/invalid-extensions/sag-config.json --json
```

Each intentionally exits 1, prints no JSON report, and explains the invalid
rule on stderr. These examples use the shared source and native configuration.
The cases show an unsupported key in `base`, a language setting on a Text rule,
and a file extension with path or glob characters, respectively.
