"""Exercise Scan rule selection through the CLI.

Run all cases: python -m pytest tests/test_rule_filters_cli.py -q
Run cache cases: python -m pytest tests/test_rule_filters_cli.py -q -k cache
"""

import json
from pathlib import Path

import pytest
import yaml

from sagrep import cli
from sagrep.output_build.models import Report
from sagrep.shared.types import JsonObject


def write_rules(path: Path, *documents: JsonObject) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump_all(documents, sort_keys=False), encoding="utf-8")


def raw_rule(rule_id: str) -> JsonObject:
    return {"id": rule_id, "engine": "raw", "pattern": "raw-token", "severity": "info"}


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    common = tmp_path / ".sag/.rules"
    local = tmp_path / "code/.rules"
    write_rules(common / "_sample.yml", raw_rule("sample-common"))
    write_rules(local / "_sample.yml", raw_rule("sample-local"))
    write_rules(
        common / "sample.yml", raw_rule("sample-check"), raw_rule("sample-check-extra"),
        {"id": "log-call", "languages": ["Python", "JavaScript"],
         "rule": {"pattern": "emit($A)"}, "severity": "info"},
    )
    write_rules(common / "sample-extra.yaml", raw_rule("watch-sample"))
    write_rules(common / "resample.yml", raw_rule("resample"))
    write_rules(local / "dispatch.yml", {"dispatch": {"language": "Python", "deny(warning)": "yaml-token"}})
    (tmp_path / "code/calls.py").write_text(
        '# @deny(warning): comment-token\n# @todo: follow up\ntext = "raw-token yaml-token comment-token"\nemit(1)\n',
        encoding="utf-8",
    )
    (tmp_path / "code/calls.js").write_text("emit(2);\n", encoding="utf-8")
    (tmp_path / "sgconfig.yml").write_text("ruleDirs: [.sag/.gen]\n", encoding="utf-8")
    (tmp_path / "sag-config.json").write_text(
        json.dumps({"env_path": ".sag", "scan_paths": ["code"]}), encoding="utf-8",
    )
    return tmp_path


def scan(capsys: pytest.CaptureFixture[str], *options: str) -> Report:
    status = cli.main([*options, "--json"])
    captured = capsys.readouterr()
    assert status == 0, captured
    return json.loads(captured.out)


ACTIVE_IDS = {"sample-check", "sample-check-extra", "watch-sample", "resample"}
DORMANT_IDS = {"sample-common", "sample-local"}
LOG_IDS = {"log-call-py", "log-call-js"}
ALL_IDS = ACTIVE_IDS | DORMANT_IDS | LOG_IDS


def test_help_lists_rule_yml_selector(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as raised:
        cli.main(["--help"])
    assert raised.value.code == 0
    assert "--rule-yml PATTERN" in capsys.readouterr().out


@pytest.mark.parametrize(("options", "ids", "annotations"), [
    ([], ACTIVE_IDS | LOG_IDS, ["comment-token", "follow up", "yaml-token"]),
    (["--rule-yml=samp"], ALL_IDS, []),
    (["--rule-yml", "sample"], ALL_IDS, []),
    (["--rule-yml=amp"], ALL_IDS, []),
    (["--rule-yml=_samp"], DORMANT_IDS, []),
    (["--rule-yml=_sample"], DORMANT_IDS, []),
    (["--rule-yml=sample-extra"], {"watch-sample"}, []),
    (["--rule-yml=sample.yml"], ALL_IDS - {"watch-sample"}, []),
    (["--rule-yml=^samp"], {"sample-check", "sample-check-extra", "watch-sample"} | LOG_IDS, []),
    (["--rule-yml=sample$"], set(), []),
    (["--rule-yml=sample[.]yml$"], ALL_IDS - {"watch-sample"}, []),
    (["--rule-yml=^sample[.]yml$"], {"sample-check", "sample-check-extra"} | LOG_IDS, []),
    (["--rule-yml=^_sample[.]yml$"], DORMANT_IDS, []),
    (["--rule-yml=SAMPLE"], set(), []),
    (["--rule-yml=(?i)SAMPLE"], ALL_IDS, []),
    (["--rule-yml=samp", "--rule-yml=dispatch", "--rule-yml=sample"], ALL_IDS, ["yaml-token"]),
    (["--rule-yml=^dispatch[.]yml$"], set(), ["yaml-token"]),
    (["--rule-yml=^missing[.]yml$"], set(), []),
    (["--rule-id=samp"], ACTIVE_IDS, []),
    (["--rule-id", "sample"], ACTIVE_IDS, []),
    (["--rule-id=amp"], ACTIVE_IDS, []),
    (["--rule-id=sample-check"], {"sample-check", "sample-check-extra"}, []),
    (["--rule-id=extra"], {"sample-check-extra"}, []),
    (["--rule-id=^samp"], {"sample-check", "sample-check-extra"}, []),
    (["--rule-id=sample$"], {"watch-sample", "resample"}, []),
    (["--rule-id=^sample$"], set(), []),
    (["--rule-id=^sample-check$"], {"sample-check"}, []),
    (["--rule-id=SAMPLE"], set(), []),
    (["--rule-id=(?i)SAMPLE"], ACTIVE_IDS, []),
    (["--rule-id=^log-call$"], LOG_IDS, []),
    (["--rule-id=log-call-py"], {"log-call-py"}, []),
    (["--rule-id=samp", "--rule-id=log-call"], ACTIVE_IDS | LOG_IDS, []),
    (["--rule-id=@deny"], set(), ["comment-token", "yaml-token"]),
    (["--rule-id=deny"], set(), []),
    (["--rule-id=^deny$"], set(), []),
    (["--rule-id=@deny", "--rule-id=@todo", "--rule-id=^sample-check$"],
     {"sample-check"}, ["comment-token", "follow up", "yaml-token"]),
    (["--rule-id=@deny", "--no-annotations"], set(), ["yaml-token"]),
    (["--rule-id=^sample-local$"], set(), []),
    (["--rule-yml=samp", "--rule-id=local"], {"sample-local"}, []),
    (["--rule-yml=sample", "--rule-id=check"], {"sample-check", "sample-check-extra"}, []),
    (["--rule-yml=^dispatch[.]yml$", "--rule-id=@deny"], set(), ["yaml-token"]),
    (["--rule-yml=sample|dispatch", "--rule-id=@deny"], set(), ["yaml-token"]),
    (["--rule-yml=^_sample[.]yml$", "--rule-id=^sample-local$"], {"sample-local"}, []),
    (["--rule-yml=^sample[.]yml$", "--rule-id=^log-call-js$"], {"log-call-js"}, []),
    (["--rule-yml=^samp[a-z]{2,2}(?:[;]missing)?[.]yml$",
      "--rule-id=^sample-chec[k]{1,1}(?:[;]missing)?$"], {"sample-check"}, []),
])
def test_scan_rule_selection(
    project: Path, capsys: pytest.CaptureFixture[str], options: list[str],
    ids: set[str], annotations: list[str],
) -> None:
    report = scan(capsys, *options)
    findings = report["findings"]
    assert sorted(finding["rule_id"] for finding in findings if "annotation" not in finding) == sorted(ids)
    assert sorted(finding["matched_text"] or finding["message"]
                  for finding in findings if "annotation" in finding) == annotations


@pytest.mark.parametrize(("options", "message"), [
    (["--rule-yml="], "--rule-yml"),
    (["--rule-id", "   "], "--rule-id"),
    (["--rule-yml=["], "invalid regex"),
    (["--rule-id=["], "invalid regex"),
    (["--rule-id=@den"], "unknown annotation"),
    (["--rule-id=@does-not-exist"], "unknown annotation"),
    (["--rule-id=@apply"], "select the component ID"),
    (["--rule-filter", "sample"], "--rule-filter"),
    (["--rule-filter=sample"], "--rule-filter"),
    (["--raw", "--pattern=value", "--rule-yml=sample"], "only available in Scan"),
    (["--ast", "--pattern=emit($A)", "--rule-id=sample"], "only available in Scan"),
])
def test_invalid_scan_rule_selectors(
    capsys: pytest.CaptureFixture[str], options: list[str], message: str,
) -> None:
    with pytest.raises(SystemExit) as raised:
        cli.main(options)
    assert raised.value.code == 2
    captured = capsys.readouterr()
    assert message in captured.err
    assert not captured.out


def test_new_cli_selection_replaces_saved_legacy_filter(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    settings = project / "sag-config.json"
    saved = json.loads(settings.read_text(encoding="utf-8"))
    settings.write_text(json.dumps({**saved, "filter": "file:missing;@todo"}), encoding="utf-8")
    assert scan(capsys)["summary"]["findings"] == 1
    assert scan(capsys, "--rule-yml=dispatch")["filters_hint"] == {"rules": 0}
    report = scan(capsys, "--rule-yml=dispatch", "--rule-id=@deny")
    assert report["filters_hint"] == {"rules": 0}
    assert [finding["matched_text"] for finding in report["findings"]] == ["yaml-token"]
    assert scan(capsys, "--rule-id=@deny").get("filters_hint", {}) == {}


@pytest.mark.parametrize(("expression", "ids", "annotations"), [
    ("file:sample", ALL_IDS, []),
    ("file:sample;@deny", ALL_IDS, ["comment-token"]),
    ("file:dispatch;@deny", set(), ["comment-token", "yaml-token"]),
])
def test_saved_filter_preserves_filename_and_annotation_selection(
    project: Path, capsys: pytest.CaptureFixture[str], expression: str,
    ids: set[str], annotations: list[str],
) -> None:
    settings = project / "sag-config.json"
    saved = json.loads(settings.read_text(encoding="utf-8"))
    settings.write_text(json.dumps({**saved, "filter": expression}), encoding="utf-8")
    findings = scan(capsys)["findings"]
    assert sorted(finding["rule_id"] for finding in findings if "annotation" not in finding) == sorted(ids)
    assert sorted(finding["matched_text"] for finding in findings if "annotation" in finding) == annotations


def test_appended_common_root_uses_configured_rule_directory(
    project: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    settings = project / "sag-config.json"
    saved = json.loads(settings.read_text(encoding="utf-8"))
    settings.write_text(json.dumps({
        **saved, "rules_dir": "custom-rules", "append_rules_paths": ["extra"],
    }), encoding="utf-8")
    (project / ".sag/custom-rules").mkdir()
    write_rules(project / "extra/custom-rules/_sample.yml", raw_rule("sample-appended"))
    write_rules(project / "extra/custom-rules/_examples/checks.yml", raw_rule("sample-active"))
    assert [finding["rule_id"] for finding in scan(capsys, "--rule-id=sample")["findings"]] == ["sample-active"]
    assert [finding["rule_id"] for finding in scan(capsys, "--rule-yml=_samp")["findings"]] == ["sample-appended"]


def test_selected_nested_local_file_keeps_its_source_scope(
    project: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    write_rules(project / "code/nested/.rules/_nested.yml", raw_rule("sample-nested"))
    (project / "code/nested/calls.py").write_text('text = "raw-token"\n', encoding="utf-8")
    report = scan(capsys, "--rule-yml=_nested")
    assert [finding["location"]["path"] for finding in report["findings"]] == ["code/nested/calls.py"]


def test_annotation_selection_preserves_reserved_origin_exclusion(
    project: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    write_rules(project / "code/.rules/dispatch.yml", {"dispatch": {"language": "Python", "todo": "YAML reminder"}})
    report = scan(capsys, "--rule-yml=dispatch", "--rule-id=@todo")
    assert report["findings"] == []
    assert report["filters_hint"] == {"rules": 0}


def test_dormant_malformed_file_is_only_read_on_filename_selection(
    project: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    path = project / "code/.rules/_broken.yml"
    path.write_text("id: [\n", encoding="utf-8")
    assert scan(capsys, "--rule-id=sample")["summary"]["findings"] == len(ACTIVE_IDS)
    assert cli.main(["--rule-yml=broken", "--json"]) == 1
    captured = capsys.readouterr()
    assert "_broken.yml" in captured.err
    assert not captured.out


def test_duplicate_ids_in_enabled_files_are_validated_before_id_filtering(
    project: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    write_rules(project / "code/.rules/_sample.yml", raw_rule("sample-common"))
    assert scan(capsys, "--rule-id=sample-common")["summary"]["findings"] == 0
    assert cli.main(["--rule-yml=_sample", "--rule-id=absent", "--json"]) == 1
    assert "sample-common" in capsys.readouterr().err


def test_yaml_apply_requires_selected_component_file(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write_rules(project / ".sag/.rules/_component.yml", {
        "id": "component-call", "component": True, "languages": ["Python", "JavaScript"],
        "rule": {"pattern": "emit($A)"}, "severity": "info",
    })
    assert scan(capsys, "--rule-yml=_component", "--rule-id=component-call")["findings"] == []
    write_rules(project / "code/.rules/dispatch.yml", {
        "dispatch": {"languages": ["Python", "JavaScript"], "apply": "component-call"},
    })
    assert cli.main(["--rule-id=component-call", "--json"]) == 1
    captured = capsys.readouterr()
    assert "component-call" in captured.err and "dispatch.yml" in captured.err
    assert cli.main(["--rule-yml=dispatch", "--rule-id=component-call", "--json"]) == 1
    assert "component-call" in capsys.readouterr().err
    report = scan(capsys, "--rule-yml=dispatch", "--rule-yml=_component", "--rule-id=^component-call-py$")
    assert [finding["rule_id"] for finding in report["findings"]] == ["component-call-py"]


def test_comment_apply_remains_a_named_rule_with_filename_filter(
    project: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    write_rules(project / ".sag/.rules/_component.yml", {
        "id": "component-call", "component": True, "language": "Python",
        "rule": {"pattern": "emit($A)"}, "severity": "info",
    })
    (project / "code/calls.py").write_text("# @apply: component-call\nemit(1)\n", encoding="utf-8")
    report = scan(capsys, "--rule-yml=_component", "--rule-id=component-call")
    assert [finding["rule_id"] for finding in report["findings"]] == ["component-call"]


def test_cached_ast_rules_validate_against_default_dormant_exclusion(
    project: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    write_rules(project / ".sag/.rules/_ast.yml", {
        "id": "dormant-ast", "language": "Python", "rule": {"pattern": "emit($A)"}, "severity": "info",
    })
    options = ("--rule-yml=^_ast[.]yml$",)
    assert [finding["rule_id"] for finding in scan(capsys, *options)["findings"]] == ["dormant-ast"]
    assert scan(capsys, *options, "--no-rules-generation")["filters_hint"] == {"rules": 1}
    assert cli.main(["--no-rules-generation", "--json"]) == 1
    assert "cached native rules differ" in capsys.readouterr().err
