"""Exercise .rules exclusion through the supported search routes.

Run with the full suite: python -m pytest -q -m "detailed or not detailed"
"""

import json
import os
from collections import Counter
from pathlib import Path

import pytest

from sagrep import cli
from sagrep.config_rule.config_loader import ConfigLoader
from sagrep.extended_directive.occurs import OccursFilter
from sagrep.process.runner import SagrepRunner

pytestmark = pytest.mark.detailed

ORDINARY = "src/main.js"
RESERVED = "src/child/.rules/probe.js"


def _write(root: Path, relative: str, content: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _runner(root: Path, *, extra_args: list[str] | None = None) -> SagrepRunner:
    (root / ".rules").mkdir(exist_ok=True)
    _write(root, "sgconfig.yml", "ruleDirs: [.gen]\n")
    settings = _write(root, "sag-config.json", json.dumps({
        "env_path": ".", "scan_paths": ["src"], "use_gitignore": False,
    }))
    loader = ConfigLoader()
    config = loader.load(str(settings), extra_args=extra_args)
    return SagrepRunner(
        config, loader.initialize(config, working_path=root), extra_args=extra_args,
    )


@pytest.mark.parametrize("options", [
    ["--run=ast", "--run-lang=JavaScript", "--run-pattern=probe()"],
    ["--run=ast", "--run-lang=JavaScript", "--run-pattern=probe()", r"--run-regex=^probe\(\)$"],
    ["--run=text", "--run-pattern=probe"],
    ["--run=text", r"--run-regex=^probe\(\)"],
], ids=["ast", "ast-regex", "text", "text-regex"])
@pytest.mark.parametrize("targets, expected", [
    ([RESERVED], set()),
    (["src/child/.rules"], set()),
    (["src/child/.rules", ORDINARY], {ORDINARY}),
    (
        [RESERVED, "src/.rules/root.js", "src/child/.rules-backup/keep.js", "src"],
        {ORDINARY, "src/child/.rules-backup/keep.js"},
    ),
])
def test_direct_search_excludes_rule_directory_matches(tmp_path, monkeypatch, capsys, options, targets, expected):
    for path in (ORDINARY, RESERVED, "src/.rules/root.js", "src/child/.rules-backup/keep.js"):
        _write(tmp_path, path, "probe();\n")
    monkeypatch.chdir(tmp_path)

    assert cli.main([*options, "--gitignore=0", "--json", "--", *targets]) == 0

    report = json.loads(capsys.readouterr().out)
    assert report["summary"]["findings"] == len(expected)
    assert {item["location"]["path"] for item in report["findings"]} == expected


@pytest.mark.parametrize("ordinary_count", [0, 1])
def test_scan_excludes_matches_before_occurs(tmp_path, monkeypatch, ordinary_count):
    _write(tmp_path, ORDINARY, "probe();\n" if ordinary_count else "other();\n")
    _write(tmp_path, RESERVED, "probe();\n")
    rules = [
        f"id: ast-{count}\nlanguage: JavaScript\nseverity: info\n"
        f"rule: {{pattern: 'probe()'}}\noccurs: {{eq: {count}}}\n"
        for count in range(3)
    ] + [
        f"id: text-{count}\nengine: text\nseverity: info\npattern: probe\n"
        f"files: [{ORDINARY}, {RESERVED}]\noccurs: {{eq: {count}}}\n"
        for count in range(3)
    ]
    _write(tmp_path, ".rules/checks.yml", "---\n".join(rules))
    runner = _runner(tmp_path, extra_args=["--no-ignore=hidden"])
    ast_process = OccursFilter.process
    text_process = OccursFilter.process_string
    observed = {}

    def capture_ast(self, entries, matches):
        observed["ast"] = ([entry.rule_id for entry in entries], [match["file"] for match in matches])
        return ast_process(self, entries, matches)

    def capture_text(self, inputs, groups):
        observed["text"] = (
            [item.entry.rule_id for item in inputs],
            [match.source_path for group in groups for result in group for match in result.matches],
        )
        return text_process(self, inputs, groups)

    monkeypatch.setattr(OccursFilter, "process", capture_ast)
    monkeypatch.setattr(OccursFilter, "process_string", capture_text)

    report = runner.run()

    for engine, (rule_ids, paths) in observed.items():
        assert {f"{engine}-{count}" for count in range(3)} <= set(rule_ids)
        expected = Counter({"main.js": 3}) if ordinary_count else Counter()
        assert Counter(Path(path).name for path in paths) == expected
    assert set(observed) == {"ast", "text"}
    assert {item["rule_id"] for item in report["findings"]} == {
        f"ast-{ordinary_count}", f"text-{ordinary_count}",
    }
    if ordinary_count == 0:
        assert all(item["location"] is None for item in report["findings"])


def test_scan_retains_other_hidden_files(tmp_path):
    _write(tmp_path, RESERVED, "probe();\n")
    _write(tmp_path, "src/child/.hidden/keep.js", "probe();\n")
    _write(
        tmp_path,
        ".rules/probe.yml",
        "id: probe-js\nlanguage: JavaScript\nseverity: info\nrule: {pattern: 'probe()'}\n",
    )
    runner = _runner(tmp_path, extra_args=["--no-ignore=hidden"])

    report = runner.run()

    assert [item["location"]["path"] for item in report["findings"]] == ["src/child/.hidden/keep.js"]


@pytest.mark.parametrize("engine", ["ast", "text"])
def test_run_counts_only_eligible_selected_files(tmp_path, monkeypatch, capsys, engine):
    _write(tmp_path, ORDINARY, "probe();\n")
    _write(tmp_path, RESERVED, "probe();\n")
    monkeypatch.chdir(tmp_path)
    options = ["--run=ast", "--run-lang=JavaScript", "--run-pattern=probe()"] if engine == "ast" else [
        "--run=text", "--run-pattern=probe",
    ]

    assert cli.main([*options, "--find=name=*.js", "--json", "src"]) == 0

    report = json.loads(capsys.readouterr().out)
    assert report["filters_hint"]["files"] == 1
    assert [item["location"]["path"] for item in report["findings"]] == [ORDINARY]


def test_annotations_exclude_rule_matches_and_origins(tmp_path):
    _write(tmp_path, ORDINARY, "// @info: Comment survives\nkept();\n")
    _write(tmp_path, RESERVED, "probe();\nkept();\n// @info: Comment removed\n// @apply: invalid-component\n")
    origin = "src/.rules/dispatch.yml"
    _write(tmp_path, origin, (
        "base: {language: JavaScript, files: [./child/.rules/probe.js]}\n"
        "---\ndispatch:\n  items:\n"
        "    - error: YAML removed\n    - fire: probe\n    - require(info): probe\n"
        "---\ndispatch:\n  files: [./main.js, ./child/.rules/probe.js]\n  fire(=1): kept\n"
    ))

    report = _runner(tmp_path).run()
    findings = report["findings"]

    assert report["result"] == "passed"
    assert report["summary"]["files"] == 1
    assert [(item["annotation"], item["location"]["path"]) for item in findings] == [
        ("fire", ORDINARY), ("info", ORDINARY),
    ]
    assert findings[0]["matched_text"] == "kept"
    assert findings[1]["message"] == "Comment survives"


def test_text_run_keeps_an_independently_selected_symlink_destination(tmp_path, monkeypatch, capsys):
    ordinary = _write(tmp_path, ORDINARY, "probe();\n")
    alias = tmp_path / RESERVED
    alias.parent.mkdir(parents=True)
    try:
        alias.symlink_to(ordinary)
    except OSError as error:
        pytest.skip(f"Cannot create a symbolic link: {error}")
    monkeypatch.chdir(tmp_path)
    options = ["--run=text", "--run-pattern=probe", "--json", "--"]

    assert cli.main([*options, RESERVED]) == 0
    assert json.loads(capsys.readouterr().out)["findings"] == []
    assert cli.main([*options, RESERVED, ORDINARY]) == 0
    assert [item["location"]["path"] for item in json.loads(capsys.readouterr().out)["findings"]] == [ORDINARY]


@pytest.mark.parametrize("engine", ["ast", "text"])
@pytest.mark.parametrize("find", [[], ["--find=name=*.js"]], ids=["direct", "find"])
def test_run_excludes_a_rule_directory_alias_to_an_ordinary_directory(tmp_path, monkeypatch, capsys, engine, find):
    ordinary = _write(tmp_path, ORDINARY, "probe();\n")
    alias = tmp_path / "child/.rules/link"
    alias.parent.mkdir(parents=True)
    if os.name == "nt":
        from _winapi import CreateJunction

        CreateJunction(str(ordinary.parent), str(alias))
    else:
        alias.symlink_to(ordinary.parent, target_is_directory=True)
    monkeypatch.chdir(tmp_path)
    options = ["--run=ast", "--run-lang=JavaScript", "--run-pattern=probe()"] if engine == "ast" else [
        "--run=text", "--run-pattern=probe",
    ]
    options += [*find, "--json", "--"]
    alias_file = (alias / ordinary.name).relative_to(tmp_path).as_posix()

    assert cli.main([*options, alias_file]) == 0
    assert json.loads(capsys.readouterr().out)["findings"] == []
    assert cli.main([*options, alias_file, ORDINARY]) == 0
    report = json.loads(capsys.readouterr().out)
    assert [item["location"]["path"] for item in report["findings"]] == [ORDINARY]
    if find:
        assert report["filters_hint"]["files"] == 1
