# Find Selection
 
Use repeatable `--find` options (or JSON `find_opts`) to select candidate source files in Scan and
Direct Run (both Run AST mode and Run Text mode):
 
```sh
sagrep --config=project/ --find='name=*.py' --find='path=*/src/*' --json
sagrep --run --pattern='print($A)' --find='name=*.py' --find=not --find='name=*.generated.py' project/ --json
sagrep --run=text --pattern=Needle --find='name=*.py' project/ --json
```
 
Quote values containing globs, regexes, or spaces so the shell does not expand or split them
(including Zsh by default).
 
## Supported predicates
 
Predicates are evaluated in order and combined with **AND**:
 
| Predicate | Syntax and behavior |
| --- | --- |
| `name=GLOB` | Match file basename (`name=*.py`). Bare `name` is an error; `name=` matches no files. |
| `path=GLOB` | Match full path as seen by GNU `find`, including the search-root prefix (`path=*/src/*`). Bare `path` is an error; `path=` matches no files. |
| `regex=EXPR`, `iregex=EXPR` | GNU `find` regex (Emacs flavor by default, for example `\(py\|js\)`) matched against the **entire** path (`regex=.*[.]py`), case-sensitive or case-insensitive. |
| `mtime=N\|-N\|+N`, `mmin=N\|-N\|+N` | Completed 24-hour periods or minutes: `N` exact, `-N` fewer than `N`, `+N` more than `N`. |
| `newermt=TIME` | Modified strictly after `TIME` (for example `2026-01-01` or `'2026-01-01 09:00:00'`). |
| `size=N[UNIT]` | File size with GNU `find` units: `c` bytes, `k` KiB, `M` MiB, `G` GiB; no unit counts 512-byte blocks. `N` exact, `-N` smaller, `+N` larger (`size=0c`, `size=+1024c`, `size=-5k`). |
| `not` | Negate **only** the immediately following predicate; a trailing `not` is an error. |
 
When `path=` or `regex=` unexpectedly matches zero files, run `--dry-run` first to inspect the exact
search root passed to `find`.
 
## Execution and report counts
 
- **Pipeline:** `find` runs once per invocation. Scan shares the selected files across AST, Text,
  and file-scoped annotations while still discovering rule YAML from the original Scan roots. Scan
  and Run AST mode pass selected files to `ast-grep` via `xargs` batches; Run Text mode searches
  in-process without `xargs` or `ast-grep`.
- **Empty selection:** Search engines are skipped cleanly (`0` findings).
- **Failures:** Any nonzero `find` exit, stderr output, or malformed NUL-delimited stdout fails
  execution (exit `1`).
- **Report hints:** Active `find` selection adds `filters_hint.files` in JSON (and
  `Filtered: N files` in text), counting selected files outside `.rules/` (including `0`). Matches
  inside `.rules/` remain excluded from findings and counts.
 
## Configuration and executables
 
- **JSON settings:** Repeated CLI `--find` replaces JSON `find_opts` for that run (`null` disables
  `find`; `[]` or `{}` enables it without extra predicates). See [Project
  configuration](configuration.md) for `find_opts` and executable path resolution.
- **Requirements:** GNU `find` is required, plus GNU `xargs` for Scan and Run AST mode.
- **Windows:** `System32\find.exe` fails with `FIND: Parameter format not correct`. Set
  `find_bin_path` in `sag-config.json` (or `PATH`) to GNU `find` (such as Git's `usr/bin/find.exe`).
- **Dry-run:** `--dry-run` shows configured executable paths without verifying or running them. For
  Run Text mode, `find-command => sagrep --run text ...` describes the in-process sequence rather than
  a runnable shell pipeline.
 