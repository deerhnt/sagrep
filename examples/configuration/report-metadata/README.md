# Report Metadata

The [configuration](sag-config.json) sets `meta.title` so readers
can identify the report. A small Text rule produces one warning.

Run from the sagrep project root:

```console
sagrep --config examples/configuration/report-metadata/
sagrep --config examples/configuration/report-metadata/ --json=pretty
```

The text report starts with:

```text
Release checks

Result: PASSED (0 errors, 1 warning)
```

The JSON report contains the title under `meta`:

```json
{
  "meta": {
    "title": "Release checks"
  }
}
```

Omit the title or set it to `""` to skip it in both formats.
