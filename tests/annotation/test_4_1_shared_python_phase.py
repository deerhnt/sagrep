"""Verify one shared source-file phase before AST execution.

Run: python -m pytest tests/annotation/test_4_1_shared_python_phase.py -q
Select cases: python -m pytest tests/annotation/test_4_1_shared_python_phase.py -q -k annotations
"""

from collections import Counter
from collections.abc import Callable
import json
from pathlib import Path
import subprocess
from threading import Barrier, current_thread

import pytest
import regex

from sagrep.annotation import CommentMarkerDiscovery, DetectedMarker
from sagrep.config_rule.config_loader import ConfigLoader
from tests.annotation.support import ObservedRunner
from sagrep.string_search import SearchMatch, SearchRule
from sagrep.string_search.matching import RuleCompiler, TextMatcher
from sagrep.string_search.preparation import FileSelector


def _runner(
    root: Path, yaml_text: str = "", source_roots: tuple[Path, ...] | None = None, **options: bool,
) -> ObservedRunner:
    """Write a real scan configuration and initialize its runner."""
    source_root = root / "source"
    source_root.mkdir(exist_ok=True)
    (root / ".rules").mkdir(exist_ok=True)
    if yaml_text:
        (root / ".rules" / "rules.yml").write_text(yaml_text, encoding="utf-8")
    (root / "sgconfig.yml").write_text("ruleDirs: [.gen]\n", encoding="utf-8")
    settings = root / "settings.json"
    settings.write_text(json.dumps({
        "env_path": str(root), "sgconfig_path": "sgconfig.yml",
        "scan_paths": [str(path) for path in source_roots] if source_roots is not None else (
            [str(source_root), str(source_root / "a.js")]
            if (source_root / "a.js").exists() else [str(source_root)]
        ),
        **options,
    }), encoding="utf-8")
    loader = ConfigLoader()
    config = loader.load(str(settings))
    return ObservedRunner(config, loader.initialize(config, working_path=root))


def _string_rule(rule_id: str, pattern: str, files: str = "source/*.js") -> str:
    return f"---\nid: {rule_id}\nengine: text\nfiles: ['{files}']\npattern: '{pattern}'\n"


def _execute_empty(
    runner: ObservedRunner, monkeypatch: pytest.MonkeyPatch,
    before_ast: Callable[[], None] | None = None,
) -> None:
    """Replace native command execution, retaining all preparation and file work."""
    def execute() -> subprocess.CompletedProcess[str]:
        assert runner.inputs.sources.source_paths
        if before_ast is not None:
            before_ast()
        return subprocess.CompletedProcess([], 0, "[]", "")
    monkeypatch.setattr(runner._command, "execute", execute)


def test_shared_phase_reads_once_for_overlapping_string_rules_and_marker_inventory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source_root = tmp_path / "source"
    source_root.mkdir()
    source = source_root / "a.js"
    data = "// café @fire: needle\r\n".encode() + b"const x = 'needle';\r\n"
    source.write_bytes(data)
    runner = _runner(tmp_path, _string_rule("first", "needle") + _string_rule("second", "needle", "source/a.js"))
    inventories: list[list[str]] = []
    select_roots = FileSelector.select_roots

    def record_inventory(selector, roots, excluded_paths=()):
        paths = select_roots(selector, roots, excluded_paths)
        inventories.append(paths)
        return paths

    monkeypatch.setattr(FileSelector, "select_roots", record_inventory)
    reads: Counter[str] = Counter()
    original = Path.read_bytes
    def read(path: Path) -> bytes:
        if path == source:
            reads[str(path)] += 1
        return original(path)
    monkeypatch.setattr(Path, "read_bytes", read)
    _execute_empty(
        runner, monkeypatch,
        before_ast=lambda: monkeypatch.setattr(Path, "read_bytes", original),
    )

    output = runner.run()

    phase = runner.inputs.sources
    assert phase.source_paths == (source.resolve(),)
    assert reads[str(source)] == 1
    assert inventories == [[str(source.resolve())]]
    assert [[len(group.matches) for group in spec] for spec in phase.string_results] == [[2], [2]]
    assert phase.marker_groups[0][0].detected_text.encode() == data[:data.index(b"\r\n")]
    assert output["summary"]["findings"] == 5


@pytest.mark.parametrize(
    "include_string_rule", [False, True], ids=["no-string-rules", "no-string-targets"],
)
def test_comment_inventory_does_not_depend_on_string_targets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, include_string_rule: bool,
) -> None:
    component_rule = (
        "id: selected\n"
        "component: true\n"
        "language: JavaScript\n"
        "rule: {kind: string, regex: needle}\n"
    )
    yaml_text = component_rule + (
        _string_rule("missing", "needle", "source/missing*.js") if include_string_rule else ""
    )
    runner = _runner(tmp_path, yaml_text)
    source = tmp_path / "source" / "a.js"
    source.write_text("// @apply: selected\n", encoding="utf-8")
    _execute_empty(runner, monkeypatch)

    runner.run()

    phase = runner.inputs.sources
    assert phase.source_paths == (source.resolve(),)
    assert phase.marker_groups[0][0].detected_text == "// @apply: selected"
    assert all(not result.matches for spec in phase.string_results for result in spec)


def test_no_annotations_keeps_string_search_without_discovery_or_marker_only_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runner = _runner(tmp_path, _string_rule("text", "needle", "source/a.js"), no_annotations=True)
    source = tmp_path / "source" / "a.js"
    source.write_text("// @fire: needle\n", encoding="utf-8")
    (source.parent / "unused.py").write_text("# @fire: needle\n", encoding="utf-8")
    def forbidden(self: CommentMarkerDiscovery, source_path: Path, source: bytes) -> tuple[DetectedMarker, ...]:
        raise AssertionError("Disabled discovery was called")
    monkeypatch.setattr(CommentMarkerDiscovery, "discover_bytes", forbidden)
    _execute_empty(runner, monkeypatch)

    runner.run()

    phase = runner.inputs.sources
    assert phase.source_paths == (source.resolve(),)
    assert phase.marker_groups == ((),)
    assert len(phase.string_results[0][0].matches) == 1


def test_file_jobs_receive_only_their_applicable_conditions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runner = _runner(tmp_path, _string_rule("first", "alpha", "source/a.js") + _string_rule("second", "beta", "source/b.js"))
    for name in ["a.js", "b.js"]:
        (tmp_path / "source" / name).write_text("alpha beta", encoding="utf-8")
    seen: dict[str, int] = {}
    original = TextMatcher.search
    def search(self: TextMatcher, text: str, source_path: str, patterns: tuple[regex.Pattern[str], ...]) -> list[list[SearchMatch]]:
        seen[Path(source_path).name] = len(patterns)
        return original(self, text, source_path, patterns)
    monkeypatch.setattr(TextMatcher, "search", search)
    _execute_empty(runner, monkeypatch)

    runner.run()

    assert seen == {"a.js": 1, "b.js": 1}
    groups = runner.inputs.sources.string_results
    assert [Path(spec[0].matches[0].source_path).name for spec in groups] == ["a.js", "b.js"]


def test_source_jobs_run_on_worker_threads_in_stable_inventory_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runner = _runner(tmp_path)
    for name in ["b.js", "a.js"]:
        (tmp_path / "source" / name).write_text("// @fire: needle\n", encoding="utf-8")
    barrier = Barrier(2)
    threads: set[str] = set()
    original = Path.read_bytes
    def read(path: Path) -> bytes:
        if path.suffix == ".js":
            threads.add(current_thread().name)
            barrier.wait(timeout=5)
        return original(path)
    monkeypatch.setattr(Path, "read_bytes", read)
    _execute_empty(
        runner, monkeypatch,
        before_ast=lambda: monkeypatch.setattr(Path, "read_bytes", original),
    )

    runner.run()

    phase = runner.inputs.sources
    assert [path.name for path in phase.source_paths] == ["a.js", "b.js"]
    assert len(threads) == 2
    assert "MainThread" not in threads
    assert [markers[0].source_path.name for markers in phase.marker_groups] == ["a.js", "b.js"]


def test_no_rules_gen_runs_source_phase_without_changing_generated_yaml(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runner = _runner(tmp_path, _string_rule("text", "needle"), no_rules_gen=True)
    (tmp_path / "source" / "a.js").write_text("// @fire: needle\n", encoding="utf-8")
    generated = runner.env.gen_path / "retained.yml"
    generated.parent.mkdir()
    generated.write_text("# retained empty AST cache\n", encoding="utf-8")
    _execute_empty(runner, monkeypatch)

    runner.run()

    assert generated.read_text(encoding="utf-8") == "# retained empty AST cache\n"
    assert len(runner.inputs.sources.string_results[0][0].matches) == 1


def test_repeated_runs_replace_internal_phase_results(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runner = _runner(tmp_path, _string_rule("text", "needle"))
    source = tmp_path / "source" / "a.js"
    source.write_text("// @fire: needle\n", encoding="utf-8")
    _execute_empty(runner, monkeypatch)
    runner.run()
    source.write_text("const value = 'other';\n", encoding="utf-8")

    runner.run()

    assert runner.inputs.sources.marker_groups == ((),)
    assert runner.inputs.sources.string_results[0][0].matches == ()


def test_omitted_string_scope_searches_configured_directories_recursively(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runner = _runner(tmp_path, "id: fallback\nengine: text\npattern: needle\n", no_annotations=True)
    source = tmp_path / "source" / "nested" / "a.js"
    source.parent.mkdir()
    source.write_text("needle", encoding="utf-8")
    _execute_empty(runner, monkeypatch)

    runner.run()

    assert runner.inputs.sources.string_results[0][0].matches[0].source_path == str(source.resolve())


def test_distinct_string_conditions_are_compiled_once_across_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runner = _runner(tmp_path, _string_rule("first", "needle") + _string_rule("second", "needle"))
    for name in ["a.js", "b.js"]:
        (tmp_path / "source" / name).write_text("needle", encoding="utf-8")
    compiled: list[str] = []
    original = RuleCompiler.compile_rule
    def compile_rule(self: RuleCompiler, rule: SearchRule) -> regex.Pattern[str]:
        compiled.append(rule.search_value)
        return original(self, rule)
    monkeypatch.setattr(RuleCompiler, "compile_rule", compile_rule)
    _execute_empty(runner, monkeypatch)

    runner.run()

    assert compiled == ["needle"]
    assert [len(spec[0].matches) for spec in runner.inputs.sources.string_results] == [2, 2]


def test_unsupported_root_sources_are_not_read_for_marker_discovery(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runner = _runner(tmp_path, _string_rule("plain", "needle", "source/a.txt"))
    selected = tmp_path / "source" / "a.txt"
    selected.write_text("@fire: needle", encoding="utf-8")
    unselected = selected.parent / "b.txt"
    unselected.write_text("@fire: needle", encoding="utf-8")
    original = Path.read_bytes
    def read(path: Path) -> bytes:
        assert path != unselected
        return original(path)
    monkeypatch.setattr(Path, "read_bytes", read)
    _execute_empty(runner, monkeypatch)

    runner.run()

    phase = runner.inputs.sources
    assert phase.source_paths == (selected.resolve(),)
    assert phase.marker_groups == ((),)
    assert len(phase.string_results[0][0].matches) == 1


def test_source_read_failure_prevents_final_yaml_and_ast_execution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    ast_rule = "id: ast\nlanguage: JavaScript\nrule: {kind: string}\n"
    runner = _runner(tmp_path, ast_rule)
    source = tmp_path / "source" / "a.js"
    source.write_text("// @fire: needle", encoding="utf-8")
    original = Path.read_bytes
    def read(path: Path) -> bytes:
        if path == source:
            raise PermissionError("source is unreadable")
        return original(path)
    def forbidden() -> subprocess.CompletedProcess[str]:
        raise AssertionError("AST executed before the source phase succeeded")
    monkeypatch.setattr(Path, "read_bytes", read)
    monkeypatch.setattr(runner._command, "execute", forbidden)

    with pytest.raises(PermissionError, match="source is unreadable"):
        runner.run()

    assert not list(runner.env.gen_path.rglob("*.yml"))


def test_native_ast_runs_once_after_shared_source_phase(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    rule = "---\nid: native\nlanguage: JavaScript\nseverity: warning\nmessage: Native match\nrule: {kind: string}\n"
    runner = _runner(tmp_path, _string_rule("text", "needle") + rule)
    (tmp_path / "source" / "a.js").write_text("// @fire: needle\nconst value = 'needle';\n", encoding="utf-8")
    executions: list[int] = []
    original = runner._command.execute
    def execute() -> subprocess.CompletedProcess[str]:
        assert runner.inputs.sources.marker_groups[0]
        executions.append(1)
        return original()
    monkeypatch.setattr(runner._command, "execute", execute)

    result = runner.run()

    assert executions == [1]
    assert result["summary"]["findings"] == 4
    assert [item["rule_id"] for item in result["findings"]] == ["native", "text", "text", None]
    assert len(runner.inputs.sources.string_results[0][0].matches) == 2


def test_string_searcher_does_not_import_annotation_or_runner_owners() -> None:
    import ast
    import inspect
    import sagrep.string_search.searcher as searcher_module

    tree = ast.parse(inspect.getsource(searcher_module))
    modules = [node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]

    assert not any("annotation" in module or "runner" in module for module in modules)


def test_literal_configured_file_scope_preserves_glob_metacharacters(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "source" / "a[1].js"
    source.parent.mkdir()
    source.write_text("// @fire: needle\n", encoding="utf-8")
    runner = _runner(
        tmp_path, "id: fallback\nengine: text\npattern: needle\n",
        source_roots=(source,),
    )
    _execute_empty(runner, monkeypatch)

    runner.run()

    assert runner.inputs.sources.source_paths == (source.resolve(),)
    assert len(runner.inputs.sources.string_results[0][0].matches) == 1


def test_no_annotations_without_string_rules_performs_no_source_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runner = _runner(tmp_path, no_annotations=True)
    source = tmp_path / "source" / "a.js"
    source.write_text("// @fire: needle", encoding="utf-8")
    original = Path.read_bytes
    def read(path: Path) -> bytes:
        assert path != source
        return original(path)
    monkeypatch.setattr(Path, "read_bytes", read)
    monkeypatch.setattr(runner._command, "execute", lambda: subprocess.CompletedProcess([], 0, "[]", ""))

    runner.run()

    assert runner.inputs.sources.source_paths == ()


def test_root_inventory_covers_hidden_sources_but_excludes_generated_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from dataclasses import replace

    runner = _runner(tmp_path, no_rules_gen=True)
    source_root = tmp_path / "source"
    source = source_root / ".hidden.js"
    source.write_text("// @fire: needle", encoding="utf-8")
    generated = source_root / "generated"
    generated.mkdir()
    (generated / "excluded.js").write_text("// @fire: excluded", encoding="utf-8")
    runner.env = replace(runner.env, gen_path=generated)
    _execute_empty(runner, monkeypatch)

    runner.run()

    assert runner.inputs.sources.source_paths == (source.resolve(),)
    assert (generated / "excluded.js").exists()


def test_marker_only_jobs_between_string_jobs_keep_condition_grouping(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source_root = tmp_path / "source"
    source_root.mkdir()
    for name in ["a-marker.js", "c-marker.js"]:
        (source_root / name).write_text("// @require: missing\n", encoding="utf-8")
    (source_root / "b-text.js").write_text('const value = "alpha";', encoding="utf-8")
    (source_root / "d-text.js").write_text('const value = "beta";', encoding="utf-8")
    runner = _runner(tmp_path,
        _string_rule("alpha-rule", "alpha", "source/b-text.js")
        + _string_rule("beta-rule", "beta", "source/d-text.js"),
    )
    _execute_empty(runner, monkeypatch)

    output = runner.run()

    phase = runner.inputs.sources
    assert [path.name for path in phase.source_paths] == [
        "a-marker.js", "b-text.js", "c-marker.js", "d-text.js",
    ]
    assert [[match.matched_text for match in group[0].matches] for group in phase.string_results] == [
        ["alpha"], ["beta"],
    ]
    assert [bool(markers) for markers in phase.marker_groups] == [True, False, True, False]
    assert [item["rule_id"] for item in output["findings"]] == ["alpha-rule", "beta-rule", None, None]


def test_repeated_source_scans_do_not_retain_previous_matches(tmp_path: Path) -> None:
    from sagrep.process.source_scanner import SourceScanner
    from sagrep.string_search import PathSpec

    path = tmp_path / "source.js"
    path.write_text('// @fire: token\nconst value = "token";', encoding="utf-8")
    processor = SourceScanner(tmp_path, (tmp_path,), ())
    specs = [PathSpec(("*.js",), (SearchRule("token", False),))]
    first = processor.scan(specs)
    path.write_text('const value = "other";', encoding="utf-8")
    second = processor.scan(specs)

    assert len(first.string_results[0][0].matches) == 2
    assert len(first.marker_groups[0]) == 1
    assert second.source_paths == (path.resolve(),)
    assert second.string_results[0][0].matches == ()
    assert second.marker_groups == ((),)
