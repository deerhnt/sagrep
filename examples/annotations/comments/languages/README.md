# Comment Annotations Across Languages

From the `sagrep` project directory with ast-grep installed:

```console
sagrep --config examples/annotations/comments/languages/ --json
```

The project reports 278 findings in nine files and exits 1. The [source files](code/)
show Comment directives in multiple languages, and [components](.sag/.rules/components.yml)
provide structural checks selected by `@apply`. Generate rules with a normal
Scan before using `--no-rules-generation`.
