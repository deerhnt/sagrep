# YAML Annotation Samples

Use the Common and Scan projects below to compare component locations. Use
[Directive patterns](#directive-patterns) to run each kind of annotation on its own.

Run from the repository's `sagrep/` directory:

```console
sagrep --config=examples/annotations/yaml/common/ --json=pretty
sagrep --config=examples/annotations/yaml/scan/ --json=pretty
```

Both commands return **5 findings across 2 files**, exit 1, with empty stderr.
Each project writes only to its own ignored `.gen/` directory.

| Variant | Component declaration | Annotation input |
| --- | --- | --- |
| [Common Path](common/sag-config.json) | `common/.rules/components.yml` | `common/source/.rules/dispatch.yml` |
| [Scan Path](scan/sag-config.json) | `scan/source/.rules/components.yml` | `scan/source/.rules/dispatch.yml` |

YAML dispatch stays in Scan rules in both projects. Common/Scan refers to the
component declaration location. Both configs disable Comment processing.
The inherited dynamic checks target `source/sample.txt`; the explicit apply
dispatch targets `source/calls.js`. Other text files are not part of this check.

The [YAML Annotation guide](../../../docs/annotations/yaml.md) explains
directive meanings, file scope, and how to reproduce the individual checks.

## Directive patterns

The [patterns project](patterns/sag-config.json) contains 25 declarations
grouped by directive. Run from the directory containing sagrep's
`pyproject.toml` with sagrep installed and ast-grep on `PATH`.

[first.js](patterns/source/first.js) and [second.js](patterns/source/second.js)
each contain one uppercase `TOKEN`. Only the first contains lowercase
`token` and a comment with another `TOKEN`. The comment is excluded from
dynamic matching. [decoy.js](patterns/source/decoy.js) contains another
matching call outside the declared file scopes.

Count conditions use distinct search terms so each finding can be traced to
one declaration through `search_hint.expression`. Counts in the tables come
from `first.js` and `second.js` together. The decoy also contains the zero-count
terms and an extra `DENY_LIMIT` to demonstrate file scope.

Run a group at a time. The filename filter loads just its YAML file. Dynamic
and message groups also name their annotation selectors.

```console
python -m sagrep --config=examples/annotations/yaml/patterns/ --rule-yml='^fire[.]yml$' --rule-id='@fire' --json=pretty
python -m sagrep --config=examples/annotations/yaml/patterns/ --rule-yml='^require[.]yml$' --rule-id='@require' --json=pretty
python -m sagrep --config=examples/annotations/yaml/patterns/ --rule-yml='^deny[.]yml$' --rule-id='@deny' --json=pretty
python -m sagrep --config=examples/annotations/yaml/patterns/ --rule-yml='^messages[.]yml$' --rule-id='@doc' --rule-id='@info' --rule-id='@warning' --rule-id='@todo' --rule-id='@error' --json=pretty
python -m sagrep --config=examples/annotations/yaml/patterns/ --rule-yml='^apply[.]yml$' --json=pretty
```

| Group | Findings | Exit |
| --- | ---: | ---: |
| Fire | 10 | 0 |
| Require | 5 | 1 |
| Deny | 8 | 1 |
| Messages | 5 | 1 |
| Apply | 3 | 0 |

Run the same project without either rule selector for all 31 findings. Run commands
separately if your shell stops on exit 1. The cases with error findings still
emit valid JSON. [Exit status and automation](../../../docs/reports/output.md#exit-status-and-automation)

### Fire

[fire.yml](patterns/source/.checks/fire.yml) shows case-sensitive literals,
two ways to write regex, repeated directives, and aggregate count conditions.

| Declaration | Expected result |
| --- | --- |
| `fire: TOKEN` | Two warning matches, one per file |
| `fire(info): '/token/i'` | Three info matches, including lowercase `token` |
| `fire(regex, 1-2, warning): '(?i)FIRE_RANGE'` | Two warning matches for `fire_range` and `FIRE_RANGE` |
| `fire(>=2, <=2, info): FIRE_EXACT` | Two info matches because both comparisons accept two matches |
| `fire(<2): FIRE_BELOW` | Zero findings from two matches |
| `fire(=0, info): FIRE_ZERO` | Zero matches in scope produce one info finding at the declaration |

### Require

[require.yml](patterns/source/.checks/require.yml) shows a satisfied requirement,
an unmet requirement, and thresholds that report when the count is too low.

| Declaration | Expected result |
| --- | --- |
| `require: TOKEN` | Zero findings because the required text is present |
| `require: ABSENT` | One error at the declaration |
| `require(<3, warning): REQUIRE_SHORT` | Two warning matches because two is below the threshold |
| `require(<2): REQUIRE_LIMIT` | Zero findings from two matches |
| `require(regex, info): '^never$'` | One info finding at the declaration because the regex has no matches |
| `require(=1, info): REQUIRE_ONE` | One info match in `second.js` because the explicit condition accepts one |

### Deny

[deny.yml](patterns/source/.checks/deny.yml) shows forbidden literals and regex,
explicit count limits, and a zero-match condition.

| Declaration | Expected result |
| --- | --- |
| `deny: TOKEN` | Two error matches |
| `deny: ABSENT` | Zero findings because the forbidden text is absent |
| `deny(warning): '/token/i'` | Three warning matches, including lowercase `token` |
| `deny(>=3): DENY_LIMIT` | Zero findings from two matches |
| `deny(=2, info): DENY_EXACT` | Two info matches |
| `deny(=0, info): DENY_ZERO` | Zero matches in scope produce one info finding at the declaration |

### Messages

[messages.yml](patterns/source/.checks/messages.yml) uses direct dispatch keys
and needs no language. Each directive emits one finding at its own declaration.

| Directive | Severity |
| --- | --- |
| `doc` | Info |
| `info` | Info |
| `warning` | Warning |
| `todo` | Warning |
| `error` | Error |

The project sets `rules_dir: .checks` so message and zero-match origins appear
as `location.kind: origin`. The Common and Scan projects use `.rules/`, whose
origins are excluded from the report.

### Apply

[apply.yml](patterns/source/.checks/apply.yml) defines two AST components and
applies them in separate scopes.

| Selector | Target | Expected result |
| --- | --- | --- |
| `pattern-emit` | `first.js` | One hint for `emit` |
| `'{apply}'` | `second.js` | Two hints, one for `emit` and one for `save` |

The `save` call in `first.js` is outside the group selector's scope. The calls
in `decoy.js` are outside both scopes.

With the test extra installed, run the checks from the sagrep project directory.
The boundary tests vary the match counts in temporary source copies and verify
the findings for each expression.

```console
python -m pytest tests/test_examples_layout.py -q -k 'yaml_annotation_pattern or yaml_annotation_count_boundaries'
```
