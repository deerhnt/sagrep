"""Verify rule scopes and native finding coordinates without an engine version.

Run: python -m pytest tests/test_path_conversion.py -q
Select cases: python -m pytest tests/test_path_conversion.py -q -k finding
"""

from copy import deepcopy
import os
from pathlib import Path

import pytest

from sagrep.config_rule.rule_converter import FileExtensionsConverter, FilePathConverter, RuleConverter
from sagrep.config_rule.rule_models import RuleFile
from sagrep.shared.module import PathResolver
from sagrep.output_build.transformer import FindingConverter


@pytest.mark.parametrize("scan", [False, True], ids=["common", "scan"])
@pytest.mark.parametrize(("pattern", "common", "scoped"), [
    ("src/*.js", "src/*.js", "../target/src/*.js"),
    ("./src/*.js", "src/*.js", "../target/src/*.js"),
    ("././src/*.js", "src/*.js", "../target/src/*.js"),
    ("src/../lib/**/*.js", "lib/**/*.js", "../target/lib/**/*.js"),
    ("../shared/*.js", "../shared/*.js", "../shared/*.js"),
    ("../../shared/*.js", "../../shared/*.js", "../../shared/*.js"),
    ("./*.js", "*.js", "../target/*.js"),
    ("source.js", "source.js", "source.js"),
    (r"literal\source.js",
     "literal/source.js" if os.name == "nt" else r"literal\source.js",
     "../target/literal/source.js" if os.name == "nt" else r"literal\source.js"),
    ("*.js", "*.js", "*.js"),
    ("=./src/../lib/*.js", "lib/*.js", "lib/*.js"),
    ("=../shared/*.js", "../shared/*.js", "../shared/*.js"),
    ("**/*.js", "**/*.js", "../target/**/*.js"),
    ("src/*.{js,php}", "src/*.{js,php}", "../target/src/*.{js,php}"),
    ("src/source[12]?.js", "src/source[12]?.js", "../target/src/source[12]?.js"),
    (" space dir/café/*.js ", "space dir/café/*.js", "../target/space dir/café/*.js"),
])
def test_rule_path_forms_use_the_owner_base(
    tmp_path: Path, scan: bool, pattern: str, common: str, scoped: str,
) -> None:
    native = tmp_path / "config"
    owner = tmp_path / "target"
    document = {
        "id": "selected", "language": "JavaScript", "rule": {"kind": "string"},
        "files": [pattern], "ignores": [pattern],
    }
    original = deepcopy(document)
    rule_file = RuleFile(scan, True, owner / ".rules" / "rule.yml", owner, owner if scan else None)

    converted = RuleConverter(FilePathConverter(native, tmp_path / "invocation")).convert(
        [document], rule_file,
    )[0]

    expected = scoped if scan else common
    assert converted["files"] == [expected]
    assert converted["ignores"] == [expected]
    assert document == original


@pytest.mark.parametrize("scan", [False, True], ids=["common", "scan"])
@pytest.mark.parametrize("location", ["config", "target"])
def test_absolute_scopes_ignore_the_rule_owner(tmp_path: Path, scan: bool, location: str) -> None:
    native = tmp_path / "config"
    owner = tmp_path / "target"
    pattern = (tmp_path / location / "src" / "*.js").as_posix()
    converter = FilePathConverter(native, tmp_path / "invocation")
    document = {"files": [pattern], "ignores": [pattern]}

    result = converter.convert_scan_rule_path(document, owner) if scan else converter.convert_common_rule_path(document)

    expected = "src/*.js" if location == "config" else "../target/src/*.js"
    assert result == {"files": [expected], "ignores": [expected]}


@pytest.mark.parametrize("scan", [False, True], ids=["common", "scan"])
@pytest.mark.parametrize("document", [{}, {"files": None}, {"files": []}])
def test_missing_scopes_preserve_common_or_select_scan_root(
    tmp_path: Path, scan: bool, document: dict[str, list[str] | None],
) -> None:
    converter = FilePathConverter(tmp_path / "config", tmp_path)

    result = converter.convert_scan_rule_path(document, tmp_path / "target") if scan else converter.convert_common_rule_path(document)

    assert result == ({"files": ["../target/**"]} if scan else document)


@pytest.mark.parametrize("scan", [False, True], ids=["common", "scan"])
@pytest.mark.parametrize(("scope", "suffix"), [
    ("./src", "src/**/*.{js,php}"),
    ("./src/*", "src/*.{js,php}"),
    ("./src/../lib/", "lib/**/*.{js,php}"),
    (".", "**/*.{js,php}"),
    ("..", "../**/*.{js,php}"),
])
def test_extensions_compose_before_scope_rebasing(
    tmp_path: Path, scan: bool, scope: str, suffix: str,
) -> None:
    native = tmp_path / "config"
    owner = tmp_path / "target"
    rule_file = RuleFile(scan, True, owner / ".rules" / "rule.yml", owner, owner if scan else None)
    document = {
        "id": "selected", "language": "JavaScript", "rule": {"kind": "string"},
        "files": [scope], "file_extensions": ["js", "php"],
        "ignores": ["./src/ignored.js"],
    }

    result = RuleConverter(FilePathConverter(native, tmp_path)).convert([document], rule_file)[0]

    expected = "../**/*.{js,php}" if scope == ".." else ("../target/" if scan else "") + suffix
    assert result["files"] == [expected]
    assert result["ignores"] == [("../target/" if scan else "") + "src/ignored.js"]
    assert "file_extensions" not in result


@pytest.mark.parametrize("working_dir", ["config", "invocation"])
@pytest.mark.parametrize(("raw_path", "source"), [
    ("src/source.js", "config/src/source.js"),
    ("./src/source.js", "config/src/source.js"),
    ("././src/../src/source.js", "config/src/source.js"),
    (r".\src\source.js", "config/src/source.js"),
    ("../target/source.js", "target/source.js"),
    ("./../target/source.js", "target/source.js"),
    (r"..\target\source.js", "target/source.js"),
    ("source.js", "config/source.js"),
])
def test_native_finding_spellings_reach_the_same_public_coordinate(
    tmp_path: Path, working_dir: str, raw_path: str, source: str,
) -> None:
    """Interpret native spellings using the host filesystem's path semantics."""
    if os.name != "nt" and "\\" in raw_path:
        source = f"config/{raw_path}"
    working = tmp_path / working_dir
    transformer = FindingConverter(FilePathConverter(tmp_path / "config", working))
    finding = {
        "file": raw_path, "text": "needle", "range": {
            "start": {"line": 2, "column": 3}, "end": {"line": 2, "column": 9},
            "byteOffset": {"start": 20, "end": 26},
        },
    }

    result = transformer.transform([finding], input_base_path=tmp_path / "config")[0]
    absolute = transformer.transform(
        [{**finding, "file": str(tmp_path / source)}], input_base_path=tmp_path / "config",
    )[0]

    assert result == absolute
    assert result["location"]["path"] == Path(os.path.relpath(tmp_path / source, working)).as_posix()
    assert (result["location"]["line"], result["location"]["column"], result["location"]["byte_offset"]) == (3, 4, 20)



@pytest.mark.parametrize(("pattern", "expected"), [
    ("src/**", ["src/**", "./src/**"]),
    ("../target/**", ["../target/**", "./../target/**"]),
    ("*.js", ["*.js", "./*.js"]),
    ("source.js", ["source.js", "./source.js"]),
    ("space café/source[[]1].js", ["space café/source[[]1].js", "./space café/source[[]1].js"]),
    ("./src/**", ["./src/**"]),
    ("/absolute/**", ["/absolute/**"]),
    ("C:/absolute/**", ["C:/absolute/**"]),
    ("C:relative/**", ["C:relative/**"]),
    (r"C:\absolute\*", [r"C:\absolute\*"]),
    ("//server/share/**", ["//server/share/**"]),
    (r"\\server\share\*", [r"\\server\share\*"]),
])
@pytest.mark.parametrize("legacy_path", [False, True])
def test_native_document_formats_both_scope_fields_without_mutation(tmp_path, pattern, expected, legacy_path):
    # Request: alternatives only at native output -> Test: both fields change on a copy, with no rebasing.
    converter = FilePathConverter(tmp_path / "config", tmp_path)
    document = {"id": "scope", "files": [pattern], "ignores": [pattern], "metadata": {"keep": "value"}}
    original = deepcopy(document)
    if os.name != "nt" and not pattern.startswith("/") and (":" in pattern or "\\" in pattern):
        expected = [pattern, f"./{pattern}"]
    result = converter.format_native_document(document, legacy_path=legacy_path)
    assert result == {**document, "files": expected if legacy_path else [pattern], "ignores": expected if legacy_path else [pattern]}
    assert document == original


def test_relative_paths_preserve_native_filename_characters(tmp_path: Path) -> None:
    source = tmp_path / r"literal\folder" / "source.py"
    expected = "literal/folder/source.py" if os.name == "nt" else r"literal\folder/source.py"

    assert PathResolver.relative_path(source, tmp_path) == expected


def test_finding_identity_preserves_native_filename_characters(tmp_path: Path) -> None:
    converter = FilePathConverter(tmp_path)
    expected = "literal/source.py" if os.name == "nt" else r"literal\source.py"

    assert converter.finding_identity(r"literal\source.py") == expected


def test_extensions_preserve_native_directory_characters() -> None:
    expected = "literal/folder/**/*.py" if os.name == "nt" else r"literal\folder/**/*.py"

    assert FileExtensionsConverter().convert_search_file_scopes(
        (r"literal\folder",), ("py",),
    ) == (expected,)


def test_native_alternatives_preserve_original_order_and_remove_duplicates(tmp_path):
    # Request: no duplicate entries or repeated prefixes -> Test: retain original ordering and idempotent output.
    converter = FilePathConverter(tmp_path)
    document = {"files": ["src/**", "other/**", "./src/**", "src/**"]}
    result = converter.format_native_document(document, legacy_path=True)
    assert result == {"files": ["src/**", "other/**", "./src/**", "./other/**"]}
    assert converter.format_native_document(result, legacy_path=True) == result


@pytest.mark.parametrize("document", [{}, {"files": None}, {"files": []}, {"ignores": None}, {"ignores": []}, {"ignores": "invalid-native-input"}])
def test_native_alternatives_keep_absent_empty_or_malformed_fields(tmp_path, document):
    # Request: keep current field validation -> Test: formatting does not invent or coerce scopes.
    original = deepcopy(document)
    assert FilePathConverter(tmp_path).format_native_document(document, legacy_path=True) == original
    assert document == original
