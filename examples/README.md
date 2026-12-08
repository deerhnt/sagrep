# sagrep Examples

Each directory is a self-contained example or a group of related examples.
Run the commands from the `sagrep` project directory after installation.
Scan examples require ast-grep on `PATH`. Scan generates native rules inside
the selected project. Reports with errors are FAILED/exit 1; successful
warning/info/hint-only or empty reports are PASSED/exit 0.

An executable project keeps its sagrep JSON, native YAML, authored rules, and
inputs together. Authored rules are under `.rules/` or `.sag/.rules/`; generated
rules use `.gen/`. Input directories are named `source/` or `code/`. The path
examples deliberately separate these locations to demonstrate resolution, and
grouped Annotation examples contain one project per Common/Scan variant.
Run a normal Scan before reusing generated rules with `--no-rules-generation`.

| Topic | Example | What it demonstrates |
| --- | --- | --- |
| Start here | [Basics](basics/) | Four small AST, text, Comment, and YAML Annotation examples. |
| Extensions | [Extension examples](extends/) | Independent occurrence, language, file extension, and file scope projects. |
| Engines | [AST](engines/ast/) | Structural patterns, scopes, and occurrence counts. |
| Engines | [Text](engines/text/) | Literal and regex checks and count conditions. |
| Rules | [Inheritance](rules/inheritance/) | Base values, overrides, and invalid inputs. |
| Rules | [Composition](rules/composition/) | Base inheritance, dispatch, and mixed rules. |
| Rules | [Language checks](rules/lint/) | Language-specific lint rules. |
| Rules | [Custom markers](rules/markers/) | Match documentation and scope markers with AST rules. |
| Rules | [Metavariables](rules/metavariables/) | Reuse a captured PHP variable in an AST rule. |
| Annotations | [Comments](annotations/comments/) | Comment directives and Common/Scan components. |
| Annotations | [Comment languages](annotations/comments/languages/) | Comment directives and components across languages. |
| Annotations | [YAML](annotations/yaml/) | Dispatch and Common/Scan components. |
| Annotations | [Messages](annotations/messages/) | Info, warning, and error messages in many languages. |
| Annotations | [Inheritance](annotations/inheritance/) | Dispatch context and component selection. |
| Annotations | [Path scopes](annotations/path-scopes/) | YAML and Comment targets in separate directories. |
| Configuration | [Path bases](configuration/paths/) | Separate settings, native config, rule environment, and source roots. |
| Configuration | [Rule locations](configuration/rule-locations/) | Common and source-local rule directories. |
| Configuration | [Report metadata](configuration/report-metadata/) | Set a title for text and JSON reports. |
| Configuration | [JSON field selection](extends/#json-field-selection) | Omit hint or source-content fields with `json_output`. |
| Complete project | [Combined](combined/) | A larger project with rules, annotations, and sources. |
| Python module | [String search](extends/string_search/) | Search an in-memory string and five sample files. |
| Advanced projects | [Production-like examples](../advanced-examples/README.md) | Larger runnable projects for rules, annotations, quality gates, and workflows. |

See [Rule Examples](rules/README.md) for rule guides and
[Python string search guide](../docs/python/string-search.md) for expected module output.
The public [documentation index](../docs/README.md) explains the features and
configuration options used by these examples.
