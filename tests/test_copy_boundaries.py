"""Verify copy reductions preserve mutable ownership boundaries.

Run: python -m pytest tests/test_copy_boundaries.py -q
Select cases: python -m pytest tests/test_copy_boundaries.py -q -k metadata
"""

from copy import deepcopy
from pathlib import Path

import pytest

from sagrep.shared.types import JsonObject
from sagrep.config_rule.rule_converter import FileExtensionsConverter, FilePathConverter, MetadataStamper
from sagrep.extended_directive.directives import ApplyDirective


def test_existing_split_metadata_is_reused() -> None:
    metadata = {"find": "author-pattern", "category": "style"}
    document: JsonObject = {"id": "rule", "rule": {"regex": "source"}, "metadata": metadata}

    result = MetadataStamper().stamp(document)

    assert result is document
    assert result["metadata"] is metadata
    assert metadata == {"find": "author-pattern", "category": "style"}


def test_new_split_pattern_preserves_external_metadata() -> None:
    metadata = {"category": "style"}
    document: JsonObject = {"id": "rule", "rule": {"regex": "source"}, "metadata": metadata}

    result = MetadataStamper().stamp(document)

    assert metadata == {"category": "style"}
    assert result["metadata"] == {"category": "style", "find": "source"}
    assert result["metadata"] is not metadata


@pytest.mark.parametrize("include_ignores", [False, True])
def test_scan_path_rewrites_preserve_source_document(tmp_path: Path, include_ignores: bool) -> None:
    document: JsonObject = {"id": "rule", "files": ["./*.py"], "rule": {"pattern": "needle"}}
    if include_ignores:
        document["ignores"] = ["generated/*.py"]
    original = deepcopy(document)

    converted = FilePathConverter(tmp_path).convert_scan_rule_path(document, tmp_path / "src")

    assert converted is not document
    assert converted["files"] == ["src/*.py"]
    if include_ignores:
        assert converted["ignores"] == ["src/generated/*.py"]
    assert document == original
    assert converted["rule"] is document["rule"]


def test_extension_scope_conversion_preserves_order_and_literal_files() -> None:
    converter = FileExtensionsConverter()
    files = ("src", "standalone.py")
    extensions = (".py", "js", "py")

    assert converter.convert_file_scopes(files, extensions) == ["src/**/*.{py,js}", "standalone.py"]
    assert converter.convert_search_file_scopes(files, extensions) == (
        "src/**/*.py", "src/**/*.js", "standalone.py",
    )
    assert files == ("src", "standalone.py")
    assert extensions == (".py", "js", "py")


def test_apply_scope_keeps_immutable_snapshot(tmp_path: Path) -> None:
    files, extensions = ["src"], ["py"]

    directive = ApplyDirective.parse(tmp_path, files, extensions)
    files.append("other")
    extensions.append("js")

    assert directive.files == ("src",)
    assert directive.file_extensions == ("py",)
