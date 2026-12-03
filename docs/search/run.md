# Direct Run

[Documentation](../README.md) / Search

Use Direct Run when you have one condition and want an immediate answer. You provide the condition and target paths; sagrep returns findings without loading Scan rules, generating `.gen/`, or processing annotations. You do not need a JSON configuration file. To reuse target paths from an existing settings file, see [Reuse targets from configuration](#reuse-targets-from-configuration). For recurring linting, use [Scan](scan.md). See [Workflows and engines](scan.md#workflows-and-engines) for an example of turning a Direct Run pattern into a saved rule.

Use `--run=text` to search file contents with either `--run-pattern` for literal text or `--run-regex` for a regular expression. Use `--run=ast` to search code structure with `--run-lang` and `--run-pattern`. In AST mode, an optional `--run-regex` filters the text of each matched node.

Install sagrep first; only Direct AST needs ast-grep. Unless stated otherwise, run every command here from the **sagrep repository root**. The included [examples](../../examples/README.md) are the inputs, so you can compare the results without creating files.

## Literal Text search

The complete input file contains one line:

```text
TODO: handle errors
```

```console
$ sagrep --run=text --run-pattern=TODO examples/basics/text/source/example.txt
```

The command exits `0` and prints:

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

![Direct Text report with one Info finding for TODO and its source excerpt on line 1](../assets/sagrep-direct-text.png)

This returns one finding at line 1, column 1, with matched text `TODO`. Literal search is case-sensitive: searching for `todo` instead returns no matches. It searches file text, so it can also find values in comments and strings.

For machine-readable output, add `--json=pretty`. JSON includes `result`, error/warning counts, `summary`, and `findings`; see [Reports](../reports/output.md). Direct matches have info severity, so a successful Direct Run is PASSED and exits 0. No matches also exits 0:

```console
$ sagrep --run=text --run-pattern=absent-token examples/basics/text/source/example.txt
```

The command exits `0`. The text report includes:

```text
Summary: 0 findings in 0 files
  Error: 0 / Warning: 0 / Info: 0 / Hint: 0

---
No findings.
```

## Regex Text search

Choose `--run-regex` **instead of** `--run-pattern`. Direct Text accepts exactly one of them. Regex searches use Python's `regex` package.

```console
$ sagrep --run=text --run-regex='(?i)\btoken\b' examples/engines/text/source/regex/first.txt --json
$ sagrep --run=text --run-regex='(?im)^begin$' examples/engines/text/source/regex/first.txt --json
$ sagrep --run=text --run-regex='(?s)BEGIN.*?END' examples/engines/text/source/regex/first.txt --json
```

The first finds the whole words `TOKEN` and `token`; `i` ignores case. The second finds `BEGIN` on a line by itself; `m` makes `^` and `$` apply to each line. The third finds one span from `BEGIN` through `END`; `s` lets dot match newlines. Do not write `/token/i` for Direct Text: the slash-delimited form belongs to dynamic Annotation syntax, not this CLI regex argument.

Compare a literal dot with a regex wildcard:

```console
$ sagrep --run=text --run-pattern=a.b examples/engines/text/source/first.txt --json
$ sagrep --run=text --run-regex=a.b examples/engines/text/source/first.txt --json
```

The literal condition returns `a.b` once. The regex returns `a.b` and `aXb`. Use `a\.b` as the regex when the dot itself should be literal.

## Structural AST search

The complete input is [calls.js](../../examples/engines/ast/source/calls.js):

```javascript
emit(1);
emit(2);
other(3);
if (ready) {
  emit(4);
}
const decoy = "emit(5)";
// emit(6);
```

Select a language and a code pattern:

```console
$ sagrep --run=ast --run-lang=JavaScript --run-pattern='emit($A)' examples/engines/ast/source/calls.js
```

The command exits `0`. The complete text report shows all three matches and their locations:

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

The result contains three calls: `emit(1)`, `emit(2)`, and `emit(4)`. `$A` is an AST placeholder for one argument. The string and comment do not match because they are not call nodes. Single quotes protect `$A` from shell expansion. Text search for `emit` in the same file returns five findings, including the string and comment:

```console
$ sagrep --run=text --run-pattern=emit examples/engines/ast/source/calls.js --json
```

A Python example uses the same idea with Python syntax:

```console
$ sagrep --run=ast --run-lang=Python --run-pattern='print($A)' examples/basics/ast/source/example.py --json
```

It returns one call: `print("debug")`. This is code analysis; the Python file is not executed. See [AST Rules](../rules/ast.md) to save a condition with messages, severity, and more detailed filters.

## Refine an AST match with regex

Direct AST can use both options because its regex filters the text of the matched AST node. It does not independently search the entire file:

```console
$ sagrep --run=ast --run-lang=JavaScript --run-pattern='emit($A)' --run-regex='^emit\([12]\)$' examples/engines/ast/source/calls.js
```

This returns `emit(1)` and `emit(2)` only. The complete text report is:

```text
Result: PASSED (0 errors)

Summary: 2 findings in 1 file
  Error: 0 / Warning: 0 / Info: 2 / Hint: 0

---
[Info]
  Triggered - ^emit\([12]\)$
  at examples/engines/ast/source/calls.js:1:1

  1 | emit(1);

[Info]
  Triggered - ^emit\([12]\)$
  at examples/engines/ast/source/calls.js:2:1

  2 | emit(2);


Completed.
```

The structural pattern is still required. Direct AST `--run-regex` notes:

- **Rust regex syntax:** No look-around (`(?=...)`) or backreferences (`\1`).
- **Substring match, whole-node span:** Matches any substring of the node text unless anchored (`^...$`), and always reports the full AST node span.
- **Concrete pattern required:** `--run-pattern` must name a node kind (not wildcard-only `$A`).
- **Exit code:** Invalid AST regex exits `1` (execution error); invalid Text regex exits `2` (usage error).

## Select targets and handle shell arguments

Supply one or more literal files or directories. Target precedence is: CLI `PATH ...` -> configured `scan_paths` (with `--config`) -> current directory. CLI targets are relative to the working directory and replace configured targets:

```console
$ sagrep --run=text --run-pattern=TOKEN examples/engines/text/source/first.txt examples/engines/text/source/second.txt --json
```

This returns two findings in two files. Targets are literal paths, not globs (spaces and brackets such as `space [1]/sample.js` are matched literally). Quote paths with spaces for your shell. Pass a directory to search recursively; missing explicit targets fail with an error.

Use `--run-pattern=VALUE` for a value beginning with a hyphen. A separate `--` marks the end of options before an option-like target path. This example searches for the `-12` in `item-12`:

```console
$ sagrep --run=text --run-pattern=-12 -- examples/engines/text/source/regex/first.txt
```

It returns one finding. The `--` is optional for this ordinary filename but shows where it goes when your actual filename begins with `-`.

## Reuse targets from configuration

Direct Run reads settings only if you explicitly pass `--config`. The basic Text example's configuration selects its `source` directory:

```console
$ sagrep --run=text --run-pattern=TODO --config=examples/basics/text/sag-config.json --json
$ sagrep --run=ast --run-lang=Python --run-pattern='print($A)' --config=examples/basics/text/sag-config.json examples/basics/ast/source/example.py --json
```

The first finds `TODO` in the configured directory. The second finds `print("debug")` because the explicit Python target replaces the configured directory. Direct Run uses only target, gitignore, and output-limit settings; it does not become a Scan because a configuration was supplied.

## Preview, ignore rules, and investigate

`.gitignore` filtering is on by default. Use `--gitignore=0` to disable it. Native AST and Text discovery differ for some explicit, hidden, and ignored paths; verify your selected files rather than expecting identical file sets.

```console
$ sagrep --run=text --run-pattern=TODO examples/basics/text/source/example.txt --dry-run
$ sagrep --run=text --run-regex='(?i)\btoken\b' examples/engines/text/source/regex/first.txt --verbose=2 --json
```

The first prints a preview and exits 0 without searching. The second keeps the two-finding report on stdout and writes diagnostics to stderr. A preview does not validate a native AST pattern by executing it. The Text preview starts with:

```text
sagrep --run text --run-pattern=TODO --gitignore=1 --
```

The preview lists the resolved input after `--`.

Direct Run accepts repeated `--find` predicates. Direct AST batches selected files through GNU xargs; Direct Text searches selected files in-process without xargs or ast-grep. See [Filter Source Files and Scan Rules](filtering.md) for predicate syntax and JSON defaults.

Direct Run does not accept Scan-only `--rule-filter`, `--strictness`, or `--separate`. See [CLI Options](../configuration/cli.md) for option combinations and [Verbose Output](../configuration/verbose.md) for the three diagnostic levels.
