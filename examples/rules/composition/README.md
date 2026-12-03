# Rule Composition Project

From the `sagrep` project directory with ast-grep installed:

```console
sagrep --config examples/rules/composition/ --json
sagrep --config examples/rules/composition/ --rule-filter '^base-inherits-plural-languages' --json
sagrep --config examples/rules/composition/ --rule-filter=base-
sagrep --config examples/rules/composition/ --json=pretty --write report.json
```

The full project reports 26 findings in four files and exits 0. The filtered
report includes four AST findings across `base-fixture.js` and `base-fixture.py`.
To include YAML Annotation findings in a filtered report, add an annotation
selector such as `@fire` to the filter expression.
The [Base rules](.sag/.rules/base/) inherit or override scope and language;
[Scan dispatch](code/.rules/dispatch/) selects components using source-local scopes.
For a separate six-language source-local rule example, see
[rule locations](../../configuration/rule-locations/).

For diagnostic levels and output options, see the
[CLI reference](../../../docs/configuration/cli.md) and [output guide](../../../docs/reports/output.md).
