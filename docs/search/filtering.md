# Filter Source Files and Scan Rules

[Documentation](../README.md) / Search

**Sections**

- [Find](#find): `--find` selects **source files** to search. For example, `--find=name=*.js` selects JavaScript files. It runs the external GNU `find` command (as used on Linux) and works in Scan and Direct Run.
- [Rule filter](#rule-filter): `--rule-filter` selects **rule files, rule IDs, or annotations** in Scan. For example, `--rule-filter='^ast-call-pattern$'` selects a rule ID. It does not select source files.
- [Combine both](#combining-filters) in Scan to choose which rules run on which source files.

The text report shows active selection counts above `Summary:`, for example `Filtered: 1 files, 1 rules`. Files are paths returned by GNU find outside `.rules`; rules are prepared AST and Text rules. These are not finding counts. A selection of zero is shown as `0`. See [Reports](../reports/output.md) for the optional JSON `filters_hint` field.

## Find

Repeat `--find` to require all predicates. Pass each predicate as one argument. The unquoted patterns below work in Bash when they do not match filenames. If your shell expands patterns, or in Zsh with its default settings, quote the predicate (for example, `'name=*.txt'`). Always quote values containing spaces. A bare `not` negates the next predicate only.

### Name, path, and regex examples

`name` matches the basename; `path` matches the path as GNU find sees it, including the search root spelling. Both use globs. `regex` and `iregex` use GNU find regex syntax and must match the entire path, not just a substring.

| CLI arguments | Selects |
| --- | --- |
| `--find=name=*.js` | Files with a `.js` extension |
| `--find=name=sample-?.js` | Files with exactly one character between `sample-` and `.js` |
| `--find='name=space name.py'` | A file with that exact basename, including the space |
| `--find=path=*/source/*` | Files under a `source` directory in the path passed to find |
| `--find=path=*/source/[cm]*.js` | JavaScript paths under `source` whose first component after `source/` starts with `c` or `m` |
| `--find=path=*/source/calls.js` | A path ending in `/source/calls.js` |
| `--find=regex=.*[.]js` | Paths ending in `.js`, case-sensitive |
| `--find=regex=.*[/]source[/][^/]*[.]js` | `.js` files directly inside a `source` directory |
| `--find=iregex=.*[.]js` | Paths ending in `.js`, `.JS`, or other case variants |
| `--find=iregex=.*[/]SOURCE[/][^/]*[.]JS` | Direct children of `source` with a `.js` extension, ignoring case for both |

### Modification time and size examples

For `mtime` and `mmin`, GNU find counts completed 24-hour periods and minutes, respectively. `N` means exactly N units, `-N` means fewer than N, and `+N` means more than N. For exact byte comparisons with `size`, use the `c` suffix.

| CLI arguments | Selects |
| --- | --- |
| `--find=mtime=-7` | Files modified less than seven 24-hour periods ago |
| `--find=mtime=1` | Files modified at least 24 but less than 48 hours ago |
| `--find=mtime=+6` | Files modified at least seven full 24-hour periods ago |
| `--find=mmin=-60` | Files modified less than an hour ago |
| `--find=mmin=30` | Files modified 30 full minutes ago but less than 31 minutes ago |
| `--find=mmin=+60` | Files modified at least 61 full minutes ago |
| `--find=newermt=2026-01-01` | Files modified strictly after midnight at the start of January 1 |
| `--find='newermt=2026-01-01 09:00:00'` | Files modified strictly after 09:00 on that date |
| `--find=size=0c` | Empty files |
| `--find=size=+1024c` | Files larger than 1024 bytes |
| `--find=size=-1024c` | Files smaller than 1024 bytes |

### Negation, combinations, and complete commands

| CLI arguments | Selects |
| --- | --- |
| `--find=name=*.js --find=not --find=name=*.test.js` | `.js` files except `.test.js` files |
| `--find=name=*.txt --find=not --find=path=*/source/regex/*` | Text files outside the `source/regex` subtree |
| `--find=name=*.js --find=path=*/source/* --find=mtime=-7` | `.js` files under `source` modified less than seven days ago |
| `--find=newermt=2026-01-01 --find=not --find=newermt=2026-02-01` | Files modified after the first timestamp and at or before the second |

`name` and `path` without `=` are errors; `name=` and `path=` select no files. A trailing `not` is an error. When a path predicate unexpectedly selects nothing, check the search roots and their spelling in `--dry-run`.

From the sagrep repository root after installation:

**Scan:** run configured rules on `.js` files other than `multiline.js`.

```console
$ sagrep --config=examples/engines/ast/ --find='name=*.js' --find=not --find=name=multiline.js
```

This selects `calls.js` and `more.js`. The Scan exits `1` because two of its 28 findings are errors. The order of findings can vary between runs.

<details>
<summary>Full report (28 findings)</summary>

```text
Result: FAILED (2 errors to fix)

Filtered: 2 files

Summary: 28 findings in 2 files
  Error: 2 / Warning: 0 / Info: 0 / Hint: 26

---
[Hint] ast-cross-file (1/5)
  Triggered - emit($A) (Found 5 matches; Condition: == 5)
  at examples/engines/ast/source/more.js:1:1

  1 | emit(7);

[Hint] ast-cross-file (2/5)
  Triggered - emit($A) (Found 5 matches; Condition: == 5)
  at examples/engines/ast/source/more.js:2:1

  2 | emit(8);

[Hint] ast-not (1/3)
  Triggered - ast-not (Found 3 matches; Condition: != 4)
  at examples/engines/ast/source/calls.js:1:1

  1 | emit(1);

[Hint] ast-not (2/3)
  Triggered - ast-not (Found 3 matches; Condition: != 4)
  at examples/engines/ast/source/calls.js:2:1

  2 | emit(2);

[Hint] ast-not (3/3)
  Triggered - ast-not (Found 3 matches; Condition: != 4)
  at examples/engines/ast/source/calls.js:5:3

  5 | emit(4);

[Hint] ast-any (1/4)
  Triggered - emit($A) (Found 4 matches; Condition: == 4)
  at examples/engines/ast/source/calls.js:1:1

  1 | emit(1);

[Hint] ast-any (2/4)
  Triggered - emit($A) (Found 4 matches; Condition: == 4)
  at examples/engines/ast/source/calls.js:2:1

  2 | emit(2);

[Hint] ast-any (3/4)
  Triggered - emit($A) (Found 4 matches; Condition: == 4)
  at examples/engines/ast/source/calls.js:3:1

  3 | other(3);

[Hint] ast-any (4/4)
  Triggered - emit($A) (Found 4 matches; Condition: == 4)
  at examples/engines/ast/source/calls.js:5:3

  5 | emit(4);

[Hint] ast-call-kind (1/4)
  Triggered - ast-call-kind (Found 4 matches; Condition: == 4)
  at examples/engines/ast/source/calls.js:1:1

  1 | emit(1);

[Hint] ast-call-kind (2/4)
  Triggered - ast-call-kind (Found 4 matches; Condition: == 4)
  at examples/engines/ast/source/calls.js:2:1

  2 | emit(2);

[Hint] ast-call-kind (3/4)
  Triggered - ast-call-kind (Found 4 matches; Condition: == 4)
  at examples/engines/ast/source/calls.js:3:1

  3 | other(3);

[Hint] ast-call-kind (4/4)
  Triggered - ast-call-kind (Found 4 matches; Condition: == 4)
  at examples/engines/ast/source/calls.js:5:3

  5 | emit(4);

[Hint] ast-ignored-file (1/3)
  Triggered - emit($A) (Found 3 matches; Condition: == 3)
  at examples/engines/ast/source/calls.js:1:1

  1 | emit(1);

[Hint] ast-ignored-file (2/3)
  Triggered - emit($A) (Found 3 matches; Condition: == 3)
  at examples/engines/ast/source/calls.js:2:1

  2 | emit(2);

[Hint] ast-ignored-file (3/3)
  Triggered - emit($A) (Found 3 matches; Condition: == 3)
  at examples/engines/ast/source/calls.js:5:3

  5 | emit(4);

[Hint] ast-cross-file (3/5)
  Triggered - emit($A) (Found 5 matches; Condition: == 5)
  at examples/engines/ast/source/calls.js:1:1

  1 | emit(1);

[Hint] ast-cross-file (4/5)
  Triggered - emit($A) (Found 5 matches; Condition: == 5)
  at examples/engines/ast/source/calls.js:2:1

  2 | emit(2);

[Hint] ast-cross-file (5/5)
  Triggered - emit($A) (Found 5 matches; Condition: == 5)
  at examples/engines/ast/source/calls.js:5:3

  5 | emit(4);

[Hint] ast-all (1/3)
  Triggered - emit($A) (Found 3 matches; Condition: >= 3 and <= 3)
  at examples/engines/ast/source/calls.js:1:1

  1 | emit(1);

[Hint] ast-all (2/3)
  Triggered - emit($A) (Found 3 matches; Condition: >= 3 and <= 3)
  at examples/engines/ast/source/calls.js:2:1

  2 | emit(2);

[Hint] ast-all (3/3)
  Triggered - emit($A) (Found 3 matches; Condition: >= 3 and <= 3)
  at examples/engines/ast/source/calls.js:5:3

  5 | emit(4);

[Hint] ast-inside (1/1)
  Check conditional call. (Found 1 match; Condition: == 1)
  at examples/engines/ast/source/calls.js:5:3

  5 | emit(4);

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

[Error] ast-required-missing
  Required call missing. (Found 0 matches; Condition: == 0)

  - | absent($A)

[Error] ast-no-targets
  Check target files. (Found 0 matches; Condition: < 1)

  - | emit($A)


Completed.
```

</details>

**Direct AST:** look for `emit` calls in `calls.js`, not its sibling files.

```console
$ sagrep --run=ast --run-lang=JavaScript --run-pattern='emit($A)' --find=name=calls.js examples/engines/ast/source/ --json
```

**Direct Text:** search for `TOKEN` in `.txt` files only, excluding `py1.py` even though it also contains `TOKEN`.

```console
$ sagrep --run=text --run-pattern=TOKEN --find=name=*.txt examples/engines/text/source/ --json
```

Scan selects candidate source files once and shares that selection across AST, Text, and file-scoped annotations. It still discovers rules from the original Scan roots. Direct AST batches selected paths through GNU xargs; Direct Text searches them in-process and needs neither xargs nor ast-grep. A successful empty selection starts no search engine. A nonzero find exit, output on stderr, or malformed nonempty NUL-delimited output is an execution error.

### find on Windows

On Windows, `--find` and `find_opts` need GNU find, not the Windows system
`find.exe`. Direct AST batching also requires GNU xargs on `PATH`. Choose one
of these approaches:

- **Use Git Bash (recommended).** Run `find --version` and `xargs --version`
  to verify that the GNU tools are selected.
- **Put GNU tools first on `PATH`.** For example, in PowerShell, adjust this
  path to your Git for Windows installation:

  ```powershell
  $env:PATH = "C:\Program Files\Git\usr\bin;$env:PATH"
  find.exe --version
  xargs.exe --version
  ```
- **Set `find_bin_path`** to the GNU find executable. GNU xargs must still be
  on `PATH` when Direct AST batching is used.

Use `ast_grep_bin_path` to select ast-grep for native search. For both settings,
relative paths resolve from the settings directory, omitted or null values use
`PATH`, and invalid explicit paths do not fall back.

### Save find predicates in JSON

```json
{
  "find_opts": ["name=*.js", "path=*/source/*"]
}
```

`find_opts` is available in all search modes. The CLI option replaces the saved value for that invocation. `find_opts: null` disables GNU find selection. An empty list or object enables find without additional predicates. Prefer a list for repeated predicates and negation, where order matters.

## Rule filter

Use `--rule-filter=EXPRESSION` in Scan to select AST and Text rules or annotation findings. It does not select source files and is not available in Direct Run.

### Choose what to match

Rule and filename alternatives use Python regular expressions. A bare expression searches rule IDs. Prefix it with `file:` or enclose it in braces to search rule-file basenames, including `.yml` or `.yaml`. A basename has no directory path, so the same filename in different rule directories can match. Annotation selectors such as `@deny` match directive names exactly, not as regular expressions.

Matching is case-sensitive and searches anywhere in the ID or basename. Use `^` and `$` to match the whole name. Quote expressions containing shell special characters such as `$`, `|`, `;`, or braces.

For a multi-language AST rule, a match on the authored ID selects all language variants. Otherwise, each generated ID is tested separately. For example, `^test-extends-extensions2-php$` selects only the PHP variant of `test-extends-extensions2`.

| Expression | Selection |
| --- | --- |
| `call` | Rule IDs containing `call`, not only the ID `call` |
| `^ast-call-pattern$` | The single rule ID `ast-call-pattern` |
| `^ast-` | All rule IDs starting with `ast-` |
| `file:patterns` | Rule-file basenames containing `patterns` |
| `file:^patterns\.yml$` or `{^patterns\.yml$}` | Rule files named `patterns.yml` |
| `^ast-call-pattern$;^ast-inside$` | Either rule ID |
| `file:^patterns\.yml$,file:^checks\.yml$` | Rule files with either basename |
| `file:^patterns\.yml$;^ast-call-pattern$` | The rule ID within the selected file |

### Combine alternatives

Separate alternatives with `;` or `,`. Alternatives in the same category use OR. If both filename and ID alternatives are present, a rule must pass both categories. For example, `file:^patterns\.yml$;^ast-call-pattern$;^ast-inside$` selects either ID, but only from files named `patterns.yml`.

Filename filtering happens before YAML loading; ID filtering selects rules from the loaded files, including generated AST variants. If either category matches nothing, no ordinary AST or Text rules are selected. An invalid regex or malformed filter is an error. Empty alternatives between separators are ignored.

Separators are split before regex parsing, including inside regex groups or character classes. Braces are reserved for the filename wrapper and cannot be used inside a pattern, including regex quantifiers such as `{2}`. Use another regex form when necessary; for example, `aa` instead of `a{2}`.

### Run a filtered Scan

Select one rule from the AST example using its exact ID:

```console
$ sagrep --config=examples/engines/ast/ --rule-filter='^ast-call-pattern$'
```

The complete report shows one selected rule and three hints, each with its position and count condition:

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

From the sagrep repository root, select two rules from the [AST example](../../examples/engines/ast/):

```console
$ sagrep --config=examples/engines/ast/ --rule-filter='^ast-call-pattern$;^ast-inside$' --json
```

The IDs are alternatives: each matching rule can run. To select a filename instead, use `--rule-filter='file:^patterns\.yml$'`; this selects matching rule files, not a rule ID named `patterns.yml`.

Rule filename and ID filters exclude standalone annotation findings unless the expression also names an annotation.

The report's `Filtered` rule count is the number of prepared AST and Text rules, not the number of findings. Use `--verbose=2` to inspect filename and rule-ID selection decisions; see [Verbose Output](../configuration/verbose.md).

### Select annotations

Use `@name` to match an exact annotation directive name in Comment or YAML findings. Separate names with `;` or `,`. Annotation-only expressions omit AST and Text findings and do not show a rule count.

```console
$ sagrep --config=examples/combined/ --rule-filter='@deny;@fire'
```

Mix directive names and rule selectors to report both sets, for example `--rule-filter='@deny;^ast-call-pattern$'`. Filename filters still restrict which YAML files are loaded, including YAML annotation declarations; they do not restrict Comment annotations. Use `--find` to restrict source files. `--no-annotations` still disables Comment Annotations, not YAML Annotations.

### Save a rule filter in JSON

```json
{
  "filter": "file:^patterns\\.yml$;^ast-call-pattern$"
}
```

`filter` is for Scan only. The CLI option replaces the saved value for that invocation; repeating `--rule-filter` keeps the last value rather than adding alternatives. To disable a saved filter for one invocation, pass an empty argument, for example `--rule-filter=''` in a POSIX shell. Use one expression with separators to select alternatives.

## Combining filters

Limit those same rules to one source basename:

```console
$ sagrep --config=examples/engines/ast/ --rule-filter='^ast-call-pattern$;^ast-inside$' --find=name=calls.js --json
```

To select one YAML file, one rule ID, and one source basename:

```console
$ sagrep --config=examples/engines/ast/ --rule-filter='file:^patterns\.yml$;^ast-call-pattern$' --find=name=calls.js --json
```

This selects `ast-call-pattern` from `patterns.yml` and reports its three matches in `source/calls.js`.
