# Documentation Index

![sagrep logo](assets/sagrep_logo.png)

## Start here

sagrep checks code in many languages against your team's rules. Run checks across a mixed-language project and review the findings in one report.

Annotations support `Bash`, `C`, `C++`, `C#`, `CSS`/`SCSS`, `Elixir`, `Go`, `HTML`, `Java`, `JavaScript`, `Kotlin`, `Lua`, `PHP`, `Python`, `Ruby`, `Rust`, `Scala`, `Swift`, `TypeScript`, and `TSX`. See [language names and extensions](languages.md#annotation-language-names-and-extensions) for the annotation catalog and scope differences.

The installed ast-grep determines AST language support, which is not limited to the annotation catalog. Text search needs no language selection. Share an AST rule across languages when its pattern is valid in each.

- [Project README](../README.md) — what sagrep does and how to install it.
- [Getting started](getting-started.md) — install sagrep and run your first scan.
- [Supported languages](languages.md) — language support, extensions, and examples.
- [Workflows and engines](search/scan.md#workflows-and-engines) — see how Scan and Direct Run use rules, annotations, and engines.
- [How sagrep uses ast-grep](why-sagrep.md#how-sagrep-uses-ast-grep) — see where AST matching fits into a Scan.
- [Skills](skills.md) — use sagrep with an AI coding assistant.

## Examples

See what sagrep reports or run an example yourself.

- [Linting examples](why-sagrep.md) — see how rules, match counts, and annotations automate code review requirements.
- [Basic examples](../examples/basics/README.md) — run small AST, text-search, Comment Annotation, and YAML Annotation examples.
- [Rule examples](../examples/rules/README.md) — explore rule composition, inheritance, and language-specific linting.
- [All runnable examples](../examples/README.md) — browse the full collection by topic.

## Configuration

Set up sagrep and choose command-line options.

- [CLI options](configuration/cli.md) — command-line arguments and option combinations.
- [JSON configuration](configuration/config.md) — project settings and paths.
- [Verbose output](configuration/verbose.md) — choose a verbosity level and investigate a run.

## Search

Run configured lint rules or search for a one-off pattern.

- [Scan](search/scan.md) — run saved rules and annotations.
- [Direct Run](search/run.md) — search for an AST or text pattern from the command line.
- [Filter files and rules](search/filtering.md) — select which files and rules to use.
- [AST path compatibility](search/ast-path-compatibility.md) — configure path spelling for ast-grep.

## Rules

Define reusable AST and text-search rules.

- [AST rules](rules/ast.md) — match code by structure using ast-grep.
- [Shared YAML settings](rules/yaml_extend.md) — select files, configure extensions, and share rule defaults.
- [Text rules](rules/text.md) — search for literal text or regular expressions.
- [Rule filters and counts](rules/filters-and-counts.md) — select which rules run and where.
- [Match counts with `occurs`](rules/occurs.md) — configure count conditions for AST and Text rules.

## Annotations

Declare lint requirements or report messages in source comments and YAML.

- [Annotation overview](annotations/overview.md) — choose a directive for matching source content or reporting a message.
- [YAML Annotations](annotations/yaml.md) — declare requirements for selected files.
- [Comment Annotations](annotations/comments.md) — declare requirements beside source code.
- [Annotation languages](languages.md#annotation-language-names-and-extensions) — language names, extensions, and scope differences.

## Reports

Read findings, interpret exit codes, or open an HTML report.

- [Output and exit codes](reports/output.md) — text and JSON report fields.
- [HTML reports](reports/html-reports.md) — browse and filter results.

## Python integration

Lint source code or search text from a Python program.

- [Python runner](python/runner.md) — run configured rules and receive a report.
- [Python string search](python/string-search.md) — search strings or files from Python.
