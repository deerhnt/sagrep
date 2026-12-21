# JSON Configuration

[Documentation](../README.md) / Configuration

Use this reference to look up `sag-config.json` keys, defaults, and relative path bases. For a complete project you can create and run, start with [Scan Setup](../workflows/scan.md). For command-line switches, use [CLI Options](cli.md).

## Paths and settings

Ordinary JSON-backed Scan uses two setup files:

| File | Role | Minimal example |
| --- | --- | --- |
| `sag-config.json` | sagrep's source roots, rule environment, and report limits. | `{"env_path":".","scan_paths":["source"]}` |
| `sgconfig.yml` | ast-grep's native project settings, pointing to generated rules. | `ruleDirs: [.gen]` |

With `--ignore-config`, JSON is optional and never loaded or created. Scan uses cwd as its source root, `.sag` as its environment, and cwd's `sgconfig.yml` as native config. Native YAML remains required, normally with `ruleDirs: [.sag/.gen]`; missing YAML can still be created after terminal confirmation. Explicit CLI overrides apply; other settings retain defaults. The flag is Scan-only and cannot be combined with `--config`. See [defaults-only Scan](../workflows/scan.md#scan-with-default-settings).

The settings file is not a place to paste an AST `rule` or an Annotation `dispatch`. Write those in `.yml` rule files. See the complete [three-language setup](../rules/ast.md#1-prepare-a-project).

Relative `--config` paths start at the current working directory. A directory checks `sag-config.json`, then `.sag/sag-config.json`. JSON paths are relative to the settings file. Direct CLI targets and `--output` are relative to the invocation directory. Direct targets take precedence over configured `scan_paths`; without either, Direct Run searches the current directory. CLI targets are literal paths, not glob patterns.

Without `--ignore-config`, CLI Scan checks only these default JSON locations or an explicit filename; it never discovers JSON/YAML recursively. Existing `sgconfig_path` references remain authoritative. Without JSON, YAML defaults to `sgconfig.yml` beside the proposed JSON. Missing selected files trigger a terminal confirmation before layout inference; approval permits creation. Library loading and Direct Run do not prompt or create configuration.

If no source roots can be inferred, setup uses the selected directory as the default scan target (`scan_paths: ["."]`), so an empty directory can be initialized. See [Missing configuration setup](../workflows/scan.md#missing-configuration-setup).

For example, [the AST sample settings](../../examples/engines/ast/sag-config.json) select `source` as the target and the settings directory as `env_path`. Its Common rules are in `.rules/`, and Scan creates `.gen/`. A first Scan generates rules; `--no-rules-generation` subsequently checks and reuses them. Stale native rules must be regenerated.

For the simple layout where both setup files and `env_path: "."` are at the project root, use these path bases:

| Value | Relative to |
| --- | --- |
| CLI `--config`, direct target paths, `--output` | The directory where the command runs. |
| JSON `scan_paths`, `env_path`, `sgconfig_path` | The directory containing `sag-config.json`. |
| Common AST/Raw rule `files` | The native `sgconfig.yml` directory. |
| Scan rule / dispatch local `files`, such as `./sample.js` | The owning Scan source root. |
| Native `ruleDirs` | The native `sgconfig.yml` directory. |

Thus `source/.rules/checks.yml` can use `files: [./sample.js]` to select `source/sample.js`, while a Common `.rules/checks.yml` uses `files: [source/sample.js]`. Keep the settings together initially; when separating their locations, use [path examples](../../examples/configuration/paths/) to check the resolved scope rather than assuming paths follow the shell's current directory.

| JSON key | Default | Purpose |
| --- | --- | --- |
| `env_path` | `.sag` | Common rule and generated-output base. |
| `sgconfig_path` | `sgconfig.yml` | Native project configuration. |
| `rules_dir` | `.rules` | Rule directory name. |
| `rules_gen_dir` | `.gen` | Generated rule directory name. |
| `append_rules_paths` | `[]` | Additional rule directories. |
| `scan_paths` | `[]` | Search roots. |
| `filter` | `null` | [Saved rule selection expression](../search/filtering.md#save-a-rule-filter-in-json). Either `--rule-yml` or `--rule-id` replaces this value for that Scan. |
| `find_opts` | `null` | Ordered find predicates in all modes; null disables selection, empty list/object enables it. |
| `find_bin_path` | `null` | Find executable path; null uses `PATH`. |
| `ast_grep_bin_path` | `null` | ast-grep executable path; null uses `PATH`. |
| `no_rules_gen` | `false` | Validate and reuse generated rules. |
| `no_annotations` | `false` | Disable Comment Annotation. |
| `use_gitignore` | `true` | Enable gitignore filtering. |
| `separate` | `true` | Separate Scan AST results before counting. |
| `legacy_path` | `false` | Add `./` alternatives to generated AST path scopes (Scan only). |
| `output_text_max` | `255` | Maximum matched-text characters; nonpositive disables truncation. |
| `meta` | `{}` | Optional `title` string for reports. |
| `output_lines_max` | `255` | Maximum excerpt characters, despite the key name; nonpositive disables truncation. |
| `output_excerpt_lines_max` | `5` | Positive integer limiting text excerpt source lines; omission marker excluded. No CLI option; JSON excerpt shortening is unchanged. |
| `json_output` | All fields `true` | Boolean switches for the report field `filters_hint` and the finding fields `search_hint`, `found_hint`, `matched_text`, and `source_excerpt`. False omits the field. Missing switches default to true. |
| `color` | `false` | Color FAILED (red), PASSED (green), Error (red), Warning (bright yellow), Info (cyan), and source code excerpts (gray) in text output. Must be a JSON boolean. `--color` enables coloring. |

Defaults are applied first, then JSON, then explicit CLI overrides. Use JSON booleans and integers. Executable paths must be nonempty strings or null. Relative executable paths resolve from the JSON directory; invalid explicit paths fail without falling back to `PATH`. Dry run does not resolve or execute them.

For example, a typical project `sag-config.json` combining source roots, report metadata, and JSON field controls:

```json
{
  "env_path": ".",
  "sgconfig_path": "sgconfig.yml",
  "scan_paths": ["source"],
  "use_gitignore": true,
  "meta": {
    "title": "Release checks"
  },
  "json_output": {
    "search_hint": false,
    "found_hint": false
  },
  "color": false
}
```

`meta.title` must be a string. A blank title is omitted from reports. See the runnable [report metadata example](../../examples/configuration/report-metadata/README.md). `json_output` must be an object containing only the listed boolean keys. It affects neither text reports nor the underlying findings.

Direct Run consumes only `scan_paths`, `find_opts`, `find_bin_path`, `ast_grep_bin_path`, `use_gitignore`, `output_text_max`, `output_lines_max`, `output_excerpt_lines_max`, `json_output`, `color`, and `meta`. Other keys are ignored. See [Rule Filters and Counts](../rules/filters-and-counts.md) for filters, counts, and file selection.

## ast-grep executable

Set `ast_grep_bin_path` in `sag-config.json` to select an executable. For example,
select `ast-grep` from a `tools` directory beside the configuration file.

```json
{"ast_grep_bin_path": "tools/ast-grep"}
```

Absolute paths are also accepted. An omitted or `null` value uses `PATH`. If
an explicit path cannot be found or run, sagrep reports an error.

## Compatibility for native AST paths

For a step-by-step explanation with before/after YAML, read [AST Path Compatibility](../search/ast-path-compatibility.md).

Here, legacy means the leading-`./` walked-path behavior found in ast-grep through 0.25.3. Default/`.` scans can include the prefix while explicitly named targets can omit it. Later versions remove this prefix.

Use the default `"legacy_path": false` unless native path spelling requires compatibility. Set the JSON boolean to `true` to support both `src/a.ts` and `./src/a.ts` spellings. This adds alternatives to generated AST scopes:

```json
{"legacy_path": true}
```

```yaml
files: [src/**, ./src/**]
ignores: [src/generated/**, ./src/generated/**]
```

One rule contains both alternatives. Commands, search roots, Raw/dynamic selection, and public report paths stay unchanged. No executable version is queried. Absolute patterns gain no prefix; drive-qualified and UNC patterns follow the host platform's path rules. Missing or empty fields retain their existing meaning. Only actual JSON booleans are accepted for this Scan setting; null, numbers, and strings are rejected. Direct Run ignores it. There is no CLI override.

After changing this flag, run Scan once without `--no-rules-generation` to regenerate scoped native rules before reusing their cache. Reuse never rewrites incompatible cached rules automatically.
