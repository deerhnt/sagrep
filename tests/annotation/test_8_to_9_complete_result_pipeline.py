"""Verify occurrence decisions and merged output through real normal Scan.

Run: python -m pytest tests/annotation/test_8_to_9_complete_result_pipeline.py -q
Select cases: python -m pytest tests/annotation/test_8_to_9_complete_result_pipeline.py -q -k zero
"""

from dataclasses import replace
import json
from pathlib import Path

import pytest

from sagrep.config_rule.config_loader import ConfigLoader
from sagrep.config_rule.rule_converter import FilePathConverter
from sagrep.output_build.transformer import FindingConverter
from tests.annotation.support import ObservedRunner


def _runner(root: Path, rules: str, source: str, *, rules_dir: str = ".rules") -> ObservedRunner:
    """Write real rules/source and construct a Scan runner in one path coordinate."""
    (root / rules_dir).mkdir()
    (root / "source").mkdir()
    (root / "source" / "source.js").write_text(source, encoding="utf-8")
    (root / rules_dir / "rules.yml").write_text(
        'id: control\nlanguage: JavaScript\nseverity: warning\nmessage: Control\n'
        'rule: {kind: string, regex: never-present}\n---\n'+rules,
        encoding="utf-8",
    )
    (root / "sgconfig.yml").write_text('ruleDirs: [.gen]\n', encoding="utf-8")
    settings=root / "settings.json"
    settings.write_text(json.dumps({
        "env_path":str(root), "scan_paths":[str(root / "source")],
        "output_text_max":0, "output_lines_max":0, "rules_dir": rules_dir,
    }),encoding="utf-8")
    loader=ConfigLoader()
    config=loader.load(str(settings))
    return ObservedRunner(config,loader.initialize(config,working_path=root))


def test_managed_scan_uses_sgconfig_directory(tmp_path: Path) -> None:
    config_root = tmp_path / "config"
    config_root.mkdir()
    original = _runner(config_root, "", 'const value = "token";')
    runner = ObservedRunner(
        original.config,
        replace(original.env, working_path=tmp_path),
    )

    assert runner._command.working_path == config_root
    assert runner.env.working_path == tmp_path


@pytest.mark.parametrize("injected_transformer", [False, True])
def test_split_base_ast_paths_reach_public_output(
    tmp_path: Path, injected_transformer: bool,
) -> None:
    config_root = tmp_path / "config"
    config_root.mkdir()
    original = _runner(
        config_root,
        'id: selected\nlanguage: JavaScript\nseverity: warning\nmessage: AST\n'
        'files: [./source/source.js]\nrule: {kind: string, regex: needle}\n',
        'const value = "needle";',
    )
    outside = tmp_path / "source"
    outside.mkdir()
    (outside / "source.js").write_text('const value = "needle";', encoding="utf-8")
    transformer = FindingConverter(FilePathConverter(config_root, tmp_path)) if injected_transformer else None
    runner = ObservedRunner(
        replace(original.config, scan_paths=[config_root / "source", outside]),
        replace(original.env, working_path=tmp_path),
        finding_converter=transformer,
    )

    result = runner.run()

    assert result["summary"]["findings"] == 1
    assert result["findings"][0]["location"]["path"] == "config/source/source.js"
    assert result["findings"][0]["rule_id"] == "selected"


@pytest.mark.parametrize(("source", "condition", "expected"), [
    ('const value = "token token";', 'eq: 2', 2),
    ('const value = "token token";', 'eq: 1', 0),
    ('const value = "other";', 'eq: 0', 1),
])
def test_string_occurrence_filtering_reaches_public_output(
    tmp_path: Path, source: str, condition: str, expected: int,
) -> None:
    runner=_runner(tmp_path,
        'id: text-rule\nengine: text\npattern: token\nfiles: [source/*.js]\n'
        'message: String result\nseverity: warning\noccurs: {'+condition+'}\n',source,
    )

    result=runner.run()

    assert result["summary"]["findings"]==expected
    if expected:
        assert {item['rule_id'] for item in result["findings"]}=={'text-rule'}
        assert {item["language"] for item in result["findings"]} == {"raw"}
        assert all('Found ' in item['message'] for item in result["findings"])
        if 'token' not in source:
            assert result["findings"][0]["matched_text"]==''
            assert result["findings"][0]["location"] is None


@pytest.mark.parametrize(("directive", "value", "expected"), [
    ('fire', 'token', 1), ('fire', 'missing', 0),
    ('require', 'missing', 1), ('require', 'token', 0),
    ('deny', 'token', 1), ('deny', 'missing', 0),
    ('require(=1)', 'token', 1), ('fire(>=2)', 'token', 0),
])
def test_comment_condition_defaults_and_overrides(
    tmp_path: Path, directive: str, value: str, expected: int,
) -> None:
    runner=_runner(tmp_path,'',f'// @{directive}: {value}\nconst value = "token";\n')

    result=runner.run()

    assert result["summary"]["findings"]==expected
    if expected:
        item=result["findings"][0]
        assert item['rule_id'] is None
        assert item["location"]["path"]=='source/source.js'
        name = directive.partition("(")[0]
        assert item["annotation"] == name
        prefix = {"fire": "Found text ", "require": "Required text ", "deny": "Disallowed text "}[name]
        predicate = "" if name == "fire" else " was not found" if value == "missing" else " was found"
        assert item["message"] == f'{prefix}"{value}"{predicate} in "source/source.js".'
        if value=='missing':
            assert item["matched_text"]==''
            assert item["location"]["byte_offset"]==0


@pytest.mark.parametrize(("source", "scope", "context"), [
    (
        "// @fire: needle\nconst value = 'needle';\n",
        "global",
        'in "source/source.js"',
    ),
    (
        "// @fire: needle\nclass TestClass { method() { return 'needle'; } }\n",
        "class",
        'in "TestClass" class',
    ),
    (
        "class TestClass {\n  // @fire: needle\n  testMethod() { return 'needle'; }\n}\n",
        "method",
        'in "testMethod" method',
    ),
])
@pytest.mark.parametrize(("options", "message_prefix"), [
    ("", "Found text"),
    ("(regex)", "Matched regex"),
])
def test_comment_annotation_output_uses_the_resolved_scope(
    tmp_path: Path, source: str, scope: str, context: str,
    options: str, message_prefix: str,
) -> None:
    runner = _runner(tmp_path, "", source.replace("@fire", f"@fire{options}", 1))

    report = runner.run()
    finding = report["findings"][0]
    from sagrep.output_build.renderers import JsonRenderer, TextRenderer
    text = TextRenderer().render(report)

    assert finding["message"] == f'{message_prefix} "needle" {context}.'
    assert f"Annotation (@fire / {scope})" in text
    assert "annotation_scope" not in json.loads(JsonRenderer().render(report))["findings"][0]


@pytest.mark.parametrize(("directive", "message"), [
    ("fire", 'Found text "token" in path "source/".'),
    ("deny", 'Disallowed text "token" was found in path "source/".'),
])
def test_yaml_aggregation_and_repeated_directive_identity(tmp_path: Path, directive: str, message: str) -> None:
    runner=_runner(tmp_path,'','const value = "token";\n')
    (tmp_path / 'source' / 'second.js').write_text('const second = "token";',encoding='utf-8')
    rules=tmp_path / 'source' / '.rules'
    rules.mkdir()
    (rules / 'dynamic.yml').write_text(
        'dispatch:\n  language: JavaScript\n  files: [./*.js]\n'
        f'  {directive}(=2): token\n  {directive}(=2): token\n  {directive}(=1): token\n',encoding='utf-8',
    )

    result=runner.run()

    assert result["summary"]["findings"]==4
    assert [item["matched_text"] for item in result["findings"]]==['token']*4
    assert {item["location"]["path"] for item in result["findings"]}=={'source/source.js','source/second.js'}
    from sagrep.output_build.renderers import TextRenderer
    text = TextRenderer().render(result)
    assert text.count(f"Annotation (@{directive} / yaml) (1/2)") == 2
    assert text.count(f"Annotation (@{directive} / yaml) (2/2)") == 2
    assert [finding["message"] for finding in result["findings"]] == [message] * 4


@pytest.mark.parametrize("route", ["yaml", "comment"])
@pytest.mark.parametrize(("options", "expected_total", "conditions"), [
    (">=2, <=5", 5, [">=2", "<=5"]),
    ("=0", 0, ["=0"]),
])
def test_annotation_reports_explicit_count_condition(
    tmp_path: Path, route: str, options: str, expected_total: int, conditions: list[str],
) -> None:
    """Report the evaluated count for matching and zero-match declarations in both routes."""
    from sagrep.output_build.renderers import JsonRenderer, TextRenderer

    term = "token" if expected_total else "absent"
    source = 'emit("token");\n' * 5
    if route == "comment":
        source = f"// @deny({options}): {term}\n" + source
    runner = _runner(tmp_path, "", source, rules_dir=".checks")
    if route == "yaml":
        rules = tmp_path / "source/.checks"
        rules.mkdir()
        (rules / "count.yml").write_text(
            f"dispatch:\n  language: JavaScript\n  files: [./source.js]\n  deny({options}): {term}\n",
            encoding="utf-8",
        )

    report = runner.run()

    findings = json.loads(JsonRenderer().render(report))["findings"]
    assert len(findings) == (expected_total or 1)
    text = TextRenderer().render(report)
    scope = "yaml" if route == "yaml" else "global"
    for position, finding in enumerate(findings, start=1):
        expected = {"conditions": conditions, "total": expected_total}
        if expected_total:
            expected["pos"] = position
            assert f"Annotation (@deny / {scope}) ({position}/{expected_total})" in text
        else:
            assert f"Annotation (@deny / {scope})\n" in text
        assert finding["found_hint"] == {"occurs": expected}
    assert f"Count condition: {' and '.join(conditions)} (actual: {expected_total})" in text
    hidden = json.loads(JsonRenderer(json_output={"found_hint": False}).render(report))
    assert all("found_hint" not in finding for finding in hidden["findings"])


def test_yaml_zero_match_uses_directive_origin_with_no_targets(tmp_path: Path) -> None:
    runner = _runner(tmp_path, '', 'const value = "token";', rules_dir=".checks")
    rules = tmp_path / 'source' / '.checks'
    rules.mkdir()
    raw = (
        '# sample\r\ndispatch:\r\n  language: JavaScript\r\n'
        '  files: [./absent.js]\r\n  require: required\r\n'
    ).encode()
    (rules / 'dynamic.yml').write_bytes(raw)

    result = runner.run()

    assert result["summary"]["findings"] == 1
    item = result["findings"][0]
    assert item["location"] == {
        "kind": "origin",
        "path": "source/.checks/dynamic.yml",
        "line": 5,
        "column": 3,
        "byte_offset": raw.index(b"require:"),
    }
    assert item["matched_text"] == ''
    assert item["language"] == 'JavaScript'
    assert item["message"] == 'Required text "required" was not found in path "source/".'
    from sagrep.output_build.renderers import TextRenderer
    assert "Annotation (@require / yaml)" in TextRenderer().render(result)


def test_string_literal_and_regex_conditions_both_count_the_same_span(tmp_path: Path) -> None:
    runner=_runner(tmp_path,
        'id: text-rule\nengine: text\nregex: token\nfiles: [source/*.js]\n'
        'occurs: {eq: 2}\n','const value = "token";',
    )

    result=runner.run()

    assert result["summary"]["findings"]==2
    assert [item["matched_text"] for item in result["findings"]]==['token','token']
    assert len({item["location"]["byte_offset"] for item in result["findings"]})==1
    assert {item["location"]["line"] for item in result["findings"]}=={1}
    assert {item["location"]["column"] for item in result["findings"]}=={16}


@pytest.mark.parametrize(("pattern", "condition", "expected"), [
    ("token", "eq: 1", 0),
    ("token", "eq: 2", 2),
    ("token", "eq: 0", 0),
    ("missing", "eq: 0", 1),
])
def test_real_ast_occurrence_condition_survives_generated_yaml(
    tmp_path: Path, pattern: str, condition: str, expected: int,
) -> None:
    runner = _runner(
        tmp_path,
        f'id: limited\nlanguage: JavaScript\nmessage: AST count\nseverity: warning\n'
        f'rule: {{kind: string, regex: {pattern}}}\noccurs: {{{condition}}}\n',
        'const value = "token token";',
    )

    result = runner.run()

    assert result["summary"]["findings"] == expected
    if pattern == "missing":
        assert result["findings"][0]["rule_id"] == "limited"
        assert result["findings"][0]["matched_text"] == ""
        assert result["findings"][0]["location"] is None


@pytest.mark.parametrize("options", ["=2", "==2", ">1", ">=2", "<3", "<=2", "!=3", "1=>", "2-", "1-2", ">=1, <=2"])
def test_dynamic_occurrence_option_forms_accept_the_same_count(tmp_path: Path, options: str) -> None:
    runner=_runner(tmp_path,'',f'// @fire({options}): token\nconst value = "token token";')

    result=runner.run()

    assert result["summary"]["findings"]==2


def test_invalid_dynamic_range_reports_marker_origin(tmp_path: Path) -> None:
    runner=_runner(tmp_path,'','// @fire(3-1): token\nconst value = "token";')

    with pytest.raises(ValueError,match=r'source.js.*invalid occurrence option'):
        runner.run()


def test_comment_count_uses_its_method_scope(tmp_path: Path) -> None:
    runner=_runner(tmp_path,'',
        'class Example {\n  // @fire(=1): token\n'
        '  method() { return "token"; }\n  field = "token";\n}\n',
    )

    result=runner.run()

    assert result["summary"]["findings"]==1
    assert result["findings"][0]["location"]["line"]==3


def test_string_and_dynamic_unicode_crlf_positions_are_one_based(tmp_path: Path) -> None:
    runner=_runner(tmp_path,
        'id: text-rule\nengine: text\npattern: token\nfiles: [source/*.js]\n',
        '// @fire: token\r\nconst value = "cafétoken";\r\n',
    )
    source=tmp_path / 'source' / 'source.js'
    # Write exact bytes so the fixture does not normalize CRLF.
    source.write_bytes('// @fire: token\r\nconst value = "cafétoken";\r\n'.encode())

    result=runner.run()

    code=[item for item in result["findings"] if item["location"]["line"]==2]
    assert len(code)==2
    assert {item["location"]["column"] for item in code}=={20}
    raw=source.read_bytes()
    offset=raw.index(b'token',raw.index(b'const'))
    assert {item["location"]["byte_offset"] for item in code}=={offset}
    assert {len(item["matched_text"]) for item in code}=={5}
    assert {item["source_excerpt"] for item in code}=={'const value = "cafétoken";'}


@pytest.mark.parametrize("no_annotations", [False,True])
def test_disabled_comment_processing_keeps_string_results(tmp_path: Path, no_annotations: bool) -> None:
    runner=_runner(tmp_path,
        'id: text-rule\nengine: text\npattern: token\nfiles: [source/*.js]\n',
        '// @fire: token\nconst value = "token";',
    )
    runner.config=replace(runner.config,no_annotations=no_annotations)

    result=runner.run()

    assert [item['rule_id'] for item in result["findings"]]==(['text-rule','text-rule'] if no_annotations else ['text-rule','text-rule',None])


def test_disabled_generation_rebuilds_conditions_without_writes(tmp_path: Path) -> None:
    runner=_runner(tmp_path,
        'id: limited\nlanguage: JavaScript\nmessage: AST count\nseverity: warning\n'
        'rule: {kind: string, regex: token}\noccurs: {eq: 1}\n','const value = "token";',
    )
    assert runner.run()["summary"]["findings"]==1
    generated={path:path.read_bytes() for path in (tmp_path / '.gen').rglob('*.yml')}
    runner.config=replace(runner.config,no_rules_gen=True)
    (tmp_path / 'source' / 'source.js').write_text('const value = "token token";',encoding='utf-8')

    result=runner.run()

    assert result["findings"]==[]
    assert {path:path.read_bytes() for path in generated}==generated


def test_comment_zero_origin_retains_real_marker_position(tmp_path: Path) -> None:
    runner=_runner(tmp_path,'','const value = "token";')
    raw='// sample\r\n// @require: missing\r\nconst value = "token";\r\n'.encode()
    (tmp_path / 'source' / 'source.js').write_bytes(raw)

    item=runner.run()["findings"][0]

    assert item["location"]["path"]=='source/source.js'
    assert item["location"]["line"]==2
    assert item["location"]["column"]==1
    assert item["location"]["byte_offset"]==raw.index(b'// @require')
    assert item["location"]["kind"] == "origin"
    assert item["matched_text"] == ""


@pytest.mark.parametrize('branch',['string','comment'])
def test_normal_scan_without_any_ast_rules_keeps_other_branches(tmp_path: Path, branch: str) -> None:
    runner=_runner(tmp_path,'','// @fire: token\nconst value="token";')
    rules=tmp_path / '.rules' / 'rules.yml'
    if branch=='string':
        rules.write_text('id: text-rule\nengine: text\npattern: token\nfiles: [source/*.js]\n',encoding='utf-8')
    else:
        rules.unlink()

    result=runner.run()

    assert result["summary"]["findings"]==(3 if branch=='string' else 1)
    assert list((tmp_path / '.gen').rglob('*.yml'))==[]


def test_all_branches_share_one_report_across_renderers(tmp_path: Path) -> None:
    from copy import deepcopy
    from sagrep.output_build.renderers import JsonRenderer, TextRenderer

    runner = _runner(tmp_path,
        'id: ast\nlanguage: JavaScript\nrule: {kind: string, regex: token}\n---\n'
        'id: zero\nlanguage: JavaScript\nrule: {kind: string, regex: missing}\noccurs: {eq: 0}\n---\n'
        'id: text\nengine: text\npattern: token\nfiles: [source/*.js]\n',
        '// @fire: token\nconst value = "token";', rules_dir=".checks",
    )
    rules = tmp_path / "source" / ".checks"
    rules.mkdir()
    (rules / "dynamic.yml").write_text(
        'dispatch:\n  language: JavaScript\n  files: [./*.js]\n  require: missing\n', encoding="utf-8",
    )
    report = runner.run()
    original = deepcopy(report)
    assert [finding["rule_id"] for finding in report["findings"]] == ["ast", "zero", "text", "text", None, None]
    assert [finding["location"]["kind"] if finding["location"] else None
            for finding in report["findings"]] == ["match", None, "match", "match", "origin", "match"]
    assert report["summary"] == {"findings": 6, "files": 2,
                                "by_severity": {"error": 4, "warning": 1, "info": 0, "hint": 1}}
    json_report = json.loads(JsonRenderer().render(report))
    assert all("annotation_scope" not in finding for finding in json_report["findings"])
    assert all("annotation_scope" in finding for finding in report["findings"] if "annotation" in finding)
    text = TextRenderer().render(report)
    assert text.startswith("Result: ")
    assert "\nSummary: 6 findings in 2 files\n" in text
    assert text.endswith("\n\n\nCompleted.\n")
    assert report == original
