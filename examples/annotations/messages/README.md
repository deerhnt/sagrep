# Message Annotation Samples

Run from the `sagrep` project directory (the directory containing `pyproject.toml`)
with sagrep installed and ast-grep on `PATH`.

```console
sagrep --config examples/annotations/messages/ --json=pretty
sagrep --config examples/annotations/messages/ --no-annotations --json
sagrep --config examples/annotations/messages/ --verbose=2 --log-output none --json
```

The default and verbose searches return **105 findings in 21 files**, exit 1.
Disabling Comment Annotation leaves **0 findings**, exit 0. The five YAML
messages originate under `.rules` and are excluded before report counts.

[source](source/) has samples for all 20 registered languages, plus SCSS. Each
contains five real Comment directives: `doc` and `info` emit info, `warning` and `todo` emit
warning, and `error` emits error severity. The YAML
[dispatch](source/.rules/messages.yml) declares the same five kinds without a
language setting. The empty Common [.rules directory](.rules/) is retained by
`.gitkeep`; this project demonstrates messages without ordinary AST rules.

Messages do not search or evaluate counts. Each declaration emits once at its
origin, with null rule ID/language/search hint and empty matched text/excerpt.
The `annotation` field records the directive name. These reports exit 1 because
they include errors; informational-only reports are PASSED/exit 0. See the
[Annotation guide](../../../docs/annotations/overview.md#output-a-message).

Verified on Windows with Python 3.11.0 and ast-grep 0.42.1 on 2026-11-05.
