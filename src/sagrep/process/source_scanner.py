"""Scan source contents once for Text matches and Comment markers."""

from dataclasses import dataclass
from pathlib import Path
from ..diagnostics import Diagnostics

from ..annotation.comment_markers import CommentMarkerDiscovery
from ..annotation.models import DetectedMarker
from ..string_search.matching import TextMatcher
from ..string_search.models import PathSpec, PreparedSearchInputs, RuleSet, SearchMatch, SearchResult
from ..string_search.preparation import FileSelector, SearchInputBuilder
from ..shared.parallel import ParallelRunner
from ..string_search.result_assembly import SearchResultAssembler


@dataclass(frozen=True, slots=True)
class FileMatches:
    matches: list[list[SearchMatch]]
    markers: tuple[DetectedMarker, ...]


@dataclass(frozen=True, slots=True)
class SourceScanResults:
    """Keep ordered source paths and separate Text/Comment result routes."""

    source_paths: tuple[Path, ...] = ()
    string_results: tuple[tuple[SearchResult, ...], ...] = ()
    marker_groups: tuple[tuple[DetectedMarker, ...], ...] = ()


class SourceScanner:
    """Execute the shared source-content phase through existing processing owners.

    Input preparation owns file/rule association; the scanner shares each read
    between pure text matching and marker discovery, then collects their routes.
    Routing, AST generation, dynamic evaluation, and output remain outside it.
    """

    def __init__(
        self, base_path: Path, source_roots: tuple[Path, ...],
        excluded_paths: tuple[Path, ...], *, discover_comments: bool = True,
        discovery: CommentMarkerDiscovery | None = None, matcher: TextMatcher | None = None,
        runner: ParallelRunner | None = None, input_builder: SearchInputBuilder | None = None,
        file_selector: FileSelector | None = None, result_assembler: SearchResultAssembler | None = None,
        use_gitignore: bool = True,
        diagnostics: Diagnostics | None = None,
        selected_paths: tuple[Path, ...] | None = None,
    ) -> None:
        self._base_path = base_path
        self._source_roots = source_roots
        self._excluded_paths = excluded_paths
        self._use_gitignore = use_gitignore
        self._diagnostics = diagnostics
        self._discovery = (
            discovery if discovery is not None else CommentMarkerDiscovery()
        ) if discover_comments else None
        self._matcher = matcher if matcher is not None else TextMatcher()
        self._parallel = runner if runner is not None else ParallelRunner(3)
        self._file_selector = file_selector if file_selector is not None else FileSelector(
            diagnostics=diagnostics,
            allowed_paths=frozenset(selected_paths) if selected_paths is not None else None,
            preserve_rule_aliases=True,
        )
        self._input_builder = (
            input_builder if input_builder is not None else SearchInputBuilder(file_selector=self._file_selector)
        )
        self._result_assembler = result_assembler if result_assembler is not None else SearchResultAssembler()

    def scan(self, path_specs: list[PathSpec]) -> SourceScanResults:
        """Read each selected file once and return ordered text matches and markers."""
        inputs = self._prepare_jobs(path_specs)
        per_file = self._parallel.map_files(inputs.work, self._scan_file)
        string_results = self._result_assembler.assemble(
            path_specs, inputs.slot_count,
            [(rules, result.matches) for (_path, rules), result in zip(inputs.work, per_file, strict=True)],
        )
        if self._diagnostics is not None:
            self._diagnostics.log_stage("source_processing", files_read=len(inputs.work), text_matches=sum(len(result.matches) for group in string_results for result in group), comment_markers=sum(len(result.markers) for result in per_file))
        return SourceScanResults(
            tuple(Path(path) for path, _rules in inputs.work),
            string_results, tuple(result.markers for result in per_file),
        )

    def _prepare_jobs(self, path_specs: list[PathSpec]) -> PreparedSearchInputs:
        """Share the Scan inventory between explicit Text scopes and Comment discovery."""
        has_explicit_scopes = any(spec.rules and spec.native_scope for spec in path_specs)
        needs_inventory = self._discovery is not None or has_explicit_scopes
        inventory = self._file_selector.select_roots(self._source_roots, self._excluded_paths) if needs_inventory else []
        scope_options = {"scan_inventory": inventory} if has_explicit_scopes else {}
        inputs = self._input_builder.prepare(
            path_specs, self._base_path, self._use_gitignore, **scope_options,
        )
        if self._discovery is None:
            return inputs
        marker_paths: list[str] = []
        for path in inventory:
            if self._discovery.supports_file(Path(path)):
                marker_paths.append(path)
            elif self._diagnostics is not None:
                self._diagnostics.log_detail("comment_selection", f"excluded reason=unsupported_comment_extension path={self._diagnostics.format_path(Path(path))}")
        if self._diagnostics is not None:
            self._diagnostics.log_stage("comment_selection", candidates=len(marker_paths))
        return self._input_builder.include_files(inputs, marker_paths)

    def _scan_file(self, path: str, rules: RuleSet) -> FileMatches:
        """Share one original-byte read; marker-only jobs need no text decoding."""
        source_path = Path(path)
        source = source_path.read_bytes()
        matches = self._matcher.search(
            source.decode("utf-8", errors="surrogateescape"), path, rules.patterns,
        ) if rules.patterns else []
        markers = self._discovery.discover_bytes(source_path, source) if self._discovery is not None else ()
        return FileMatches(matches, markers)
