# Additional Execution Options

## Scan setup and selection

For a project using built-in defaults, run `sagrep --ignore-config --json` from its root. This is
Scan-only, cannot combine with `--config` or `--run`, and never reads or creates `sag-config.json`.
Path bases and the `sgconfig.yml` requirement are in [Project
configuration](configuration.md#discovery-precedence-and-path-bases). `--dry-run`,
`--no-rules-generation`, and noninteractive runs never create files.

```sh
sagrep --config=project/ --rule-filter='file:^checks\.yml$;^no-print$' --json
sagrep --config=project/ --rule-filter='@deny;@fire' --json
sagrep --config=project/ --no-rules-generation --json
```

| Option | Use and interaction |
| --- | --- |
| `--rule-filter=EXPR` | Scan-only selector; replaces JSON `filter` (repeating keeps the last flag; `--rule-filter=''` clears a saved filter). See syntax rules below. |
| `--no-annotations` | Scan-only effect; disables Comment Annotations while keeping YAML `dispatch` annotations active. |
| `--no-rules-generation` | Validate and reuse `.gen/` without writing. Fails if `.gen/` is missing or does not match the currently selected AST rules (including any active `--rule-filter`). Accepted but ineffective in Direct Run. |
| `--gitignore[=BOOL]` | Respect `.gitignore` (default `1`; accepts `0`/`1`, `true`/`false`, `yes`/`no`; bare flag means `1`). Native AST and Python Text differ on explicit files, hidden paths, and `.ignore`, while `.rules/` is always excluded. |
| `--separate={0,1}` | Scan-only (rejected in Direct Run). Default `1` (or JSON `separate`): split AST matches carrying `metadata.find` into individual occurrences before `occurs` counting; `0` keeps native node units. |
| `--strictness=VALUE` | Scan-only native `ast-grep` matching strictness, forwarded to `ast-grep`; rejected in Direct Run. An unsupported value fails execution with exit `1`. |

### `--rule-filter` syntax and report hints

Split alternatives with `;` or `,` (split happens **before** regex parsing, and `{` / `}` are
reserved for filename wrappers, so avoid `{N}` regex quantifiers and `,` inside patterns):

- **Rule ID regex (`REGEX`):** Case-sensitive Python regex searched anywhere in rule IDs (`^id$` for
  exact match). Matching an authored multi-language AST ID selects all generated language variants
  (such as `-js` and `-py`); matching a suffixed ID selects only that variant.
- **Rule filename regex (`file:REGEX` or `{REGEX}`):** Case-sensitive regex on rule-file basenames
  including `.yml`/`.yaml`, applied before YAML loading (restricts YAML `dispatch` files as well,
  not Comment annotations).
- **Annotation selector (`@name`):** Exact directive name (such as `@deny` or `@todo`), not regex.

Alternatives within a category use OR; when both filename and ID selectors are present, rules must
match both. Rule filename/ID filters exclude standalone annotation findings unless `@name` is also
specified, and add `filters_hint.rules` (prepared AST/Text rule count, not finding count) to JSON
reports. `@name`-only filters omit AST/Text rules and omit `filters_hint.rules`.

For source-file predicates, see [Find selection](find-selection.md). For JSON equivalents, see
[Project configuration](configuration.md).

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
