"""Verify command previews, CLI migration, and diagnostic independence."""

import json
import builtins
import subprocess
import io
import logging
import os
import sys
import shutil
from collections import Counter
from pathlib import Path

import pytest

from sagrep import cli
from sagrep.command.ast_grep_command import AstGrepCommand
from sagrep.diagnostics import Diagnostics
from sagrep.annotation.models import CommentDynamicInputs


def _project(root: Path) -> Path:
    """Write an isolated Scan configuration with one native rule."""
    (root / ".rules").mkdir()
    (root / "source").mkdir()
    (root / "source" / "sample.js").write_text("foo(1); foo(2);\n", encoding="utf-8")
    (root / "sgconfig.yml").write_text("ruleDirs: [.gen]\n", encoding="utf-8")
    (root / ".rules" / "rule.yml").write_text(
        "id: calls\nlanguage: JavaScript\nrule: {pattern: foo($A)}\n", encoding="utf-8",
    )
    settings = root / "sag-config.json"
    settings.write_text(json.dumps({"env_path": ".", "scan_paths": ["source"]}), encoding="utf-8")
    return settings


@pytest.mark.parametrize("level", [1, 2, 3])
def test_three_verbose_levels_separate_operational_and_system_records(tmp_path: Path, capsys, level: int) -> None:
    """Request: three verbose levels -> internal models and default raw output appear only at 3."""
    settings = _project(tmp_path)
    (tmp_path / "source" / "sample.js").write_text("// @fire: foo\nfoo(1); foo(2);\n", encoding="utf-8")
    options = ["--config", str(settings), "--json"]
    assert cli.main(options) == 0
    baseline = capsys.readouterr().out

    assert cli.main([*options, f"--verbose={level}"]) == 0
    captured = capsys.readouterr()
    assert captured.out == baseline
    assert "Stage output ->" in captured.err
    assert "settings_path=" in captured.err
    assert ("Detail comment_dynamic ->" in captured.err) is (level >= 2)
    assert ("Environment ->" in captured.err) is (level >= 2)
    assert ("Command ->" in captured.err) is (level >= 2)
    assert ("Common rule files (relative to working_path)" in captured.err) is (level >= 2)
    assert ("CommentDynamicInputs(" in captured.err) is (level == 3)
    assert ("effective_settings=" in captured.err) is (level == 3)
    assert ("cli_options=" in captured.err) is (level == 3)
    assert ("Command output (stdout)" in captured.err) is (level == 3)


@pytest.mark.parametrize(("level", "severity", "expected_renders"), [
    (None, "DEBUG", 0), (1, "DEBUG", 0), (2, "DEBUG", 0),
    (3, "DEBUG", 1), (3, "INFO", 0),
])
def test_hidden_comment_inputs_are_not_rendered(tmp_path: Path, monkeypatch, capsys, level, severity: str, expected_renders: int) -> None:
    """Request: avoid rendering hidden snapshots -> observe real Comment input representations."""
    settings = _project(tmp_path)
    (tmp_path / "source" / "sample.js").write_text("// @fire: foo\nfoo(1);\n", encoding="utf-8")
    rendered: list[Path] = []
    original_repr = CommentDynamicInputs.__repr__

    def observed_repr(inputs: CommentDynamicInputs) -> str:
        rendered.append(inputs.source_path)
        return original_repr(inputs)

    monkeypatch.setattr(CommentDynamicInputs, "__repr__", observed_repr)
    options = ["--config", str(settings), "--log-level", severity, "--log-output", "none"]
    if level is not None:
        options.append(f"--verbose={level}")
    assert cli.main(options) == 0
    captured = capsys.readouterr()
    assert len(rendered) == expected_renders
    assert ("CommentDynamicInputs(" in captured.err) is bool(expected_renders)
    if level is None:
        assert "Environment ->" in captured.err
        assert "Command ->" in captured.err
        assert "Stage " not in captured.err


@pytest.mark.parametrize("level", [1, 2, 3])
@pytest.mark.parametrize("severity", ["INFO", "ERROR"])
def test_severity_filters_verbose_records_without_promoting_level(tmp_path: Path, capsys, level: int, severity: str) -> None:
    """Request: independent severity -> INFO keeps summaries and ERROR suppresses optional diagnostics."""
    settings = _project(tmp_path)
    assert cli.main(["--config", str(settings), f"--verbose={level}", "--log-level", severity, "--log-output", "all"]) == 0
    captured = capsys.readouterr()
    assert ("Stage output ->" in captured.err) is (severity == "INFO")
    assert ("settings_path=" in captured.err) is (severity == "INFO")
    for hidden in ("Environment ->", "Command ->", "effective_settings=", "Command output (", "Detail selection ->"):
        assert hidden not in captured.err


def test_nested_diagnostic_context_restores_system_level(capsys) -> None:
    """Request: restore diagnostic lifecycle -> nested summary scope cannot lose the system level."""
    logger = logging.Logger("sagrep.lifecycle", logging.ERROR)
    original_handler = logging.NullHandler()
    logger.addHandler(original_handler)
    diagnostics = Diagnostics(logger=logger)
    with diagnostics.configure(3, "DEBUG"):
        diagnostics.log_detail("system", "before", min_level=3)
        with diagnostics.configure(1, "INFO"):
            diagnostics.log_detail("configuration", "summary", min_level=1)
            diagnostics.log_detail("system", "hidden", min_level=3)
        assert diagnostics.is_enabled(min_level=3)
        diagnostics.log_detail("system", "after", min_level=3)
    captured = capsys.readouterr()
    assert "Detail configuration -> summary" in captured.err
    assert "Detail system -> before" in captured.err
    assert "Detail system -> after" in captured.err
    assert "hidden" not in captured.err
    assert logger.handlers == [original_handler]
    assert logger.level == logging.ERROR
    assert logger.propagate is True
    assert not diagnostics.is_enabled(1)


def test_new_cli_names_keep_existing_json_destinations() -> None:
    args = cli.build_arg_parser().parse_args([
        "--write", "report.json", "--json", "--rule-filter", "calls",
        "--dry-run", "--log-output", "stderr", "--no-rules-generation", "--no-annotations",
    ])
    assert (args.output, args.json, args.filter) == ("report.json", "compact", "calls")
    assert args.dryrun and args.no_rules_gen and args.no_annotations
    assert args.log_output == "stderr"


@pytest.mark.parametrize("legacy_path", [False, True])
def test_dry_run_does_not_search_or_write(tmp_path: Path, monkeypatch, capsys, legacy_path: bool) -> None:
    settings = _project(tmp_path)
    values = json.loads(settings.read_text(encoding="utf-8"))
    settings.write_text(json.dumps({**values, "legacy_path": legacy_path}), encoding="utf-8")
    before = {str(path.relative_to(tmp_path)): path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()}

    def forbidden_execute(*args, **kwargs):
        raise AssertionError("Dry run must not execute native search")

    original_read = Path.read_bytes

    def read_bytes(path: Path) -> bytes:
        if path.suffix == ".js":
            raise AssertionError("Dry run must not read source bodies")
        return original_read(path)

    monkeypatch.setattr(AstGrepCommand, "execute", forbidden_execute)
    monkeypatch.setattr(Path, "read_bytes", read_bytes)
    assert cli.main(["--config", str(settings), "--dry-run", "--json", "--write", str(tmp_path / "report.json")]) == 0
    assert capsys.readouterr().out == "ast-grep scan --config sgconfig.yml --json=compact --include-metadata source\n"
    after = {str(path.relative_to(tmp_path)): original_read(path) for path in tmp_path.rglob("*") if path.is_file()}
    assert after == before


@pytest.mark.parametrize("document", [
    "id: [\n",
    "id: duplicate\nlanguage: JavaScript\nrule: {pattern: foo}\n---\nid: duplicate\nlanguage: JavaScript\nrule: {pattern: bar}\n",
])
def test_scan_rejects_invalid_yaml_batches(tmp_path: Path, document: str, capsys) -> None:
    settings = _project(tmp_path)
    (tmp_path / ".rules" / "rule.yml").write_text(document, encoding="utf-8")
    assert cli.main(["--config", str(settings), "--json"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "error" in captured.err
    assert not (tmp_path / ".gen").exists()


def test_dry_run_displays_run_command_without_native_executable(tmp_path: Path, monkeypatch, capsys) -> None:
    settings = _project(tmp_path)
    monkeypatch.setenv("PATH", "")
    assert cli.main(["--config", str(settings), "--run", "ast", "--run-pattern", "foo($A)", "--run-lang", "JavaScript", "--dry-run", "--json"]) == 0
    assert capsys.readouterr().out.startswith("ast-grep run --json=compact ")


def test_scan_rejects_unknown_selector(tmp_path: Path, capsys) -> None:
    settings = _project(tmp_path)
    (tmp_path / "source" / ".rules").mkdir()
    (tmp_path / "source" / ".rules" / "apply.yml").write_text(
        "dispatch:\n  language: JavaScript\n  apply: missing\n", encoding="utf-8",
    )
    assert cli.main(["--config", str(settings)]) == 1
    assert "unknown" in capsys.readouterr().err


@pytest.mark.parametrize("verbose", ["--verbose=1", "--verbose=2", "--verbose=3"])
def test_verbose_preserves_native_report(tmp_path: Path, capsys, verbose: str) -> None:
    settings = _project(tmp_path)
    options = ["--config", str(settings), "--json", "--no-annotations"]
    assert cli.main(options) == 0
    baseline = capsys.readouterr().out
    assert cli.main([*options, verbose, "--log-output", "none"]) == 0
    observed = capsys.readouterr()
    assert observed.out == baseline
    assert "selection" in observed.err.lower()
    assert "output" in observed.err.lower()
    if verbose.endswith("2"):
        assert "calls" in observed.err


@pytest.mark.parametrize("verbose", [None, 1, 2, 3])
def test_dry_run_reads_no_rule_source_or_cache_contents(tmp_path: Path, monkeypatch, capsys, verbose: int | None) -> None:
    settings = _project(tmp_path)
    (tmp_path / ".rules" / "text.yml").write_text(
        "id: text\nengine: text\npattern: foo\n", encoding="utf-8",
    )
    (tmp_path / "source" / ".rules").mkdir()
    (tmp_path / "source" / ".rules" / "dynamic.yml").write_text(
        "dispatch:\n  language: JavaScript\n  fire: foo\n", encoding="utf-8",
    )
    (tmp_path / ".gen").mkdir()
    cache = tmp_path / ".gen" / "sentinel.yml"
    cache.write_bytes(b"not valid YAML: [")
    original_path_open = Path.open
    original_open = builtins.open

    def check_path(path):
        path = Path(path)
        if path.suffix in {".js", ".yml"} or path == cache:
            raise AssertionError(f"Forbidden content read: {path}")

    def guarded_path_open(path, *args, **kwargs):
        check_path(path)
        return original_path_open(path, *args, **kwargs)

    def guarded_open(path, *args, **kwargs):
        check_path(path)
        return original_open(path, *args, **kwargs)

    def forbidden_process(*args, **kwargs):
        raise AssertionError("Dry run must not launch any process")

    with monkeypatch.context() as patch:
        patch.setattr(Path, "open", guarded_path_open)
        patch.setattr(builtins, "open", guarded_open)
        patch.setattr(subprocess, "run", forbidden_process)
        options = ["--config", str(settings), "--dry-run", "--json", "--no-rules-generation"]
        if verbose is not None:
            options.append(f"--verbose={verbose}")
        assert cli.main(options) == 0
    captured = capsys.readouterr()
    assert captured.out.startswith("ast-grep scan ")
    assert "Stage matching" not in captured.err
    assert "Stage conditions" not in captured.err
    assert cache.read_bytes() == b"not valid YAML: ["


@pytest.mark.parametrize("document", [
    "id: text\nengine: text\nregex: '['\n",
    "dispatch:\n  language: Json\n  files: [./missing.json]\n  fire: needle\n",
    "dispatch:\n  language: JavaScript\n  fire(regex): '['\n",
])
def test_scan_validates_text_and_dynamic_syntax(tmp_path: Path, capsys, document: str) -> None:
    settings = _project(tmp_path)
    rules = tmp_path / "source" / ".rules"
    rules.mkdir()
    (rules / "invalid.yml").write_text(document, encoding="utf-8")
    assert cli.main(["--config", str(settings)]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "error" in captured.err


def test_scan_excluded_yaml_is_not_loaded(tmp_path: Path, capsys) -> None:
    settings = _project(tmp_path)
    invalid = tmp_path / ".rules" / "excluded.yml"
    invalid.write_text("id: [\n", encoding="utf-8")
    assert cli.main(["--config", str(settings), "--json", "--rule-filter", "file:^rule", "--verbose=2", "--log-output", "none"]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out)["summary"]["findings"] == 2
    assert f"excluded reason=filename_filter target={Path(os.path.relpath(invalid)).as_posix()}" in captured.err


def test_scan_rejects_expanded_id_collisions(tmp_path: Path, capsys) -> None:
    settings = _project(tmp_path)
    (tmp_path / ".rules" / "rule.yml").write_text(
        "id: calls\nlanguages: [JavaScript, Python]\nrule: {pattern: foo}\n"
        "---\nid: calls-js\nlanguage: JavaScript\nrule: {pattern: bar}\n", encoding="utf-8",
    )
    assert cli.main(["--config", str(settings)]) == 1
    assert "duplicate executable" in capsys.readouterr().err
    assert not (tmp_path / ".gen").exists()


@pytest.mark.parametrize("verbose", [None, 1, 2, 3])
@pytest.mark.parametrize("selection", [None, "none", "stdout", "stderr", "all"])
def test_raw_stream_defaults_and_overrides(verbose, selection, capsys) -> None:
    """Request: default native streams only at level 3 -> explicit choices win at every level."""
    diagnostics = Diagnostics(log_output=selection)
    with diagnostics.configure(verbose, "DEBUG"):
        diagnostics.log_process_output("native-stdout", "native-stderr")
    observed = capsys.readouterr()
    assert observed.out == ""
    effective = selection if selection is not None else ("all" if verbose == 3 else "none")
    assert ("native-stdout" in observed.err) is (effective in {"stdout", "all"})
    assert ("native-stderr" in observed.err) is (effective in {"stderr", "all"})


def test_verbose_all_routes_preserves_report_and_source_read_counts(tmp_path: Path, monkeypatch, capsys) -> None:
    settings = _project(tmp_path)
    source = tmp_path / "source" / "sample.js"
    source.write_text("// @fire: foo\nfoo(1); foo(2);\n", encoding="utf-8")
    (tmp_path / ".rules" / "text.yml").write_text(
        "id: text\nengine: text\npattern: foo\n", encoding="utf-8",
    )
    rules = tmp_path / "source" / ".rules"
    rules.mkdir()
    (rules / "dynamic.yml").write_text(
        "dispatch:\n  language: JavaScript\n  items:\n    - fire: foo\n    - require: missing\n", encoding="utf-8",
    )
    reads: Counter[Path] = Counter()
    original_read = Path.read_bytes

    def read_bytes(path: Path) -> bytes:
        if path.suffix == ".js":
            reads[path.resolve()] += 1
        return original_read(path)

    monkeypatch.setattr(Path, "read_bytes", read_bytes)
    base_options = ["--config", str(settings), "--json"]
    assert cli.main(base_options) == 1
    baseline = capsys.readouterr().out
    baseline_reads = reads.copy()
    assert baseline_reads[source.resolve()] > 0
    for level in (1, 2, 3):
        reads.clear()
        assert cli.main([*base_options, f"--verbose={level}", "--log-output", "none"]) == 1
        observed = capsys.readouterr()
        assert observed.out == baseline
        assert reads == baseline_reads
        for stage in ("yaml_loading", "source_processing", "yaml_dynamic", "comment_dynamic", "conditions", "output"):
            assert f"Stage {stage}" in observed.err
        assert "Stage output.routes -> ast=2, text=3, annotation=5" in observed.err
        # Request: resolve Section 15.2 -> distinguish candidates and emitted route counts.
        assert "Stage comment_selection -> candidates=1" in observed.err
        assert "Stage output.annotation_routes -> yaml=3, comment=2, unknown=0" in observed.err
        assert "use_gitignore=1, separate=1" in observed.err
        assert ("Detail configuration -> effective_settings=" in observed.err) is (level == 3)
        assert ("CommentDynamicInputs(" in observed.err) is (level == 3)
        if level >= 2:
            assert "document 1 directive 1" in observed.err
            assert "reason=occurs_condition" in observed.err
            assert "Detail comment_dynamic" in observed.err
            # Request: resolve Section 15.3 -> correlate both positive and zero output with origins.
            assert "Detail output.annotation -> route=yaml source=" in observed.err
            assert "directive 2" in observed.err
            assert "directive=require" in observed.err
            assert "Detail output.annotation -> route=comment source=" in observed.err
            assert f"Detail configuration -> settings_path={Path(os.path.relpath(settings)).as_posix()}" in observed.err
            assert f"Detail configuration -> raw_target='source' resolved_target={Path(os.path.relpath(tmp_path / 'source')).as_posix()}" in observed.err
            assert "Stage native -> returncode=" in observed.err
            assert "invocation=" not in observed.err
            yaml_output = [line for line in observed.err.splitlines() if "Detail output.annotation -> route=yaml " in line]
            comment_output = [line for line in observed.err.splitlines() if "Detail output.annotation -> route=comment " in line]
            assert len(yaml_output) == 3
            assert len(comment_output) == 2
            zero_output = [line for line in yaml_output if "directive=require " in line]
            assert len(zero_output) == 1
            assert "document 1 directive 2" in zero_output[0]
            assert "'kind': 'origin'" in zero_output[0]
            assert all("document 1 directive 1" in line for line in yaml_output if "directive=fire " in line)
            assert all(f"source={Path(os.path.relpath(source)).as_posix()}:" in line and "'kind': 'match'" in line for line in comment_output)


@pytest.mark.parametrize("stage", [
    "comment_dynamic", "conditions.annotation", "output.annotation",
    "yaml_loading", "conversion",
])
def test_verbose_source_locations_are_relative(tmp_path: Path, monkeypatch, capsys, stage: str) -> None:
    """Request: relative paths in verbose output -> preserve source suffixes without absolute prefixes."""
    project = tmp_path / "project with spaces"
    project.mkdir()
    settings = _project(project)
    source = project / "source" / "sample.js"
    source.write_text("// @fire: foo\nfoo(1); foo(2);\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    assert cli.main([
        "--config", str(settings), "--verbose=2", "--log-output", "none", "--json",
    ]) == 0
    captured = capsys.readouterr()
    lines = [line for line in captured.err.splitlines() if f"Detail {stage} ->" in line]
    assert lines
    expected = (
        "project with spaces/.rules/rule.yml document 1"
        if stage in {"yaml_loading", "conversion"}
        else "project with spaces/source/sample.js:0-13"
    )
    assert all(f"source={expected}" in line for line in lines), lines
    assert all(str(tmp_path) not in line and tmp_path.as_posix() not in line for line in lines)


def test_native_json_selection_remains_supported(tmp_path: Path, capsys) -> None:
    settings = _project(tmp_path)
    (tmp_path / "source" / "data.json").write_text('{"name": "needle"}', encoding="utf-8")
    assert cli.main(["--config", str(settings), "--run", "ast", "--run-lang", "Json", "--run-pattern", '"needle"', "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["summary"]["findings"] == 1


def test_run_diagnostics_do_not_claim_annotation_zero_matches(tmp_path: Path, capsys) -> None:
    settings = _project(tmp_path)
    assert cli.main([
        "--config", str(settings), "--run", "ast", "--run-lang", "JavaScript", "--run-pattern", "foo($A)",
        "--verbose", "--log-output", "none", "--json",
    ]) == 0
    captured = capsys.readouterr()
    assert "sagrep error:" not in captured.err, captured.err
    assert json.loads(captured.out)["summary"]["findings"] == 2
    assert "Stage direct.ast -> matches=2" in captured.err
    assert "conditions" not in captured.err
    assert "matching.annotation" not in captured.err


def test_yaml_apply_summary_counts_directives_not_component_groups(tmp_path: Path, capsys) -> None:
    """Request: resolve Section 15.2 -> two apply directives can select one component group."""
    settings = _project(tmp_path)
    (tmp_path / ".rules" / "component.yml").write_text(
        "id: component\ncomponent: true\nlanguage: JavaScript\nrule: {pattern: foo($A)}\n", encoding="utf-8",
    )
    scan_rules = tmp_path / "source" / ".rules"
    scan_rules.mkdir()
    (scan_rules / "dispatch.yml").write_text(
        "dispatch:\n  language: JavaScript\n  items:\n    - apply: component\n    - apply: component\n", encoding="utf-8",
    )
    assert cli.main(["--config", str(settings), "--verbose", "--no-annotations"]) == 0
    captured = capsys.readouterr()
    assert "Stage association -> groups=1, yaml_apply_directives=2" in captured.err


def test_command_stdout_uses_utf8_independent_of_initial_encoding(tmp_path: Path, monkeypatch) -> None:
    root = tmp_path / "café"
    root.mkdir()
    settings = _project(root)
    output = io.BytesIO()
    stream = io.TextIOWrapper(output, encoding="ascii")
    with monkeypatch.context() as patch:
        patch.setattr(sys, "stdout", stream)
        assert cli.main(["--config", str(settings), "--dry-run", "--run", "ast", "--run-lang", "JavaScript", "--run-pattern", root.name]) == 0
    stream.flush()
    command = output.getvalue().decode("utf-8")
    assert root.name in command
    assert command.startswith("ast-grep run ")


@pytest.mark.parametrize("options", [
    ["--dry-run"], pytest.param(["--json=pretty"], marks=pytest.mark.detailed),
    pytest.param(["--json", "--write", "report.json"], marks=pytest.mark.detailed),
    pytest.param(["--verbose=1", "--log-output", "none"], marks=pytest.mark.detailed),
    pytest.param(["--verbose=2", "--log-output", "stderr"], marks=pytest.mark.detailed),
    pytest.param(["--json", "--verbose=2", "--log-level", "ERROR"], marks=pytest.mark.detailed),
    pytest.param(["--run", "ast", "--run-lang", "JavaScript", "--run-pattern", "console.log($A)"], marks=pytest.mark.detailed),
])
def test_reference_examples_execute_in_isolated_copy(tmp_path: Path, monkeypatch, capsys, options: list[str]) -> None:
    examples = Path(__file__).resolve().parents[1] / "examples" / "combined"
    project = tmp_path / "project"
    shutil.copytree(examples, project, ignore=shutil.ignore_patterns(".gen"))
    monkeypatch.chdir(tmp_path)
    status = cli.main(["--config", str(project), *options])
    captured = capsys.readouterr()
    assert status in {0, 1}
    assert "sagrep error:" not in captured.err
    if "--write" in options:
        assert captured.out == ""
        assert json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))["summary"]
    elif "--dry-run" in options:
        assert status == 0
        assert captured.out.startswith("ast-grep scan ")
    else:
        assert captured.out


@pytest.mark.parametrize("report_options", [[], ["--json=pretty"], ["--write", "missing/report.json"]])
def test_dry_run_only_displays_command(tmp_path: Path, monkeypatch, capsys, report_options: list[str]) -> None:
    """Request: remove the planner -> display only the command without inspecting YAML or sources."""
    settings = _project(tmp_path)
    (tmp_path / ".rules" / "rule.yml").write_text("id: [\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert cli.main(["--config", str(settings), "--dry-run", *report_options]) == 0
    captured = capsys.readouterr()
    assert captured.out == "ast-grep scan --config sgconfig.yml --json=compact --include-metadata source\n"
    assert captured.err == ""
    assert not (tmp_path / ".gen").exists()
    assert not (tmp_path / "missing").exists()


def test_directory_config_logs_resolved_settings_path_and_raw_targets(
    tmp_path: Path, monkeypatch, capsys,
) -> None:
    """Request: resolve Section 15.1 -> record nested sag-config.json path and original scan_paths without rereading."""
    project = tmp_path / "project"
    sag_dir = project / ".sag"
    (sag_dir / ".rules").mkdir(parents=True)
    target = project / "src"
    target.mkdir()
    (project / "sgconfig.yml").write_text("ruleDirs: [.sag/.gen]\n", encoding="utf-8")
    settings = sag_dir / "sag-config.json"
    settings.write_text(
        json.dumps({"env_path": ".", "sgconfig_path": "../sgconfig.yml", "scan_paths": ["../src"]}),
        encoding="utf-8",
    )
    reads: Counter[Path] = Counter()
    original_open = builtins.open

    def counting_open(path, *args, **kwargs):
        resolved = Path(path).resolve()
        if resolved == settings.resolve():
            reads[resolved] += 1
        return original_open(path, *args, **kwargs)

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(builtins, "open", counting_open)

    assert cli.main(["--config", str(project), "--dry-run", "--verbose=2"]) == 0
    captured = capsys.readouterr()
    assert reads[settings.resolve()] == 1
    assert "settings_path: project/.sag/sag-config.json" in captured.err
    assert "Detail configuration -> settings_path=project/.sag/sag-config.json" in captured.err
    assert "Detail configuration -> raw_target='../src' resolved_target=project/src" in captured.err
