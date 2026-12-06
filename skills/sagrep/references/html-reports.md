# HTML Reports
 
Convert JSON output from Scan or Direct Run into an interactive HTML report with `sagrep-report`.
 
## Pipe
 
Run from the directory containing `project/` and its existing configuration:
 
```sh
sagrep --config=project/ --json | sagrep-report
sagrep --run --pattern='print($A)' example.py --json | sagrep-report
```
 
The second command uses the `example.py` from the main skill. Keep stdout free for the JSON and
leave stderr separate from the pipe. Do not pipe `--dry-run` output (a command preview, not JSON) or
`--write` output (the JSON goes to the file, not stdout).
 
## Keep the scan exit status
 
A Scan with error findings can emit valid JSON and exit `1`, and the pipeline returns the
converter's status. When both statuses matter, save the JSON first and convert it separately:
 
```sh
sagrep --config=project/ --json --write=result.json; echo "scan exit: $?"
sagrep-report result.json
```
 
The parent directory of `--write` must already exist.
 
## Options and output
 
- `--title=TEXT` overrides the report title. With a configured `meta.title`, the heading is
  `sagrep report: <title>`; the default heading is `sagrep report`.
- Default output is `report.html` in the current directory. Use `--output=FILE` for a different path
  or `--output=-` for stdout.
- Use `python -m sagrep_report` if the `sagrep-report` launcher is unavailable.
 
Open the HTML file to filter or group findings, inspect source excerpts, and copy locations. The
report embeds only the source excerpts present in the JSON, so `json_output` settings that omit
`source_excerpt` leave them out of the report. The interactive view loads Tailwind CSS and Alpine.js
from CDNs, so the browser needs access to them.
 