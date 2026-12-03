# Path Configuration Cases

These JSON files use the same [native config](../config/sgconfig.yml) and
[Common rules](../environment/.rules/). Their paths are relative to this directory.

| File | Purpose |
| --- | --- |
| [sag-config.json](sag-config.json) | Select the target directory and an explicit source file. |
| [path samples.json](path%20samples.json) | The same settings under a filename containing a space. |
| [scan-file.json](scan-file.json) | Select a single source file rather than its directory. |

From this directory, run the following cases independently. Both exit 0 and
report one hint at `../target/src/source.js`.

```console
python -m sagrep --config "path samples.json" --rule-filter '^path-common-ast-child$' --json
python -m sagrep --config scan-file.json --rule-filter '^path-common-ast-child$' --json
```

Quote the configuration filename containing a space. The single-file case uses
a Common rule. [Compare working directories](../README.md)
