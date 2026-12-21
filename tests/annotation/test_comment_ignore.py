"""Unit and integration tests for file-level @ignore Comment Annotations."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import pytest

from sagrep.annotation.comment_ignore import CommentIgnoreResolver, FileIgnorePolicy, FileIgnoreSet
from sagrep.annotation.comment_markers import CommentMarkerDiscovery, CommentMarkerRouter
from sagrep.annotation.directive_syntax import DirectiveSyntaxError, DirectiveSyntaxParser
from sagrep.arguments import CliArgumentParser
from sagrep.config_rule.config_loader import ConfigLoader
from sagrep.process.rule_scan import RuleScan


# --- Syntax parsing ---


@pytest.mark.parametrize(
    ("text", "expected_all", "expected_ids"),
    [
        ("@ignore all", True, frozenset()),
        ("@ignore ALL", True, frozenset()),
        ("@ignore: All", True, frozenset()),
        ("@ignore rule-a", False, frozenset({"rule-a"})),
        ("@ignore rule-a, rule-b, rule-c", False, frozenset({"rule-a", "rule-b", "rule-c"})),
        ("@ignore: rule-a, rule-b, rule-a", False, frozenset({"rule-a", "rule-b"})),
    ],
)
def test_parse_ignore_syntax_valid(text: str, expected_all: bool, expected_ids: frozenset[str]) -> None:
    parser = DirectiveSyntaxParser()
    syntax = parser.parse(text)
    assert syntax.name == "ignore"
    ignore_all, rule_ids = parser.parse_ignore_targets(syntax.value)
    assert ignore_all is expected_all
    assert rule_ids == expected_ids


@pytest.mark.parametrize(
    "text",
    [
        "@ignore",
        "@ignore:",
        "@ignore   ",
        "@ignore a, , b",
        "@ignore ,rule-a",
        "@ignore rule-a,",
        "@ignore all, rule-a",
        "@ignore ALL, rule-a",
        "@ignore rule a",
        "@ignore all trailing",
        "@ignore {group}",
    ],
)
def test_parse_ignore_syntax_invalid(text: str) -> None:
    parser = DirectiveSyntaxParser()
    with pytest.raises(DirectiveSyntaxError):
        syntax = parser.parse(text)
        parser.parse_ignore_targets(syntax.value)


def test_ignore_rejects_options(tmp_path: Path) -> None:
    source = tmp_path / "sample.py"
    source.write_text("# @ignore(warning) all\nprint(1)\n", encoding="utf-8")
    markers = CommentMarkerDiscovery().discover(source)
    routes = CommentMarkerRouter().route_sources((source,), (markers,))
    with pytest.raises(ValueError, match="does not accept options"):
        CommentIgnoreResolver().resolve_sources(routes)


def test_ignore_block_comment_and_merge(tmp_path: Path) -> None:
    source = tmp_path / "sample.js"
    source.write_text(
        "/*\n * @ignore rule-a, rule-b\n * @todo: keep note\n */\n"
        "// @ignore rule-c\n"
        "console.log(1);\n",
        encoding="utf-8",
    )
    markers = CommentMarkerDiscovery().discover(source)
    routes = CommentMarkerRouter().route_sources((source,), (markers,))
    ignores = CommentIgnoreResolver().resolve_sources(routes)
    policy = ignores.policy_for(source)
    assert policy == FileIgnorePolicy(ignore_all=False, rule_ids=frozenset({"rule-a", "rule-b", "rule-c"}))
    assert len(routes[0].routes.message_directives) == 1


def test_ignore_merge_all_wins(tmp_path: Path) -> None:
    source = tmp_path / "sample.py"
    source.write_text("# @ignore rule-a\n# @ignore ALL\nprint(1)\n", encoding="utf-8")
    markers = CommentMarkerDiscovery().discover(source)
    routes = CommentMarkerRouter().route_sources((source,), (markers,))
    ignores = CommentIgnoreResolver().resolve_sources(routes)
    assert ignores.policy_for(source) == FileIgnorePolicy(ignore_all=True, rule_ids=frozenset())


def test_ignore_filter_matches_authored_id(tmp_path: Path) -> None:
    source = tmp_path / "a.py"
    source.write_text("print(1)\n", encoding="utf-8")
    ignores = FileIgnoreSet({source.resolve(): FileIgnorePolicy(ignore_all=False, rule_ids=frozenset({"shared-check"}))})
    findings = [
        {"file": "a.py", "ruleId": "shared-check-py"},
        {"file": "a.py", "ruleId": "other-rule"},
    ]
    kept = ignores.filter_ast(findings, tmp_path, {"shared-check-py": "shared-check"})
    assert kept == [{"file": "a.py", "ruleId": "other-rule"}]


def test_cli_rejects_rule_id_at_ignore() -> None:
    with pytest.raises(SystemExit) as exc:
        CliArgumentParser().parse(["--rule-id=@ignore"])
    assert exc.value.code == 2


# --- Integration tests (RuleScan) ---


def _setup_project(tmp_path: Path, *, rules: dict[str, str], sources: dict[str, str], no_annotations: bool = False) -> Path:
    (tmp_path / "sag-config.json").write_text(
        json.dumps({"env_path": ".", "scan_paths": ["src"], "no_annotations": no_annotations}),
        encoding="utf-8",
    )
    (tmp_path / "sgconfig.yml").write_text("ruleDirs: [.gen]\n", encoding="utf-8")
    rules_dir = tmp_path / ".rules"
    rules_dir.mkdir()
    for name, content in rules.items():
        (rules_dir / name).write_text(content, encoding="utf-8")
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    for name, content in sources.items():
        file_path = src_dir / name
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(content, encoding="utf-8")
    return tmp_path


def _run_scan(project: Path, *, no_rules_gen: bool = False, no_annotations: bool | None = None):
    args = argparse.Namespace(
        no_rules_gen=True if no_rules_gen else None,
        no_annotations=no_annotations,
    )
    loader = ConfigLoader()
    config = loader.load(str(project), args)
    env = loader.initialize(config, working_path=project)
    return RuleScan(config, env).run()


def test_scan_ignore_all_suppresses_all_four_routes(tmp_path: Path) -> None:
    project = _setup_project(
        tmp_path,
        rules={
            "checks.yml": (
                "id: no-print\n"
                "language: Python\n"
                "severity: error\n"
                "message: No print.\n"
                "rule:\n"
                "  pattern: print($A)\n"
                "---\n"
                "id: no-fixme\n"
                "engine: raw\n"
                "severity: error\n"
                "files: [src/*.py]\n"
                "message: No FIXME.\n"
                "pattern: FIXME\n"
            ),
        },
        sources={
            ".rules/dispatch.yml": (
                "dispatch:\n"
                "  language: Python\n"
                "  files: [./*.py]\n"
                "  items:\n"
                "    - deny: SECRET_TOKEN\n"
            ),
            "ignored.py": (
                "# @ignore all\n"
                "# @todo: should be suppressed\n"
                "# @deny: BAD_CALL\n"
                "print('FIXME')\n"
                "x = 'SECRET_TOKEN'\n"
                "BAD_CALL()\n"
            ),
            "active.py": (
                "# @todo: active note\n"
                "print('FIXME')\n"
                "x = 'SECRET_TOKEN'\n"
            ),
        },
    )
    report = _run_scan(project)
    paths = {finding["location"]["path"] for finding in report["findings"]}
    assert paths == {"src/active.py"}
    kinds = {(finding.get("rule_id"), finding.get("annotation")) for finding in report["findings"]}
    assert ("no-print", None) in kinds
    assert ("no-fixme", None) in kinds
    assert (None, "deny") in kinds
    assert (None, "todo") in kinds


def test_scan_ignore_suppresses_comment_apply_component(tmp_path: Path) -> None:
    project = _setup_project(
        tmp_path,
        rules={
            "components.yml": (
                "id: comp-print\n"
                "component: true\n"
                "language: Python\n"
                "severity: error\n"
                "message: Component print.\n"
                "rule:\n"
                "  pattern: print($A)\n"
            ),
        },
        sources={
            "ignored.py": "# @ignore comp-print\n# @apply: comp-print\nprint(1)\n",
            "active.py": "# @apply: comp-print\nprint(2)\n",
        },
    )
    report = _run_scan(project)
    found = [(finding["location"]["path"], finding["rule_id"]) for finding in report["findings"]]
    assert found == [("src/active.py", "comp-print")]


def test_scan_ignore_specific_rules_and_languages_base_id(tmp_path: Path) -> None:
    project = _setup_project(
        tmp_path,
        rules={
            "checks.yml": (
                "id: shared-print\n"
                "languages: [Python, JavaScript]\n"
                "severity: error\n"
                "message: No print.\n"
                "rule:\n"
                "  pattern: print($A)\n"
                "---\n"
                "id: no-fixme\n"
                "engine: raw\n"
                "severity: error\n"
                "files: [src/*.py]\n"
                "message: No FIXME.\n"
                "pattern: FIXME\n"
                "---\n"
                "id: no-eval\n"
                "language: Python\n"
                "severity: error\n"
                "message: No eval.\n"
                "rule:\n"
                "  pattern: eval($A)\n"
            ),
        },
        sources={
            "a.py": (
                "# @ignore shared-print, no-fixme\n"
                "print('FIXME')\n"
                "eval('1')\n"
            ),
            "b.py": (
                "print('FIXME')\n"
            ),
        },
    )
    report = _run_scan(project)
    found = sorted((finding["location"]["path"], finding["rule_id"]) for finding in report["findings"])
    assert found == [
        ("src/a.py", "no-eval"),
        ("src/b.py", "no-fixme"),
        ("src/b.py", "shared-print-py"),
    ]


def test_scan_ignore_runs_before_occurs_and_supports_no_rules_gen(tmp_path: Path) -> None:
    project = _setup_project(
        tmp_path,
        rules={
            "checks.yml": (
                "id: limit-print\n"
                "language: Python\n"
                "severity: error\n"
                "message: Too many prints.\n"
                "rule:\n"
                "  pattern: print($A)\n"
                "occurs:\n"
                "  gt: 1\n"
            ),
        },
        sources={
            "ignored.py": "# @ignore limit-print\nprint(1)\n",
            "active.py": "print(2)\n",
        },
    )
    # First run generates .gen/ and evaluates occurs with only active.py (count=1, <= 1 -> 0 findings).
    report_first = _run_scan(project)
    assert report_first["findings"] == []

    # Second run with --no-rules-generation reuses .gen/ and still honors @ignore.
    report_reuse = _run_scan(project, no_rules_gen=True)
    assert report_reuse["findings"] == []

    # With --no-annotations, @ignore is disabled so both files count (count=2 > 1 -> 2 findings).
    report_no_ann = _run_scan(project, no_rules_gen=True, no_annotations=True)
    assert len(report_no_ann["findings"]) == 2
