# Install sagrep and Run Your First Scan

[Documentation](README.md) / Getting started

Check code in multiple languages against your team's rules. Run a Scan to collect findings from across the project in one report.

Use Scan to apply reusable YAML rules and annotations across a project, or Direct Run to evaluate one AST or text condition. sagrep reports the resulting findings for review or automation.

Annotations support `C`, `C++`, `C#`, `CSS`/`SCSS`, `Elixir`, `Go`, `HTML`, `Java`, `JavaScript`, `Kotlin`, `Lua`, `PHP`, `Python`, `Ruby`, `Rust`, `Scala`, `Swift`, `TypeScript`, and `TSX`. See [annotation languages](languages.md#annotation-language-names-and-extensions) for names, extensions, and scope differences. AST language support depends on the installed ast-grep; text search does not require a language selection.

## Install

From a checkout of the `sagrep` repository, install Python 3.10 or later and run:

```console
$ python -m pip install .
$ sagrep --version
$ ast-grep --version
```

The current release prints `sagrep 0.9.0`; `sagrep -v` is equivalent. For an editable development installation with test dependencies, use `python -m pip install -e ".[test]"` instead.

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
$ sagrep --config=examples/engines/ast/ --rule-filter='^ast-call-pattern$'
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

Each finding also includes the rule ID and matched location. Scan writes generated rules under `examples/engines/ast/.gen/`; it does not rewrite source files. Remove the filter to run all selected rules in the project. See [Filter Source Files and Scan Rules](search/filtering.md) for `--find` and `--rule-filter` examples, and [Rule Filters and Counts](rules/filters-and-counts.md) for count conditions.

## Missing Scan configuration

If built-in settings fit your project, `sagrep --ignore-config` skips JSON loading and creation. Native `sgconfig.yml` is still needed, and missing YAML can be created after confirmation. See [Scan without JSON settings](search/scan.md#scan-without-json-settings). The ordinary JSON-backed setup flow follows.

For Scan, you can point sagrep at a source project before creating its setup files. For example, from the directory containing your project:

```console
$ sagrep --config=my-project/ --json
```

`my-project/` is a placeholder for your source directory. If configuration is missing at the default paths, sagrep lists the missing files on stderr and asks the following question in a terminal. It does not search subdirectories for other JSON or YAML configuration files:

```text
Create missing configuration files? [y/N]
```

Enter `y` or `yes` to create only the missing files and continue the same Scan. After approval, sagrep inspects source paths and rule directories, displays the proposed contents and layout, and creates the files if validation succeeds. If no sources can be inferred, setup uses `scan_paths: ["."]` for the selected directory, so empty projects can be initialized. Decline performs no layout inspection or writes. Setup does not create lint rules or rewrite source code. Existing JSON or YAML is preserved.

Non-interactive use never prompts or creates configuration. With missing setup, `--dry-run` previews the proposal but exits 1 without writing; reuse mode (`--no-rules-generation`, including its saved JSON setting) rejects creation. Ambiguous Common rules or native output directories need explicit settings. Direct Run (`--run=ast` and `--run=text`) does not use this setup flow. See [Scan setup](search/scan.md#missing-configuration-setup) for layout rules.

## Find a code pattern

For a one-off Direct Run without a project setup, pass `--run=ast` or `--run=text`. With ast-grep installed, find JavaScript calls in [calls.js](../examples/engines/ast/source/calls.js):

```console
$ sagrep --run=ast --run-lang=JavaScript --run-pattern='emit($A)' examples/engines/ast/source/calls.js --json
```

The report contains three findings in one file. `$A` matches an argument; single quotes prevent the shell from expanding it.

The matches are `emit(1)`, `emit(2)`, and `emit(4)`. To keep only calls with `1` or `2` as the argument, add `--run-regex`:

```console
$ sagrep --run=ast --run-lang=JavaScript --run-pattern='emit($A)' --run-regex='^emit\([12]\)$' examples/engines/ast/source/calls.js --json=pretty
```

The complete JSON report shows both matches and their locations:

```json
{
  "result": "passed",
  "fix_required": 0,
  "warnings": 0,
  "summary": {
    "findings": 2,
    "files": 1,
    "by_severity": {
      "error": 0,
      "warning": 0,
      "info": 2,
      "hint": 0
    }
  },
  "findings": [
    {
      "rule_id": null,
      "language": "JavaScript",
      "severity": "info",
      "message": "Triggered - ^emit\\([12]\\)$",
      "search_hint": {
        "expression": "^emit\\([12]\\)$",
        "regex": true
      },
      "location": {
        "kind": "match",
        "path": "examples/engines/ast/source/calls.js",
        "line": 1,
        "column": 1,
        "byte_offset": 0
      },
      "matched_text": "emit(1)",
      "source_excerpt": "emit(1);"
    },
    {
      "rule_id": null,
      "language": "JavaScript",
      "severity": "info",
      "message": "Triggered - ^emit\\([12]\\)$",
      "search_hint": {
        "expression": "^emit\\([12]\\)$",
        "regex": true
      },
      "location": {
        "kind": "match",
        "path": "examples/engines/ast/source/calls.js",
        "line": 2,
        "column": 1,
        "byte_offset": 9
      },
      "matched_text": "emit(2)",
      "source_excerpt": "emit(2);"
    }
  ]
}
```

The second finding is `emit(2)` on line 2. The structural pattern is still required. The regex refines the matched node text. AST regex and Text regex use different engines, so their supported syntax can differ.

## Find text

Search the included [example.txt](../examples/basics/text/source/example.txt) with Direct Text:

```console
$ sagrep --run=text --run-pattern=TODO examples/basics/text/source/example.txt
```

The result identifies the matched text and its one-based location:

```text
Result: PASSED (0 errors)

Summary: 1 finding in 1 file
  Error: 0 / Warning: 0 / Info: 1 / Hint: 0

---
[Info]
  Triggered - TODO
  at examples/basics/text/source/example.txt:1:1

  1 | TODO: handle errors


Completed.
```

Use `--run-regex='(?i)todo'` in place of `--run-pattern=TODO` to match case-insensitively. Use `--json` for a machine-readable report. Error findings cause FAILED/exit 1; successful warning/info/hint-only or empty reports are PASSED/exit 0. An execution error also exits 1 and reports the error on stderr.

## Search more than one file

Supply literal target paths after the options. This example searches two text files without selecting a language:

```console
$ sagrep --run=text --run-pattern=TOKEN examples/engines/text/source/first.txt examples/engines/text/source/second.txt --json
```

The result contains two findings in two files. If a condition has no matches, the report is still valid:

```console
$ sagrep --run=text --run-pattern=absent-token examples/basics/text/source/example.txt --json
```

This returns `{"result":"passed","fix_required":0,"warnings":0,"summary":{"findings":0,"files":0,"by_severity":{"error":0,"warning":0,"info":0,"hint":0}},"findings":[]}` and exits 0. For Direct Run without CLI paths, an explicitly supplied configuration can provide targets; otherwise the current directory is used.

## Define your lint rules

For your first configured project, follow [AST Rules](rules/ast.md). It provides every required file: JSON settings, native `sgconfig.yml`, three source files, and a multi-document YAML rule file. The walkthrough returns nine findings in JavaScript, Python, and PHP without executing those source files.

Choose the authoring route before editing configuration:

- To match code by structure, write an [AST YAML rule](rules/ast.md#3-write-the-yaml-rules).
- For literal or regex file searches, write a [Text rule](rules/text.md#write-text-rules).
- For a requirement near a method or class, write a [Comment Annotation](annotations/comments.md#enable-discovery-and-prepare-the-project).
- To apply an Annotation to selected source files, use a [YAML Annotation](annotations/yaml.md#prepare-the-sample-project).
- For a note that needs no search, use a [message Annotation](annotations/overview.md#output-a-message).

If a command returns no findings, verify its selected files before making the pattern more complex. `--verbose=2` explains decisions on stderr; `--dry-run` previews execution but does not prove that a native pattern will match.

For reusable rules, see [Rule Filters and Counts](rules/filters-and-counts.md) and [Annotations](annotations/overview.md). For options and output, see [CLI Options](configuration/cli.md).

## Included Scan and Direct Run examples

The following examples use the included sample projects from the repository root.

### Try Scan

Install sagrep from a checkout, then run these commands from the **sagrep project directory** (the directory containing `pyproject.toml`).

```console
$ python -m pip install .
```

These commands use the included [basic examples](../examples/basics/). Each sample contains its own `sag-config.json`, `sgconfig.yml`, and source files. A Scan can write generated rules to the sample's `.gen/` directory; copy a sample first if you want to keep the checkout untouched.

```console
$ sagrep --config=examples/basics/ast/ --json
$ sagrep --config=examples/basics/text/ --json
$ sagrep --config=examples/basics/comment/ --json
$ sagrep --config=examples/basics/yaml/ --json
```

Each report has one finding in one file:

| Example | Input and rule | Finding |
| --- | --- | --- |
| AST rule | [Python source](../examples/basics/ast/source/example.py), [rule](../examples/basics/ast/.rules/check.yml) | `print("debug")` matches `print($A)`. |
| Text rule | [Text source](../examples/basics/text/source/example.txt), [rule](../examples/basics/text/.rules/check.yml) | `TODO` produces the warning `Resolve the TODO`. |
| Comment Annotation | [JavaScript source](../examples/basics/comment/source/example.js) | `@todo: Handle errors` emits a warning. |
| YAML Annotation | [Python source](../examples/basics/yaml/source/example.py), [rule](../examples/basics/yaml/source/.rules/check.yml) | The input contains the forbidden text `return 1`. |

For a larger example of reusable AST settings, the [inheritance sample](../examples/rules/inheritance/.rules/a_inheritance.yml) shares languages, file paths, and extensions through `base`. Run the one rule:

```console
$ sagrep --config=examples/rules/inheritance/ --rule-filter='^base-shared-ast$' --json
```

It reports three `emit("TOKEN")` matches in three JavaScript and Python files. The generated rule IDs include `base-shared-ast-js` and `base-shared-ast-py`.

A report with errors exits **1**; successful warning/info/hint-only and empty reports exit **0**. An execution error also exits **1** with an error on stderr. Invalid arguments exit **2**. See [Output and Exit Codes](reports/output.md) for report fields and diagnostics.

### Try Direct Run

For a one-off search without project setup, search the included [example.txt](../examples/basics/text/source/example.txt) for a literal:

```console
$ sagrep --run=text --run-pattern=TODO examples/basics/text/source/example.txt
```

The report shows the match and its location:

```text
Result: PASSED (0 errors)

Summary: 1 finding in 1 file
  Error: 0 / Warning: 0 / Info: 1 / Hint: 0

---
[Info]
  Triggered - TODO
  at examples/basics/text/source/example.txt:1:1

  1 | TODO: handle errors


Completed.
```

Replace `--run-pattern=TODO` with `--run-regex='(?i)todo'` to match case-insensitively. Direct Text does not require ast-grep.

For machine-readable output, run the original search with `--json=pretty`:

```console
$ sagrep --run=text --run-pattern=TODO examples/basics/text/source/example.txt --json=pretty
```

The JSON report contains the same finding:

```json
{
  "result": "passed",
  "fix_required": 0,
  "warnings": 0,
  "summary": {
    "findings": 1,
    "files": 1,
    "by_severity": {"error": 0, "warning": 0, "info": 1, "hint": 0}
  },
  "findings": [
    {
      "rule_id": null,
      "language": "raw",
      "severity": "info",
      "message": "Triggered - TODO",
      "search_hint": {
        "expression": "TODO",
        "regex": false
      },
      "location": {
        "kind": "match",
        "path": "examples/basics/text/source/example.txt",
        "line": 1,
        "column": 1,
        "byte_offset": 0
      },
      "matched_text": "TODO",
      "source_excerpt": "TODO: handle errors"
    }
  ]
}
```

With ast-grep on `PATH`, search [calls.js](../examples/engines/ast/source/calls.js) by structure:

```console
$ sagrep --run=ast --run-lang=JavaScript --run-pattern='emit($A)' examples/engines/ast/source/calls.js
```

`$A` matches one argument. The complete report is:

```text
Result: PASSED (0 errors)

Summary: 3 findings in 1 file
  Error: 0 / Warning: 0 / Info: 3 / Hint: 0

---
[Info]
  Triggered - emit($A)
  at examples/engines/ast/source/calls.js:1:1

  1 | emit(1);

[Info]
  Triggered - emit($A)
  at examples/engines/ast/source/calls.js:2:1

  2 | emit(2);

[Info]
  Triggered - emit($A)
  at examples/engines/ast/source/calls.js:5:3

  5 | emit(4);


Completed.
```

The string `emit(5)` and the comment `emit(6)` are excluded. Single quotes protect `$A` from shell expansion. See [Direct Run](search/run.md) for more patterns and targets.
