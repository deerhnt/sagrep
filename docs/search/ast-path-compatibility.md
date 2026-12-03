# AST Path Compatibility

[Documentation](../README.md) / Search

Use this guide when AST rules miss files because native paths sometimes start with `./`. The setting is `legacy_path` in `sag-config.json`.

## When to use it

| Situation | Action |
| --- | --- |
| A current ast-grep version handles your rules correctly. | Keep the default `false`. |
| An older ast-grep uses `./`-prefixed paths that do not match generated AST scopes. | Try `true` and regenerate rules. |
| Text Search or an Annotation selection is missing a file. | Check its own scope and filters; this setting does not change those selection rules. |
| A rule still misses files after enabling it. | Check the generated scopes, search roots, ignores, and rule filters; this setting only addresses path spelling. |

## What changes between normal and legacy paths?

These two strings can identify the same file:

```text
src/a.ts
./src/a.ts
```

An AST rule with `files: [src/**]` may miss the second spelling in older ast-grep behavior. The prefix is part of the string tested against the glob.

| Native path behavior | Setting to use |
| --- | --- |
| Normal: the leading `./` is removed (ast-grep 0.25.4 onward in the path reference). | Keep `"legacy_path": false`, the default. |
| Legacy: default/`.` scans can retain `./` (through ast-grep 0.25.3). Explicitly named targets can still omit it. | Use `"legacy_path": true` to add prefixed alternatives for relative scopes. |

The later change from cwd-based to project-based rule globs is already handled by sagrep's native working directory. You do not need another setting for it.

## Turn compatibility on

Add this field to your existing `sag-config.json`, keeping your other settings:

```json
{"legacy_path": true}
```

Continue writing your original rule normally:

```yaml
files: [src/**/*.js]
ignores: [src/generated/**]
```

After sagrep converts the rule's scope to the native project coordinate, it adds alternatives to the final generated YAML. For example, if the converted scopes are `src/**/*.js` and `src/generated/**`, false leaves them unchanged; true produces:

```yaml
files: [src/**/*.js, ./src/**/*.js]
ignores: [src/generated/**, ./src/generated/**]
```

The original rule file stays unchanged. The alternatives remain in one rule; they do not add another rule or another search. `ignores` gains the same alternatives so exclusions work with both path spellings.

The formatter retains the original patterns in order, adds missing alternatives, and removes duplicates. It does not remove `./` from an existing pattern to create an unprefixed alternative. Empty or absent fields stay unchanged.

| Final pattern before formatting | With `legacy_path: true` |
| --- | --- |
| `src/**` | `src/**`, `./src/**` |
| `./src/**` | `./src/**` |
| `../shared/**` | `../shared/**`, `./../shared/**` |
| `/shared/**` | `/shared/**` |

Absolute patterns gain no prefix. Drive-qualified and UNC patterns are treated according to the host platform's path rules; on Windows they gain no prefix. The formatter acts on final converted patterns, not necessarily the spelling in the authored YAML.

## Run once to refresh generated rules

From your project directory, run:

```console
$ sagrep --config=sag-config.json
```

After successful generation, you can reuse the cache:

```console
$ sagrep --config=sag-config.json --no-rules-generation
```

Repeat normal generation after changing `legacy_path`. If cached scopes differ from the selected setting, reuse asks you to regenerate and leaves the cache unchanged. Do not edit generated YAML by hand.

## Check the generated scopes

1. Check the `files` and `ignores` in the generated native YAML, not just the authored rule. The generated directory is controlled by `env_path` and `rules_gen_dir`; see [JSON Configuration](../configuration/config.md).
2. With `legacy_path: true`, check that each applicable relative scope has its `./` alternative. Check `ignores` too: an excluded file should remain excluded under either spelling.
3. If the expected rule or file is absent, use `--verbose=2` to inspect selection and check `--rule-filter`, `--find`, and gitignore settings. See [Verbose Output](../configuration/verbose.md) and [Filter Source Files and Scan Rules](filtering.md).

Dry run validates and previews the command without regenerating the YAML. A normal Scan is needed to refresh generated scopes after changing this setting.

## What stays the same?

Commands, source roots, and report paths keep their existing behavior. Public paths stay relative to the directory where you invoked sagrep. Text Search, YAML dynamic matching, and Comment processing keep their original selection rules. The flag affects final generated AST scopes, including AST components selected by YAML or Comment Apply.

The setting accepts only JSON booleans. There is no CLI switch or automatic version detection. This compatibility covers path spelling; other native features retain their own requirements.

## Check which tool version you are reading

```console
$ sagrep --version
$ sagrep -v
```

Both print sagrep's own release. To inspect the external search tool manually, use `ast-grep --version`. Its version is separate from sagrep's. The program does not use that command to select `legacy_path`.

For defaults and types, see [JSON Configuration](../configuration/config.md#compatibility-for-native-ast-paths).
