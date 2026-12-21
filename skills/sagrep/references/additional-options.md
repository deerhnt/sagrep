# Additional Execution Options

## Scan setup and selection

For a project using built-in defaults, run `sagrep --ignore-config --json` from its root. This is
Scan-only, cannot combine with `--config` or `--run`, and never reads or creates `sag-config.json`.
Path bases and the `sgconfig.yml` requirement are in [Project
configuration](configuration.md#discovery-precedence-and-path-bases). `--dry-run`,
`--no-rules-generation`, and noninteractive runs never create files.

```sh
sagrep --config=project/ --rule-yml='^checks[.]yml$' --rule-id='^no-print$' --json
sagrep --config=project/ --rule-id=@deny --rule-id=@fire --json
sagrep --config=project/ --no-rules-generation --json
```

| Option | Use and interaction |
| --- | --- |
| `--rule-yml=PATTERN` | Scan-only regex on the YAML filename including its extension. Repeat for alternatives. |
| `--rule-id=SELECTOR` | Scan-only regex on rule IDs or an exact annotation like `@deny`. Repeat for alternatives. |
| `--no-annotations` | Scan-only effect; disables Comment Annotations while keeping YAML `dispatch` annotations active. |
| `--no-rules-generation` | Validate and reuse `.gen/` without writing. Fails if `.gen/` is missing or does not match the currently selected AST rules. Accepted but ineffective in Direct Run. |
| `--gitignore[=BOOL]` | Respect `.gitignore` (default `1`; accepts `0`/`1`, `true`/`false`, `yes`/`no`; bare flag means `1`). Native AST and Python Raw differ on explicit files, hidden paths, and `.ignore`, while `.rules/` is always excluded. |
| `--separate={0,1}` | Scan-only (rejected in Direct Run). Default `1` (or JSON `separate`): split AST matches carrying `metadata.find` into individual occurrences before `occurs` counting; `0` keeps native node units. |
| `--strictness=VALUE` | Scan-only native `ast-grep` matching strictness, forwarded to `ast-grep`; rejected in Direct Run. An unsupported value fails execution with exit `1`. |

### Rule selectors and report hints

- `--rule-yml=sample` loads YAML basenames containing `sample`, including `_sample.yml`. Files
  starting with `_` need a filename match to load. Use `--rule-yml='^sample[.]yml$'` for an exact name.
- `--rule-id=check` selects IDs containing `check`. Matching an authored multi-language AST ID
  selects all generated variants. Match a generated ID such as `^check-py$` to select one variant.
- `--rule-id=@deny` selects that annotation type from eligible YAML and source comments. Combine it
  with `--rule-yml` to select YAML directives from specific files.

Filename and ID regexes are case-sensitive by default. Repeat either flag to accept any of its
operands. When both flags are present, the ID or directive must come from the selected rule files.
Either flag replaces the saved JSON `filter` for that Scan.

JSON `filters_hint.rules` counts executable AST and Raw rules. A filename selection with only YAML
annotation findings counts zero rules. An annotation-only ID selection without a filename filter
omits the rule count. See [Find selection](find-selection.md) for source-file predicates.

## Diagnostic controls

| Option | Use and interaction |
| --- | --- |
| `--verbose[=1,2,3]` | Send diagnostics to stderr (`1` stage summary, `2` selection/match decisions, `3` internal settings and raw streams); bare `--verbose` selects `1`. CLI-only (no JSON key); the report and the exit status for findings do not change. Level `3` is for troubleshooting, not a stable format, and replaces the former `--debug`. |
| `--log-output={none,stdout,stderr,all}` | Raw native `ast-grep` streams in diagnostics; defaults to `none` at levels `1`/`2` and `all` at level `3`. Does not suppress execution errors. Raw streams are `DEBUG` records, so `--log-level` must permit `DEBUG` to show them. |
| `--log-level=LEVEL` | Minimum diagnostic log severity (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`; default `DEBUG` with `--verbose`, `WARNING` without). Setting `DEBUG` alone does not enable `--verbose` stages; does not filter report finding severities. |

```sh
sagrep --config=project/ --verbose=2 --log-output=none --json
```

JSON reports stay on stdout and diagnostics stay on stderr. Use `--verbose=3 --log-output=none` when
inspecting resolved settings without raw native output. For triage steps, see [Debug sagrep
execution](debug.md).
