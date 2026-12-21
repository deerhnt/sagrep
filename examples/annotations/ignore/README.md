# Comment `@ignore` Example

Demonstrates file-level lint suppression with `@ignore ALL` and partial rule disabling (`@ignore rule-id1, rule-id2`).

Run from the `sagrep` project directory:

```console
sagrep --config=examples/annotations/ignore/
sagrep --config=examples/annotations/ignore/ --no-annotations
```

## Expected results

- **Default Scan (`exit 1`, 3 findings in 2 files):**
  - `source/ignore_all.py` (`# @ignore ALL`): **0 findings** (AST, Raw, and Comment Annotations all suppressed).
  - `source/ignore_partial.py` (`# @ignore no-debug-print, no-todo-marker`): **1 finding** (`no-eval` only).
  - `source/active.py` (no `@ignore`): **2 findings** (`no-debug-print` and `no-todo-marker`).
- **With `--no-annotations` (`exit 1`, 8 findings in 3 files):**
  - Comment Annotations including `@ignore` are disabled, so all AST and Raw findings in `ignore_all.py` and `ignore_partial.py` are reported.
