# Comment Annotation Samples

Run from the repository's `sagrep/` directory:

```console
sagrep --config=examples/annotations/comments/common/ --json=pretty
sagrep --config=examples/annotations/comments/scan/ --json=pretty
```

Common returns **8 findings** (2 errors, 5 warnings, 1 info), FAILED/exit 1.
Scan returns **5 warning/info findings**, PASSED/exit 0. Both have empty stderr.
Each project writes only to its own ignored `.gen/` directory.

| Variant | Component declaration | Annotation input |
| --- | --- | --- |
| [Common Path](common/sag-config.json) | `common/.rules/components.yml` | `common/source/sample.js` comments |
| [Scan Path](scan/sag-config.json) | `scan/source/.rules/components.yml` | `scan/source/sample.js` comments |
| [File Ignore](../ignore/sag-config.json) | `../ignore/.rules/checks.yml` | `../ignore/source/*.py` (`@ignore ALL` and partial rule IDs) |

The sources demonstrate `@fire`, `@require`, `@deny`, and `@apply`.
Both samples include class-scoped checks. Common also demonstrates three
method-scoped checks; [languages](languages/) provides further examples.
Add `--no-annotations` to either command for **0 findings, exit 0**.

The [languages](languages/) example exercises Comment directives and `@apply`
components across multiple languages:

```console
sagrep --config=examples/annotations/comments/languages/ --json
sagrep --config=examples/annotations/comments/languages/ --rule-id=annotation-marker-javascript
```

The filtered command reports only the selected rule's findings. To select
Comment directives instead, use a directive name such as `--rule-id=@fire`.

The [Comment Annotation guide](../../../docs/annotations/comments.md) explains
directive meanings, method scope, and how to reproduce the individual checks.

## Count conditions

The [occurs project](occurs/sag-config.json) groups the examples by directive in
[fire.js](occurs/source/fire.js), [require.js](occurs/source/require.js), and
[deny.js](occurs/source/deny.js). Each condition has its own search expression
and is evaluated within its method. The unannotated `outside()` methods contain
matches excluded from the annotated methods' counts. The comment inside
`fireZero()` is also excluded.

Run from the `sagrep` project directory with sagrep and ast-grep installed.

```console
python -m sagrep --config=examples/annotations/comments/occurs/
python -m sagrep --config=examples/annotations/comments/occurs/ --json=pretty
python -m sagrep --config=examples/annotations/comments/occurs/ --rule-id='@deny'
```

The full example reports **19 findings in three files** and exits 1 because it
contains six error findings. The `@deny` filter reports nine findings and
also exits 1. Run the commands separately if your shell stops on exit 1.

| Method | Declaration | Matches in scope | Findings |
| --- | --- | ---: | --- |
| `atLeast` | `@fire(>=2): FIRE_AT_LEAST` | 2 | Two matches |
| `rangeRegex` | `@fire(1-2, info): /fire_range/i` | 2 | Two matches across both letter cases |
| `below` | `@fire(<2): FIRE_BELOW` | 2 | None |
| `fireZero` | `@fire(=0, info): FIRE_ZERO` | 0 | One finding at the comment |
| `tooFew` | `@require(<2, warning): REQUIRE_SHORT` | 1 | One match |
| `requireZero` | `@require(=0): REQUIRE_ZERO` | 0 | One finding at the comment |
| `requireLimit` | `@require(<2): REQUIRE_LIMIT` | 2 | None |
| `different` | `@require(!=2, info): REQUIRE_DIFFERENT` | 3 | Three matches |
| `five` | `@deny(=5): DENY_FIVE` | 5 | Five matches numbered `(1/5)` through `(5/5)` |
| `denyLimit` | `@deny(>=3): DENY_LIMIT` | 2 | None |
| `denyZero` | `@deny(=0, info): DENY_ZERO` | 0 | One finding at the comment |
| `bounds` | `@deny(>=2, <=3, info): DENY_BOUNDS` | 3 | Three matches numbered `(1/3)` through `(3/3)` |

Explicit conditions specify when to report. For example, `@require(<2)` reports
when the count falls below two. JSON exposes the condition, total, and match
position under `found_hint.occurs`. An accepted zero count points to the comment
and has a total of zero.

With the test extra installed, run the checks below. The boundary tests change
input counts in temporary copies and verify which conditions start or stop reporting.

```console
python -m pytest tests/test_examples_layout.py -q -k 'comment_annotation_count_example or comment_annotation_example_count_boundaries'
```
