# Raw Rules

Run from the `sagrep` project directory with ast-grep installed for Scan:

```console
sagrep --config examples/engines/raw/ --json
```

The sample reports 87 findings in six files and exits 1. [search.yml](.sag/.rules/search.yml),
[regex.yml](.sag/.rules/regex.yml), and [occurs.yml](.sag/.rules/occurs.yml)
check the [source files](source/). The generated directory is `.sag/.gen/`.
The [child rules](source/child/.rules/child.yml) omit `files` and add ten findings
in two files under `source/child`. Use `--rule-filter 'child.+'` to see those alone.
For extended Python `regex` features and fuzzy matching (`i`/`d`/`s`/`e`), see
[Extended Raw Regex](../raw-extended/README.md).
Direct Raw can also search text without ast-grep; see the
[Direct Run guide](../../../docs/workflows/run.md).
