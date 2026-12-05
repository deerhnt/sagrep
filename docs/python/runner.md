# Run sagrep from Python

[Documentation](../README.md) / Python runner

Use `SagrepRunner` to lint source code from Python and work with the report as a dictionary. The runner uses the same rule and annotation workflow as the CLI. To search strings or files independently, use [Python string search](string-search.md).

## Run a configured scan

Run this example from the repository root after [installing sagrep](../getting-started.md#install). It copies the included Text rule example to a temporary directory so rule generation can write there.

```python
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory

from sagrep import ConfigLoader, SagrepRunner

with TemporaryDirectory() as directory:
    example = Path(directory) / "text"
    copytree("examples/basics/text", example)
    loader = ConfigLoader()
    config = loader.load(str(example))
    env = loader.initialize(config, working_path=example)

    runner = SagrepRunner(config, env)
    print(runner.get_command())
    report = runner.run()
    print(report["summary"]["findings"])
```

`get_command()` returns a preview without running the rules. `run()` returns one finding for the example's TODO. See [Report fields](../reports/output.md) for the result structure.

```mermaid
flowchart LR
    PROJECT["Scan project"] --> LOAD["ConfigLoader.load()"]
    LOAD --> CONFIG["Config"]
    CONFIG --> INIT["ConfigLoader.initialize()"]
    INIT --> ENV["Environment"]
    CONFIG --> RUNNER["SagrepRunner"]
    ENV --> RUNNER
    RUNNER --> PREVIEW["get_command(): command preview"]
    RUNNER --> RUN["run(): execute scan"]
    RUN --> REPORT["Report dictionary"]
```

## Public API

| Method | Role |
| --- | --- |
| `SagrepRunner(config, env, extra_args=None, ...)` | Create a runner from `Config` and `Env`. Optional keyword arguments inject collaborators (`diagnostics`, `rule_loader`, `report_builder`, etc.). |
| `runner.get_command() -> str` | Return the Scan command preview without executing it. |
| `runner.run() -> Report` | Run the configured Scan and return a `Report` dictionary. |

Use `ConfigLoader().load(...)` and `loader.initialize(...)` to load settings. Library loading never prompts interactively or creates missing files.
