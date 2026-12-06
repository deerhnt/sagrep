# Scan Setup

[Documentation](../README.md) / Workflows

Use a Scan project when you want a repeatable set of rules and annotations. This guide explains the files you maintain and how to generate and reuse rules. For exact JSON defaults and path bases, use [JSON Configuration](../configuration/config.md). For individual option spelling, see [CLI Options](../configuration/cli.md); for direct commands without a project, see [Direct Run](run.md).

In a typical Scan project, `sag-config.json` selects source paths and the rule environment. The native `sgconfig.yml` points ast-grep to the generated rules. Put your reusable checks in authored [AST rule](../rules/ast.md) or [Text rule](../rules/text.md) files. Use [YAML Annotations](../annotations/yaml.md) to declare directives for selected files or [Comment Annotations](../annotations/comments.md) to declare them next to the code.

## Workflows and engines

Choose the workflow by where the condition comes from. **Scan** loads project rules and looks for annotations. **Direct Run** takes one AST or Text condition on the command line. Use `--run` or `--run=ast` for AST, and `--run=text` for Text. An optional `--config` in Direct Run can supply target and report settings. The condition still comes from the command line.

```mermaid
%%{init: {"flowchart": {"defaultRenderer": "elk"}, "elk": {"mergeEdges": false, "nodePlacementStrategy": "NETWORK_SIMPLEX", "considerModelOrder": "NODES_AND_EDGES"}}}%%
flowchart LR
    Scan["Scan"]
    Direct["Direct Run"]

    subgraph Engines["Engines"]
        AST["AST engine (ast-grep)"]
        Text["Text engine"]
    end

    subgraph Annotations["Annotations"]
        YamlAnn["YAML Annotation"]
        CommentAnn["Comment Annotation"]
        Ann["Annotation evaluation"]
    end

    Report["Findings report"]

    Scan -->|YAML AST rule| AST
    Scan -->|YAML Text rule| Text
    Direct -->|--run=ast| AST
    Direct -->|--run=text| Text
    AST --> Report
    Text --> Report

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
    class AST,Text,Ann evaluation
    class Report result
    class YamlAnn,CommentAnn annotation
```


| What you want to check | Where to define it | How it is evaluated |
| --- | --- | --- |
| A function call, expression, or nesting relationship | [YAML AST rule](../rules/ast.md), with `engine: ast` or the default engine | ast-grep matches parsed code using the rule's language and `rule` condition. |
| A token, regular expression, or string in a comment or text file | [YAML Text rule](../rules/text.md), with `engine: text` | sagrep's Text engine searches the contents of the selected files. |
| A requirement for selected files declared outside the source | [YAML Annotation](../annotations/yaml.md), under `dispatch` in a source-local Scan rule file | Dynamic directives search selected whole files using the declared language. |
| A requirement beside the code it describes | [Comment Annotation](../annotations/comments.md), in a source comment | Dynamic directives use the resolved scope, such as a method, class, or file. |

Annotations also have two other actions. `apply` (or `@apply` in a comment) selects a named AST component for the target file. Message directives such as `todo` add findings directly at their declaration. See the [annotation guide](../annotations/overview.md) for the directive syntax and examples.

### Run a saved check

The basic Python sample saves `print($A)` as an AST rule named `no-debug-print`. From the sagrep project directory, run the sample's saved check.

```console
$ sagrep --config=examples/basics/ast/
```

The complete report is:

```text
Result: PASSED (0 errors, 1 warning)

Summary: 1 finding in 1 file
  Error: 0 / Warning: 1 / Info: 0 / Hint: 0

---
[Warning] no-debug-print
  Remove debug logging
  at examples/basics/ast/source/example.py:1:1

  1 | print("debug")


Completed.
```

The Scan reports the location as a Warning under `no-debug-print` and exits `0`. See the [rule file](../../examples/basics/ast/.rules/check.yml) and [sample walkthrough](../../examples/basics/ast/README.md) for the complete inputs and expected result.

## Missing configuration setup

The following setup flow applies without `--ignore-config`. For JSON-free operation, use [Scan without JSON settings](#scan-without-json-settings).

When Scan cannot find JSON settings or their referenced native YAML, it can propose the missing setup. Run `sagrep --config=PROJECT/` from your terminal, replacing `PROJECT/` with the directory you approve for inspection. Without `--config`, the approved search scope is the current directory.

| Existing files | Proposed action |
| --- | --- |
| Both settings files exist | Normal Scan, with no setup prompt. |
| JSON exists; its native YAML is missing | Create YAML at the JSON's resolved `sgconfig_path`; preserve JSON. |
| JSON is missing; default native YAML exists | Create JSON referring to that YAML, preserving YAML bytes. |
| Both are missing | Infer the layout and propose both files. |

Directory selection checks only `sag-config.json`, then `.sag/sag-config.json`. An explicit missing JSON filename remains the proposed destination. Existing JSON selects YAML through `sgconfig_path`; without JSON, check `sgconfig.yml` beside the proposed JSON. JSON and YAML in other subdirectories are ignored.

In ordinary interactive Scan, missing files always trigger the single `[y/N]` question before source/rule inference. stderr lists the missing paths. Any other response or EOF declines, exits 1, and performs no inventory or writes. After approval, setup displays the inferred contents, source roots, Common rule directory, and generated output directory. Validation must succeed before files are created. stdin and stderr must both be terminals. JSON reports stay on stdout.

Inference uses source paths, not guessed application behavior:

- Each immediate child directory containing eligible source files becomes a root; eligible files at the inspected root remain individual targets.
- Shared Annotation source suffixes identify eligible source files. Gitignore filtering follows `--gitignore`, enabled by default. Default configuration paths are checked even if Gitignored.
- Source-local `.rules` stays Scan rules. Common rules outside source roots can identify the environment; otherwise the default is `.sag`.
- A reusable native YAML must identify exactly one generated `.gen` path. Authored or ambiguous native rule directories require explicit JSON.
- Generated output and Git internals are excluded. Inspection does not follow symbolic links or Windows junctions, or expand upward beyond the approved scope.

For example, a project containing `code/sample.js` and `.sag/.rules/check.yml` can produce JSON with `env_path: ".sag"`, `sgconfig_path: "sgconfig.yml"`, and `scan_paths: ["code"]`. YAML points to `.sag/.gen`. A source-local `code/.rules/` is reused as Scan rules rather than added as Common rules.

Separated settings are supported. An existing JSON may explicitly reference `../config/sgconfig.yml` and an environment at `../environment`; only the missing YAML is proposed, with `ruleDirs: [../environment/.gen]` relative to the YAML's directory. Setup does not move JSON beside YAML or rewrite existing settings.

If no source roots can be inferred, setup uses the selected directory as the default scan target (`scan_paths: ["."]`), so an empty directory can be initialized.

Setup never invents authored rules. If no Common directory exists, approval creates the needed empty directory. The normal generator owns `.gen/`. Missing rules alone do not trigger setup when both configuration files exist. Existing malformed settings produce errors instead of being replaced.

`--dry-run` shows an inferable missing-setup proposal without prompting or writing, then exits 1. Non-interactive runs and reuse mode never create setup. If creation fails, Scan does not run; stderr identifies the failure and any configuration files already created. Existing files are never overwritten or automatically rolled back. To search a wider scope, explicitly select a wider `--config` directory; setup never expands to a parent on its own.

## Scan without JSON settings

Use `--ignore-config` when the built-in settings fit your project. Run from its root, with authored Common rules under `.sag/.rules/` or source-local Scan rules under `.rules/` directories:

```console
$ sagrep --ignore-config --json
$ sagrep --ignore-config --gitignore=0 --separate=0
$ sagrep --ignore-config --dry-run
```

This Scan uses cwd as the source root for AST, Text, and Annotation routes. The environment is `.sag`, Common rules are `.sag/.rules`, and generated rules are `.sag/.gen`. Existing JSON, even malformed JSON, is not loaded or changed. Missing JSON is neither reported nor created. Other settings use their normal defaults and explicit CLI overrides.

Native `sgconfig.yml` in cwd is still required and must point at the generated rules, normally `ruleDirs: [.sag/.gen]`. If missing, interactive Scan asks the usual confirmation question and creates only YAML plus needed setup directories after approval. A dry run previews missing YAML and exits 1 without writing; noninteractive use and `--no-rules-generation` cannot create it. If YAML exists but Common rules are missing, normal validation still reports that error.

The flag is Scan-only and cannot be combined with `--config` or `--run`. There is no `--no-config` alias. JSON-backed Scan remains available for custom source roots, rule environments, and other project settings.

## Create the smallest Scan project

After [installing sagrep](../getting-started.md#install), create `scan-demo` with the following files.

```text
scan-demo/
  sag-config.json
  sgconfig.yml
  .rules/
    checks.yml
  source/
    sample.js
```

Save `sag-config.json`:

```json
{
  "env_path": ".",
  "scan_paths": ["source"],
  "no_annotations": true
}
```

Save `sgconfig.yml`:

```yaml
ruleDirs: [.gen]
```

Save `.rules/checks.yml`:

```yaml
id: setup-emit
language: JavaScript
severity: warning
message: Review this emit call.
files: [source/sample.js]
rule:
  pattern: emit($A)
```

Save `source/sample.js`:

```javascript
emit("hello");
```

From the directory containing `scan-demo`, run:

```console
$ sagrep --config=scan-demo/ --json
```

This reports one warning finding in one file and exits 0. It creates `.gen/` under `scan-demo`; it does not execute or rewrite `sample.js`. You authored the JSON settings, the native project config, the YAML rule, and the source. The generated native rule is an output, not another file you must prepare by hand.

Use `.rules/` for rules shared across the project. When adding YAML dispatch, put it in a source-owned location such as `source/.rules/dispatch.yml` and follow [YAML Annotations](../annotations/yaml.md). To enable source comments, set `no_annotations` to `false` and follow [Comment Annotations](../annotations/comments.md).

## Choose between the default and explicit environment layout

The examples set `env_path: "."` so all setup files are visible together. If you omit it, the default environment directory is `.sag`: Common rules and generated output move under `.sag/.rules/` and `.sag/.gen/`. The native `sgconfig.yml` must point `ruleDirs` at the actual generated directory. For example, if `sgconfig.yml` stays at the project root, use:

```yaml
ruleDirs: [.sag/.gen]
```

Changing only `env_path` without matching `ruleDirs` can make ast-grep load a different directory from the one sagrep generated. The included [Text sample project](../../examples/engines/text/) demonstrates the `.sag` layout. Pick one layout initially and keep its settings together.

## Generate, edit, and reuse rules

A normal Scan loads authored YAML, validates and converts it, writes generated AST rules, and runs the enabled searches. Keep edits in authored `.rules/` files. After changing them, run normally to regenerate.

```mermaid
flowchart LR
    YAML["Authored YAML rules"] --> VALIDATE["Validate and convert"]
    VALIDATE --> GENERATED["Generated AST rules"]
    GENERATED --> SCAN["Run enabled searches"]
    SOURCE["Source files"] --> SCAN
    SCAN --> REPORT["Report"]
```

```console
$ sagrep --config=examples/engines/ast/ --json
$ sagrep --config=examples/engines/ast/ --no-rules-generation --json
```

Run these from the sagrep repository root. The second reuses generated rules from the first; both return 29 findings in three files with unchanged inputs. This flag is useful when deliberately reusing a prepared cache, not as a general way to skip configuration validation. A missing or stale cache needs regeneration. `--dry-run` previews a search but does not create that cache.

Generated directories are not source roots for annotation matching. Do not edit generated rules to customize future Scans, and do not put authored rules there: the next generation owns their contents.

## Native path spelling compatibility

If your native AST scan needs both plain and `./` path spellings, set `"legacy_path": true` in `sag-config.json`. Generated AST `files: [src/**]` then becomes `files: [src/**, ./src/**]`; `ignores` uses the same rule. The default is false. Commands, targets, and public paths stay unchanged. Regenerate once without `--no-rules-generation` after changing it. See [AST Path Compatibility](../search/ast-path-compatibility.md) for normal/legacy examples and the regeneration steps.

## Apply defaults and overrides deliberately

Suppose JSON sets `"use_gitignore": false`. Passing `--gitignore=1` enables filtering for that invocation; leaving the option out retains the JSON value. Similarly, `--separate=0` overrides JSON `separate` for native AST Scan only. JSON booleans are `true`/`false`, not the strings `"true"`/`"false"`.

Output limits affect presentation, not how many matches a condition finds. `output_text_max` limits matched text; `output_lines_max` limits excerpt **characters**, despite its name. Set a nonpositive value to disable a limit. `output_excerpt_lines_max` is a positive integer, default 5, limiting text excerpt source lines with an unnumbered omission marker. It is configured in `sag-config.json`, also applies to explicitly configured Direct Run, and has no CLI option. JSON character shortening is unchanged. See [Reports](../reports/output.md#field-reference) before using excerpts as input to tools.

`--rule-filter` selects rules and annotations; `--find` selects candidate source files for AST, Text, and file-scoped annotations. See [Filter Source Files and Scan Rules](../search/filtering.md) for syntax, examples, and the corresponding JSON settings.

## Direct Run settings are a smaller contract

Direct Run reads JSON only with explicit `--config`, and consumes target paths, gitignore, and output limits. It does not load Scan rules, apply annotations, or generate rules. See [Direct target precedence](run.md#reuse-targets-from-configuration) for two executed examples. Use a Scan command when you intend to run authored YAML.
