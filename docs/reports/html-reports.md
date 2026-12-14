# HTML Reports

[Documentation](../README.md) / Reports

`sagrep-report` converts a sagrep JSON report into a single HTML file for reviewing validation results in a browser. It accepts JSON from a saved file or standard input and writes `report.html` in the current directory by default. The command is installed with sagrep.

The report shows the overall result and counts alongside individual findings. You can filter by severity, rule, file, language, and match location, group and sort findings, inspect available source excerpts, and copy findings or locations. If the JSON includes `meta.title`, the report displays it in its header.

Conversion uses the findings and excerpts already in the JSON and works without the original source files or ast-grep. Opening the interactive report requires network access to load its browser libraries from CDNs.

Open the [generated example](example.html) in a browser to see the report and its filters. It uses the release-notes configuration shown below.

## Save a report and open it in a browser

Run from the sagrep project directory:

```console
$ sagrep --config=examples/configuration/report-metadata/ --json --output=result.json
$ sagrep-report result.json
```

Open `report.html`. The example shows one warning and uses `meta.title` from the JSON to display “Release checks” in the header.

![Release checks report showing one draft-marker warning, the severity filters, and the highlighted DRAFT marker](../assets/sagrep-html-report.png)

Configure the title in `sag-config.json` under `meta`.

You can also pipe the release-notes Scan directly into the converter:

```console
$ sagrep --config=examples/configuration/report-metadata/ --json | sagrep-report
```

The resulting `report.html` displays **Release checks** and one warning. For a pipeline without project configuration, use this Direct Run example with the AST engine:

```console
$ sagrep --ast --pattern='print($A)' examples/basics/ast/source/example.py --json | sagrep-report
```

This creates `report.html` in the working directory. The report contains one Info finding at `examples/basics/ast/source/example.py:1:1`, with the source excerpt `print("debug")`. The converter writes the file without printing a success message. To confirm the file was created, run:

```console
$ python -c 'from pathlib import Path; print(Path("report.html").is_file())'
```

```text
True
```

`[INPUT]` accepts a JSON file; omit it or use `-` to read stdin (interactive empty stdin exits `2`). Use `-o FILE` or `--output=FILE` to set the output path (option abbreviations are disabled; `--output=-` writes to stdout). Output is UTF-8 and overwrites existing files. Conversion warnings appear on stderr and in the report. Use `--title="Custom title"` to override the HTML title. `python -m sagrep_report` accepts the same arguments.

## Review a failed scan

The combined sample reports errors across several files and languages. The scan exits with status `1` because it found errors, but the JSON is still valid.

```console
$ sagrep --config=examples/combined/ --json --output=combined.json
$ sagrep-report combined.json --output=combined.html
```

In `combined.html`, enter `@deny,@require` in **Rule**, turn off **Info**, and set **Group by** to **Rule** to see the view below.

![Failed combined scan filtered to deny and require findings and grouped by rule](../assets/sagrep-html-findings.png)

## Review the findings

- Use the severity, rule, and file filters to narrow the list. Select a file in the tree to see just that file's findings.
- Open **More options** to filter by language or match location and toggle excerpts and search expressions. **No match location** includes both annotation origins and findings without a location.
- Group by file, rule, or severity, and use the copy buttons for findings, groups, or locations. The browser may require clipboard permission.

HTML generation works offline. When opened, the page loads Tailwind CSS and Alpine.js from CDNs for styling and interaction. The HTML embeds findings, paths, and any source excerpts present in the JSON. Review those contents before sharing the file.

## Exit status

| Status | Meaning |
| --- | --- |
| `0` | Conversion succeeded. Reports with failed scans can still be converted. |
| `1` | Input, report format, or output error. |
| `2` | Invalid command usage. |

A sagrep scan can exit `1` because of error findings while still writing a valid JSON report. To keep the scan and conversion statuses separate, save the report first and convert it in a separate command. See [report output and exit codes](output.md) for the scan behavior.
