"""Exercise missing Scan configuration through the real CLI and filesystem.

Run: python -m pytest tests/test_configuration_setup.py -q
Focus: python -m pytest tests/test_configuration_setup.py -q -k interactive
"""

import builtins
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import shutil

import pytest
import yaml

from sagrep import cli
from sagrep.config_rule.config_loader import ConfigLoader
from sagrep.config_rule.config_setup import inspect_setup, write_setup


def test_defaults_only_loader_uses_cwd_without_json_discovery(tmp_path, monkeypatch):
    # Request: ignore JSON -> Test: resolve default settings and CLI overrides without JSON access.
    monkeypatch.chdir(tmp_path)
    loader = ConfigLoader()

    def forbidden_json(*args, **kwargs):
        raise AssertionError("defaults-only configuration accessed JSON")

    monkeypatch.setattr(loader, "_read_config", forbidden_json)
    monkeypatch.setattr(loader.path_resolver, "resolve_config_file", forbidden_json)
    args = cli.build_arg_parser().parse_args(["--gitignore", "0", "--separate", "0"])
    config = loader.load(None, args=args)
    assert config.config_file is None
    assert config.scan_paths == [tmp_path]
    assert config.raw_scan_paths == (".",)
    assert config.env_path == tmp_path / ".sag"
    assert config.sgconfig_path == tmp_path / "sgconfig.yml"
    assert not config.use_gitignore
    assert not config.separate


@pytest.mark.parametrize("settings_name", ["sag-config.json", ".sag/sag-config.json"])
@pytest.mark.parametrize("contents", [None, "not JSON", '{"env_path":"missing","scan_paths":["missing"],"no_rules_gen":true}'])
def test_ignore_config_bypasses_json_and_preserves_files(tmp_path, monkeypatch, capsys, settings_name, contents):
    # Request: ignore existing and missing JSON -> Test: normal native Scan does not load or create settings.
    make_project(tmp_path)
    native = tmp_path / "sgconfig.yml"
    native.write_text("ruleDirs: [.sag/.gen]\n# preserve\n", encoding="utf-8")
    native_bytes = native.read_bytes()
    settings = tmp_path / settings_name
    if contents is not None:
        settings.parent.mkdir(parents=True, exist_ok=True)
        settings.write_text(contents, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    output = terminal(monkeypatch)

    def forbidden_read(*args, **kwargs):
        raise AssertionError("JSON was read")

    monkeypatch.setattr(ConfigLoader, "_read_config", forbidden_read)
    assert cli.main(["--ignore-config", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["summary"]["findings"] == 1
    assert "Create missing" not in output.getvalue()
    assert native.read_bytes() == native_bytes
    assert settings.exists() == (contents is not None)
    if contents is not None:
        assert settings.read_text(encoding="utf-8") == contents
    assert not (tmp_path / (".sag/sag-config.json" if settings_name == "sag-config.json" else "sag-config.json")).exists()


@pytest.mark.parametrize("existing_json", [False, True])
def test_ignore_config_creates_only_native_yaml_then_reuses_rules(tmp_path, monkeypatch, capsys, existing_json):
    # Request: keep YAML setup -> Test: consent creates YAML without JSON and subsequent reuse stays read-only.
    make_project(tmp_path)
    settings = tmp_path / "sag-config.json"
    if existing_json:
        settings.write_text("broken JSON", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    output = terminal(monkeypatch)
    arguments = ["--ignore-config", "--json"]
    assert cli.main(arguments) == 0
    assert json.loads(capsys.readouterr().out)["summary"]["findings"] == 1
    native = tmp_path / "sgconfig.yml"
    assert yaml.safe_load(native.read_text()) == {"ruleDirs": [".sag/.gen"]}
    generated = {path: path.read_bytes() for path in (tmp_path / ".sag/.gen").rglob("*") if path.is_file()}
    assert generated
    assert cli.main([*arguments, "--no-rules-generation"]) == 0
    assert json.loads(capsys.readouterr().out)["summary"]["findings"] == 1
    assert all(path.read_bytes() == data for path, data in generated.items())
    assert output.getvalue().count("Create missing configuration files? [y/N]") == 1
    assert "sag-config.json" not in output.getvalue()
    assert list(tmp_path.rglob("sag-config.json")) == ([settings] if existing_json else [])
    if existing_json:
        assert settings.read_text(encoding="utf-8") == "broken JSON"


@pytest.mark.parametrize("options,answer", [([], "no\n"), ([], ""), (["--dry-run"], "yes\n"), (["--no-rules-generation"], "yes\n")])
def test_ignore_config_protected_setup_never_writes(tmp_path, monkeypatch, capsys, options, answer):
    # Request: preserve setup safeguards -> Test: decline, EOF, preview, and reuse never create native or JSON files.
    (tmp_path / "sample.js").write_text("emit(1);\n")
    monkeypatch.chdir(tmp_path)
    output = terminal(monkeypatch, answer)
    assert cli.main(["--ignore-config", *options]) == 1
    assert capsys.readouterr().out == ""
    assert not (tmp_path / "sgconfig.yml").exists()
    assert not (tmp_path / ".sag").exists()
    assert not (tmp_path / "sag-config.json").exists()
    assert "sag-config.json" not in output.getvalue()
    if "--dry-run" in options:
        assert "ruleDirs" in output.getvalue()
        assert "Create missing configuration files?" not in output.getvalue()


@pytest.mark.parametrize("arguments", [["--config", "other.json"], ["--run", "text", "--run-pattern", "needle"], ["--run", "ast", "--run-pattern", "foo($A)", "--run-lang", "JavaScript"]])
def test_ignore_config_rejects_incompatible_modes(tmp_path, monkeypatch, capsys, arguments):
    # Request: Scan-only defaults mode -> Test: reject conflicting config/Run options before filesystem work.
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as result:
        cli.main(["--ignore-config", *arguments])
    assert result.value.code == 2
    assert "--ignore-config" in capsys.readouterr().err
    assert not list(tmp_path.iterdir())


def test_ignore_config_runs_ast_text_and_both_annotation_routes(tmp_path, monkeypatch, capsys):
    # Request: consistent defaults-only source scope -> Test: all Scan routes use cwd.
    rules = tmp_path / ".sag/.rules"
    rules.mkdir(parents=True)
    (tmp_path / "source").mkdir()
    (tmp_path / "source/sample.js").write_text('// @require: COMMENT_MISSING\n// @todo: review\nemit("TOKEN");\n')
    (tmp_path / "sgconfig.yml").write_text("ruleDirs: [.sag/.gen]\n")
    (rules / "checks.yml").write_text(
        "id: ast-check\nlanguage: JavaScript\nrule: {pattern: 'emit($A)'}\n"
        "---\nid: text-check\nengine: text\npattern: TOKEN\nfiles: [source/sample.js]\n",
        encoding="utf-8",
    )
    (tmp_path / "source/.rules").mkdir()
    (tmp_path / "source/.rules/dispatch.yml").write_text(
        "dispatch:\n  language: JavaScript\n  files: [./sample.js]\n  items:\n"
        "    - require: YAML_MISSING\n    - fire: TOKEN\n    - info: YAML note\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    terminal(monkeypatch)
    assert cli.main(["--ignore-config", "--json"]) == 1
    findings = json.loads(capsys.readouterr().out)["findings"]
    assert len(findings) == 5
    assert {finding["rule_id"] for finding in findings if finding["rule_id"]} == {"ast-check", "text-check"}
    origins = [finding for finding in findings if finding["location"]["kind"] == "origin"]
    assert len(origins) == 2
    assert {finding["message"] for finding in origins if finding["severity"] in {"info", "warning"}} == {"review"}
    assert sum(finding.get("annotation") == "fire" and finding["location"]["path"] == "source/sample.js" for finding in findings) == 1
    assert not list(tmp_path.rglob("sag-config.json"))


def test_common_rules_keep_ownership_when_json_scan_root_contains_environment(tmp_path, monkeypatch, capsys):
    # Request: consistent root discovery -> Test: a Common file is loaded once when Scan includes its directory.
    make_project(tmp_path)
    (tmp_path / "sag-config.json").write_text('{"scan_paths":["."]}')
    (tmp_path / "sgconfig.yml").write_text("ruleDirs: [.sag/.gen]\n")
    monkeypatch.chdir(tmp_path)
    assert cli.main(["--json"]) == 0
    assert json.loads(capsys.readouterr().out)["summary"]["findings"] == 1


@pytest.mark.parametrize("stream_name", ["stdin", "stderr"])
def test_ignore_config_missing_yaml_requires_terminal_streams(tmp_path, monkeypatch, capsys, stream_name):
    # Request: retain terminal consent -> Test: either nonterminal stream prevents native setup.
    monkeypatch.chdir(tmp_path)
    output = terminal(monkeypatch)
    monkeypatch.setattr(getattr(cli.sys, stream_name), "isatty", lambda: False)
    assert cli.main(["--ignore-config"]) == 1
    assert capsys.readouterr().out == ""
    assert "rerun Scan in a terminal" in output.getvalue()
    assert "Create missing configuration files?" not in output.getvalue()
    assert not list(tmp_path.iterdir())


def test_ignore_config_approved_yaml_setup_creates_empty_common_directory(tmp_path, monkeypatch, capsys):
    # Request: preserve YAML-only setup -> Test: an empty project initializes defaults without JSON.
    monkeypatch.chdir(tmp_path)
    terminal(monkeypatch)
    assert cli.main(["--ignore-config", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["summary"]["findings"] == 0
    assert (tmp_path / ".sag/.rules").is_dir()
    assert (tmp_path / "sgconfig.yml").is_file()
    assert not list(tmp_path.rglob("sag-config.json"))


def test_ignore_config_complete_native_setup_does_not_bootstrap_rules(tmp_path, monkeypatch, capsys):
    # Request: preserve existing validation -> Test: existing YAML does not trigger missing-rule creation.
    (tmp_path / "sgconfig.yml").write_text("ruleDirs: [.sag/.gen]\n")
    monkeypatch.chdir(tmp_path)
    output = terminal(monkeypatch)
    assert cli.main(["--ignore-config"]) == 1
    assert "rules path does not exist" in output.getvalue()
    assert "Create missing" not in output.getvalue()
    assert not (tmp_path / ".sag").exists()


def test_ignore_config_dry_run_logs_defaults_without_loading_json(tmp_path, monkeypatch, capsys):
    # Request: explain defaults-only diagnostics -> Test: existing YAML previews with no settings provenance or writes.
    make_project(tmp_path)
    (tmp_path / "sgconfig.yml").write_text("ruleDirs: [.sag/.gen]\n")
    monkeypatch.chdir(tmp_path)
    output = terminal(monkeypatch)
    assert cli.main(["--ignore-config", "--dry-run", "--verbose=1"]) == 0
    assert "--config sgconfig.yml" in capsys.readouterr().out
    assert "settings_path=(none)" in output.getvalue()
    assert not (tmp_path / ".sag/.gen").exists()
    assert not list(tmp_path.rglob("sag-config.json"))


class Terminal(StringIO):
    def isatty(self) -> bool:
        return True


def make_project(root: Path) -> None:
    """Create one source and Common AST check without configuration files."""
    (root / "code").mkdir(parents=True)
    (root / "code/sample.js").write_text("emit(1);\n", encoding="utf-8")
    rules = root / ".sag/.rules"
    rules.mkdir(parents=True)
    (rules / "check.yml").write_text(
        "id: setup-check\nlanguage: JavaScript\nrule: {pattern: 'emit($A)'}\n",
        encoding="utf-8",
    )


def terminal(monkeypatch, answer: str = "yes\n") -> Terminal:
    """Provide terminal consent while leaving report stdout independently captured."""
    output = Terminal()
    monkeypatch.setattr(cli.sys, "stdin", Terminal(answer))
    monkeypatch.setattr(cli.sys, "stderr", output)
    return output


def plan_for(root: Path, *options: str):
    """Inspect the same arguments consumed by the Scan CLI without any writes."""
    args = cli.build_arg_parser().parse_args(["--config", str(root), *options])
    return inspect_setup(args.config, args=args, extra_args=[])


def test_interactive_setup_creates_missing_files_then_runs_scan(tmp_path, monkeypatch, capsys):
    # Request: implement approved setup -> Test: consent creates configuration and continues Scan.
    make_project(tmp_path)
    output = terminal(monkeypatch, " YES \n")
    monkeypatch.chdir(tmp_path)

    assert cli.main(["--json"]) == 0

    assert (tmp_path / "sag-config.json").is_file()
    values = json.loads((tmp_path / "sag-config.json").read_text())
    assert values["scan_paths"] == ["code"]
    assert yaml.safe_load((tmp_path / "sgconfig.yml").read_text()) == {"ruleDirs": [".sag/.gen"]}
    assert json.loads(capsys.readouterr().out)["summary"] == {
        "findings": 1, "files": 1,
        "by_severity": {"error": 0, "warning": 0, "info": 0, "hint": 1},
    }
    assert "Create missing configuration files? [y/N]" in output.getvalue()
    assert "emit(1)" not in output.getvalue()


def test_existing_json_preserves_bytes_when_yaml_is_created(tmp_path, monkeypatch, capsys):
    # Request: separated settings -> Test: native ruleDirs is relative to its own parent.
    make_project(tmp_path)
    (tmp_path / "settings").mkdir()
    settings = tmp_path / "settings/custom.json"
    contents = b'{"env_path":"../.sag", "sgconfig_path":"../native/sgconfig.yml", "scan_paths":["../code"]}\n'
    settings.write_bytes(contents)
    terminal(monkeypatch)

    assert cli.main(["--config", str(settings), "--json"]) == 0

    assert (tmp_path / "native/sgconfig.yml").is_file()
    assert yaml.safe_load((tmp_path / "native/sgconfig.yml").read_text()) == {"ruleDirs": ["../.sag/.gen"]}
    assert settings.read_bytes() == contents
    assert json.loads(capsys.readouterr().out)["summary"]["findings"] == 1


def test_missing_json_reuses_default_yaml_without_rewriting(tmp_path, monkeypatch, capsys):
    # Request: check the default YAML -> Test: preserve its bytes when creating JSON.
    make_project(tmp_path)
    native = tmp_path / "sgconfig.yml"
    contents = b'ruleDirs: [.sag/.gen]\n# keep this custom comment\n'
    native.write_bytes(contents)
    terminal(monkeypatch)

    assert cli.main(["--config", str(tmp_path), "--json"]) == 0

    assert (tmp_path / "sag-config.json").is_file()
    values = json.loads((tmp_path / "sag-config.json").read_text())
    assert values["sgconfig_path"] == "sgconfig.yml"
    assert native.read_bytes() == contents
    assert json.loads(capsys.readouterr().out)["summary"]["findings"] == 1


@pytest.mark.parametrize("arguments", [[], ["--dry-run"], ["--no-rules-generation"]])
def test_protected_modes_never_create_setup(tmp_path, monkeypatch, capsys, arguments):
    # Request: protected modes -> Test: missing setup never writes in non-interactive use.
    make_project(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli.sys, "stdin", StringIO("yes\n"))

    assert cli.main([*arguments, "--json"]) == 1

    assert not (tmp_path / "sag-config.json").exists()
    assert not (tmp_path / "sgconfig.yml").exists()
    assert not (tmp_path / ".sag/.gen").exists()
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("answer", ["no\n", "", "\n"])
def test_declining_setup_does_not_create_files(tmp_path, monkeypatch, capsys, answer):
    # Request: consent before writes -> Test: decline and EOF leave inputs intact.
    make_project(tmp_path)
    terminal(monkeypatch, answer)

    assert cli.main(["--config", str(tmp_path), "--json"]) == 1

    assert not (tmp_path / "sag-config.json").exists()
    assert not (tmp_path / "sgconfig.yml").exists()
    assert capsys.readouterr().out == ""


def test_nested_json_does_not_suppress_default_setup_prompt(tmp_path, monkeypatch, capsys):
    # Request: no recursive discovery -> Test: nested JSON does not replace a missing default file.
    make_project(tmp_path)
    nested = tmp_path / "settings"
    nested.mkdir()
    settings = nested / "sag-config.json"
    settings.write_text(json.dumps({"env_path": "../.sag", "scan_paths": ["../code"], "sgconfig_path": "../sgconfig.yml"}))
    (tmp_path / "sgconfig.yml").write_text("ruleDirs: [.sag/.gen]\n")
    output = terminal(monkeypatch, "no\n")

    assert cli.main(["--config", str(tmp_path), "--json"]) == 1

    assert capsys.readouterr().out == ""
    assert "Create missing configuration files? [y/N]" in output.getvalue()
    assert settings.is_file()
    assert not (tmp_path / "sag-config.json").exists()



def test_missing_explicit_filename_is_not_replaced_by_another_json(tmp_path):
    # Request: explicit destination -> Test: another named settings file does not replace it.
    make_project(tmp_path)
    other = tmp_path / "sag-config.json"
    other.write_text("{}")
    plan = plan_for(tmp_path / "custom.json")
    assert plan.settings_path == tmp_path / "custom.json"
    assert plan.settings_text is not None
    assert other.read_text() == "{}"


def test_ambiguous_common_directories_do_not_write(tmp_path):
    # Request: preserve rule ownership -> Test: conflicting Common roots remain an error.
    make_project(tmp_path)
    for name in ("a", "b"):
        (tmp_path / name / ".rules").mkdir(parents=True)
    with pytest.raises(ValueError, match="multiple .*candidates") as error:
        plan_for(tmp_path)
    assert str(tmp_path / "a") in str(error.value)
    assert str(tmp_path / "b") in str(error.value)
    assert not (tmp_path / "sag-config.json").exists()


def test_scan_rules_and_generated_sources_are_not_common_inference(tmp_path):
    # Request: source-local rule ownership -> Test: generated source files do not become roots.
    make_project(tmp_path)
    (tmp_path / "code/.rules").mkdir()
    (tmp_path / "code/.gen").mkdir()
    (tmp_path / "code/.gen/generated.py").write_text("pass")
    (tmp_path / ".gen").mkdir()
    (tmp_path / ".gen/generated.js").write_text("fake()")
    (tmp_path / "root.py").write_text("pass")
    plan = plan_for(tmp_path)
    assert plan.sources == (tmp_path / "code", tmp_path / "root.py")
    assert plan.rules_path == tmp_path / ".sag/.rules"
    assert "append_rules_paths" not in json.loads(plan.settings_text)


@pytest.mark.parametrize("options", [(), ("--gitignore=0",)])
def test_inferred_sources_respect_gitignore(tmp_path, options):
    # Request: effective Gitignore -> Test: disabling it changes the bounded source inventory.
    make_project(tmp_path)
    (tmp_path / ".gitignore").write_text("code/\n")
    if options:
        assert plan_for(tmp_path, *options).sources == (tmp_path / "code",)
    else:
        assert plan_for(tmp_path).sources == (tmp_path,)


def test_gitignored_default_configuration_is_still_reused(tmp_path):
    # Request: default-path lookup -> Test: Gitignore cannot hide the default YAML.
    make_project(tmp_path)
    (tmp_path / "sgconfig.yml").write_text("ruleDirs: [.sag/.gen]\n")
    (tmp_path / ".gitignore").write_text("sgconfig.yml\n")
    plan = plan_for(tmp_path)
    assert plan.native_path == tmp_path / "sgconfig.yml"
    assert plan.native_text is None


@pytest.mark.parametrize("contents", ["ruleDirs: [authored]\n", "ruleDirs: [a/.gen, b/.gen]\n", "[not-a-mapping]\n", "ruleDirs: [\n"])
def test_native_configuration_requires_unambiguous_generated_root(tmp_path, contents):
    # Request: conservative native reuse -> Test: do not guess an authored or malformed directory.
    make_project(tmp_path)
    native = tmp_path / "sgconfig.yml"
    native.write_text(contents)
    with pytest.raises(ValueError):
        plan_for(tmp_path)
    assert native.read_text() == contents
    assert not (tmp_path / "sag-config.json").exists()


def test_empty_project_uses_selected_scope_as_default_source(tmp_path):
    # Request: approved setup creates files -> Test: source evidence is optional for default settings.
    (tmp_path / "notes.txt").write_text("plain text")
    plan = plan_for(tmp_path)
    assert plan.sources == (tmp_path,)
    assert json.loads(plan.settings_text)["scan_paths"] == ["."]
    assert not (tmp_path / "sag-config.json").exists()


def test_approved_project_without_common_rules_creates_empty_directory(tmp_path):
    # Request: no fabricated rules -> Test: only the needed empty Common directory is created.
    (tmp_path / "sample.js").write_text("emit(1)")
    plan = plan_for(tmp_path)
    write_setup(plan)
    assert plan.rules_path.is_dir()
    assert list(plan.rules_path.iterdir()) == []
    assert not plan.generated_path.exists()
    assert ConfigLoader().load(str(plan.settings_path)).scan_paths == [tmp_path / "sample.js"]


def test_blocked_native_parent_is_rejected_before_json_write(tmp_path):
    # Request: validate the full proposal -> Test: blocked required paths cause no first write.
    make_project(tmp_path)
    settings = tmp_path / "sag-config.json"
    settings.write_text(json.dumps({"env_path": ".sag", "sgconfig_path": "blocked/sgconfig.yml"}))
    (tmp_path / "blocked").write_text("not a directory")
    with pytest.raises(OSError):
        plan_for(tmp_path)
    assert not (tmp_path / "blocked/sgconfig.yml").exists()


def test_exclusive_creation_preserves_concurrent_native_file(tmp_path, monkeypatch):
    # Request: exclusive writes -> Test: a concurrent file is preserved and partial creation is reported.
    make_project(tmp_path)
    plan = plan_for(tmp_path)
    original_open = Path.open

    def racing_open(path, mode="r", *args, **kwargs):
        if path == plan.native_path and mode == "x":
            with original_open(path, "w", encoding="utf-8") as stream:
                stream.write("concurrent owner\n")
        return original_open(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", racing_open)
    with pytest.raises(OSError, match="already created files:") as error:
        write_setup(plan)
    assert str(plan.settings_path) in str(error.value)
    assert plan.native_path.read_text() == "concurrent owner\n"
    assert plan.settings_path.is_file()
    assert not plan.generated_path.exists()


def test_effective_json_reuse_option_prevents_native_creation(tmp_path, monkeypatch, capsys):
    # Request: effective no-rules-generation -> Test: a saved flag protects setup too.
    make_project(tmp_path)
    (tmp_path / "sag-config.json").write_text('{"no_rules_gen": true}')
    output = terminal(monkeypatch)
    assert cli.main(["--config", str(tmp_path), "--json"]) == 1
    assert "Create missing" not in output.getvalue()
    assert not (tmp_path / "sgconfig.yml").exists()
    assert capsys.readouterr().out == ""


def test_native_generated_symlink_is_not_reused_as_authored_directory(tmp_path):
    # Request: never infer authored output -> Test: a .gen link must not redirect generation.
    (tmp_path / "code").mkdir()
    (tmp_path / "code/source.js").write_text("emit(1)")
    (tmp_path / "authored").mkdir()
    (tmp_path / "environment").mkdir()
    try:
        (tmp_path / "environment/.gen").symlink_to(tmp_path / "authored", target_is_directory=True)
    except OSError:
        if os.name != "nt":
            pytest.skip("directory symlinks are unavailable on this platform")
        result = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(tmp_path / "environment/.gen"), str(tmp_path / "authored")],
            capture_output=True, text=True,
        )
        assert result.returncode == 0, result.stderr
    (tmp_path / "sgconfig.yml").write_text("ruleDirs: [environment/.gen]\n")
    with pytest.raises(ValueError, match="link"):
        plan_for(tmp_path)


@pytest.mark.parametrize("example", ["annotations/comments/languages", "rules/composition", "configuration/rule-locations"])
def test_reference_layouts_keep_common_and_scan_ownership(tmp_path, example):
    # Request: use example project layouts -> Test: missing settings reuse their source/rule locations.
    original = Path(__file__).parents[1] / "examples" / example
    project = tmp_path / Path(example).name
    shutil.copytree(original, project, ignore=shutil.ignore_patterns(".gen", "__pycache__"))
    (project / "sag-config.json").unlink()
    (project / "sgconfig.yml").unlink()
    plan = plan_for(project)
    assert plan.sources == (project / "code",)
    assert plan.rules_path == project / ".sag/.rules"
    values = json.loads(plan.settings_text)
    assert set(values) == {"env_path", "sgconfig_path", "scan_paths"}
    assert values["scan_paths"] == ["code"]
    write_setup(plan)
    assert ConfigLoader().load(str(plan.settings_path)).env_path == project / ".sag"


@pytest.mark.parametrize("missing", ["json", "yaml"])
def test_separated_path_examples_serialize_from_each_owner(tmp_path, missing):
    # Request: explicit paths remain supported -> Test: preserve existing files while using the selected destination.
    original = Path(__file__).parents[1] / "examples/configuration/paths"
    project = tmp_path / "paths"
    shutil.copytree(original, project, ignore=shutil.ignore_patterns(".gen"))
    settings = project / "settings/sag-config.json"
    native = project / "config/sgconfig.yml"
    kept = native if missing == "json" else settings
    contents = kept.read_bytes()
    (settings if missing == "json" else native).unlink()
    plan = plan_for(project if missing == "json" else settings)
    if missing == "json":
        values = json.loads(plan.settings_text)
        assert values == {"env_path": "environment", "sgconfig_path": "sgconfig.yml", "scan_paths": ["config", "target"]}
        assert plan.native_path == project / "sgconfig.yml"
        assert plan.native_text is not None
    else:
        assert yaml.safe_load(plan.native_text) == {"ruleDirs": ["../environment/.gen"]}
    write_setup(plan)
    assert kept.read_bytes() == contents


@pytest.mark.parametrize("non_terminal", ["stdin", "stderr"])
def test_setup_requires_both_terminal_streams(tmp_path, monkeypatch, capsys, non_terminal):
    # Request: terminal stdin and stderr -> Test: either non-terminal prevents reads and writes.
    make_project(tmp_path)
    output = terminal(monkeypatch)
    stream = cli.sys.stdin if non_terminal == "stdin" else output
    monkeypatch.setattr(stream, "isatty", lambda: False)

    def forbidden_read(*args, **kwargs):
        raise AssertionError("non-interactive setup read stdin")

    monkeypatch.setattr(cli.sys.stdin, "readline", forbidden_read)
    assert cli.main(["--config", str(tmp_path), "--json"]) == 1
    assert not (tmp_path / "sag-config.json").exists()
    assert capsys.readouterr().out == ""
    assert "Create missing configuration files?" not in output.getvalue()


def test_dry_run_previews_full_plan_without_creating_directories(tmp_path, monkeypatch, capsys):
    # Request: preview only -> Test: contents and paths are shown but no setup directories appear.
    (tmp_path / "sample.js").write_text("emit(1)")
    output = terminal(monkeypatch)
    assert cli.main(["--config", str(tmp_path), "--dry-run", "--json"]) == 1
    assert "scan_paths" in output.getvalue()
    assert "ruleDirs" in output.getvalue()
    assert "Source root:" in output.getvalue()
    assert not (tmp_path / ".sag").exists()
    assert capsys.readouterr().out == ""


def test_complete_setup_does_not_create_missing_rules(tmp_path, monkeypatch, capsys):
    # Request: missing rules alone are not setup -> Test: preserve existing runner validation.
    (tmp_path / "sag-config.json").write_text("{}")
    (tmp_path / "sgconfig.yml").write_text("ruleDirs: [.sag/.gen]\n")
    output = terminal(monkeypatch)
    assert cli.main(["--config", str(tmp_path), "--json"]) == 1
    assert "rules path does not exist" in output.getvalue()
    assert "Create missing" not in output.getvalue()
    assert not (tmp_path / ".sag").exists()
    assert capsys.readouterr().out == ""


def test_second_invocation_does_not_prompt_again(tmp_path, monkeypatch, capsys):
    # Request: later scans use normal setup -> Test: successful creation asks only once.
    make_project(tmp_path)
    output = terminal(monkeypatch)
    arguments = ["--config", str(tmp_path), "--json"]
    for _ in range(2):
        assert cli.main(arguments) == 0
        assert json.loads(capsys.readouterr().out)["summary"]["findings"] == 1
    assert output.getvalue().count("Create missing configuration files? [y/N]") == 1


def test_narrow_scope_does_not_search_its_parent(tmp_path):
    # Request: no upward expansion -> Test: default targets stay inside the selected empty scope.
    make_project(tmp_path)
    narrow = tmp_path / "settings"
    narrow.mkdir()
    plan = plan_for(narrow)
    assert plan.sources == (narrow,)
    assert json.loads(plan.settings_text)["scan_paths"] == ["."]
    assert not (narrow / "sag-config.json").exists()


def test_inventory_read_errors_do_not_become_missing_evidence(tmp_path, monkeypatch):
    # Request: read errors are errors -> Test: incomplete inspection cannot propose empty defaults.
    from sagrep.config_rule import config_setup

    make_project(tmp_path)

    def inaccessible_walk(scope, **options):
        options["onerror"](PermissionError("inventory access denied"))
        return iter(())

    monkeypatch.setattr(config_setup.os, "walk", inaccessible_walk)
    with pytest.raises(PermissionError, match="inventory access denied"):
        plan_for(tmp_path)
    assert not (tmp_path / "sag-config.json").exists()


def test_write_failure_keeps_preexisting_inputs_and_stops_scan(tmp_path, monkeypatch, capsys):
    # Request: partial failure never runs Scan -> Test: exclusive I/O failure cannot return a report.
    make_project(tmp_path)
    output = terminal(monkeypatch)
    original_open = Path.open

    def denied_open(path, mode="r", *args, **kwargs):
        if path == tmp_path / "sgconfig.yml" and mode == "x":
            raise PermissionError("native destination access denied")
        return original_open(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", denied_open)
    assert cli.main(["--config", str(tmp_path), "--json"]) == 1
    assert (tmp_path / "sag-config.json").is_file()
    assert not (tmp_path / "sgconfig.yml").exists()
    assert not (tmp_path / ".sag/.gen").exists()
    assert "already created files:" in output.getvalue()
    assert "native destination access denied" in output.getvalue()
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("layout", ["empty", "nested-configs", "ambiguous-rules"])
def test_missing_default_settings_prompt_before_layout_inspection(tmp_path, monkeypatch, capsys, layout):
    # Request: missing default files always prompt -> Test: inference cannot suppress consent.
    if layout != "empty":
        make_project(tmp_path)
        for name in ("a", "b"):
            directory = tmp_path / name
            directory.mkdir()
            if layout == "nested-configs":
                (directory / "sag-config.json").write_text("invalid nested JSON")
                (directory / "sgconfig.yml").write_text("invalid nested YAML")
            else:
                (directory / ".rules").mkdir()
    output = terminal(monkeypatch, "no\n")

    assert cli.main(["--config", str(tmp_path), "--json"]) == 1

    assert "Create missing configuration files? [y/N]" in output.getvalue()
    assert "setup declined" in output.getvalue()
    assert not (tmp_path / "sag-config.json").exists()
    assert not (tmp_path / "sgconfig.yml").exists()
    assert capsys.readouterr().out == ""


def test_approved_setup_ignores_nested_configuration_candidates(tmp_path, monkeypatch, capsys):
    # Request: check default paths only -> Test: nested JSON/YAML cannot select or block setup.
    make_project(tmp_path)
    nested_contents = []
    for name in ("a", "b"):
        directory = tmp_path / name
        directory.mkdir()
        for filename in ("sag-config.json", "sgconfig.yml"):
            path = directory / filename
            path.write_text("invalid nested configuration")
            nested_contents.append((path, path.read_bytes()))
    output = terminal(monkeypatch)

    assert cli.main(["--config", str(tmp_path), "--json"]) == 0

    values = json.loads((tmp_path / "sag-config.json").read_text())
    assert values["sgconfig_path"] == "sgconfig.yml"
    assert (tmp_path / "sgconfig.yml").is_file()
    assert all(path.read_bytes() == contents for path, contents in nested_contents)
    assert output.getvalue().count("Create missing configuration files? [y/N]") == 1
    assert json.loads(capsys.readouterr().out)["summary"]["findings"] == 1



def test_missing_yaml_setup_reads_existing_json_once(tmp_path, monkeypatch, capsys):
    # Request: remove waste -> Test: setup reuses the JSON already loaded for Scan.
    make_project(tmp_path)
    settings = tmp_path / "sag-config.json"
    settings.write_text('{"scan_paths": ["code"]}')
    terminal(monkeypatch)
    original_open = builtins.open
    reads = []

    def counted_open(path, mode="r", *args, **kwargs):
        if Path(path) == settings and mode == "r":
            reads.append(path)
        return original_open(path, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", counted_open)
    assert cli.main(["--config", str(tmp_path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["summary"]["findings"] == 1
    assert len(reads) == 1



@pytest.mark.parametrize("layout", ["empty", "unrecognized", "gitignored"])
def test_accepting_setup_creates_defaults_without_inferred_sources(tmp_path, monkeypatch, capsys, layout):
    # Request: y must create missing files -> Test: source inference cannot block empty-directory setup.
    if layout == "unrecognized":
        (tmp_path / "notes.txt").write_text("plain text")
    elif layout == "gitignored":
        (tmp_path / "sample.js").write_text("emit(1)")
        (tmp_path / ".gitignore").write_text("sample.js\n")
    output = terminal(monkeypatch, "y\n")
    monkeypatch.chdir(tmp_path)

    result = cli.main(["--json"])

    assert (tmp_path / "sag-config.json").is_file(), output.getvalue()
    assert (tmp_path / "sgconfig.yml").is_file()
    assert json.loads((tmp_path / "sag-config.json").read_text()) == {
        "env_path": ".sag", "sgconfig_path": "sgconfig.yml", "scan_paths": ["."],
    }
    assert yaml.safe_load((tmp_path / "sgconfig.yml").read_text()) == {"ruleDirs": [".sag/.gen"]}
    assert result == 0, output.getvalue()
    assert json.loads(capsys.readouterr().out)["summary"]["findings"] == 0
    assert output.getvalue().count("Create missing configuration files? [y/N]") == 1
