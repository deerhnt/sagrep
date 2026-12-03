# Basic AST Rule

Run `sagrep --config examples/basics/ast/ --json` from the
project root. The rule in [.rules/check.yml](.rules/check.yml) matches the
`print` call in [source/example.py](source/example.py), producing one
warning. The report is PASSED and the command exits 0.
