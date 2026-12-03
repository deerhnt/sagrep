# Metavariable Rule

Run `sagrep --config examples/rules/metavariables/ --json`
from the project root. The [rule](.rules/meta/meta_var.yaml) captures a PHP
variable and checks its later use in [the input](source/meta/test.php). The scan
reports one warning and exits 0 (PASSED).
