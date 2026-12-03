# Configuration Path Bases

Run from the `sagrep` project directory with ast-grep installed:

```console
sagrep --config examples/configuration/paths/settings/sag-config.json --json
```

With only the included rules, the sample reports 108 findings in six files and
exits 1. To try an absolute scope, copy this example and add a Common rule under
`environment/.rules/` with an absolute `files` entry for `target/src/source.js`
and a `call_expression` check. The full scan then reports one additional finding.
The [settings](settings/),
[native config](config/), [Common rules](environment/.rules/), and [sources](target/)
are deliberately separate. The rule scopes also exercise nested paths and a
filename containing spaces, Unicode, and brackets.

To verify the path bases, run this command from the `sagrep` project directory.

```console
python -m sagrep --config examples/configuration/paths/settings/ --rule-filter '^path-common-ast-child$' --json
```

Then run from `examples/configuration/paths/settings/`.

```console
python -m sagrep --config . --rule-filter '^path-common-ast-child$' --json
```

Both runs exit 0 and report one hint for the same file. The path ends in
`examples/configuration/paths/target/src/source.js` in the first report and
appears as `../target/src/source.js` in the second. [Other settings](settings/README.md)
