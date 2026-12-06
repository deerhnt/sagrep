# Project Configuration

Configure `sag-config.json` and connect it to native `sgconfig.yml`. Inspect existing settings first
and preserve values outside the requested change. Keep search conditions in authored `.rules/*.yml`
files or source comments, never inside `sag-config.json` or generated `.gen/` files.

## File roles and minimal project

| Path | Owns |
| --- | --- |
| `sag-config.json` | Source roots, rule environment, filters, execution controls, executable paths, and report limits. |
| `sgconfig.yml` | Native ast-grep project configuration whose `ruleDirs` points to sagrep's generated directory. |
| `.rules/*.yml` | Authored AST/Text rules, reusable AST components, and source-local Scan `dispatch` files. |
| `.gen/` | Generated native AST rules written by Scan; never maintain edits here. |

`sag-config.json` uses strict JSON (`true`/`false` booleans and numeric literals, with no comments
or trailing commas). It is unrelated to `--json` report output and to JSON source files. Annotation
grammars do not parse JSON source, but ordinary Text rules and Run Text mode can search it.

Minimal runnable project in `project/`:

```text
project/
  sag-config.json
  sgconfig.yml
  .rules/checks.yml
  source/example.py
```

`sag-config.json`:

```json
{
  "env_path": ".",
  "scan_paths": ["source"],
  "no_annotations": true
}
```

`sgconfig.yml`:

```yaml
ruleDirs: [.gen]
```

`.rules/checks.yml`:

```yaml
id: no-print
language: Python
severity: warning
message: Replace debug output.
files: [source/*.py]
rule: {pattern: 'print($A)'}
```

`source/example.py`:

```python
print("hello")
```

Run from the directory containing `project/` (requires `sagrep` and `ast-grep`):

```sh
sagrep --config=project/ --dry-run
sagrep --config=project/ --json
sagrep --config=project/ --no-rules-generation --json
```

- `--dry-run` previews the command and exits `0` without creating `.gen/` or validating native rule
  execution.
- Normal Scan creates `project/.gen/`, reports one warning finding, and exits `0`.
- `--no-rules-generation` validates and reuses `project/.gen/` without rewriting it.

If `env_path` is omitted or `null`, it defaults to `.sag` (`project/.sag/.rules` and
`project/.sag/.gen`), so a root `sgconfig.yml` needs `ruleDirs: [.sag/.gen]`.

## Discovery, precedence, and path bases

Settings resolve in order: **built-in defaults -> `sag-config.json` -> explicit CLI options**.

- **JSON-backed Scan:** Without `--config`, Scan checks `./sag-config.json`, then
  `./.sag/sag-config.json`. Passing `--config=DIR` checks `DIR/sag-config.json`, then
  `DIR/.sag/sag-config.json`. Passing `--config=FILE` uses that file. Lookup is never recursive, and
  existing `sgconfig_path` references stay authoritative.
- **JSON-free Scan (`--ignore-config`):** Scan-only; cannot combine with `--config` or `--run`.
  Ignores and never creates `sag-config.json`, uses cwd as the source root, and uses `.sag`
  (`.sag/.rules` and `.sag/.gen`) as the environment. Native `sgconfig.yml` in cwd is still required
  (normally `ruleDirs: [.sag/.gen]`).
- **Direct Run (`--run=ast` / `--run=text`):** Loads `sag-config.json` **only** when `--config` is
  passed explicitly. Consumes only `scan_paths`, `find_opts`, `find_bin_path`, `ast_grep_bin_path`,
  `use_gitignore`, `output_text_max`, `output_lines_max`, `output_excerpt_lines_max`, `json_output`,
  `color`, and `meta`; other Scan keys are ignored. Positional CLI targets are literal paths (no
  globs) resolved from cwd and replace `scan_paths`; without either, Direct Run uses cwd:

  ```sh
  sagrep --run --pattern='print($A)' --config=project/ --json
  sagrep --run=text --pattern=hello --config=project/ --json
  ```

| Value | Relative base |
| --- | --- |
| CLI `--config`, literal Direct Run `PATH` targets, `--write` | Invocation directory (cwd). |
| JSON `env_path`, `scan_paths`, `sgconfig_path`, `append_rules_paths`, `find_bin_path`, `ast_grep_bin_path` | Directory containing `sag-config.json` (or cwd with `--ignore-config`). |
| Native `ruleDirs` and Common rule `files` / `ignores` | Directory containing `sgconfig.yml`. |
| Source-local Scan rule and `dispatch` `files` / `ignores` (for example `./example.py` in `source/.rules/`) | Owning Scan source root (`source/`). |

## JSON keys

Use the exact JSON types below. Output format (`--json`, `--json=pretty`) and report file path
(`--write`) are CLI-only options; do not add JSON keys for them.

| Key | Type and default | Scope / CLI override | Meaning |
| --- | --- | --- | --- |
| `env_path` | String or `null`; `".sag"` | Scan | Base directory for Common rules and generated output. |
| `sgconfig_path` | String; `"sgconfig.yml"` | Scan | Path to native ast-grep project configuration. |
| `rules_dir` | String; `".rules"` | Scan | Authored rule directory name (Common and source-local Scan). |
| `rules_gen_dir` | String; `".gen"` | Scan | Generated native-rule directory name under `env_path`. |
| `append_rules_paths` | String list; `[]` | Scan | Extra `<rules_dir>` directories, or parent directories containing `<rules_dir>`. |
| `scan_paths` | String list; `[]` | Scan, Direct Run (replaced by `PATH`) | Source roots to search. |
| `filter` | String or `null`; `null` | Scan / `--rule-filter` | Rule filename, rule ID, or `@name` annotation selector. |
| `find_opts` | String list, object, or `null`; `null` | Scan, Direct Run / repeated `--find` | GNU `find` candidate-file predicates. |
| `find_bin_path` | Nonempty string or `null`; `null` | Scan, Direct Run | GNU `find` executable path; `null` uses `PATH`. |
| `ast_grep_bin_path` | Nonempty string or `null`; `null` | Scan, Direct Run | `ast-grep` executable path; `null` uses `PATH`. |
| `no_rules_gen` | Boolean; `false` | Scan / `--no-rules-generation` | Validate and reuse existing generated rules without rewriting. |
| `no_annotations` | Boolean; `false` | Scan / `--no-annotations` | Disable Comment Annotations only; YAML `dispatch` still runs. |
| `use_gitignore` | Boolean; `true` | Scan, Direct Run / `--gitignore[=BOOL]` | Respect `.gitignore` when selecting source files. |
| `separate` | Boolean; `true` | Scan / `--separate={0,1}` | Split Scan AST matches into pattern occurrences before counting. JSON key is ignored and the CLI option is rejected in Direct Run. |
| `legacy_path` | Boolean; `false` | Scan | Add `./` prefix alternatives to generated relative AST `files` and `ignores`. No CLI override. |
| `output_text_max` | Integer; `255` | Scan, Direct Run | Max `matched_text` characters; `<= 0` disables truncation. |
| `output_lines_max` | Integer; `255` | Scan, Direct Run | Max excerpt **characters** (despite key name); `<= 0` disables truncation. |
| `output_excerpt_lines_max` | Positive integer; `5` | Scan, Direct Run | Max text-report excerpt source lines (excluding omission marker); JSON unchanged. No CLI option. |
| `meta` | Object; `{}` | Scan, Direct Run | Report metadata; supports string `title` (blank omitted). |
| `json_output` | Object; `{}` (all `true`) | Scan, Direct Run | Boolean switches for `filters_hint`, `search_hint`, `found_hint`, `matched_text`, `source_excerpt`; only these boolean keys are allowed, missing switches stay `true`, and text reports and finding counts are unaffected. |
| `color` | Boolean; `false` | Scan, Direct Run / `--color` | Color PASSED/FAILED, severities, and source excerpts in text output; `--color` enables it. Must be a JSON boolean. |

Truncation limits change rendered text only, never finding counts. Explicit `find_bin_path` and
`ast_grep_bin_path` values fail immediately if invalid without falling back to `PATH`.

## Filters, reuse, and AST path compatibility

- **`filter`:** Same syntax and semantics as `--rule-filter` (alternatives split by `;` or `,`;
  `file:REGEX` / `{REGEX}` for filenames, bare `REGEX` for rule IDs, `@name` for annotations); see
  [Additional options](additional-options.md#--rule-filter-syntax-and-report-hints). Double
  backslashes in JSON strings, and pass `--rule-filter=''` on the CLI to clear a saved filter for
  one run:

  ```json
  {"filter": "file:^checks\\.yml$;^no-print$;@deny"}
  ```

- **`find_opts`:** Prefer an ordered list such as `["mmin=-10", "not", "name=*.generated.py"]` when
  negation or repeated predicates matter; an object such as
  `{"mtime": -1, "not": null, "name": "*.generated.py"}` converts in member order. `null` disables
  GNU `find`; `[]` or `{}` enables it with no extra predicates. Any CLI `--find` replaces the saved
  `find_opts`. Predicate rules and GNU `find`/`xargs` requirements: [Find
  selection](find-selection.md).
- **`legacy_path`:** Keep `false` unless native ast-grep path matching needs compatibility with
  leading `./` paths (ast-grep `<= 0.25.3`). Setting `true` (actual JSON boolean only) emits both
  `src/**` and `./src/**` in generated relative AST `files` and `ignores` without changing search
  roots, Text/dynamic matching, or report paths.
- **Generated-rule reuse:** After changing `legacy_path`, `filter` / `--rule-filter`, rule scopes,
  or authored rules, run a normal Scan once to regenerate `.gen/` before using `no_rules_gen: true`
  or `--no-rules-generation`. Reuse validates existing generated files against the currently
  selected AST rules and rejects missing or mismatched output instead of rewriting it.

## Missing setup and post-edit validation

- **Interactive Scan setup:** When `stdin` and `stderr` are terminals and `--ignore-config` is not
  set, Scan lists missing `sag-config.json` and/or `sgconfig.yml` paths and prompts `[y/N]` before
  layout inference. Approval creates only missing configuration files, preserves existing files,
  falls back to `scan_paths: ["."]` when no eligible sources are found, and never invents authored
  rules. Declining writes nothing and exits `1`.
- **With `--ignore-config`:** Only missing `sgconfig.yml` in cwd participates in the setup prompt;
  JSON is never read or proposed.
- **Non-interactive / dry-run / reuse:** Non-interactive Scan, `--no-rules-generation`, and Direct
  Run never prompt or create setup. Missing-setup `--dry-run` prints the inferred proposal and exits
  `1` without writing files.
- **Validation:** After editing settings, run a real check (not only `--dry-run`) against matching
  and nonmatching inputs. Test from another working directory when path bases changed, verify CLI
  overrides and `.gitignore` behavior when relevant, and regenerate before testing reuse.

## Debug configuration

Rerun the failing check from the same working directory with `--verbose=2` (or `--verbose=3` for
full resolved settings). Replace `project/` with the target configuration path:

```sh
sagrep --config=project/ --verbose=2 --json
sagrep --config=project/ --verbose=3 --log-output=none --json
```

| Symptom | Check |
| --- | --- |
| Startup or parse failure before logs | `stderr`: the `--config` path, strict JSON syntax/types, and required `sgconfig.yml`. In Direct Run, pass `--config` explicitly when JSON settings should load. |
| Wrong settings file or path base | `settings_path` (level `>= 1`); the `Environment` block (`working_path`, `sgconfig_path`, `sgconfig_base_path`, `rules_paths`, `gen_path` at level `>= 2`); `raw_target` vs `resolved_target` (Scan, level `>= 2`). Confirm `sgconfig.yml` `ruleDirs` points to `gen_path` relative to `sgconfig.yml`. |
| Unexpected option precedence | `cli_options` and `effective_settings` at level `3`. In Direct Run, `ignored_settings` (level `>= 2`) lists Scan-only keys and JSON keys overridden by CLI arguments. |
| Stale cache or subprocess failure | If `--no-rules-generation` rejects `.gen/`, run one normal Scan first. If `ast-grep` or `find` fails to launch, inspect `Command ->` at level `>= 2`, verify `ast_grep_bin_path` / `find_bin_path` relative to `sag-config.json`, and use `--verbose=3 --log-output=stderr` for raw native `ast-grep` errors. |
