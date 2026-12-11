# Search Strings and Files from Python

[Documentation](../README.md) / Python raw search

This optional guide is for using the module inside a Python program. For the usual command-line workflow, start with [Getting Started](../getting-started.md) or [Direct Run](../workflows/run.md). To lint source code with sagrep from Python, see [Run sagrep from Python](runner.md).

Use `sagrep.raw_search` from Python to find literal raw or regular expressions in a string or in files. It returns Python result objects; it does not run the sagrep CLI, ast-grep, YAML rules, or annotations.

## Install and run the sample

Use Python 3.10 or later. Install sagrep from the checkout to use the source version required by this sample. Then run it from the sagrep project directory:

```console
$ python examples/extends/raw_search/raw_search.py
```

The [sample program](../../examples/extends/raw_search/raw_search.py) searches an in-memory string and the files in [examples/extends/raw_search/data](../../examples/extends/raw_search/data/). It runs from any working directory after installation; file paths are resolved relative to the script. No ast-grep executable is required. It reads the sample files but does not modify them.

The first section searches `Needle\nneedle\n` with a case-sensitive literal, a case-insensitive regex, and a condition with no matches. The second searches the five included text files using a literal and a regex. One file has no matches. Each condition has its own result, even when it has no matches.

Expected output:

```text
In-memory search
literal: 1 match(es)
  memory.txt:1:1: Needle
regex: 2 match(es)
  memory.txt:1:1: Needle
  memory.txt:2:1: needle
missing: 0 match(es)

File search
literal: 1 match(es)
  first.txt:1:1: Needle
regex: 5 match(es)
  first.txt:1:12: token
  fourth.txt:1:5: token
  second.txt:1:1: token
  second.txt:1:7: TOKEN
  third.txt:1:12: TOKEN
```

## Search an in-memory string

```python
from sagrep.raw_search import SearchRule, RawSearcher

rules = [
    SearchRule("Needle", rule_id="literal"),
    SearchRule("needle", is_regex=True, ignore_case=True, rule_id="regex"),
]
results = RawSearcher().search_text("Needle\nneedle\n", "example.txt", rules)

for result in results:
    print(result.rule.rule_id, len(result.matches))
```

`search_text()` returns one `SearchResult` per rule, in rule order. The `source_path` argument is a label for returned matches; no file is read and no gitignore rules are applied. This example prints `literal 1` and `regex 2`.

```mermaid
flowchart LR
    TEXT["In-memory text and source label"] --> SEARCH["search_text()"]
    RULES["SearchRule list"] --> SEARCH
    SEARCH --> RESULTS["One SearchResult per rule"]
    RESULTS --> MATCHES["Zero or more matches per result"]
```

## Search files

```python
from pathlib import Path
from sagrep.raw_search import PathSpec, SearchRule, RawSearcher

rules = (SearchRule("Needle", rule_id="literal"),)
specs = [PathSpec(path_globs=("*.txt",), rules=rules)]
groups = RawSearcher().search(specs, base_path=Path("examples/extends/raw_search/data"))

for result in groups[0]:
    for match in result.matches:
        print(match.source_path, match.line_number, match.column_number, match.matched_text)
```

Run this example from the repository root. `search()` returns one tuple for each `PathSpec`, containing one `SearchResult` per rule. Thus `groups[0][0]` is the result of the first rule in the first path specification. An unmatched rule still has a result with an empty `matches` tuple. A PathSpec without rules returns an empty inner tuple; an empty PathSpec list returns `()`.

```mermaid
flowchart LR
    INPUT["PathSpecs and base path"] --> FILES["Select files"]
    FILES --> SEARCH["Read and search with workers"]
    SEARCH --> RESULTS["Results grouped by PathSpec and rule"]
```

Relative glob patterns use `base_path` or the current directory when omitted. Globs support `*`, `**`, `?`, and character classes. Pass a sequence such as `("*.txt",)`, not a single string. Files are read as UTF-8 with `surrogateescape`; read errors and invalid base directories propagate. Results are ordered by normalized file path, then position in the file.

File searches apply `.gitignore` by default, including for explicit file paths. Construct `RawSearcher(use_gitignore=False)` to include ignored files. Global Git excludes and `.git/info/exclude` are not used by this option.

## Concurrent file searches

`search()` can read and search different selected files concurrently using worker threads. Set `max_workers` when creating the searcher:

```python
from pathlib import Path
from sagrep.raw_search import PathSpec, SearchRule, RawSearcher

rules = (SearchRule("Needle", rule_id="literal"),)
specs = [PathSpec(path_globs=("*.txt",), rules=rules)]
searcher = RawSearcher(max_workers=4)
groups = searcher.search(specs, base_path=Path("examples/extends/raw_search/data"))
print(len(groups[0][0].matches))  # 1
```

Run this example from the repository root. The default is three workers; `max_workers=1` runs files sequentially. `None` selects an automatic limit of `min(32, (os.cpu_count() or 1) + 4)`. Other values must be positive integers. The number of workers used cannot exceed the number of selected files; fewer than two file jobs run without worker threads.

Each selected file is read once per `search()` call, even if multiple rules or `PathSpec` objects select it. Results retain normalized path and match-position order regardless of worker completion order, and read errors propagate to the caller. `search_text()` works on the supplied string and does not use this file-worker pool. Parallel execution does not guarantee a speedup.

## Rules and results

`SearchRule(search_value, is_regex=False, ignore_case=False, regex_flags="", rule_id=None)` describes one condition. Literal values match literally; regex values use the Python `regex` package. `regex_flags` accepts `i`, `m`, and `s` for case, multiline anchors, and dot-all (duplicate flag letters are normalized); `ignore_case=True` also enables case-insensitive matching. Empty search values and unsupported flag letters raise `ValueError`. `rule_id` is an optional label and does not change matching.

Each `SearchResult` has `rule` and `matches`. Each `SearchMatch` provides:

| Field | Meaning |
| --- | --- |
| `matched_text` | Matched string. |
| `source_path` | File path or the label supplied to `search_text()`. |
| `line_number`, `column_number` | One-based Unicode character position. |
| `start_byte`, `end_byte` | Zero-based, half-open UTF-8 byte range (can differ from character columns with CRLF or multibyte text). |
| `lines` | Source lines covering the match. |

`SearchResults` is an optional flat collection of `SearchResult` objects. Its `find_by_rule_id()` and `find_by_rule()` return the first matching group or `None`; `count_results()`, `count_matches()`, and `exists()` summarize it. It is not the return type of `search()`.

For checkout setup and verification commands, see the [testing guide](../../tests/TESTING.md).
