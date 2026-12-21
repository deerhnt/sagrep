# Filter Source Files and Scan Rules

[Documentation](../README.md) / Search

**Sections**

- [Find](#find): `--find` selects **source files** to search. For example, `--find=name=*.js` selects JavaScript files. It runs the external GNU `find` command (as used on Linux) and works in Scan and Direct Run.
- [Scan rule selection](#scan-rule-selection) uses `--rule-yml` for YAML basenames and `--rule-id` for named rules or annotations. See [Save a rule filter in JSON](#save-a-rule-filter-in-json) for project defaults.
- [Combine both](#combining-filters) in Scan to choose which rules run on which source files.

The text report shows active selection counts above `Summary:`, for example `Filtered: 1 files, 1 rules`. Files are paths returned by GNU find outside `.rules`; rules are prepared AST and Raw rules. These are not finding counts. A selection of zero is shown as `0`. See [Reports](../reports/output.md) for the optional JSON `filters_hint` field.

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
| `--find=name=*.txt --find=not --find=path=*/source/regex/*` | Raw files outside the `source/regex` subtree |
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

For examples of `--find` with both engines, see [Direct Run](../workflows/run.md#filter-direct-run-targets).

Scan selects candidate source files once and shares that selection across AST, Raw, and file-scoped annotations. It still discovers rules from the original Scan roots. The AST engine in Direct Run batches selected paths through GNU xargs; the Raw engine in Direct Run searches them in-process and needs neither xargs nor ast-grep. A successful empty selection starts no search engine. A nonzero find exit, output on stderr, or malformed nonempty NUL-delimited output is an execution error.

### find on Windows

On Windows, `--find` and `find_opts` need GNU find, not the Windows system
`find.exe`. The AST engine in Direct Run batching also requires GNU xargs on `PATH`. Choose one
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
  on `PATH` when Direct Run batches files for the AST engine.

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

## Scan rule selection

Choose the flag for the name you know.

| What you know | Use | Example |
| --- | --- | --- |
| The YAML filename | `--rule-yml=PATTERN` | `--rule-yml=checks` |
| The `id:` in the YAML or the rule ID in a report | `--rule-id=SELECTOR` | `--rule-id='^no-print$'` |
| The annotation directive name | `--rule-id=@NAME` | `--rule-id=@deny` |
| The source filename to search | `--find=name=GLOB` | `--find='name=*.py'` |

Both rule flags are Scan-only. Use one value per flag, written as `--option=VALUE`. Repeat a flag for alternatives. For example, `--rule-yml=sample --rule-yml=dispatch` accepts filenames matching either regex. Commas, semicolons, and braces stay part of the regex. Blank operands, invalid regexes, and unknown annotation names exit with status 2.

### Select rule files

A `--rule-yml` pattern searches the filename including its extension. Use the filename's descriptive part, such as `sample` for `_sample.yml`.

| Pattern | What it matches |
| --- | --- |
| `sample` | Any filename containing `sample`, including `sample-extra.yaml`, `_sample.yml`, and `resample.yml` |
| `sample[.]yml$` | Filenames ending in `sample.yml`, including `_sample.yml` |
| `sample$` | No YAML filenames because the extension follows `sample` |

Both rule flags use case-sensitive Python regexes that search anywhere in the name. Use `^` for the start, `$` for the end, and `[.]` for a literal dot. Add `(?i)` to ignore case. Quote patterns containing shell characters such as `$` or `|`.

Scan applies the filename filter before reading YAML from Common, appended Common, or source-local rule directories. It searches the last path segment, including when `rules_dir` is customized. Selected source-local rules keep their original source scope.

Selected files undergo YAML and duplicate-ID validation before ID filtering. For YAML Apply, select both the dispatch file and any referenced component files.

With `--rule-yml` alone, Scan evaluates named rules and YAML annotations from the selected files. A filename filter limits direct annotation findings to YAML. Comment Apply bindings can still produce findings from selected component rules.

### Run a rule file only when selected

Start the filename with `_` to keep a rule file out of routine scans. For example, keep routine rules in `checks.yml` and put an on-demand rule named `sample-check` in `_sample.yml`.

Run from your configured project directory. This example assumes you have no [saved filter](#save-a-rule-filter-in-json).

| Command | What happens to `_sample.yml` |
| --- | --- |
| `sagrep` | Scan loads `checks.yml` and skips `_sample.yml`. |
| `sagrep --rule-yml=sample` | Scan loads `_sample.yml` and runs its rules. |
| `sagrep --rule-id='^sample-check$'` | Scan skips `_sample.yml` because it selects files before checking IDs. |

Use `sample` as the search text. It matches any rule filename containing `sample`. A matching filename pattern in the saved JSON `filter` also loads the file, so keep that pattern for the command line if you want to run the file only on demand.

### Select rules and annotations

| Selector | What it matches |
| --- | --- |
| `sample-check` | Rule IDs containing the fragment, such as `sample-check-extra` |
| `^sample-check$` | The exact rule ID `sample-check` |
| `^log-call$` | All variants of the multi-language rule authored as `log-call` |
| `^log-call-py$` | The generated Python variant `log-call-py` |
| `@deny` | The exact `deny` directive, including forms such as `deny(warning)` |

`--rule-id=deny` searches for named rules containing `deny`. Use `--rule-id=@deny` to select the annotation. The name must be complete. For example, `--rule-id=@den` exits with status 2.

Supported names are `@fire`, `@require`, `@deny`, `@doc`, `@info`, `@warning`, `@error`, and `@todo`. Annotation findings still follow their normal scope, count, and location rules. For example, a finding whose origin is under `.rules` is omitted. `--no-annotations` disables Comment Annotation processing.

`@apply` is a usage error. Select an applied component through its authored or generated ID. A YAML or Comment Apply declaration must bind the component before it can produce a finding.

Repeat the flag to combine named rules and annotations. For example, `--rule-id='^sample-check$' --rule-id=@deny` selects that exact rule plus eligible YAML and Comment `deny` directives.

### Use both flags

Scan first selects the YAML files, then limits results to the selected rule IDs or annotation names.

| Example | Result |
| --- | --- |
| `--rule-yml=sample --rule-id='^sample-local$'` | Loads matching files such as `_sample.yml`, then selects the exact rule `sample-local`. |
| `--rule-yml=dispatch --rule-id=@deny` | Selects YAML `deny` directives declared in matching files. |
| `--rule-id=@deny` | Selects YAML `deny` directives from eligible files and Comment `deny` directives from sources. |

If nothing qualifies and Scan succeeds, it exits 0. The selected-rule count covers executable AST and Raw rules. A filename selection with only YAML annotation findings shows zero selected rules. An annotation-only ID selection without a filename filter omits the rule count. `--find` controls the source-file count independently.

With `--no-rules-generation`, the cached AST rules must match the current selection, including any opted-in files.

### Run a filtered Scan

Select one rule from the AST example using its exact ID.

```console
$ sagrep --config=examples/engines/ast/ --rule-id='^ast-call-pattern$'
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

### Save a rule filter in JSON

Use `filter` in `sag-config.json` to set a default for Scan.

```json
{
  "filter": "file:^patterns\\.yml$;^ast-call-pattern$"
}
```

The saved expression uses plain regexes for IDs, `file:REGEX` or `{REGEX}` for filenames, and exact `@name` selectors for annotations. It splits alternatives on `;` and `,` before parsing regexes and reserves braces for the filename wrapper. A saved filename pattern can enable files starting with `_`.

A saved filename-only filter selects named rules. To include direct annotations, add an exact annotation selector. For example, `"filter": "file:dispatch;@deny"` selects named rules from matching files and eligible YAML and Comment `deny` findings.

Passing either CLI rule flag replaces the entire saved expression for that Scan. The equivalent CLI selection for the example is `--rule-yml='^patterns[.]yml$' --rule-id='^ast-call-pattern$'`. Set `filter` to `null` to clear the saved default.

## Combining filters

Select either of two rule IDs and run them on one source filename.

```console
$ sagrep --config=examples/engines/ast/ --rule-id='^ast-call-pattern$' --rule-id='^ast-inside$' --find=name=calls.js --json
```

Select one YAML filename, one rule ID, and one source filename.

```console
$ sagrep --config=examples/engines/ast/ --rule-yml='^patterns[.]yml$' --rule-id='^ast-call-pattern$' --find=name=calls.js --json
```

This selects `ast-call-pattern` from `patterns.yml` and reports its three matches in `source/calls.js`.
