# Install sagrep and Run Your First Scan

[Documentation](README.md) / Getting started

Check code in multiple languages against your team's rules. Run a Scan to collect findings from across the project in one report.

Use Scan to apply reusable YAML rules and annotations across a project, or Direct Run to evaluate one condition with the AST engine for code structure or the Raw engine for file text. sagrep reports the resulting findings for review or automation.

Annotations support `C`, `C++`, `C#`, `CSS`/`SCSS`, `Elixir`, `Go`, `HTML`, `Java`, `JavaScript`, `Kotlin`, `Lua`, `PHP`, `Python`, `Ruby`, `Rust`, `Scala`, `Swift`, `TypeScript`, and `TSX`. See [annotation languages](languages.md#annotation-language-names-and-extensions) for names, extensions, and scope differences. AST language support depends on the installed ast-grep; text search does not require a language selection.

## Install

With Python 3.10 or later, install sagrep from PyPI:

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

`sagrep --version` prints the installed version. `sagrep -v` is equivalent.

pip installs `ast-grep-cli` with sagrep. With pip's default upgrade strategy, an
existing `ast-grep-cli` in the same Python environment is kept if it meets the
minimum version. pip upgrades older versions.

Check the [ast-grep-cli release files](https://pypi.org/project/ast-grep-cli/#files)
for wheels matching your operating system and CPU architecture. pip may need
to build ast-grep from source when a compatible wheel is unavailable.

ast-grep 0.35.0 is the minimum version. It supports Elixir and the PHP AST
patterns used by sagrep, including patterns written without an opening PHP tag.

### Choose an ast-grep executable

Set `ast_grep_bin_path` in `sag-config.json` to use a specific executable. The
setting accepts an absolute path or a path relative to the JSON file. sagrep
uses `PATH` when the setting is omitted or `null`. An invalid explicit path
causes an error. See the [configuration example](configuration/config.md#ast-grep-executable).

### Requirements and dependencies

The Python dependency declarations are in [pyproject.toml](../pyproject.toml).
pip installs them with sagrep.

| Requirement | Details |
| --- | --- |
| Python | 3.10 or later |
| `typing-extensions` | Installed by pip |
| `pathspec` | Installed by pip |
| `PyYAML` | Installed by pip |
| `regex` | Installed by pip |
| Tree-sitter | Installed by pip |
| Tree-sitter grammar packages | Installed by pip |
| ast-grep | 0.35.0 or later |
| Platform | Linux, Windows, macOS |

The `test` extra installs pytest and setuptools. The `release` extra installs
build and twine.

The commands below run from the repository root. Single-quoted patterns work in PowerShell and POSIX shells.

## Run reusable rules

The [AST sample project](../examples/engines/ast/) includes settings, source files, and YAML rules. With ast-grep installed, run one selected rule with Scan:

```console
$ sagrep --config=examples/engines/ast/ --rule-id='^ast-call-pattern$'
```

The command exits `0` and reports three hints in one file:

```text
Result: PASSED (0 errors)

Filtered: 1 rules

Summary: 3 findings in 1 file
  Error: 0 / Warning: 0 / Info: 0 / Hint: 3

---
[Hint] ast-call-pattern (1/3)
  Check emit call. (Found 3 matches; Condition: == 3)
  at examples/engines/ast/source/calls.js:1:1

  1 | emit(1);

[Hint] ast-call-pattern (2/3)
  Check emit call. (Found 3 matches; Condition: == 3)
  at examples/engines/ast/source/calls.js:2:1

  2 | emit(2);

[Hint] ast-call-pattern (3/3)
  Check emit call. (Found 3 matches; Condition: == 3)
  at examples/engines/ast/source/calls.js:5:3

  5 | emit(4);


Completed.
```

Each finding also includes the rule ID and matched location. Scan writes generated rules under `examples/engines/ast/.gen/`; it does not rewrite source files. Remove the filter to run all selected rules in the project. See [Filter Source Files and Scan Rules](search/filtering.md) for `--find`, `--rule-yml`, and `--rule-id` examples, and [Rule Filters and Counts](rules/filters-and-counts.md) for count conditions.

## Missing Scan configuration

If built-in settings fit your project, `sagrep --ignore-config` skips JSON loading and creation. Native `sgconfig.yml` is still needed, and missing YAML can be created after confirmation. See [Scan with default settings](workflows/scan.md#scan-with-default-settings). The ordinary JSON-backed setup flow follows.

For Scan, you can point sagrep at a source project before creating its setup files. For example, from the directory containing your project:

```console
$ sagrep --config=my-project/ --json
```

`my-project/` is a placeholder for your source directory. If configuration is missing at the default paths, sagrep lists the missing files on stderr and asks the following question in a terminal. It does not search subdirectories for other JSON or YAML configuration files:

```text
Create missing configuration files? [y/N]
```

Enter `y` or `yes` to create only the missing files and continue the same Scan. After approval, sagrep inspects source paths and rule directories, displays the proposed contents and layout, and creates the files if validation succeeds. If no sources can be inferred, setup uses `scan_paths: ["."]` for the selected directory, so empty projects can be initialized. Decline performs no layout inspection or writes. Setup does not create lint rules or rewrite source code. Existing JSON or YAML is preserved.

Non-interactive use never prompts or creates configuration. With missing setup, `--dry-run` previews the proposal but exits 1 without writing; reuse mode (`--no-rules-generation`, including its saved JSON setting) rejects creation. Ambiguous Common rules or native output directories need explicit settings. Direct Run (`--run`, `--run=ast`, or `--run=raw`) does not use this setup flow. See [Scan setup](workflows/scan.md#missing-configuration-setup) for layout rules.

## One-off searches

For an immediate structural search, use `--run --pattern='emit($A)'` with a source path. Bare `--run` selects AST and detects the language from the file extension. For more examples and Raw search, see [Direct Run](workflows/run.md).

## Define your lint rules

For your first configured project, follow [AST Rules](rules/ast.md). It provides every required file: JSON settings, native `sgconfig.yml`, three source files, and a multi-document YAML rule file. The walkthrough returns nine findings in JavaScript, Python, and PHP without executing those source files.

Choose the authoring route before editing configuration:

- To match code by structure, write an [AST YAML rule](rules/ast.md#3-write-the-yaml-rules).
- For literal or regex file searches, write a [Raw rule](rules/raw.md#write-raw-rules).
- For a requirement near a method or class, write a [Comment Annotation](annotations/comments.md#enable-discovery-and-prepare-the-project).
- To apply an Annotation to selected source files, use a [YAML Annotation](annotations/yaml.md#prepare-the-sample-project).
- For a note that needs no search, use a [message Annotation](annotations/overview.md#output-a-message).

If a command returns no findings, verify its selected files before making the pattern more complex. `--verbose=2` explains decisions on stderr; `--dry-run` previews execution but does not prove that a native pattern will match.

For reusable rules, see [Rule Filters and Counts](rules/filters-and-counts.md) and [Annotations](annotations/overview.md). For options and output, see [CLI Options](configuration/cli.md).

## Included Scan examples

The following examples use the included sample projects from the repository root.

### Try Scan

Follow the [installation instructions](#install), then run these commands from the **sagrep project directory** (the directory containing `pyproject.toml`).

These commands use the included [basic examples](../examples/basics/). Each sample contains its own `sag-config.json`, `sgconfig.yml`, and source files. A Scan can write generated rules to the sample's `.gen/` directory; copy a sample first if you want to keep the checkout untouched.

```console
$ sagrep --config=examples/basics/ast/ --json
$ sagrep --config=examples/basics/raw/ --json
$ sagrep --config=examples/basics/comment/ --json
$ sagrep --config=examples/basics/yaml/ --json
```

Each report has one finding in one file:

| Example | Input and rule | Finding |
| --- | --- | --- |
| AST rule | [Python source](../examples/basics/ast/source/example.py), [rule](../examples/basics/ast/.rules/check.yml) | `print("debug")` matches `print($A)`. |
| Raw rule | [Raw source](../examples/basics/raw/source/example.txt), [rule](../examples/basics/raw/.rules/check.yml) | `TODO` produces the warning `Resolve the TODO`. |
| Comment Annotation | [JavaScript source](../examples/basics/comment/source/example.js) | `@todo: Handle errors` emits a warning. |
| YAML Annotation | [Python source](../examples/basics/yaml/source/example.py), [rule](../examples/basics/yaml/source/.rules/check.yml) | The input contains the forbidden text `return 1`. |

For a larger example of reusable AST settings, the [inheritance sample](../examples/rules/inheritance/.rules/a_inheritance.yml) shares languages, file paths, and extensions through `base`. Run the one rule:

```console
$ sagrep --config=examples/rules/inheritance/ --rule-id='^base-shared-ast$' --json
```

It reports three `emit("TOKEN")` matches in three JavaScript and Python files. The generated rule IDs include `base-shared-ast-js` and `base-shared-ast-py`.

A report with errors exits **1**; successful warning/info/hint-only and empty reports exit **0**. An execution error also exits **1** with an error on stderr. Invalid arguments exit **2**. See [Output and Exit Codes](reports/output.md) for report fields and diagnostics.

For one-off searches, see [Direct Run](workflows/run.md).
