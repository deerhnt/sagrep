"""Search an in-memory string and sample files with the public Python API.

From the repository root:
    python -m pip install -e .
    python examples/extends/string_search/string_search.py

After installation, the script also works from another working directory:
    python /path/to/sagrep/examples/extends/string_search/string_search.py
"""

from pathlib import Path

from sagrep.string_search import PathSpec, SearchRule, StringSearcher


def main() -> None:
    searcher = StringSearcher()

    print("In-memory search")
    text_rules = [
        SearchRule("Needle", rule_id="literal"),
        SearchRule("needle", is_regex=True, ignore_case=True, rule_id="regex"),
        SearchRule("missing", rule_id="missing"),
    ]
    for result in searcher.search_text("Needle\nneedle\n", "memory.txt", text_rules):
        print(f"{result.rule.rule_id}: {len(result.matches)} match(es)")
        for match in result.matches:
            print(f"  {match.source_path}:{match.line_number}:{match.column_number}: {match.matched_text}")

    print("\nFile search")
    sample_dir = Path(__file__).resolve().parent / "data"
    file_rules = (
        SearchRule("Needle", rule_id="literal"),
        SearchRule(r"\btoken\b", is_regex=True, ignore_case=True, rule_id="regex"),
    )
    specs = [PathSpec(path_globs=("*.txt",), rules=file_rules)]
    for group in searcher.search(specs, base_path=sample_dir):
        for result in group:
            print(f"{result.rule.rule_id}: {len(result.matches)} match(es)")
            for match in result.matches:
                name = Path(match.source_path).name
                print(f"  {name}:{match.line_number}:{match.column_number}: {match.matched_text}")


if __name__ == "__main__":
    main()
