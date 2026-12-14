"""Verify demand-driven grammar loading in fresh interpreter processes.

Run: python -m pytest tests/annotation/test_language_loading.py -q
Select cases: python -m pytest tests/annotation/test_language_loading.py -q -k concurrent
"""

import importlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

from sagrep import cli
from sagrep.annotation import languages
from sagrep.shared.exceptions import SaGrepGrammarMissingError


@pytest.mark.parametrize("action", [
    "pass",
    "from sagrep.annotation.languages import language_config_for; "
    "language_config_for(Path('sample.scss'), 'JavaScript')",
    "from sagrep.annotation.languages import source_language_config_for; "
    "assert source_language_config_for(Path('sample.unknown')) is None",
])
def test_unrequested_grammar_packages_are_not_loaded(action: str) -> None:
    program = f"""
import sys
from pathlib import Path
import sagrep
{action}
loaded = {{name for name in sys.modules if name.startswith('tree_sitter_') and '.' not in name}}
expected = {{'tree_sitter_javascript'}} if 'JavaScript' in {action!r} else set()
assert loaded == expected, loaded
"""
    result = subprocess.run([sys.executable, "-c", program], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_concurrent_first_requests_share_one_grammar_configuration() -> None:
    program = """
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from sagrep.annotation.languages import language_config_for
with ThreadPoolExecutor(max_workers=8) as pool:
    configs = list(pool.map(lambda _: language_config_for(Path('sample.js')), range(32)))
assert all(config is configs[0] for config in configs)
"""
    result = subprocess.run([sys.executable, "-c", program], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_dialect_extensions_preserve_configuration_identity() -> None:
    program = """
from pathlib import Path
from sagrep.annotation.languages import language_config_for, source_language_config_for
from sagrep.languages import LANGUAGE_DEFINITIONS
for definition in LANGUAGE_DEFINITIONS.values():
    for suffix in definition['extensions']:
        config = source_language_config_for(Path('sample' + suffix))
        assert config is not None
        assert language_config_for(Path('sample' + suffix)) is config
css_config = source_language_config_for(Path('sample.css'))
scss_config = source_language_config_for(Path('sample.scss'))
assert css_config is not scss_config
assert language_config_for(Path('sample.scss'), 'Css') is scss_config
assert source_language_config_for(Path('sample.ts')) is not source_language_config_for(Path('sample.tsx'))
"""
    result = subprocess.run([sys.executable, "-c", program], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def _write_scan_project(root: Path, *, source_name: str, source_text: str) -> Path:
    rules_dir = root / ".rules"
    rules_dir.mkdir(parents=True, exist_ok=True)
    (rules_dir / "check.yml").write_text(
        "id: py-noop\nlanguage: Python\nrule:\n  pattern: '__never_matches__'\n",
        encoding="utf-8",
    )
    (root / "sgconfig.yml").write_text("ruleDirs: [.gen]\n", encoding="utf-8")
    (root / source_name).write_text(source_text, encoding="utf-8")
    config_path = root / "sag-config.json"
    config_path.write_text(json.dumps({"env_path": ".", "scan_paths": [source_name]}), encoding="utf-8")
    return config_path


def _block_grammars(monkeypatch: pytest.MonkeyPatch, missing: set[str]) -> None:
    real_import = importlib.import_module

    def fake_import(name: str, package: str | None = None):
        if name in missing:
            raise ModuleNotFoundError(f"No module named {name!r}", name=name)
        return real_import(name, package)

    monkeypatch.setattr(languages, "_REGISTRY", languages.LanguageConfigRegistry())
    monkeypatch.setattr(languages, "import_module", fake_import)


@pytest.mark.parametrize(("filename", "source", "module_name", "package_name"), [
    ("sample.css", "/* @fire: color */\n.a { color: red; }\n", "tree_sitter_css", "tree-sitter-css"),
    ("sample.html", "<!-- @fire: div -->\n<div></div>\n", "tree_sitter_html", "tree-sitter-html"),
    ("sample.scss", "// @fire: color\n.a { color: red; }\n", "tree_sitter_scss", "tree-sitter-scss"),
])
def test_missing_grammar_reports_install_hint_and_exits_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    filename: str, source: str, module_name: str, package_name: str,
) -> None:
    config = _write_scan_project(tmp_path, source_name=filename, source_text=source)
    _block_grammars(monkeypatch, {module_name})
    monkeypatch.chdir(tmp_path)

    exit_code = cli.main(["--config", str(config)])
    stderr = capsys.readouterr().err

    assert exit_code == 1
    assert stderr.strip() == f"sagrep error: missing grammar package '{package_name}'. Install it with: pip install {package_name}"
    assert "Traceback" not in stderr


def test_python_scan_succeeds_when_optional_grammars_are_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    config = _write_scan_project(tmp_path, source_name="sample.py", source_text="# @fire: value\nvalue = 1\n")
    _block_grammars(monkeypatch, {"tree_sitter_css", "tree_sitter_html", "tree_sitter_scss"})
    monkeypatch.chdir(tmp_path)

    exit_code = cli.main(["--config", str(config)])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    assert "value" in captured.out


def test_no_annotations_css_scan_succeeds_without_yaml_annotation_or_grammar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    config = _write_scan_project(tmp_path, source_name="sample.css", source_text=".a { color: red; }\n")
    _block_grammars(monkeypatch, {"tree_sitter_css"})
    monkeypatch.chdir(tmp_path)

    exit_code = cli.main(["--config", str(config), "--no-annotations"])
    assert exit_code == 0
    assert capsys.readouterr().err == ""


def test_no_annotations_with_yaml_annotation_on_css_reports_missing_grammar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    target = tmp_path / "src"
    (target / ".rules").mkdir(parents=True)
    (target / ".rules" / "dispatch.yml").write_text(
        "dispatch:\n  language: Css\n  fire: 'color'\n", encoding="utf-8",
    )
    (target / "sample.css").write_text(".a { color: red; }\n", encoding="utf-8")
    (tmp_path / ".rules").mkdir()
    (tmp_path / ".rules" / "check.yml").write_text(
        "id: py-noop\nlanguage: Python\nrule:\n  pattern: '__never_matches__'\n", encoding="utf-8",
    )
    (tmp_path / "sgconfig.yml").write_text("ruleDirs: [.gen]\n", encoding="utf-8")
    config = tmp_path / "sag-config.json"
    config.write_text(json.dumps({"env_path": ".", "scan_paths": ["src"]}), encoding="utf-8")
    _block_grammars(monkeypatch, {"tree_sitter_css"})
    monkeypatch.chdir(tmp_path)

    exit_code = cli.main(["--config", str(config), "--no-annotations"])
    stderr = capsys.readouterr().err

    assert exit_code == 1
    assert stderr.strip() == (
        "sagrep error: missing grammar package 'tree-sitter-css'. "
        "Install it with: pip install tree-sitter-css"
    )


def test_unannotated_css_target_reports_missing_grammar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    config = _write_scan_project(tmp_path, source_name="sample.css", source_text=".a { color: red; }\n")
    _block_grammars(monkeypatch, {"tree_sitter_css"})
    monkeypatch.chdir(tmp_path)

    exit_code = cli.main(["--config", str(config)])
    stderr = capsys.readouterr().err

    assert exit_code == 1
    assert stderr.strip() == (
        "sagrep error: missing grammar package 'tree-sitter-css'. "
        "Install it with: pip install tree-sitter-css"
    )


def test_installed_css_grammar_preserves_annotation_results(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    config = _write_scan_project(tmp_path, source_name="sample.css", source_text="/* @fire: color */\n.a { color: red; }\n")
    monkeypatch.chdir(tmp_path)

    exit_code = cli.main(["--config", str(config)])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    assert "color" in captured.out


def test_nested_import_error_inside_grammar_package_is_reraised(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_import(name: str, package: str | None = None):
        raise ModuleNotFoundError("No module named '_internal_dep'", name="_internal_dep")

    monkeypatch.setattr(languages, "_REGISTRY", languages.LanguageConfigRegistry())
    monkeypatch.setattr(languages, "import_module", fake_import)

    with pytest.raises(ModuleNotFoundError) as exc_info:
        languages.source_language_config_for(Path("sample.css"))
    assert exc_info.value.name == "_internal_dep"
    assert not isinstance(exc_info.value, SaGrepGrammarMissingError)
