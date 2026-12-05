# Basic YAML Annotation

Run `sagrep --config examples/basics/yaml/ --json` from the
project root. The dispatch in [source/.rules/check.yml](source/.rules/check.yml)
flags the forbidden text `return 1` in [source/example.py](source/example.py).
The report points to the match in the Python file. The command exits 1.
