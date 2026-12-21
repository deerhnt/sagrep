# Scan

[Documentation](../README.md) / Workflows

Scan is the default workflow when you omit Direct Run flags. Use it for repeatable checks in local development, code review, and CI. A single Scan can run saved AST and Raw rules, evaluate annotations, and combine their findings in one report. See [Workflows and engines](overview.md) for how Scan differs from Direct Run.

## How a Scan runs

1. **Load project settings.** `sag-config.json` sets `scan_paths` (where to search), `env_path` (where Common rules and generated rules live), and `sgconfig_path` (which native ast-grep configuration to use). The native `sgconfig.yml` points `ruleDirs` at the generated rule directory. See [JSON configuration](../configuration/config.md) for defaults and path bases.
2. **Find rules and select source files.** Put shared rules in the environment's `.rules/` and source-local rules in a `.rules/` directory beside the code. Use `--rule-yml` to select rule YAML files, `--rule-id` to select rules and annotations, and `--find` to narrow source files. See [file and rule filters](../search/filtering.md).
3. **Generate and evaluate.** Scan generates native AST rules in `.gen/` and passes them to ast-grep. Raw rules search selected file contents directly. YAML and Comment Annotations evaluate their own scopes; an `apply` directive selects an AST component. See [rule generation and reuse](#generate-edit-and-reuse-rules) and [annotations](../annotations/overview.md).
4. **Read the report.** Scan combines findings in one report. Error findings cause exit `1`. A completed Scan with only warnings, info, or hints exits `0`. Use `--json` for automation, and check stderr if the command exits `1` without producing a report. See [reports and exit codes](../reports/output.md).

## Choose rules for each engine

Scan selects an engine **per rule**, so a project can use both engines in the same run.

- An [AST rule](../rules/ast.md) defaults to `engine: ast` and puts its structural condition under `rule`.
- A [Raw rule](../rules/raw.md) sets `engine: raw` and puts `pattern` or `regex` at the top level.

See the [engine comparison](overview.md#choose-a-search-engine) for what each engine matches.

Annotations run during Scan. Their text checks use syntax-aware scopes, while `apply` selects an AST component. See [Annotations](../annotations/overview.md) for the available directives.

## Run a saved check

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

The Scan reports a Warning under `no-debug-print` and exits `0` because there are no errors. See the [rule file](../../examples/basics/ast/.rules/check.yml) and [sample walkthrough](../../examples/basics/ast/README.md) for the complete inputs and expected result.

## Missing configuration setup

The following setup flow applies without `--ignore-config`. To use built-in defaults, see [Scan with default settings](#scan-with-default-settings).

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

## Scan with default settings

Use `--ignore-config` to scan the current directory with built-in settings and CLI overrides. Common rules belong in `.sag/.rules/`, source-local rules remain in `.rules/`, and generated rules go to `.sag/.gen/`.

```console
$ sagrep --ignore-config
$ sagrep --ignore-config --gitignore=0 --separate=0
$ sagrep --ignore-config --dry-run
```

The native `sgconfig.yml` must point to the generated rules. This Scan-only option cannot be combined with `--config` or `--run`. See [configuration defaults](../configuration/config.md) for setup and option details.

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

### Run an AST rule and a Raw rule together

Append this second YAML document to `.rules/checks.yml` in `scan-demo`:

```yaml
---
id: setup-hello
engine: raw
severity: info
message: Found the hello text.
pattern: hello
```

Run the same Scan again. The report now contains one warning from the AST rule and one info finding from the Raw rule. Both match `source/sample.js`, and the Scan still exits 0. To run only the Raw rule, add `--rule-id='^setup-hello$'` to the Scan command.

## Choose between the default and explicit environment layout

The examples set `env_path: "."` so all setup files are visible together. If you omit it, the default environment directory is `.sag`: Common rules and generated output move under `.sag/.rules/` and `.sag/.gen/`. The native `sgconfig.yml` must point `ruleDirs` at the actual generated directory. For example, if `sgconfig.yml` stays at the project root, use:

```yaml
ruleDirs: [.sag/.gen]
```

Changing only `env_path` without matching `ruleDirs` can make ast-grep load a different directory from the one sagrep generated. The included [Raw sample project](../../examples/engines/raw/) demonstrates the `.sag` layout. Pick one layout initially and keep its settings together.

## Generate, edit, and reuse rules

A normal Scan loads authored YAML, validates and converts it, writes generated AST rules, and runs the enabled searches. Keep edits in authored `.rules/` files. After changing them, run normally to regenerate.

For an on-demand check, name its rule file `_sample.yml`. From your configured project directory, run `sagrep --rule-yml=sample` to select it. A plain `sagrep` skips the file unless a saved filename filter matches it. See [Run a rule file only when selected](../search/filtering.md#run-a-rule-file-only-when-selected).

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

`--find` selects candidate source files for AST, Raw, and file-scoped annotations. See [Filter Source Files and Scan Rules](../search/filtering.md) for rule selector examples and saved filter settings.
