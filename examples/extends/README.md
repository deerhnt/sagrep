# Extension Examples

Each project runs independently from the sagrep repository root. Scan requires
ast-grep. Findings with error severity cause exit status 1.

| Project | Extension | What to check |
| --- | --- | --- |
| [occurs](occurs/) | `occurs` | Two matching calls exercise `gte`, `lte`, ranges, `or`, rejected counts, and `eq: 0`. Nine findings. |
| [languages](languages/) | `languages` | One rule searches JavaScript and Python comments. Two findings, one per file. |
| [file-extensions](file-extensions/) | `file_extensions` | The Text rule matches `sample.txt`; `sample.js` is excluded. One finding. |
| [files](files/) | `files` | `included.js` matches; `excluded.js` is outside the rule's file selection. One finding. |

```console
sagrep --config examples/extends/occurs/ --json
sagrep --config examples/extends/languages/ --json
sagrep --config examples/extends/file-extensions/ --json
sagrep --config examples/extends/files/ --json
```

All four commands report errors and exit 1. Each project generates its own
native rules in `.gen/`; run the command once before using `--no-rules-generation`.

To verify the `occurs` thresholds, run the boundary tests from the sagrep
project directory with the test extra installed. They vary the number of
`emit` and `missing` calls in a temporary copy and check findings by rule ID.

```console
python -m pytest tests/test_examples_layout.py -q -k occurs_example_count_boundaries
```

The [combined project](../combined/) retains representative extension rules
alongside its other features. For Base inheritance, dispatch, and component
examples, see [Rules](../rules/) and [Annotations](../annotations/).

## Python String Search

The [String Search sample](string_search/) uses the Python module to search
an in-memory string and five files. It runs without ast-grep.

```console
python examples/extends/string_search/string_search.py
```

## JSON field selection

The `occurs` project also provides two alternate settings files:

```console
sagrep --config examples/extends/occurs/json-no-hints.json --json=pretty
sagrep --config examples/extends/occurs/json-no-content.json --json=pretty
```

The first omits `search_hint` and `found_hint`; the second omits `matched_text`
and `source_excerpt`. Other finding fields remain present. The same rules,
finding counts, and exit status apply; these switches do not change text output.
