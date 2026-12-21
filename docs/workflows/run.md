# Direct Run

[Documentation](../README.md) / Workflows

Use Direct Run when you have one condition and want an immediate answer. You provide the condition and target paths; sagrep returns findings without loading Scan rules, generating `.gen/`, or processing annotations. To reuse target paths from an existing settings file, see [Reuse targets from configuration](#reuse-targets-from-configuration). For recurring linting, use [Scan](scan.md). See [Workflows and engines](overview.md) to compare both workflows and choose an engine.

## Choose an engine

Direct Run executes one search with the engine selected on the command line. It reports each match as an Info finding. A successful search exits 0, even if there are no matches.

- Use `--ast` for structural matching. Select a language with `--lang` or use automatic detection.
- Use `--raw` with `--pattern` for literal text or `--regex` for a regular expression. No language is selected.

`--run` and `-R` are equivalent. A bare flag selects AST. `--run=ast` and `--run=raw` remain supported. Combining selectors is allowed when they choose the same engine.

See the [engine comparison](overview.md#choose-a-search-engine) for what each engine matches.

Select paths as command arguments. `--find` can narrow the selected files. For repeatable checks with rule messages, severity, and annotations, save a rule and use [Scan](scan.md).

| AST engine option | Description |
| --- | --- |
| `-p`, `--pattern=PATTERN` | Match a structural pattern. Use a pattern, a kind, or both. |
| `-l`, `--lang=LANG` | Select a language. The default, `auto`, detects languages from file extensions. |
| `--selector=KIND` | Select a node within the pattern context. Requires `--pattern`. |
| `-k`, `--kind=KIND` | Match a node kind. Use a kind, a pattern, or both. |

| Raw engine option | Description |
| --- | --- |
| `-p`, `--pattern=PATTERN` | Match case-sensitive literal text. Use exactly one of `--pattern` or `--regex`. |
| `-e`, `--regex=EXPRESSION` | Match a Python `regex` expression. Use exactly one of `--regex` or `--pattern`. |

For example, `sagrep --ast --lang=JavaScript --kind=call_expression src/` finds JavaScript call expressions. Kind searches with automatic language detection require native `ast-grep run --kind` support (verified with 0.51.3). Set `--lang` explicitly for kind searches on older releases.

Install sagrep first; only the AST engine in Direct Run needs ast-grep. Unless stated otherwise, run every command here from the **sagrep repository root**. The included [examples](../../examples/README.md) are the inputs, so you can compare the results without creating files.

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

Pass a code pattern and a target:

```console
$ sagrep --ast --pattern='emit($A)' examples/engines/ast/source/calls.js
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

The result contains three calls: `emit(1)`, `emit(2)`, and `emit(4)`. `$A` is an AST placeholder for one argument. The string and comment do not match because they are not call nodes. Single quotes protect `$A` from shell expansion.

A Python example uses the same idea with Python syntax:

```console
$ sagrep --ast --lang=Python --pattern='print($A)' examples/basics/ast/source/example.py
```

It returns one call: `print("debug")`. This is code analysis; the Python file is not executed. See [AST Rules](../rules/ast.md) to save a condition with messages, severity, and more detailed filters.

A successful search exits 0, including when there are no matches. Direct findings have Info severity. See [Reports](../reports/output.md) for report formats and fields.

### Automatic and explicit languages

Omitting `--lang` is equivalent to `--lang=auto`. ast-grep detects each file's language from its extension using its own discovery rules. A directory can contain multiple supported languages. The same pattern is interpreted for each detected language.

Set `--lang=JavaScript` or another ast-grep language to select a parser explicitly:

```console
$ sagrep --ast --lang=auto --pattern='emit($A)' examples/engines/ast/source/calls.js
$ sagrep --ast --lang=JavaScript --pattern='emit($A)' examples/engines/ast/source/calls.js
```

Both commands find the same three calls. An unsupported language or an invalid pattern produces an execution error. An empty `--lang` is a usage error.

`--ast` uses automatic detection when `--lang` is omitted. For example:

```console
$ sagrep --ast --pattern='emit(4)' examples/engines/ast/source/calls.js
$ sagrep --ast --pattern='other($A)' examples/engines/ast/source/calls.js
$ sagrep --ast --pattern='print($A)' examples/basics/ast/source/example.py
```

The first finds `emit(4)` on line 5. The second finds `other(3)` on line 3. The third detects Python and finds `print("debug")` on line 1.

### More structural patterns

Match a particular argument, or use a placeholder for the function name:

```console
$ sagrep --ast --lang=JavaScript --pattern='emit(2)' examples/engines/ast/source/calls.js
$ sagrep --ast --lang=JavaScript --pattern='$FUNC(3)' examples/engines/ast/source/calls.js
```

The first returns `emit(2)` on line 2. The second returns `other(3)` on line 3; `$FUNC` matches the function name.

Match a larger structure to find a call inside an `if` statement:

```console
$ sagrep --ast --lang=JavaScript --pattern='if ($COND) { emit($A); }' examples/engines/ast/source/calls.js
```

This returns the `if (ready)` statement on lines 4-6. `$COND` matches `ready`, and `$A` matches `4`. The finding covers the whole `if` statement, because that is the structure in the pattern.

### Select a node from a pattern

Use `--selector` to match the call expression inside a larger pattern context:

```console
$ sagrep --ast --lang=JavaScript --pattern='if ($COND) { emit($A); }' --selector=call_expression examples/engines/ast/source/calls.js
```

The command returns `emit(1)`, `emit(2)`, and `emit(4)`. The context supplies a complete JavaScript pattern, and the selector matches its `call_expression` node. All three calls match, including those outside an `if` statement.

### Match a node kind

Use `--kind` to find nodes by their JavaScript AST kind:

```console
$ sagrep --ast --lang=JavaScript --kind=call_expression examples/engines/ast/source/calls.js
```

The command returns four findings: `emit(1)`, `emit(2)`, `other(3)`, and `emit(4)`. The string and comment are excluded because they are not call expressions. The short form is `-k call_expression`.

### Search a directory

```console
$ sagrep --ast --pattern='emit($A)' examples/engines/ast/source/
```

This finds six calls in three files, including the multiline call in `multiline.js`.

### Match a multiline call

```console
$ sagrep --ast --lang=JavaScript --pattern='emit($A)' examples/engines/ast/source/multiline.js
```

The report has one finding whose matched text spans three lines. AST matching recognizes the call even though its argument is on another line.

## Select targets and handle shell arguments

Supply literal files or directories. CLI paths override configured `scan_paths`. Without either, Direct Run searches the current directory. Quote paths containing spaces. Use `--pattern=VALUE` for a value beginning with a hyphen, and `--` before an option-like target path. Missing explicit targets produce an error.

## Reuse targets from configuration

The AST configuration selects its `source` directory:

```console
$ sagrep --ast --pattern='emit($A)' --config=examples/engines/ast/sag-config.json
$ sagrep --ast --pattern='emit($A)' --config=examples/engines/ast/sag-config.json examples/engines/ast/source/calls.js
```

The first finds six calls in three files. The second finds three calls because the explicit file replaces the configured directory. Direct Run loads target and output settings from an explicit `--config`; it does not load Scan rules or process annotations.

## Filter Direct Run targets

Use `--find` to select `calls.js` from the AST sample directory. This requires GNU find and GNU xargs.

```console
$ sagrep --ast --pattern='emit($A)' --find=name=calls.js examples/engines/ast/source/
```

The report contains three findings in one file. See [Filter Source Files and Scan Rules](../search/filtering.md) for predicates.

## Preview, ignore rules, and investigate

ast-grep applies its native file discovery rules, including `.gitignore`. Use `--gitignore=0` to disable Git ignore filtering.

```console
$ sagrep --ast --pattern='emit($A)' examples/engines/ast/source/calls.js --dry-run
$ sagrep --ast --pattern='emit($A)' examples/engines/ast/source/calls.js --verbose=2
```

The first previews the native command without searching. It does not validate the pattern by executing ast-grep. The second prints the three-finding report on stdout and diagnostics on stderr.

Rule selectors (`--rule-yml` and `--rule-id`), `--strictness`, and `--separate` are Scan-only. See [CLI Options](../configuration/cli.md) and [Verbose Output](../configuration/verbose.md).

## Raw engine search

Use `--raw` to search file contents. Choose one of `--pattern` for case-sensitive literal text or `--regex` for a regular expression. The Raw engine in Direct Run does not accept `--lang`.

## Literal Raw search

The complete input file contains one line:

```text
TODO: handle errors
```

```console
$ sagrep --raw --pattern=TODO examples/basics/raw/source/example.txt
```

The command exits `0` and prints:

```text
Result: PASSED (0 errors)

Summary: 1 finding in 1 file
  Error: 0 / Warning: 0 / Info: 1 / Hint: 0

---
[Info]
  Triggered - TODO
  at examples/basics/raw/source/example.txt:1:1

  1 | TODO: handle errors


Completed.
```

![Raw engine report with one Info finding for TODO and its source excerpt on line 1](../assets/sagrep-direct-raw.png)

This returns one finding at line 1, column 1, with matched text `TODO`. Literal search is case-sensitive: searching for `todo` instead returns no matches. It searches file text, so it can also find values in comments and strings.

Direct matches have Info severity, so a successful Direct Run is PASSED and exits 0. No matches also exits 0:

```console
$ sagrep --raw --pattern=absent-token examples/basics/raw/source/example.txt
```

The command exits `0`. The text report includes:

```text
Summary: 0 findings in 0 files
  Error: 0 / Warning: 0 / Info: 0 / Hint: 0

---
No findings.
```

## Regex Raw search

Choose `--regex` **instead of** `--pattern`. Direct Run evaluates only the supplied regular expression using Python's `regex` package, including extended features such as variable-length lookbehind, Unicode properties (`\p{...}`), `\K`, recursion, and fuzzy matching (see [Extended regex features](../rules/raw.md#extended-regex-features)). A YAML Raw rule's `regex` field also searches for the expression's literal spelling. See [Raw rules](../rules/raw.md).

```console
$ sagrep --raw --regex='(?i)\btoken\b' examples/engines/raw/source/regex/first.txt
$ sagrep --raw --regex='(?im)^begin$' examples/engines/raw/source/regex/first.txt
$ sagrep --raw --regex='(?s)BEGIN.*?END' examples/engines/raw/source/regex/first.txt
```

The first finds the whole words `TOKEN` and `token`; `i` ignores case. The second finds `BEGIN` on a line by itself; `m` makes `^` and `$` apply to each line. The third finds one span from `BEGIN` through `END`; `s` lets dot match newlines. Do not write `/token/i` for the Raw engine in Direct Run: the slash-delimited form belongs to dynamic Annotation syntax, not this CLI regex argument.

Compare a literal dot with a regex wildcard:

```console
$ sagrep --raw --pattern=a.b examples/engines/raw/source/first.txt
$ sagrep --raw --regex=a.b examples/engines/raw/source/first.txt
```

The literal condition returns `a.b` once. The regex returns `a.b` and `aXb`. Use `a\.b` as the regex when the dot itself should be literal.

## Various examples

### Filter source files

Use `--find` to select source files before either search:

```console
$ sagrep --ast --pattern='emit($A)' --find=name=calls.js examples/engines/ast/source/
$ sagrep --raw --pattern=TOKEN --find=name=*.txt examples/engines/raw/source/
```

The AST command finds three calls in `calls.js`. The Raw command searches only matching `.txt` files. Both commands require GNU find; the AST engine in Direct Run also requires GNU xargs. See [Filter Source Files and Scan Rules](../search/filtering.md) for predicate syntax.

### Reuse configured targets

Pass a settings file to reuse its `scan_paths`:

```console
$ sagrep --ast --pattern='emit($A)' --config=examples/engines/ast/sag-config.json
$ sagrep --raw --pattern=TODO --config=examples/basics/raw/sag-config.json
```

The AST command finds six calls in three files. The Raw command finds one `TODO` in one file.

### Search multiple files

Pass multiple file paths to search them in one command:

```console
$ sagrep --ast --pattern='emit($A)' examples/engines/ast/source/calls.js examples/engines/ast/source/more.js
$ sagrep --raw --pattern=TOKEN examples/engines/raw/source/first.txt examples/engines/raw/source/second.txt
```

The AST command reports five calls in two files. The Raw command reports two findings in two files.

### Handle no matches

```console
$ sagrep --ast --pattern='emit(99)' examples/engines/ast/source/calls.js
$ sagrep --raw --pattern=absent-token examples/basics/raw/source/example.txt
```

Both commands exit 0 with zero findings.
