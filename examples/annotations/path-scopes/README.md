# Annotation Path Scopes

Run from the `sagrep` project directory (the directory containing `pyproject.toml`).
Install the checkout with `python -m pip install -e .` and confirm that
`ast-grep --version` works. [Installation guide](../../../docs/getting-started.md#install)

Run each case separately so a shell's stop-on-error setting does not skip the
next case. Scan generates native rules in `environment/.gen/`.

```console
python -m sagrep --config examples/annotations/path-scopes/settings/yaml.json --json
python -m sagrep --config examples/annotations/path-scopes/settings/comment.json --json
python -m sagrep --config examples/annotations/path-scopes/settings/comment-space.json --json
```

| Settings | JSON `result` | `summary.findings` | `summary.files` | Exit |
| --- | --- | ---: | ---: | ---: |
| `yaml.json` | `passed` | 9 | 2 | 0 |
| `comment.json` | `failed` | 3 | 1 | 1 |
| `comment-space.json` | `failed` | 3 | 1 | 1 |

Both Comment cases intentionally produce an error finding and a valid JSON
report. An execution error also exits 1. Check stderr for its diagnostic.
[Exit status](../../../docs/reports/output.md#exit-status-and-automation)

YAML finding paths end in `target/src/source.js` and `target/other/source.js`.
Both Comment cases report all three findings at
`comment-source/space dir/café[1].js`. The adjacent `decoy.js` has no directives
and stays out of the report. `comment-space.json` starts at the directory with
a space in its name. [Settings](settings/README.md)

To check the report path base, change to `examples/annotations/path-scopes/settings/`
and run `python -m sagrep --config yaml.json --json`. Expect the same counts
with finding paths starting at `../target/`.

For an automated check, install the test extra with
`python -m pip install -e ".[test]"` and run from the `sagrep` project directory.

```console
python -m pytest tests/test_examples_layout.py -q -k path_scopes
```
