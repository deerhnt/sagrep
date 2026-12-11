# sagrep

<div>

<a href="https://github.com/deerhnt/sagrep/actions/workflows/lint.yml"><img alt="GitHub Actions build status (Lint)" src="https://github.com/deerhnt/sagrep/actions/workflows/lint.yml/badge.svg"></a>
<a href="https://codecov.io/gh/deerhnt/sagrep"><img alt="Coverage" src="https://codecov.io/gh/deerhnt/sagrep/graph/badge.svg?branch=master"></a>
<img alt="PyPI - Status" src="https://img.shields.io/pypi/status/sagrep">
<a href="https://github.com/deerhnt/sagrep/blob/master/LICENSE"><img alt="License - MIT" src="https://img.shields.io/pypi/l/sagrep.svg"></a>
<a href="https://pypi.org/project/sagrep/"><img alt="Newest PyPI version" src="https://img.shields.io/pypi/v/sagrep.svg"></a>
<a href="https://pypi.org/project/sagrep/"><img alt="Number of PyPI downloads" src="https://img.shields.io/pypi/dm/sagrep.svg"></a>
<img alt="GitHub code size in bytes" src="https://img.shields.io/github/languages/code-size/deerhnt/sagrep">
<a href="https://pypi.org/project/sagrep/"><img alt="Supported Python versions" src="https://img.shields.io/pypi/pyversions/sagrep.svg"></a>
<a href="https://pypi.org/project/sagrep/"><img alt="PyPI - Wheel" src="https://img.shields.io/pypi/wheel/sagrep"></a>
<a href="https://socket.dev/pypi/package/sagrep"><img alt="Socket.dev" src="https://img.shields.io/badge/Report-Socket.dev-7036fe?logo=socket&logoColor=white"></a>
<a href="https://sagrep.deerh.workers.dev/"><img alt="sagrep documentation" src="https://img.shields.io/badge/Docs-Website-73DC8C"></a>

</div>

![sagrep logo](https://github.com/deerhnt/sagrep/blob/master/docs/assets/sagrep_logo.png?raw=true)

**Lint, search, and validate source code with static analysis via [ast-grep](https://ast-grep.github.io/), regex rules, and annotations** (powered by **Tree-sitter**). Enforce code quality, security rules, and structural conventions across `Python`, `JavaScript`, `TypeScript`, `PHP`, `Go`, `Ruby`, `Java`, and other languages. Use AST patterns, raw text/regex searches, or syntax-scoped annotations to find unwanted code, verify required patterns, and set match-count limits. For example:

> "This method must call `validate()`."
> "Don't leave `print("debug")` or `eval()` in production code."
> "`emit()` may be called at most twice."

Save checks as YAML rules or declare them in annotations, then run a Scan locally, in CI, or from AI coding agents (such as Claude Code and Codex via bundled Agent Skills). For a one-off code search, pass an AST or raw text condition on the command line. sagrep shows **what it found and where**, in the terminal, as JSON for automation, or in an interactive HTML report.

Explore [Advanced examples](https://sagrep.deerh.workers.dev/advanced-examples/) for ready-to-run, production-like projects covering security hardening, frontend checks, code quality, and structural patterns.

## Requirements and installation

Install **Python 3.10 or later**. pip installs the **[ast-grep](https://ast-grep.github.io/) executable** with sagrep. sagrep also requires a compatible SCSS grammar wheel.

Install sagrep from PyPI:

```console
$ pip install sagrep
```

If `ast-grep` is already on your `PATH`, you can install the published sagrep CLI from PyPI with uv:

```console
$ uv tool install sagrep
```

Check the installed commands:

```console
$ sagrep --version
$ ast-grep --version
```

The executable must be on `PATH` or configured with `ast_grep_bin_path`.

### Requirements and dependencies

| Requirement | Details |
| --- | --- |
| Python | 3.10 or later |
| Tree-sitter | Installed by pip |
| ast-grep | 0.35.0 or later |
| Platform | Linux, Windows, macOS |

pip installs Tree-sitter and the pinned grammar packages with sagrep. The `test`
and `release` extras provide development tools. See the [dependency details](https://github.com/deerhnt/sagrep/blob/master/docs/getting-started.md#requirements-and-dependencies).

## Table of Contents

- [sagrep](#sagrep)
  - [Requirements and installation](#requirements-and-installation)
    - [Requirements and dependencies](#requirements-and-dependencies)
  - [Table of Contents](#table-of-contents)
  - [Supported languages](#supported-languages)
  - [How is this different from ast-grep?](#how-is-this-different-from-ast-grep)
  - [Try it](#try-it)
  - [How sagrep works](#how-sagrep-works)
  - [Run checks and search code](#run-checks-and-search-code)
    - [Scan: run saved checks](#scan-run-saved-checks)
    - [Direct Run: search from the command line](#direct-run-search-from-the-command-line)
    - [Filter: choose which rules run](#filter-choose-which-rules-run)
    - [Find: choose which source files are checked](#find-choose-which-source-files-are-checked)
  - [Rules and annotations](#rules-and-annotations)
  - [YAML rules](#yaml-rules)
  - [Annotations](#annotations)
    - [YAML Annotations](#yaml-annotations)
    - [Comment Annotations](#comment-annotations)
  - [YAML extensions](#yaml-extensions)
  - [Result output](#result-output)
    - [Save a text report](#save-a-text-report)
    - [Colored text output](#colored-text-output)
    - [JSON for automation](#json-for-automation)
  - [HTML reports with `sagrep-report`](#html-reports-with-sagrep-report)
  - [Verbose mode](#verbose-mode)
  - [Documentation](#documentation)
  - [Reference](#reference)
  - [Examples](#examples)
  - [Skills](#skills)
  - [Project layout](#project-layout)
  - [License](#license)


## Supported languages

sagrep supports these languages:

`C`, `C++`, `C#`, `CSS`/`SCSS`, `Elixir`, `Go`, `HTML`, `Java`, `JavaScript`, `Kotlin`, `Lua`, `PHP`, `Python`, `Ruby`, `Rust`, `Scala`, `Swift`, `TypeScript`, and `TSX`.

Check a mixed-language project in one Scan and review its findings in one report. When the same code pattern is valid in several languages, use `languages` to share an AST rule instead of writing separate rules. Use separate rules when syntax differs.

Language support varies by feature. AST language support depends on the installed ast-grep, and text searches work on text files without selecting a language. See [language names, extensions, and scope](https://github.com/deerhnt/sagrep/blob/master/docs/languages.md) for details.

## How is this different from ast-grep?

- **Match code with ast-grep.** For example, `emit($A)` finds calls with one argument.
- **Check counts with sagrep.** Set `gt: 2` under `occurs` to report three or more matches across the files selected by the rule.
- **Reuse YAML rules and settings.** Use `base` to share settings. Mark an AST rule with `component: true` so a YAML or Comment Annotation can select it with `apply`.
- **Check file text in the same Scan.** A YAML Raw rule can flag a literal `TODO`.

See [How sagrep uses ast-grep](https://github.com/deerhnt/sagrep/blob/master/docs/why-sagrep.md#how-sagrep-uses-ast-grep) for the workflow and [YAML extensions](#yaml-extensions) for the settings.

## Try it

Run the included Python example from the `sagrep` project directory. The sample already includes the settings and a YAML AST rule:

```console
$ cd examples/basics/ast/
$ sagrep

// or specifying config
$ sagrep --config=examples/basics/ast/
```

![Sagrep AST scan passes with one no-debug-print warning at line 1 of the Python sample](https://github.com/deerhnt/sagrep/blob/master/docs/assets/sagrep-ast-scan.png?raw=true)

The complete source file is:

```python
print("debug")
```

The YAML rule matches `print($A)`, where `$A` stands for one argument. The Scan exits `0`:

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

More examples: [Linting examples](https://github.com/deerhnt/sagrep/blob/master/docs/why-sagrep.md).

## How sagrep works

- **Scan** runs saved YAML AST and Raw rules and evaluates YAML and Comment Annotations.
- **Direct Run** takes one search condition from the command line. Use `--run` or `--run=ast` for a code pattern, or select the Raw engine for a text search.

Both modes use ast-grep for AST matching and sagrep's Raw engine for file text. Annotations are evaluated during Scan.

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
    Direct -->|--run=ast| AST
    Direct -->|--run=raw| Raw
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

See [Workflows and engines](https://github.com/deerhnt/sagrep/blob/master/docs/workflows/scan.md#workflows-and-engines) for what each check reads, how annotations choose a scope, and which workflow to start with.


## Run checks and search code

Run the examples from the `sagrep` project directory after [installing sagrep](#requirements-and-installation). Choose [Scan](#scan-run-saved-checks) to enforce saved checks or [Direct Run](#direct-run-search-from-the-command-line) to test a single condition.

### Scan: run saved checks

Run Scan for repeatable checks in code review or CI. Scan is the default workflow. It reads project settings, selects source files, runs the applicable YAML AST rules, YAML Raw rules, and annotations, then combines their findings in one report.

The [Comment Annotation example](https://github.com/deerhnt/sagrep/tree/master/examples/basics/comment/) includes this source file:

```javascript
// @todo: Handle errors
function run() {
  return 1;
}
```

Run the saved project:

```console
$ sagrep --config=examples/basics/comment/
```

The scan exits `0` and reports one warning at the annotation's declaration:

```text
Result: PASSED (0 errors, 1 warning)

Summary: 1 finding in 1 file
  Error: 0 / Warning: 1 / Info: 0 / Hint: 0

---
[Warning] Message(@todo)
  Handle errors
  declared at examples/basics/comment/source/example.js:1:1


Completed.
```

`--config` accepts a settings file or its directory.

For project setup and scanning without JSON settings, see the [Scan guide](https://github.com/deerhnt/sagrep/blob/master/docs/workflows/scan.md).

### Direct Run: search from the command line

Use Direct Run to test a condition against source files.

**Run AST mode:** Find `emit` calls. Bare `--run` is equivalent to `--run=ast`.

```console
$ sagrep --run --pattern='emit($A)' examples/engines/ast/source/calls.js
$ sagrep --run=ast --pattern='emit($A)' examples/engines/ast/source/calls.js
```

**Run Raw mode:** Use `--run=raw` to search file contents with a literal pattern.

```console
$ sagrep --run=raw --pattern=TODO examples/basics/raw/source/example.txt
```

The [Direct Run guide](https://github.com/deerhnt/sagrep/blob/master/docs/workflows/run.md) explains both modes and their options.

### Filter: choose which rules run

Use `--rule-filter` to select saved rules by ID, filename, or annotation directive. The [rule filter guide](https://github.com/deerhnt/sagrep/blob/master/docs/search/filtering.md#run-a-filtered-scan) shows the command and complete report for selecting a single AST rule.

### Find: choose which source files are checked

Use `--find` to select source files by name, path, time, or size. The [file selection guide](https://github.com/deerhnt/sagrep/blob/master/docs/search/filtering.md#negation-combinations-and-complete-commands) shows how to include JavaScript files, exclude one by name, and read the resulting report.

## Rules and annotations

A rule defines a reusable check: what to match, where it applies, and what message and severity to report. Use a YAML AST rule when the shape of the code matters. Use a YAML Raw rule when the characters themselves are the condition.

An annotation declares a requirement for a particular source scope or set of files. It can check source content, opt in to a named AST rule, or add a note to the Scan report. For example, a rule can flag debug logging across a project, while an annotation can require a validation step in one method.

| Feature | Where to define it | Use it for |
| --- | --- | --- |
| **YAML AST rule** `engine: ast` | A YAML rule with an ast-grep condition | Find function calls or check that a call is inside an `if`. [AST rules](https://github.com/deerhnt/sagrep/blob/master/docs/rules/ast.md) |
| **YAML Raw rule** `engine: raw` | A YAML rule with a literal or regex | Match comment markers, config values, or text in logs and docs. [Raw rules](https://github.com/deerhnt/sagrep/blob/master/docs/rules/raw.md) |
| **YAML Annotation** | A `dispatch` declaration in a source-local Scan rule file | Check selected files or add a report message. [YAML guide](https://github.com/deerhnt/sagrep/blob/master/docs/annotations/yaml.md) |
| **Comment Annotation** | A source comment | Check the surrounding code scope or add a report message. [Comment guide](https://github.com/deerhnt/sagrep/blob/master/docs/annotations/comments.md) |

## YAML rules

Authored YAML files define your checks. The native YAML configuration, `sgconfig.yml`, tells ast-grep where to load generated rules. For example, the basic AST sample uses this setting:

```yaml
ruleDirs:
  - .gen
```

The separate JSON file, `sag-config.json`, selects source paths and the rule environment. See [Scan setup](https://github.com/deerhnt/sagrep/blob/master/docs/workflows/scan.md) for the project layout.

An ordinary rule defines a check that can run wherever the rule applies. For example, the [first Scan rule](https://github.com/deerhnt/sagrep/blob/master/examples/basics/ast/.rules/check.yml) searches Python code for a call to `print` with one argument and reports a warning:

```yaml
id: no-debug-print
language: Python
severity: warning
message: Remove debug logging
rule:
  pattern: print($A)
```

AST is the default engine. The [basic Raw rule](https://github.com/deerhnt/sagrep/blob/master/examples/basics/raw/.rules/check.yml) sets `engine: raw` and uses a literal `pattern`. Raw rules also accept `regex`. Choose a guide to [write AST rules](https://github.com/deerhnt/sagrep/blob/master/docs/rules/ast.md) or [write Raw rules](https://github.com/deerhnt/sagrep/blob/master/docs/rules/raw.md). For directives that apply to selected files, see [YAML Annotations](#yaml-annotations).

## Annotations

Both annotation forms run during Scan. `require` and `deny` check for required or forbidden text in parsed source, `apply` selects an AST component, and `todo` and `warning` add messages. The [annotation overview](https://github.com/deerhnt/sagrep/blob/master/docs/annotations/overview.md) explains each directive.

### YAML Annotations

Declare a requirement centrally when it should apply to selected files without adding source comments. Put `dispatch` in a source-local Scan rule file. This [sample declaration](https://github.com/deerhnt/sagrep/blob/master/examples/basics/yaml/source/.rules/check.yml) forbids `return 1` in `example.py`:

```yaml
dispatch:
  language: Python
  files: [./example.py]
  items:
    - deny: "return 1"
```

```console
$ sagrep --config=examples/basics/yaml/
```

The complete Python source selected by `files` is:

```python
def run():
    return 1
```

The Scan exits `1` and reports the matching line in the Python file:

```text
Result: FAILED (1 error to fix)

Summary: 1 finding in 1 file
  Error: 1 / Warning: 0 / Info: 0 / Hint: 0

---
[Error] Annotation (@deny / yaml)
  Disallowed raw "return 1" was found in path "examples/basics/yaml/source/".
  at examples/basics/yaml/source/example.py:2:5

  2 | return 1


Completed.
```

YAML Annotations still run when Comment Annotations are disabled. See [YAML Annotations](https://github.com/deerhnt/sagrep/blob/master/docs/annotations/yaml.md) for file selection and component reuse.

### Comment Annotations

Place a requirement in a source comment to check the surrounding method, class, or file. In the [sample file](https://github.com/deerhnt/sagrep/blob/master/examples/annotations/comments/common/source/sample.js), this block precedes `run()`:

```javascript
/*
 * @fire: method-value
 * @require: method-missing
 * @deny: method-value
 */
run() {
   emit("TOKEN");

   return "method-value marker";
}
```

Select the `require` directives to see the method and class findings:

```console
$ sagrep --config=examples/annotations/comments/common/ --rule-filter=@require
```

The Scan exits `1` because `run()` has no `method-missing` text. The separate class requirement produces an Info finding. See the [complete report](https://github.com/deerhnt/sagrep/blob/master/docs/why-sagrep.md#write-the-requirement-next-to-the-code) and [Comment Annotations](https://github.com/deerhnt/sagrep/blob/master/docs/annotations/comments.md) for scope and discovery.

## YAML extensions

[`occurs`](https://github.com/deerhnt/sagrep/blob/master/docs/rules/occurs.md) counts matches across the files a rule selects. To allow at most two matches, report a finding above two:

```yaml
occurs:
  gt: 2
```

Use `base` to share settings, `languages` to reuse a pattern across languages, and `component: true` with annotation `apply` to run an AST rule where requested. The [shared YAML guide](https://github.com/deerhnt/sagrep/blob/master/docs/rules/yaml_extend.md) explains file selection and shared settings. See [AST components](https://github.com/deerhnt/sagrep/blob/master/docs/rules/ast.md#run-an-ast-rule-where-an-annotation-selects-it) for a reusable check.

## Result output

sagrep prints a text report by default. `Result` shows whether the check passed, `Summary` shows the finding counts, and each finding shows its message and any available location. Run this Run AST mode search from the project directory:

```console
$ sagrep --run --pattern='emit(2)' examples/engines/ast/source/calls.js
```

```text
Result: PASSED (0 errors)

Summary: 1 finding in 1 file
  Error: 0 / Warning: 0 / Info: 1 / Hint: 0

---
[Info]
  Triggered - emit(2)
  at examples/engines/ast/source/calls.js:2:1

  2 | emit(2);


Completed.
```

The search exits `0`. Warnings also pass. An error finding or an execution error produces exit status `1`. See [text report format and exit codes](https://github.com/deerhnt/sagrep/blob/master/docs/reports/output.md#text-presentation-and-limits).

### Save a text report

Use `--write=FILE` to save the report. This command saves the same report to `report.txt` in the current directory:

```console
$ sagrep --run --pattern='emit(2)' examples/engines/ast/source/calls.js --write=report.txt
```

### Colored text output

Use `--color` to distinguish status and severity in the terminal. This Scan selects the JavaScript message annotations and requires GNU `find` on `PATH`:

```console
$ sagrep --config=examples/annotations/messages/ --find=name=javascript.js --color
```

![Colored Scan showing one Error, two Warnings, and two Info findings](https://github.com/deerhnt/sagrep/blob/master/docs/assets/sagrep-color-severities.png?raw=true)

The Scan exits `1` because it reports one error. See the [color guide](https://github.com/deerhnt/sagrep/blob/master/docs/reports/output.md#colored-text-output) for the severity colors.

### JSON for automation

For scripts and CI, use `--json`. See [JSON reports](https://github.com/deerhnt/sagrep/blob/master/docs/reports/output.md#json-report) for complete examples and field definitions.

## HTML reports with `sagrep-report`

`sagrep-report` turns a Scan report into an HTML file. In the browser, you can filter findings by severity or rule, group them by file, inspect source excerpts, and copy locations.

From the sagrep project directory, pipe the sample Scan into the converter:

```console
$ sagrep --config=examples/configuration/report-metadata/ --json | sagrep-report
```

Open `report.html` in the current directory. The sample is titled **Release checks** and shows one warning for the `DRAFT` marker.

![Release checks report with one draft-marker warning and the severity filters](https://github.com/deerhnt/sagrep/blob/master/docs/assets/sagrep-html-report.png?raw=true)

For a larger example, the [failed Scan walkthrough](https://github.com/deerhnt/sagrep/blob/master/docs/reports/html-reports.md#review-a-failed-scan) shows how to filter the report to `@deny` and `@require` findings and group them by rule. You can also open the [example report](https://github.com/deerhnt/sagrep/blob/master/docs/reports/example.html) or follow the [HTML report guide](https://github.com/deerhnt/sagrep/blob/master/docs/reports/html-reports.md#save-a-report-and-open-it-in-a-browser) to generate HTML from a saved report.

## Verbose mode

Use `--verbose` to see which files and rules ran. Diagnostics go to stderr. The [verbose guide](https://github.com/deerhnt/sagrep/blob/master/docs/configuration/verbose.md#read-the-report-and-diagnostics-together) shows how to read the normal report alongside the diagnostics and choose the right level.

## Documentation

See the [documentation index](https://github.com/deerhnt/sagrep/blob/master/docs/README.md) for a guide by task.

| Area | Guides |
| --- | --- |
| Start here | [Linting examples](https://github.com/deerhnt/sagrep/blob/master/docs/why-sagrep.md), [Getting started](https://github.com/deerhnt/sagrep/blob/master/docs/getting-started.md) |
| Configuration | [CLI options](https://github.com/deerhnt/sagrep/blob/master/docs/configuration/cli.md), [JSON settings and paths](https://github.com/deerhnt/sagrep/blob/master/docs/configuration/config.md), [verbose logging](https://github.com/deerhnt/sagrep/blob/master/docs/configuration/verbose.md) |
| Search | [Configure a Scan project](https://github.com/deerhnt/sagrep/blob/master/docs/workflows/scan.md), [Direct Run](https://github.com/deerhnt/sagrep/blob/master/docs/workflows/run.md), [filter source files and rules](https://github.com/deerhnt/sagrep/blob/master/docs/search/filtering.md), [AST path compatibility](https://github.com/deerhnt/sagrep/blob/master/docs/search/ast-path-compatibility.md) |
| Rules | [Write AST rules](https://github.com/deerhnt/sagrep/blob/master/docs/rules/ast.md), [write Raw rules](https://github.com/deerhnt/sagrep/blob/master/docs/rules/raw.md), [select rules and count matches](https://github.com/deerhnt/sagrep/blob/master/docs/rules/filters-and-counts.md) |
| Annotations | [Concepts and directives](https://github.com/deerhnt/sagrep/blob/master/docs/annotations/overview.md), [YAML](https://github.com/deerhnt/sagrep/blob/master/docs/annotations/yaml.md), [Comment](https://github.com/deerhnt/sagrep/blob/master/docs/annotations/comments.md), [language names and extensions](https://github.com/deerhnt/sagrep/blob/master/docs/languages.md#annotation-language-names-and-extensions) |
| Reports | [Report format and exit codes](https://github.com/deerhnt/sagrep/blob/master/docs/reports/output.md), [HTML reports](https://github.com/deerhnt/sagrep/blob/master/docs/reports/html-reports.md) |
| Python integration | [Python runner](https://github.com/deerhnt/sagrep/blob/master/docs/python/runner.md), [Python raw search](https://github.com/deerhnt/sagrep/blob/master/docs/python/raw-search.md) |

## Reference

- [Documentation Website](https://sagrep.deerh.workers.dev/)
- [Documentation Index on GitHub](https://github.com/deerhnt/sagrep/blob/master/docs/README.md)
- [tree-sitter](https://github.com/tree-sitter)
- [ast-grep](https://github.com/ast-grep/ast-grep)

## Examples

The [example catalog](https://github.com/deerhnt/sagrep/blob/master/examples/README.md) groups runnable projects by rules, annotations, configuration, and Python usage. Each sample explains its inputs, command, and expected result.

For larger, production-like projects, use the [advanced examples](advanced-examples/README.md). They are organized into four areas:

- **Security (`security/`):** OWASP and hardening checks for PHP, Node.js/Express, Python (Flask/FastAPI), Ruby on Rails, Nginx, Apache, and leftover debug/environment exposure.
- **Frontend (`frontend/`):** browser JS/TS security (DOM XSS, `postMessage`, Web Storage, CSP), React/TSX quality, CSS policy, and Tailwind CSS allow-lists.
- **Quality (`quality/`):** Python correctness, PHP correctness, and Java/Spring lifecycle checks.
- **Patterns (`patterns/`):** AST span limits, required comments, occurrence gates (`occurs`), Python annotations, and ticketed TODO workflows.

## Skills

sagrep includes two **Agent Skills** for AI coding tools such as **Claude Code**, **Codex**, and GitHub Copilot. Combined with `--json` output and deterministic exit codes, they let AI agents run static analysis, security checks, and structural code searches, then verify fixes directly.

- [sagrep](skills/sagrep/SKILL.md) covers running scans, direct AST/raw searches, interpreting JSON reports, and configuring projects.
- [sagrep-rule](skills/sagrep-rule/SKILL.md) helps you author and validate YAML AST/Raw rules, `occurs` gates, and annotations.

See the [Skills guide](https://github.com/deerhnt/sagrep/blob/master/docs/skills.md) for example requests and when to use each skill.

## Project layout

- [src](src/) contains the `sagrep` and `sagrep_report` packages.
- [docs](https://github.com/deerhnt/sagrep/blob/master/docs/README.md), [examples](https://github.com/deerhnt/sagrep/blob/master/examples/README.md), [advanced-examples](advanced-examples/README.md), and [skills](skills/) cover usage and runnable projects.

## License

Licensed under the [MIT License](LICENSE).
