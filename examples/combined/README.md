# Combined Project

From the `sagrep` project directory with ast-grep installed, generate the
native rules with the first command. Run the second separately to reuse them.

```console
sagrep --config examples/combined/ --json
sagrep --config examples/combined/ --no-rules-generation --json
```

Both scans produce a valid JSON report with 88 findings in 20 files and exit 1
because the sample includes error findings. After editing rules, run the first
command again to regenerate `.sag/.gen/`. Authored rules are
under [.sag/.rules](.sag/.rules/) and inputs are under [code](code/). The
`languages-comment` and `test-extends-extensions` rules use comments in several
languages; `match_sample.yml` checks the [PHP class](code/annotations/exists.php).
For focused extension cases, see [Extension Examples](../extends/).
