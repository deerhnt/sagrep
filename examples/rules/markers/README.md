# Custom Markers

Run `sagrep --config examples/rules/markers/ --json`
from the project root. The rules in [.rules](.rules/) find documentation and
scope markers in [source](source/). The scan reports 19 findings in five files
and exits 0 (PASSED, info/hint-only). These markers are matched by AST rules,
not sagrep Annotations; hint is retained separately from info.
