from pathlib import Path

from ..shared.parallel import ParallelRunner
from .matching import RuleCompiler, TextMatcher
from .models import PathSpec, RuleSet, SearchMatch, SearchResult, SearchRule
from .preparation import SearchInputBuilder
from .result_assembly import SearchResultAssembler


class StringSearcher:
    """Search normalized conditions in files or caller-supplied text.

    Default collaborators retain only configuration and are reused across calls.
    Callers can supply alternatives at the same processing boundaries.
    """

    def __init__(
        self, max_workers: int | None = 3, use_gitignore: bool = True, *,
        compiler: RuleCompiler | None = None, input_builder: SearchInputBuilder | None = None,
        matcher: TextMatcher | None = None, runner: ParallelRunner | None = None,
        result_assembler: SearchResultAssembler | None = None,
    ) -> None:
        self._use_gitignore = use_gitignore
        self._compiler = compiler if compiler is not None else RuleCompiler()
        self._input_builder = input_builder if input_builder is not None else SearchInputBuilder(self._compiler)
        self._matcher = matcher if matcher is not None else TextMatcher()
        self._runner = runner if runner is not None else ParallelRunner(max_workers)
        self._result_assembler = result_assembler if result_assembler is not None else SearchResultAssembler()

    def search(
        self, path_specs: list[PathSpec], base_path: Path | None = None
    ) -> tuple[tuple[SearchResult, ...], ...]:
        """Search each PathSpec's files; `results[i][j]` is rule `j` of PathSpec `i`.

        Every file is read once, however many PathSpecs and rules select it.
        Gitignore rules filter files unless use_gitignore is disabled.
        Path and read errors propagate.
        """
        if not path_specs:
            return ()

        inputs = self._input_builder.prepare(path_specs, base_path, self._use_gitignore)
        per_file = self._runner.map_files(inputs.work, self._search_file)
        return self._result_assembler.assemble(path_specs, inputs.slot_count, per_file)

    def search_text(self, text: str, source_path: str, rules: list[SearchRule]) -> tuple[SearchResult, ...]:
        """Match conditions and report positions relative to the supplied text."""
        patterns = tuple(self._compiler.compile_rule(rule) for rule in rules)
        matches_by_rule = self._matcher.search(text, source_path, patterns)
        return tuple(SearchResult(rule, tuple(matches)) for rule, matches in zip(rules, matches_by_rule, strict=True))

    def _search_file(self, path: str, rule_set: RuleSet) -> tuple[RuleSet, list[list[SearchMatch]]]:
        """Read one file once and run every pattern of its RuleSet."""
        text = self._read_text(path)
        return rule_set, self._matcher.search(text, path, rule_set.patterns)

    def _read_text(self, path: str) -> str:
        with open(path, "rb", buffering=0) as handle:  # unbuffered: one read, no BufferedReader
            data = handle.read()
        return data.decode("utf-8", errors="surrogateescape")
