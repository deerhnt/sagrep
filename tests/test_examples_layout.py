"""Verify the reorganized sample projects using isolated copies.

Run all examples: python -m pytest tests/test_examples_layout.py -q -m "detailed or not detailed"
"""

import json
import os
from collections import Counter
from functools import cache
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


def _run_project(project: Path, config: str = "sag-config.json", *options: str) -> subprocess.CompletedProcess[str]:
    """Execute a copied example from outside its project directory."""
    environment = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    return subprocess.run(
        [sys.executable, "-m", "sagrep", "--config", str(project / config), "--json", *options],
        cwd=project.parent, env=environment, capture_output=True, text=True, encoding="utf-8",
    )


@pytest.fixture(scope="module")
def example_run(tmp_path_factory: pytest.TempPathFactory):
    """Reuse identical example executions while keeping each copied project isolated."""
    @cache
    def run(sample: str, config: str, *options: str) -> subprocess.CompletedProcess[str]:
        project = tmp_path_factory.mktemp("example") / "project"
        shutil.copytree(EXAMPLES / sample, project, ignore=shutil.ignore_patterns(".gen", "__pycache__", "absolute.yml"))
        return _run_project(project, config, *options)

    return run


def test_example_catalog_has_only_group_directories_at_root() -> None:
    assert not [path for path in EXAMPLES.iterdir() if path.is_file() and path.suffix.lower() in {".json", ".yml", ".yaml"}]
    assert (EXAMPLES / "extends/string_search/string_search.py").is_file()


@pytest.mark.detailed
@pytest.mark.parametrize("comments_enabled", [True, False])
def test_messages_example_excludes_rule_origins_from_cli_output(tmp_path: Path, comments_enabled: bool) -> None:
    """Scan the example from its own directory with implicit configuration."""
    project = tmp_path / "messages"
    shutil.copytree(
        EXAMPLES / "annotations" / "messages", project,
        ignore=shutil.ignore_patterns(".gen", "report.html"),
    )
    environment = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    options = [] if comments_enabled else ["--no-annotations"]
    expected = {"error": 21, "warning": 42, "info": 42, "hint": 0}
    files = 21 if comments_enabled else 0
    count = 105 if comments_enabled else 0
    for format_options in ([], ["--json"]):
        result = subprocess.run(
            [sys.executable, "-m", "sagrep", *options, *format_options],
            cwd=project, env=environment, capture_output=True, text=True, encoding="utf-8",
        )
        assert result.returncode == int(comments_enabled), result.stderr
        assert result.stderr == ""
        assert "messages.yml" not in result.stdout
        if format_options:
            report = json.loads(result.stdout)
            assert report["summary"] == {
                "findings": count, "files": files,
                "by_severity": {severity: value if comments_enabled else 0 for severity, value in expected.items()},
            }
            paths = {finding["location"]["path"] for finding in report["findings"]}
            assert len(paths) == files
            assert all(".rules" not in Path(path).parts for path in paths)
        else:
            assert f"Summary: {count} findings in {files} files" in result.stdout
            assert ".rules" not in result.stdout


@pytest.mark.parametrize(("sample", "expected"), [
    ("occurs", {
        ("occurs-at-least-two", "sample.js"): 2, ("occurs-at-most-two", "sample.js"): 2,
        ("occurs-range", "sample.js"): 2, ("occurs-either", "sample.js"): 2, ("occurs-none", None): 1,
    }),
    ("languages", {("comments-js", "sample.js"): 1, ("comments-py", "sample.py"): 1}),
    ("file-extensions", {("text-extension", "sample.txt"): 1}),
    ("files", {("selected-file", "included.js"): 1}),
])
def test_extension_example_runs_independently(example_run, sample: str, expected: dict[tuple[str, str | None], int]) -> None:
    result = example_run(f"extends/{sample}", "sag-config.json")
    assert result.returncode == 1, result.stderr
    assert result.stderr == ""
    findings = json.loads(result.stdout)["findings"]
    actual = [(finding["rule_id"], Path(finding["location"]["path"]).name if finding["location"] else None)
              for finding in findings]
    assert Counter(actual) == expected


@pytest.mark.parametrize(("config", "omitted"), [
    ("json-no-hints.json", ("search_hint", "found_hint")),
    ("json-no-content.json", ("matched_text", "source_excerpt")),
])
def test_occurs_json_field_selection_example(tmp_path: Path, config: str, omitted: tuple[str, str]) -> None:
    project = tmp_path / "occurs"
    shutil.copytree(EXAMPLES / "extends" / "occurs", project, ignore=shutil.ignore_patterns(".gen"))
    baseline = _run_project(project)
    filtered = _run_project(project, config)
    assert baseline.returncode == filtered.returncode == 1
    assert baseline.stderr == filtered.stderr == ""
    original = json.loads(baseline.stdout)
    result = json.loads(filtered.stdout)
    assert original["summary"] == result["summary"]
    assert any("found_hint" in finding for finding in original["findings"])
    assert all(all(field not in finding for field in omitted) for finding in result["findings"])
    for finding in original["findings"]:
        for field in omitted:
            finding.pop(field, None)
    assert Counter(json.dumps(finding, sort_keys=True) for finding in original["findings"]) == Counter(
        json.dumps(finding, sort_keys=True) for finding in result["findings"]
    )


@pytest.mark.parametrize(("emit_calls", "missing_calls", "accepted_rules"), [
    (1, 0, {"at-most-two"}),
    (2, 1, {"at-least-two", "at-most-two", "range", "either"}),
    (3, 0, {"at-least-two", "more-than-two", "exactly-three", "range"}),
    (5, 0, {"at-least-two", "more-than-two", "range"}),
    (6, 0, {"at-least-two", "more-than-two"}),
    (10, 0, {"at-least-two", "more-than-two"}),
    (11, 0, {"at-least-two", "more-than-two", "either"}),
])
def test_occurs_example_count_boundaries(
    tmp_path: Path, emit_calls: int, missing_calls: int, accepted_rules: set[str],
) -> None:
    """Vary the aggregate count to verify each ordinary occurs rule independently."""
    project = tmp_path / "occurs"
    shutil.copytree(EXAMPLES / "extends/occurs", project, ignore=shutil.ignore_patterns(".gen"))
    source = 'emit("value");\n' * emit_calls + 'missing("value");\n' * missing_calls
    (project / "source/sample.js").write_text(source, encoding="utf-8")

    result = _run_project(project)

    assert result.returncode == int(missing_calls == 0), result.stderr
    assert result.stderr == ""
    findings = json.loads(result.stdout)["findings"]
    expected = {f"occurs-{rule}": emit_calls for rule in accepted_rules}
    if not missing_calls:
        expected["occurs-none"] = 1
    assert Counter(finding["rule_id"] for finding in findings) == expected


@pytest.mark.parametrize("sample,has_native_rules", [
    ("extends/occurs", True),
    ("extends/languages", True),
    ("extends/file-extensions", False),
    ("extends/files", True),
    ("combined", True),
])
def test_example_reuses_rules_after_normal_scan(tmp_path: Path, sample: str, has_native_rules: bool) -> None:
    project = tmp_path / Path(sample).name
    shutil.copytree(EXAMPLES / sample, project, ignore=shutil.ignore_patterns(".gen"))
    generated = _run_project(project)
    cached_files = {path: path.read_bytes() for path in project.rglob("*.yml") if ".gen" in path.parts}
    assert bool(cached_files) == has_native_rules
    reused = _run_project(project, "sag-config.json", "--no-rules-generation")
    assert generated.returncode == reused.returncode == 1
    assert generated.stderr == reused.stderr == ""
    original_report = json.loads(generated.stdout)
    reused_report = json.loads(reused.stdout)
    assert original_report["summary"] == reused_report["summary"]
    assert Counter(json.dumps(finding, sort_keys=True) for finding in original_report["findings"]) == Counter(
        json.dumps(finding, sort_keys=True) for finding in reused_report["findings"]
    )
    assert all(path.read_bytes() == content for path, content in cached_files.items())


@pytest.mark.parametrize("sample,config,findings,files,severity_counts", [
    pytest.param("engines/ast", "sag-config.json", 29, 3, (2, 0, 0, 27), marks=pytest.mark.detailed),
    pytest.param("engines/text", "sag-config.json", 87, 6, (87, 0, 0, 0), marks=pytest.mark.detailed),
    pytest.param("rules/inheritance", "sag-config.json", 29, 8, (23, 0, 0, 6), marks=pytest.mark.detailed),
    pytest.param("rules/lint", "sag-config.json", 45, 6, (5, 40, 0, 0), marks=pytest.mark.detailed),
    pytest.param("rules/markers", "sag-config.json", 19, 5, (0, 0, 4, 15), marks=pytest.mark.detailed),
    pytest.param("rules/metavariables", "sag-config.json", 1, 1, (0, 1, 0, 0), marks=pytest.mark.detailed),
    pytest.param("annotations/comments/common", "sag-config.json", 8, 1, (2, 5, 1, 0), marks=pytest.mark.detailed),
    pytest.param("annotations/comments/scan", "sag-config.json", 5, 1, (0, 4, 1, 0), marks=pytest.mark.detailed),
    pytest.param("annotations/yaml/common", "sag-config.json", 5, 2, (1, 4, 0, 0), marks=pytest.mark.detailed),
    pytest.param("annotations/yaml/scan", "sag-config.json", 5, 2, (1, 4, 0, 0), marks=pytest.mark.detailed),
    pytest.param("annotations/messages", "sag-config.json", 105, 21, (21, 42, 42, 0), marks=pytest.mark.detailed),
    pytest.param("annotations/inheritance", "sag-config.json", 10, 4, (0, 8, 0, 2), marks=pytest.mark.detailed),
    pytest.param("annotations/path-scopes", "settings/yaml.json", 9, 2, (0, 8, 0, 1), marks=pytest.mark.detailed),
    pytest.param("configuration/paths", "settings/sag-config.json", 108, 6, (52, 0, 0, 56), marks=pytest.mark.detailed),
    ("combined", "sag-config.json", 88, 20, (55, 13, 20, 0)),
    pytest.param("annotations/comments/languages", "sag-config.json", 278, 9, (91, 138, 49, 0), marks=pytest.mark.detailed),
    pytest.param("rules/composition", "sag-config.json", 26, 4, (0, 0, 1, 25), marks=pytest.mark.detailed),
    ("configuration/rule-locations", "sag-config.json", 7, 6, (6, 0, 1, 0)),
], ids=[
    "engines/ast-sag-config.json-29-3",
    "engines/text-sag-config.json-87-6",
    "rules/inheritance-sag-config.json-29-8",
    "rules/lint-sag-config.json-45-6",
    "rules/markers-sag-config.json-19-5",
    "rules/metavariables-sag-config.json-1-1",
    "annotations/comments/common-sag-config.json-8-1",
    "annotations/comments/scan-sag-config.json-5-1",
    "annotations/yaml/common-sag-config.json-5-2",
    "annotations/yaml/scan-sag-config.json-5-2",
    "annotations/messages-sag-config.json-105-21",
    "annotations/inheritance-sag-config.json-10-4",
    "annotations/path-scopes-settings/yaml.json-9-2",
    "configuration/paths-settings/sag-config.json-108-6",
    "combined-sag-config.json-88-20",
    "annotations/comments/languages-sag-config.json-278-9",
    "rules/composition-sag-config.json-26-4",
    "configuration/rule-locations-sag-config.json-7-6",
])
def test_example_project_generates_expected_report(
    example_run, sample: str, config: str, findings: int, files: int, severity_counts: tuple[int, int, int, int],
) -> None:
    # Request: preserve each runnable sample -> Test: fresh rule generation produces its documented result.
    result = example_run(sample, config)
    errors, warnings, infos, hints = severity_counts
    assert result.returncode == int(errors > 0), result.stderr
    assert json.loads(result.stdout)["summary"] == {
        "findings": findings, "files": files,
        "by_severity": {"error": errors, "warning": warnings, "info": infos, "hint": hints},
    }
    assert result.stderr == ""


@pytest.mark.parametrize("sample,rule_id,severity,message,language", [
    ("ast", "no-debug-print", "warning", "Remove debug logging", "Python"),
    ("text", "no-todo", "warning", "Resolve the TODO", "raw"),
    ("comment", None, "warning", "Handle errors", None),
    ("yaml", None, "error", 'Required text "validate" was not found in path "source/".', "Python"),
])
def test_basic_example_finding_explains_its_check(
    tmp_path: Path, sample: str, rule_id: str | None, severity: str, message: str, language: str | None
) -> None:
    project = tmp_path / sample
    shutil.copytree(EXAMPLES / "basics" / sample, project, ignore=shutil.ignore_patterns(".gen", "__pycache__", "absolute.yml"))
    result = _run_project(project)
    assert result.returncode == int(severity == "error"), result.stderr
    assert result.stderr == ""
    report = json.loads(result.stdout)
    assert report["summary"] == {
        "findings": 1, "files": 1,
        "by_severity": {"error": int(severity == "error"), "warning": int(severity == "warning"),
                        "info": 0, "hint": 0},
    }
    finding, = report["findings"]
    assert (finding["rule_id"], finding["severity"], finding["message"]) == (rule_id, severity, message)
    assert finding["language"] == language


@pytest.mark.parametrize("case,error", [
    ("invalid-base-engine", "base contains unsupported keys"),
    ("invalid-string-language", "Text Search does not support language"),
    ("invalid-extensions", "file_extensions must not contain path or glob characters"),
])
def test_invalid_rule_case_reports_its_specific_error(tmp_path: Path, case: str, error: str) -> None:
    # Request: retain meaningful negative samples -> Test: each case reaches its intended validation.
    project = tmp_path / "inheritance"
    shutil.copytree(EXAMPLES / "rules/inheritance", project, ignore=shutil.ignore_patterns(".gen"))
    result = _run_project(project, f"{case}/sag-config.json")
    assert result.returncode == 1
    assert result.stdout == ""
    assert error in result.stderr


@pytest.mark.detailed
@pytest.mark.parametrize("sample, exit_status", [
    pytest.param("annotations/comments/languages", 1, id="annotations/comments/languages"),
    pytest.param("rules/composition", 0, id="rules/composition"),
    pytest.param("configuration/rule-locations", 1, id="configuration/rule-locations"),
])
def test_example_project_reuses_its_shipped_generated_rules(tmp_path: Path, sample: str, exit_status: int) -> None:
    # Request: keep moved sample projects usable -> Test: shipped caches remain valid without rewriting.
    project = tmp_path / Path(sample).name
    shutil.copytree(EXAMPLES / sample, project)
    generated = {path: path.read_bytes() for path in (project / ".sag/.gen").rglob("*") if path.is_file()}
    assert generated
    result = _run_project(project, "sag-config.json", "--no-rules-generation")
    assert result.returncode == exit_status, result.stderr
    assert json.loads(result.stdout)["summary"]["findings"] > 0
    assert all(path.read_bytes() == content for path, content in generated.items())


def test_rule_composition_inherited_language_checks_find_both_sources(tmp_path: Path) -> None:
    # Request: make sample content meaningful -> Test: both inherited languages match actual source files.
    project = tmp_path / "composition"
    shutil.copytree(EXAMPLES / "rules/composition", project, ignore=shutil.ignore_patterns(".gen"))
    result = _run_project(project, "sag-config.json", "--rule-filter", "^base-inherits-plural-languages")
    assert result.returncode == 0, result.stderr  # The selected findings are hints.
    findings = json.loads(result.stdout)["findings"]
    matches = {(finding["rule_id"], Path(finding["location"]["path"]).name)
               for finding in findings if finding["rule_id"] and finding["location"]}
    assert ("base-inherits-plural-languages-js", "base-fixture.js") in matches
    assert ("base-inherits-plural-languages-py", "base-fixture.py") in matches


@pytest.mark.parametrize(("config", "findings", "exit_status", "source_paths"), [
    ("yaml.json", 9, 0, {"target/src/source.js", "target/other/source.js"}),
    ("comment.json", 3, 1, {"comment-source/space dir/café[1].js"}),
    ("comment-space.json", 3, 1, {"comment-source/space dir/café[1].js"}),
])
def test_annotation_path_scopes_example(
    example_run, config: str, findings: int, exit_status: int, source_paths: set[str],
) -> None:
    """Verify the documented report and the selected source paths in a clean copy."""
    result = example_run("annotations/path-scopes", f"settings/{config}")
    assert result.returncode == exit_status, result.stderr
    assert result.stderr == ""
    report = json.loads(result.stdout)
    assert report["result"] == ("failed" if exit_status else "passed")
    assert report["summary"]["findings"] == findings
    assert report["summary"]["files"] == len(source_paths)
    actual_paths = {Path(finding["location"]["path"]).relative_to("project").as_posix()
                    for finding in report["findings"]}
    assert actual_paths == source_paths


@pytest.mark.parametrize(("group", "annotation_names", "expected"), [
    ("fire", {"fire"}, {
        ("TOKEN", "warning", "match", "TOKEN"): 2,
        ("token", "info", "match", "TOKEN"): 2,
        ("token", "info", "match", "token"): 1,
        ("(?i)FIRE_RANGE", "warning", "match", "fire_range"): 1,
        ("(?i)FIRE_RANGE", "warning", "match", "FIRE_RANGE"): 1,
        ("FIRE_EXACT", "info", "match", "FIRE_EXACT"): 2,
        ("FIRE_ZERO", "info", "origin", ""): 1,
    }),
    ("require", {"require"}, {
        ("ABSENT", "error", "origin", ""): 1,
        ("^never$", "info", "origin", ""): 1,
        ("REQUIRE_SHORT", "warning", "match", "REQUIRE_SHORT"): 2,
        ("REQUIRE_ONE", "info", "match", "REQUIRE_ONE"): 1,
    }),
    ("deny", {"deny"}, {
        ("TOKEN", "error", "match", "TOKEN"): 2,
        ("token", "warning", "match", "TOKEN"): 2,
        ("token", "warning", "match", "token"): 1,
        ("DENY_EXACT", "info", "match", "DENY_EXACT"): 2,
        ("DENY_ZERO", "info", "origin", ""): 1,
    }),
    ("messages", {"doc", "info", "warning", "todo", "error"}, {
        ("doc", "info", "origin", ""): 1,
        ("info", "info", "origin", ""): 1,
        ("warning", "warning", "origin", ""): 1,
        ("todo", "warning", "origin", ""): 1,
        ("error", "error", "origin", ""): 1,
    }),
])
def test_yaml_annotation_pattern_reports(
    example_run, group: str, annotation_names: set[str], expected: dict[tuple[str, str, str, str], int],
) -> None:
    """Check each documented directive group against its matching and nonmatching inputs."""
    directives = ";".join(f"@{name}" for name in sorted(annotation_names))
    result = example_run(
        "annotations/yaml/patterns", "sag-config.json", f"--rule-filter=file:^{group}[.]yml$;{directives}",
    )
    assert result.returncode == int(any(severity == "error" for _, severity, _, _ in expected)), result.stderr
    assert result.stderr == ""
    findings = json.loads(result.stdout)["findings"]
    assert {finding["annotation"] for finding in findings} == annotation_names
    assert Counter(
        (
            finding["search_hint"]["expression"] if finding["search_hint"] else finding["annotation"],
            finding["severity"], finding["location"]["kind"], finding["matched_text"],
        )
        for finding in findings
    ) == expected
    for finding in findings:
        location = finding["location"]
        path = Path(location["path"])
        if location["kind"] == "origin":
            assert path.parts[-2:] == (".checks", f"{group}.yml")
        else:
            assert path.name in {"first.js", "second.js"}


@pytest.mark.parametrize(("directive", "expression", "token", "count", "expected"), [
    ("fire", "(?i)FIRE_RANGE", "fire_range", 0, 0),
    ("fire", "(?i)FIRE_RANGE", "fire_range", 1, 1),
    ("fire", "(?i)FIRE_RANGE", "fire_range", 3, 0),
    ("fire", "FIRE_EXACT", "FIRE_EXACT", 1, 0),
    ("fire", "FIRE_EXACT", "FIRE_EXACT", 3, 0),
    ("fire", "FIRE_BELOW", "FIRE_BELOW", 1, 1),
    ("fire", "FIRE_ZERO", "FIRE_ZERO", 1, 0),
    ("require", "REQUIRE_SHORT", "REQUIRE_SHORT", 3, 0),
    ("require", "REQUIRE_LIMIT", "REQUIRE_LIMIT", 1, 1),
    ("require", "REQUIRE_ONE", "REQUIRE_ONE", 2, 0),
    ("deny", "DENY_LIMIT", "DENY_LIMIT", 3, 3),
    ("deny", "DENY_EXACT", "DENY_EXACT", 1, 0),
    ("deny", "DENY_EXACT", "DENY_EXACT", 3, 0),
    ("deny", "DENY_ZERO", "DENY_ZERO", 1, 0),
])
def test_yaml_annotation_count_boundaries(
    tmp_path: Path, directive: str, expression: str, token: str, count: int, expected: int,
) -> None:
    """Move one declaration across its count boundary using controlled source files."""
    project = tmp_path / "patterns"
    shutil.copytree(EXAMPLES / "annotations/yaml/patterns", project, ignore=shutil.ignore_patterns(".gen"))
    for name, copies in (("first.js", (count + 1) // 2), ("second.js", count // 2)):
        (project / "source" / name).write_text(f'emit("{token}");\n' * copies, encoding="utf-8")

    result = _run_project(project, "sag-config.json", f"--rule-filter=file:^{directive}[.]yml$;@{directive}")

    assert result.returncode in (0, 1), result.stderr
    assert result.stderr == ""
    findings = json.loads(result.stdout)["findings"]
    matches = [finding for finding in findings if finding["search_hint"]["expression"] == expression]
    assert len(matches) == expected
    assert all(finding["location"]["kind"] == "match" and finding["matched_text"] == token for finding in matches)


def test_yaml_annotation_pattern_applies_id_and_filename_group(example_run) -> None:
    """Verify the single ID and file group select distinct components and scopes."""
    result = example_run("annotations/yaml/patterns", "sag-config.json", "--rule-filter=file:^apply[.]yml$")
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    findings = json.loads(result.stdout)["findings"]
    assert Counter((finding["rule_id"], Path(finding["location"]["path"]).name) for finding in findings) == {
        ("pattern-emit", "first.js"): 1,
        ("pattern-emit", "second.js"): 1,
        ("pattern-save", "second.js"): 1,
    }


def test_comment_annotation_count_example(example_run) -> None:
    """Verify each emitted condition, method, and match position in the example."""
    result = example_run("annotations/comments/occurs", "sag-config.json")
    assert result.returncode == 1, result.stderr
    assert result.stderr == ""
    report = json.loads(result.stdout)
    assert report["summary"]["files"] == 3
    findings = report["findings"]
    expected = {
        "FIRE_AT_LEAST": ("fire", [">=2"], 2, "atLeast"),
        "fire_range": ("fire", ["1-2"], 2, "rangeRegex"),
        "FIRE_ZERO": ("fire", ["=0"], 0, "fireZero"),
        "REQUIRE_SHORT": ("require", ["<2"], 1, "tooFew"),
        "REQUIRE_ZERO": ("require", ["=0"], 0, "requireZero"),
        "REQUIRE_DIFFERENT": ("require", ["!=2"], 3, "different"),
        "DENY_FIVE": ("deny", ["=5"], 5, "five"),
        "DENY_ZERO": ("deny", ["=0"], 0, "denyZero"),
        "DENY_BOUNDS": ("deny", [">=2", "<=3"], 3, "bounds"),
    }
    observed = Counter()
    for finding in findings:
        expression = finding["search_hint"]["expression"]
        directive, conditions, total, method = expected[expression]
        assert finding["annotation"] == directive
        assert Path(finding["location"]["path"]).name == f"{directive}.js"
        assert f'"{method}" method' in finding["message"]
        assert finding["location"]["kind"] == ("match" if total else "origin")
        occurs = finding["found_hint"]["occurs"]
        assert occurs["conditions"] == conditions
        assert occurs["total"] == total
        observed[expression, occurs.get("pos")] += 1
    assert observed == {
        (expression, position): 1
        for expression, (_, _, total, _) in expected.items()
        for position in (range(1, total + 1) if total else (None,))
    }


@pytest.mark.parametrize(("method", "expression", "count", "reports"), [
    ("atLeast", "FIRE_AT_LEAST", 1, False),
    ("rangeRegex", "fire_range", 0, False),
    ("rangeRegex", "fire_range", 3, False),
    ("below", "FIRE_BELOW", 1, True),
    ("fireZero", "FIRE_ZERO", 1, False),
    ("tooFew", "REQUIRE_SHORT", 2, False),
    ("requireZero", "REQUIRE_ZERO", 1, False),
    ("requireLimit", "REQUIRE_LIMIT", 1, True),
    ("different", "REQUIRE_DIFFERENT", 2, False),
    ("five", "DENY_FIVE", 4, False),
    ("denyLimit", "DENY_LIMIT", 3, True),
    ("denyZero", "DENY_ZERO", 1, False),
    ("bounds", "DENY_BOUNDS", 1, False),
    ("bounds", "DENY_BOUNDS", 4, False),
])
def test_comment_annotation_example_count_boundaries(
    tmp_path: Path, method: str, expression: str, count: int, reports: bool,
) -> None:
    """Change just the selected method's input to cross its count boundary."""
    project = tmp_path / "occurs"
    shutil.copytree(EXAMPLES / "annotations/comments/occurs", project, ignore=shutil.ignore_patterns(".gen"))
    directive = expression.partition("_")[0].lower()
    source = project / "source" / f"{directive}.js"
    before, after = source.read_text(encoding="utf-8").split(f"  {method}() {{\n", maxsplit=1)
    _, remaining = after.split("\n  }", maxsplit=1)
    body = "\n".join(f'    emit("{expression}");' for _ in range(count))
    source.write_text(f"{before}  {method}() {{\n{body}\n  }}{remaining}", encoding="utf-8")

    result = _run_project(project)

    assert result.returncode == 1, result.stderr
    assert result.stderr == ""
    findings = json.loads(result.stdout)["findings"]
    selected = [finding["found_hint"]["occurs"] for finding in findings
                if finding["search_hint"]["expression"] == expression]
    assert [(item["pos"], item["total"]) for item in selected] == (
        [(position, count) for position in range(1, count + 1)] if reports else []
    )


def test_rule_locations_match_common_and_scan_rules(example_run) -> None:
    result = example_run("configuration/rule-locations", "sag-config.json")
    assert result.returncode == 1, result.stderr
    identifiers = {finding["rule_id"] for finding in json.loads(result.stdout)["findings"]}
    assert identifiers == {
        "comment-1-css", "comment-1-go", "comment-1-html", "comment-1-js",
        "comment-1-php", "comment-1-py", "normal-string-javascript",
    }


def test_path_example_optional_absolute_rule_adds_one_finding(tmp_path: Path) -> None:
    project = tmp_path / "paths"
    shutil.copytree(EXAMPLES / "configuration/paths", project, ignore=shutil.ignore_patterns(".gen", "absolute.yml"))
    target = (project / "target/src/source.js").as_posix()
    rule = project / "environment/.rules/absolute.yml"
    rule.write_text(
        f'id: path-absolute-ast\nlanguage: JavaScript\nfiles: [{json.dumps(target)}]\nrule:\n  kind: call_expression\n',
        encoding="utf-8",
    )
    result = _run_project(project, "settings/sag-config.json")
    assert result.returncode == 1, result.stderr
    document = json.loads(result.stdout)
    assert document["summary"] == {
        "findings": 109, "files": 6,
        "by_severity": {"error": 52, "warning": 0, "info": 0, "hint": 57},
    }
    assert sum(finding["rule_id"] == "path-absolute-ast" for finding in document["findings"]) == 1


def test_combined_project_rules_reach_their_sample_inputs(example_run) -> None:
    # Request: make each sample useful -> Test: path, language, extension, and scoped AST examples actually match.
    result = example_run("combined", "sag-config.json")
    assert result.returncode == 1, result.stderr
    identifiers = {finding["rule_id"] for finding in json.loads(result.stdout)["findings"]}
    assert {
        "fire-sample-Hello-class", "fire-sample-hello-method", "languages-comment-py",
        "occurs-1", "test-1-1", "test-2-1", "test-files-path1",
        "test-extends-extensions2-js", "test-extends-extensions2-php",
    } <= identifiers


def test_string_search_module_example_runs_from_another_directory(tmp_path: Path) -> None:
    # Request: move module samples under examples -> Test: the script finds its five adjacent data files.
    script = EXAMPLES / "extends/string_search/string_search.py"
    environment = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    result = subprocess.run([sys.executable, str(script)], cwd=tmp_path, env=environment,
                            capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 0, result.stderr
    assert "In-memory search" in result.stdout
    assert "File search" in result.stdout
    assert "memory.txt:1:1: Needle" in result.stdout
    assert len(list((EXAMPLES / "extends/string_search/data").glob("*.txt"))) == 5
