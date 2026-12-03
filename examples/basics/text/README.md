# Basic Text Rule

Run `sagrep --config examples/basics/text/ --json` from the
project root. The rule in [.rules/check.yml](.rules/check.yml) searches for
`TODO` in [source/example.txt](source/example.txt), producing one warning.
The report is PASSED and the command exits 0.
