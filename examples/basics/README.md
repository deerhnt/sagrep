# Basic Examples

Each example is a small standalone Scan with one input and one finding. Run
the commands from the sagrep project directory with ast-grep installed. Each
AST, Text, and Comment commands report warnings and exit 0 (PASSED).
The YAML command reports an error and exits 1 (FAILED).

| Example | Input | What the finding means |
| --- | --- | --- |
| [AST rule](ast/) | Python | A `print` call matches the structural rule. |
| [Text rule](text/) | Plain text | The file contains `TODO`. |
| [Comment Annotation](comment/) | JavaScript | An `@todo` comment emits a warning. |
| [YAML Annotation](yaml/) | Python | The input contains the forbidden text `return 1`. |

```console
sagrep --config examples/basics/ast/ --json
sagrep --config examples/basics/text/ --json
sagrep --config examples/basics/comment/ --json
sagrep --config examples/basics/yaml/ --json
```

Each project has `sag-config.json`, `sgconfig.yml`, and `source/`. Rule examples
place authored rules in `.rules/`. The YAML Annotation is in `source/.rules/`.
Generated native rules go in `.gen/` and can be recreated by running the scan.
