"""Verify explicit dynamic languages and matching through normal Scan.

Run: python -m pytest tests/annotation/test_7_1_dynamic_language_execution.py -q
Select cases: python -m pytest tests/annotation/test_7_1_dynamic_language_execution.py -q -k runner
"""

from dataclasses import replace
import json
from pathlib import Path
import subprocess

import pytest

from sagrep.annotation import AnnotationFindRule, AnnotationFoundResult, AnnotationMatcher
from sagrep.config_rule.config_loader import ConfigLoader
from tests.annotation.support import ObservedRunner


@pytest.mark.parametrize(("language", "source"), [
    ("JavaScript", '// token\nconst value = "token";'),
    ("jAvAsCrIpT", '// token\nconst value = "token";'),
    ("Python", '# token\nvalue = "token"'),
])
def test_explicit_language_parses_selected_text_files(
    tmp_path: Path, language: str, source: str,
) -> None:
    path = tmp_path / "source.txt"
    path.write_text(source, encoding="utf-8")

    results = AnnotationMatcher().find_matches(
        path, [AnnotationFindRule("token", False)], language=language,
    )

    assert [match.line for match in results[0].found_matches] == [2]


def test_explicit_language_overrides_a_different_known_extension(tmp_path: Path) -> None:
    path = tmp_path / "source.py"
    path.write_text('// token\nconst value = "token";', encoding="utf-8")

    results = AnnotationMatcher().find_matches(
        path, [AnnotationFindRule("token", False)], language="JavaScript",
    )

    assert [match.line for match in results[0].found_matches] == [2]


@pytest.mark.parametrize("language", ["UnknownGrammar", "", "Unknown"])
def test_unsupported_explicit_language_is_rejected(tmp_path: Path, language: str) -> None:
    path = tmp_path / "source.js"
    path.write_text('const value = "token";', encoding="utf-8")

    with pytest.raises(ValueError, match="unsupported dynamic language"):
        AnnotationMatcher().find_matches(
            path, [AnnotationFindRule("token", False)], language=language,
        )


def _runner(root: Path, source_root: Path) -> ObservedRunner:
    """Write a real Scan configuration with an ordinary AST control rule."""
    rules = root / ".rules"
    rules.mkdir()
    (rules / "baseline.yml").write_text(
        'id: baseline\nlanguage: JavaScript\nseverity: warning\n'
        'message: Baseline\nrule: {kind: string, regex: never-present}\n',
        encoding="utf-8",
    )
    (root / "sgconfig.yml").write_text("ruleDirs: [.gen]\n", encoding="utf-8")
    settings = root / "settings.json"
    settings.write_text(json.dumps({
        "env_path": str(root), "sgconfig_path": "sgconfig.yml",
        "scan_paths": [str(source_root)],
    }), encoding="utf-8")
    loader = ConfigLoader()
    config = loader.load(str(settings))
    return ObservedRunner(config, loader.initialize(config, working_path=root))


def _dispatch(source_root: Path, text: str) -> Path:
    """Write one Scan dispatch fixture beneath its source scope."""
    rules = source_root / ".rules"
    rules.mkdir(exist_ok=True)
    path = rules / "dynamic.yml"
    path.write_text(text, encoding="utf-8")
    return path


def test_runner_matches_both_routes_after_one_ast_scan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source_root = tmp_path / "source"
    source_root.mkdir()
    runner = _runner(tmp_path, source_root)
    text_path = source_root / "data.txt"
    text_path.write_text('value = "token"', encoding="utf-8")
    comment_path = source_root / "source.js"
    comment_path.write_text(
        '// @fire(warning): token\n// @require: missing\nconst value = "token";',
        encoding="utf-8",
    )
    origin = _dispatch(source_root,
        'dispatch:\n  languages: [JavaScript, Python]\n  files: [./data.txt]\n'
        '  fire: token\n  fire: token\n'
        '---\ndispatch:\n  language: JavaScript\n  files: [absent.txt]\n  require: missing\n',
    )
    events: list[str] = []
    execute = runner._command.execute
    match = AnnotationMatcher.find_matches

    def execute_ast() -> subprocess.CompletedProcess[str]:
        """Record real AST execution before forwarding to the native command."""
        events.append("ast")
        return execute()

    def find_matches(
        self: AnnotationMatcher, source_path: Path, rules: list[AnnotationFindRule],
        *, language: str | None = None,
    ) -> list[AnnotationFoundResult]:
        """Record real matching calls without replacing their behavior."""
        events.append(source_path.name)
        return match(self, source_path, rules, language=language)

    monkeypatch.setattr(runner._command, "execute", execute_ast)
    monkeypatch.setattr(AnnotationMatcher, "find_matches", find_matches)

    output = runner.run()

    assert events[0] == "ast"
    assert events.count("ast") == 1
    assert events.count("data.txt") == 2  # One parse per effective grammar.
    assert events.count("source.js") == 1
    raw = runner.annotation_matches
    assert len(raw) == 7
    assert len({plan.identity for plan in runner.inputs.rules.dynamic_inputs}) == 5
    for result in raw[:4]:
        assert result.origin_path == origin
        assert [path for path, _match in result.matches] == [text_path.resolve()]
        assert [match.text for _path, match in result.matches] == ["token"]
    assert raw[4].matches == ()
    assert [result.directive.directive_name for result in raw[5:]] == ["fire", "require"]
    assert [len(result.matches) for result in raw[5:]] == [1, 0]
    assert all(result.origin_path == comment_path.resolve() for result in raw[5:])
    assert output["summary"]["findings"] == 6
    assert all(item["location"]["path"] != "source/.rules/dynamic.yml" for item in output["findings"])



@pytest.mark.parametrize("no_annotations", [False, True])
def test_runner_enforces_source_roots_and_resets_raw_results(
    tmp_path: Path, no_annotations: bool,
) -> None:
    source_root = tmp_path / "source"
    source_root.mkdir()
    runner = _runner(tmp_path, source_root)
    runner.config = replace(runner.config, no_annotations=no_annotations)
    inside = source_root / "inside.txt"
    inside.write_text('value = "token"', encoding="utf-8")
    (tmp_path / "outside.txt").write_text('value = "token"', encoding="utf-8")
    _dispatch(source_root,
        'dispatch:\n  language: JavaScript\n  files: [./inside.txt, ../outside.txt]\n  fire: token\n',
    )

    runner.run()

    result = runner.annotation_matches[0]
    assert [path for path, _match in result.matches] == [inside.resolve()]
    assert len(result.matches) == 1
    inside.write_text('value = "other"', encoding="utf-8")
    runner.run()
    assert runner.annotation_matches[0].matches == ()


def test_runner_rejects_unsupported_language_even_without_targets(tmp_path: Path) -> None:
    source_root = tmp_path / "source"
    source_root.mkdir()
    runner = _runner(tmp_path, source_root)
    _dispatch(source_root,
        'dispatch:\n  language: UnknownGrammar\n  files: [absent.txt]\n  fire: token\n',
    )

    with pytest.raises(ValueError, match=r"dynamic.yml.*document 1.*unsupported dynamic language.*UnknownGrammar"):
        runner.run()


def test_runner_shares_one_parse_for_yaml_and_scoped_comment_rules(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source_root = tmp_path / "source"
    source_root.mkdir()
    runner = _runner(tmp_path, source_root)
    path = source_root / "source.js"
    path.write_text(
        'const outside = "token";\nclass Example {\n'
        '  // @fire: token\n  method() { return "token"; }\n}\n',
        encoding="utf-8",
    )
    _dispatch(source_root,
        'dispatch:\n  language: JavaScript\n  files: [./source.js]\n'
        '  fire: token\n  fire: token\n',
    )
    original = AnnotationMatcher.find_matches
    calls: list[int] = []

    def find_matches(
        self: AnnotationMatcher, source_path: Path, rules: list[AnnotationFindRule],
        *, language: str | None = None,
    ) -> list[AnnotationFoundResult]:
        """Observe grouped work while executing the original matcher."""
        calls.append(len(rules))
        return original(self, source_path, rules, language=language)

    monkeypatch.setattr(AnnotationMatcher, "find_matches", find_matches)

    runner.run()

    assert calls == [3]
    phase = runner.annotation_matches
    assert [len(result.matches) for result in phase[:2]] == [2, 2]
    assert [match.line for _path, match in phase[2].matches] == [4]


@pytest.mark.parametrize("route", ["yaml", "comment"])
def test_batch_associates_relative_targets_with_their_real_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, route: str,
) -> None:
    source = tmp_path / "source.js"
    source.write_text('// @fire: token\nconst value = "token";', encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    from sagrep.annotation.comment_annotation import CommentAnnotationRuleExtractor
    from sagrep.annotation.comment_markers import CommentMarkerDiscovery
    from sagrep.annotation.models import CommentDynamicInputs
    from sagrep.config_rule.rule_converter import FilePathConverter
    from sagrep.config_rule.yaml_dynamics import YamlDynamicInputs
    from sagrep.extended_directive.occurs import AnnotationEvaluator
    from sagrep.extended_directive.directives import YamlAnnotationRule
    from sagrep.config_rule.yaml_dynamics import YamlDynamicRuleParser
    from sagrep.output_build.transformer import FindingConverter

    if route == "yaml":
        origin = YamlAnnotationRule("fire", "token", 1, 1, source_path=tmp_path / "rules.yml")
        directive, rule = YamlDynamicRuleParser().parse(origin)
        plans = (YamlDynamicInputs(origin, "JavaScript", directive, rule, (), (Path("source.js"),)),)
        comments = ()
    else:
        directives, rules = CommentAnnotationRuleExtractor().extract(
            source, CommentMarkerDiscovery().discover(source),
        )
        plans = ()
        comments = (CommentDynamicInputs(Path("source.js"), tuple(directives), tuple(rules)),)
    raw = AnnotationMatcher().search_batch(plans, comments, (tmp_path,))
    accepted = AnnotationEvaluator().process(raw)
    findings = FindingConverter(FilePathConverter(tmp_path)).transform_annotations(accepted)

    assert len(findings) == 1
    assert findings[0]["location"]["path"] == "source.js"
    assert findings[0]["matched_text"] == "token"
    assert findings[0]["location"]["line"] == 2
