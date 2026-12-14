# Workflows and Engines

[Documentation](../README.md) / Workflows

## Choose a workflow

Choose based on where your checks are defined. **Scan** runs a project's saved checks. **Direct Run** runs one search you give on the command line. Both workflows return a findings report and can use the AST or Raw engine.

### Scan: run saved project checks

Use Scan for checks you want to repeat locally or in CI. Project settings select the source files, and sagrep runs the applicable YAML rules and evaluates YAML and Comment Annotations. A single Scan can include both AST and Raw rules. Scan is the default workflow when you omit Direct Run flags.

Try the included Python project from the sagrep repository root:

```console
$ sagrep --config=examples/basics/ast/
```

This runs the saved rule and reports one warning for `print("debug")`.

**[Scan](scan.md)** explains project configuration, rule placement, running checks, and reading results.

### Direct Run: search once from the command line

Use Direct Run to explore unfamiliar code or try a pattern before saving it as a rule. Pass the condition and target paths directly. Direct Run searches those targets without loading saved rules or evaluating annotations.

```console
$ sagrep --ast --lang=Python --pattern='print($A)' examples/basics/ast/source/example.py
$ sagrep --raw --pattern=TODO examples/basics/raw/source/example.txt
```

The first command finds a Python call with one argument. The second finds the literal text `TODO`. See the Direct Run guide for the equivalent `--run` and `-R` forms.

**[Direct Run](run.md)** explains AST patterns, literal and regex searches, target selection, and reading results.

## Choose a search engine

| | AST engine | Raw engine |
| --- | --- | --- |
| What it matches | Code structure parsed by ast-grep | File text, including comments and string contents |
| Scan rule | `engine: ast` (default), with the condition under `rule` | `engine: raw`, with top-level `pattern` or `regex` |
| Direct Run | `--ast` | `--raw` |
| Language | YAML rules select a language or inherit one. Direct Run detects it by default. | No language selection |

Choose the **AST engine** when the structure matters. For example, `print($A)` matches a call with one argument even when the call spans multiple lines. Choose the **Raw engine** when the characters themselves matter. The literal `print(` also matches in comments and strings, and Raw can search files such as logs or Markdown without a language setting.

Direct Run can [reuse target and report settings](run.md#reuse-targets-from-configuration) via `--config`. The search condition still comes from the command line.

## Shared selection and reporting

Both workflows can narrow source files with `--find` and control Git ignore filtering with `--gitignore`. See [file and rule filtering](../search/filtering.md) for predicates and workflow-specific behavior.

Both workflows produce a findings report. Output limits control presentation, not matching: `output_text_max` limits matched text, `output_lines_max` limits excerpt characters, and `output_excerpt_lines_max` limits excerpt lines. A nonpositive character limit disables that limit; the excerpt line limit is a positive integer and defaults to 5. Direct Run uses configured limits when given an explicit `--config`. See [report fields and exit codes](../reports/output.md) and [configuration](../configuration/config.md) for details.

## How findings reach the report

```mermaid
%%{init: {"flowchart": {"defaultRenderer": "elk"}, "elk": {"mergeEdges": false, "nodePlacementStrategy": "NETWORK_SIMPLEX", "considerModelOrder": "NODES_AND_EDGES"}}}%%
flowchart LR
    Scan["Scan"]
    Direct["Direct Run"]

    subgraph Engines["Engines"]
        AST["AST engine (ast-grep)"]
        Raw["Raw engine"]
    end

    subgraph Annotations["Annotations"]
        YamlAnn["YAML Annotation"]
        CommentAnn["Comment Annotation"]
        Ann["Annotation evaluation"]
    end

    Report["Findings report"]

    Scan -->|YAML AST rule| AST
    Scan -->|YAML Raw rule| Raw
    Direct -->|--ast| AST
    Direct -->|--raw| Raw
    AST --> Report
    Raw --> Report

    Scan --> YamlAnn
    Scan --> CommentAnn
    YamlAnn --> Ann
    CommentAnn --> Ann
    Ann --> Report

    linkStyle 0,1,6,7 stroke:#10B981,stroke-width:2px,color:#34A355
    linkStyle 2,3 stroke:#EA580C,stroke-width:2px,color:#E27A3B

    classDef scan fill:#059669,stroke:#065F46,color:#FFFFFF
    classDef direct fill:#EA580C,stroke:#9A3412,color:#FFFFFF
    classDef evaluation fill:#1D4ED8,stroke:#1E3A8A,color:#FFFFFF
    classDef result fill:#EDE9FE,stroke:#7C3AED,color:#4C1D95
    classDef annotation fill:#CCFBF1,stroke:#0F766E,color:#042F2E

    class Scan scan
    class Direct direct
    class AST,Raw,Ann evaluation
    class Report result
    class YamlAnn,CommentAnn annotation
```

## Choose where to define a check

| What you want to check | Where to define it | How it is evaluated |
| --- | --- | --- |
| A function call, expression, or nesting relationship | [AST rule](../rules/ast.md) | ast-grep matches parsed code using the rule's language and `rule` condition. |
| A token, regular expression, or string in a comment or text file | [Raw rule](../rules/raw.md) | The Raw engine searches the contents of the selected files. |
| A requirement for selected files declared outside the source | [YAML Annotation](../annotations/yaml.md), under `dispatch` in a Scan rule file kept with the source | Dynamic directives search selected whole files using the declared language. |
| A requirement beside the code it describes | [Comment Annotation](../annotations/comments.md), in a source comment | Dynamic directives use the resolved scope, such as a method, class, or file. |

Annotations also have two other actions. `apply` (or `@apply` in a comment) selects a named AST component for the target file. Message directives such as `todo` add findings directly at their declaration. See the [annotation guide](../annotations/overview.md) for the directive syntax and examples.

