from dataclasses import dataclass, field
import glob
import os
from pathlib import Path
import stat

import regex

from .gitignore import GitIgnoreMatcher
from .matching import RuleCompiler
from .native_scope import ScopePatternCompiler
from .models import PathSpec, PreparedSearchInputs, RuleCatalog, RuleSet
from ..diagnostics import Diagnostics
from ..shared.module import PathResolver


@dataclass(slots=True)
class ExpansionCache:
    """Per-call memo so each glob, file and directory is examined once."""

    globs: dict[str, list[tuple[str, str]]] = field(default_factory=dict)  # pattern -> (key, path)
    native_scopes: dict[str, dict[str, str]] = field(default_factory=dict)
    files: dict[str, tuple[str, str] | None] = field(default_factory=dict)  # matched -> entry or not a file
    real_dirs: dict[str, str] = field(default_factory=dict)  # directory -> its real path


class FileSelector:
    """Expand PathSpec globs into files, each paired with the PathSpecs that selected them."""

    def __init__(
        self, *, diagnostics: Diagnostics | None = None, allowed_paths: frozenset[Path] | None = None,
        preserve_rule_aliases: bool = False,
    ) -> None:
        self._diagnostics = diagnostics
        self._allowed_paths = allowed_paths
        self._preserve_rule_aliases = preserve_rule_aliases
        self._scope_compiler = ScopePatternCompiler()

    def select(
        self, path_specs: list[PathSpec], base_path: Path | None, use_gitignore: bool = True,
        *, scan_inventory: list[str] | None = None,
    ) -> list[tuple[str, tuple[int, ...]]]:
        """Return (file, PathSpec indexes) pairs ordered by normalized path.

        A PathSpec without rules selects nothing, so its globs are never expanded. Each glob
        string is expanded once, and each matched path is examined once for the whole call,
        however many PathSpecs select it.
        Gitignore filtering uses one call-local cache unless explicitly disabled.
        """
        resolved_base = self._resolve_base_path(base_path)
        cache = ExpansionCache()
        files: dict[str, tuple[str, list[int]]] = {}
        base_validated = False
        native_candidates: list[tuple[str, bytes, bool]] | None = None

        for spec_index, spec in enumerate(path_specs):
            if not spec.rules:
                continue
            if not base_validated and any(not Path(pattern).is_absolute() for pattern in spec.path_globs):
                self._validate_base_path(resolved_base)
                base_validated = True

            if spec.native_scope and scan_inventory is not None:
                if native_candidates is None:
                    native_candidates = self._native_candidates(scan_inventory, resolved_base)
                matches = self._native_files(spec.path_globs, native_candidates, resolved_base, cache)
            else:
                matches = self._glob_files(spec.path_globs, resolved_base, cache)
            for key, path in matches.items():
                entry = files.get(key)
                if entry is None:
                    files[key] = (path, [spec_index])
                else:
                    entry[1].append(spec_index)

        matcher = GitIgnoreMatcher() if use_gitignore else None
        selected: list[tuple[str, tuple[int, ...]]] = []
        for key in sorted(files):
            path, indexes = files[key]
            if self._allowed_paths is not None and Path(path) not in self._allowed_paths:
                if self._diagnostics is not None:
                    self._diagnostics.log_detail("source_selection", f"excluded reason=find path={self._diagnostics.format_path(Path(path))}")
                continue
            ignored = matcher is not None and matcher.is_ignored(path)
            if self._diagnostics is not None:
                self._diagnostics.log_detail("source_selection", f"{'excluded reason=gitignore' if ignored else 'selected'} path={self._diagnostics.format_path(Path(path))}")
            if not ignored:
                selected.append((path, tuple(indexes)))
        if self._diagnostics is not None:
            self._diagnostics.log_stage("source_selection", candidates=len(files), selected=len(selected), excluded=len(files) - len(selected))
        return selected

    def _native_candidates(self, inventory: list[str], base: Path) -> list[tuple[str, bytes, bool]]:
        """Render Scan paths in the sgconfig coordinate and identify hidden components."""
        candidates: list[tuple[str, bytes, bool]] = []
        for path in inventory:
            try:
                relative = os.path.relpath(path, base)
            except ValueError:
                relative = path  # Windows paths on another drive stay absolute.
            candidates.append((path, os.fsencode(relative.replace(os.sep, "/")), self._has_hidden_component(relative)))
        return candidates

    def _native_files(
        self, patterns: tuple[str, ...], candidates: list[tuple[str, bytes, bool]],
        base: Path, cache: ExpansionCache,
    ) -> dict[str, str]:
        """Associate files with explicit scopes, sharing each pattern's selection."""
        matches: dict[str, str] = {}
        for pattern in patterns:
            if pattern not in cache.native_scopes:
                compiled = self._scope_compiler.compile(pattern)
                # Text keeps its existing dot-path selection rules alongside native wildcard matching.
                explicit_hidden = (
                    self._glob_files((pattern,), base, cache)
                    if self._has_hidden_component(pattern)
                    else {}
                )
                cache.native_scopes[pattern] = {
                    self._normalize_path_key(path): path
                    for path, relative, hidden in candidates
                    if compiled.fullmatch(relative)
                    and (not hidden or self._normalize_path_key(path) in explicit_hidden)
                }
            matches.update(cache.native_scopes[pattern])
        return matches

    def _has_hidden_component(self, path: str) -> bool:
        """Detect dot-prefixed names while allowing parent path segments."""
        return any(part.startswith(".") and part != ".." for part in Path(path).parts)

    def select_files(self, path_globs: tuple[str, ...], base_path: Path | None) -> list[str]:
        """Return the real paths of files matching `path_globs`, ordered by normalized path.

        Unlike `select`, no PathSpec or rule is required. Used to build the marker discovery inventory.
        """
        resolved_base = self._resolve_base_path(base_path)
        if any(not Path(glob_pattern).is_absolute() for glob_pattern in path_globs):
            self._validate_base_path(resolved_base)
        selected = self._glob_files(path_globs, resolved_base, ExpansionCache())
        return [selected[key] for key in sorted(selected)]

    def filter_targets(
        self, targets: tuple[Path, ...], source_roots: tuple[Path, ...],
        excluded_paths: tuple[Path, ...] = (),
    ) -> tuple[Path, ...]:
        """Retain real targets under configured roots, excluding generated paths."""
        roots = tuple((root.resolve(), root.is_dir()) for root in source_roots)
        excluded = tuple(path.resolve() for path in excluded_paths)
        selected: dict[Path, None] = {}
        for target in dict.fromkeys(targets):
            source = target.resolve()
            if any(source == path or source.is_relative_to(path) for path in excluded):
                if self._diagnostics is not None:
                    self._diagnostics.log_detail("source_selection", f"excluded reason=generated_path path={self._diagnostics.format_path(source)}")
                continue
            if any(source == root or (directory and source.is_relative_to(root)) for root, directory in roots):
                path = (
                    PathResolver.preserve_rule_directory(target.absolute(), source)
                    if self._preserve_rule_aliases else source
                )
                selected.setdefault(path, None)
            elif self._diagnostics is not None:
                self._diagnostics.log_detail("source_selection", f"excluded reason=outside_scan_roots path={self._diagnostics.format_path(source)}")
        return tuple(selected)

    def select_roots(
        self, source_roots: tuple[Path, ...], excluded_paths: tuple[Path, ...] = (),
    ) -> list[str]:
        """Enumerate source roots without rules, deduplicating real files and pruning exclusions."""
        if self._allowed_paths is not None:
            source_roots = self.filter_targets(tuple(self._allowed_paths), source_roots, excluded_paths)
        excluded = tuple(self._normalize_path_key(os.path.realpath(path)) for path in excluded_paths)
        selected: dict[str, str] = {}
        real_dirs: dict[str, str] = {}
        visited_dirs: set[str] = set()
        for root in source_roots:
            if self._is_excluded(str(root), excluded):
                continue
            if root.is_file():
                self._add_root_file(str(root), selected, real_dirs)
                continue
            for directory, directories, filenames in os.walk(root, onerror=self._raise_walk_error):
                key = self._normalize_path_key(os.path.realpath(directory))
                if key in visited_dirs:
                    directories.clear()
                    continue
                visited_dirs.add(key)
                directories[:] = [
                    name for name in directories
                    if not self._is_excluded(os.path.join(directory, name), excluded)
                ]
                for name in filenames:
                    self._add_root_file(os.path.join(directory, name), selected, real_dirs)
        return [selected[key] for key in sorted(selected)]

    def _is_excluded(self, path: str, excluded: tuple[str, ...]) -> bool:
        key = self._normalize_path_key(os.path.realpath(path))
        result = any(key == root or key.startswith(root + os.sep) for root in excluded)
        if result and self._diagnostics is not None:
            self._diagnostics.log_detail("source_selection", f"excluded reason=generated_path path={self._diagnostics.format_path(Path(path))}")
        return result

    def _add_root_file(
        self, path: str, selected: dict[str, str], real_dirs: dict[str, str],
    ) -> None:
        entry = self._file_entry(path, real_dirs)
        if entry is not None:
            key, real_path = entry
            selected.setdefault(key, real_path)

    def _raise_walk_error(self, error: OSError) -> None:
        """Propagate unreadable source-root errors rather than returning an incomplete inventory."""
        raise error

    def _glob_files(self, path_globs: tuple[str, ...], base_path: Path, cache: ExpansionCache) -> dict[str, str]:
        """Return {key: path} for files matching any glob, each recorded once."""
        selected: dict[str, str] = {}
        for glob_pattern in path_globs:
            resolved_pattern = self._absolute_pattern(glob_pattern, base_path)
            for key, path in self._expand_glob(resolved_pattern, cache):
                selected.setdefault(key, path)
        return selected

    def _absolute_pattern(self, glob_pattern: str, base_path: Path) -> str:
        pattern_path = Path(glob_pattern)
        return str(pattern_path if pattern_path.is_absolute() else base_path / pattern_path)

    def _expand_glob(self, resolved_pattern: str, cache: ExpansionCache) -> list[tuple[str, str]]:
        entries = cache.globs.get(resolved_pattern)
        if entries is None:
            entries = cache.globs[resolved_pattern] = self._collect_files(resolved_pattern, cache)
        return entries

    def _collect_files(self, resolved_pattern: str, cache: ExpansionCache) -> list[tuple[str, str]]:
        entries: list[tuple[str, str]] = []
        for matched in glob.glob(resolved_pattern, recursive=True):
            if matched in cache.files:
                entry = cache.files[matched]
            else:
                entry = cache.files[matched] = self._file_entry(matched, cache.real_dirs)
            if entry is not None:
                entries.append(entry)
        return entries

    def _file_entry(self, matched: str, real_dirs: dict[str, str]) -> tuple[str, str] | None:
        """Return (key, real path) when `matched` is a file, using one lstat for ordinary files.

        A regular file's real path is its directory's real path plus its name, so the
        directory is resolved once and reused instead of walking every path component per file.
        """
        try:
            mode = os.lstat(matched).st_mode
        except OSError:
            return None

        if stat.S_ISREG(mode):
            real_path = self._join_real_directory(matched, real_dirs)
        elif stat.S_ISLNK(mode) and os.path.isfile(matched):
            real_path = os.path.realpath(matched)  # symlinks may point anywhere
        else:
            return None
        if self._preserve_rule_aliases and matched != real_path:
            real_path = str(PathResolver.preserve_rule_directory(Path(matched).absolute(), Path(real_path)))
        return self._normalize_path_key(real_path), real_path

    def _join_real_directory(self, matched: str, real_dirs: dict[str, str]) -> str:
        directory, name = os.path.split(matched)
        real_dir = real_dirs.get(directory)
        if real_dir is None:
            real_dir = real_dirs[directory] = os.path.realpath(directory)
        return os.path.join(real_dir, name)

    def _resolve_base_path(self, base_path: Path | None) -> Path:
        selected_base = Path.cwd() if base_path is None else base_path
        if not selected_base.is_absolute():
            selected_base = Path.cwd() / selected_base
        return selected_base.resolve()

    def _validate_base_path(self, base_path: Path) -> None:
        if not base_path.exists():
            raise FileNotFoundError(f"base_path does not exist: {base_path}")
        if not base_path.is_dir():
            raise NotADirectoryError(f"base_path is not a directory: {base_path}")

    def _normalize_path_key(self, path: str) -> str:
        return os.path.normcase(os.path.normpath(path))


class SearchInputBuilder:
    """Share equivalent rules and RuleSets so no work or object is duplicated per file."""

    def __init__(
        self, compiler: RuleCompiler | None = None, *, file_selector: FileSelector | None = None,
    ) -> None:
        self._compiler = compiler if compiler is not None else RuleCompiler()
        self._file_selector = file_selector if file_selector is not None else FileSelector()

    def prepare(
        self, path_specs: list[PathSpec], base_path: Path | None, use_gitignore: bool = True,
        *, scan_inventory: list[str] | None = None,
    ) -> PreparedSearchInputs:
        """Compile conditions before selecting files and associating their work slots."""
        catalog = self.compile_rules(path_specs)
        if scan_inventory is None:
            selected = self._file_selector.select(path_specs, base_path, use_gitignore)
        else:
            selected = self._file_selector.select(path_specs, base_path, use_gitignore, scan_inventory=scan_inventory)
        return self.build(catalog, selected)

    def include_files(self, inputs: PreparedSearchInputs, additional_paths: list[str]) -> PreparedSearchInputs:
        """Add selected real files as empty-condition jobs, preserving existing rule slots."""
        if not additional_paths:
            return inputs
        work = {os.path.normcase(path): (path, rules) for path, rules in inputs.work}
        empty_rules = RuleSet((), (), ())
        for path in additional_paths:
            work.setdefault(os.path.normcase(path), (path, empty_rules))
        return PreparedSearchInputs([work[key] for key in sorted(work)], inputs.slot_count)

    def compile_rules(self, path_specs: list[PathSpec]) -> RuleCatalog:
        """Compile each distinct rule once and lay out one result slot per (PathSpec, rule)."""
        patterns: list[regex.Pattern[str]] = []
        pattern_ids: dict[tuple[bool, str, bool, bool, bool], int] = {}
        spec_slot_starts: list[int] = []
        spec_pattern_ids: list[tuple[int, ...]] = []
        slot_count = 0

        for spec in path_specs:
            spec_slot_starts.append(slot_count)
            spec_ids: list[int] = []
            for rule in spec.rules:
                key = self._compiler.rule_key(rule)
                pattern_id = pattern_ids.get(key)
                if pattern_id is None:
                    pattern_id = pattern_ids[key] = len(patterns)
                    patterns.append(self._compiler.compile_rule(rule))
                spec_ids.append(pattern_id)
            spec_pattern_ids.append(tuple(spec_ids))
            slot_count += len(spec.rules)

        return RuleCatalog(tuple(patterns), tuple(spec_slot_starts), tuple(spec_pattern_ids), slot_count)

    def build(self, catalog: RuleCatalog, selected_files: list[tuple[str, tuple[int, ...]]]) -> PreparedSearchInputs:
        """Pair each file with the RuleSet of its PathSpec combination, creating one per combination."""
        rule_sets: dict[tuple[int, ...], RuleSet] = {}
        work: list[tuple[str, RuleSet]] = []
        for path, spec_indices in selected_files:
            rule_set = rule_sets.get(spec_indices)
            if rule_set is None:
                rule_set = rule_sets[spec_indices] = self._build_rule_set(catalog, spec_indices)
            work.append((path, rule_set))
        return PreparedSearchInputs(work, catalog.slot_count)

    def _build_rule_set(self, catalog: RuleCatalog, spec_indices: tuple[int, ...]) -> RuleSet:
        slots: list[int] = []
        slot_positions: list[int] = []
        patterns: list["regex.Pattern[str]"] = []
        positions_by_id: dict[int, int] = {}  # catalog pattern id -> index in `patterns`

        for spec_index in spec_indices:
            first_slot = catalog.spec_slot_starts[spec_index]
            for offset, pattern_id in enumerate(catalog.spec_pattern_ids[spec_index]):
                position = positions_by_id.get(pattern_id)
                if position is None:
                    position = positions_by_id[pattern_id] = len(patterns)
                    patterns.append(catalog.patterns[pattern_id])
                slots.append(first_slot + offset)
                slot_positions.append(position)

        return RuleSet(tuple(slots), tuple(patterns), tuple(slot_positions))
