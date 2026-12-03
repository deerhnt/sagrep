# HTML Reports

Pipe JSON from a Scan directly into the converter. Run from the
directory containing `project/` and its existing configuration.

```sh
sagrep --config=project/ --json | sagrep-report
```

Direct Run works with the same pipeline. This example uses the `example.py`
from the main skill.

```sh
sagrep --run=text --run-pattern=Needle example.py --json | sagrep-report
```

Keep stdout available for JSON on the Scan side. `--write` sends the JSON to a
file, and `--dry-run` produces a command preview. Leave stderr separate from
the pipe. A Scan with error findings can emit valid JSON and exit `1`.
The converter returns its own status. If both exit codes matter, capture them
using the shell's pipeline support or save the JSON and convert it separately.

```sh
sagrep-report result.json
```

`--title` overrides the report title. With a configured `meta.title`, the
heading uses `sagrep report: <title>`. The default heading is `sagrep report`.
Use `python -m sagrep_report` if the launcher is unavailable. The default
output is `report.html` in the current directory. Use `--output=FILE` for a
different path or `--output=-` for stdout.

Open the HTML file to filter or group findings, inspect source excerpts, and
copy locations. The report embeds the source excerpts present in the JSON.
The browser loads Tailwind CSS and Alpine.js from CDNs for its interactive view.
