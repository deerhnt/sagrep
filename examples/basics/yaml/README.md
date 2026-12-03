# Basic YAML Annotation

Run `sagrep --config examples/basics/yaml/ --json` from the
project root. The dispatch in [source/.checks/check.yml](source/.checks/check.yml)
checks [source/example.py](source/example.py) for `validate`. Its absence
produces one error at the YAML directive. The command exits 1.

This sample sets `rules_dir` to `.checks` so the directive can appear in the
report with its declaration location.
