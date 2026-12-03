# Rule Locations

From the `sagrep` project directory with ast-grep installed:

```console
sagrep --config examples/configuration/rule-locations/ --json
```

The project reports seven findings in six files and exits 1. Compare Common
[.sag/.rules](.sag/.rules/) with the source-local
[code/comment/.rules](code/comment/.rules/). Its JSON settings disable Comment
Annotation processing; the source files remain inputs to ordinary rules.
The source-local rule matches one comment in each of the six language samples;
the Common JavaScript rule also matches the `"normal"` string.
