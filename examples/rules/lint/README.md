# Language Checks

Run `sagrep --config examples/rules/lint/ --json`
from the project root. The rules in [.rules](.rules/) check the corresponding
HTML, JavaScript, PHP, and Python examples in [source/errors](source/errors/).
The scan reports 45 findings in six files and exits 1.
