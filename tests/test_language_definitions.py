"""Verify the approved language policy and lookup boundaries.

Run: python -m pytest tests/test_language_definitions.py -q
Select cases: python -m pytest tests/test_language_definitions.py -q -k extension
"""

from pathlib import Path

import pytest

from sagrep.annotation.languages import (
    language_config_for, source_language_config_for,
)
from sagrep.languages import (
    LANGUAGE_DEFINITIONS, language_name_for, source_language_name_for,
)


_CONFIRMED_LANGUAGES = [
    ("Bash", (), (".sh",)),
    ("C", (), (".c", ".h")),
    ("Cpp", ("c++",), (".cpp", ".hpp")),
    ("CSharp", ("cs",), (".cs",)),
    ("Css", (), (".css", ".scss")),
    ("Elixir", ("ex",), (".ex",)),
    ("Go", ("golang",), (".go",)),
    ("Html", (), (".html", ".htm", ".xhtml")),
    ("Java", (), (".java",)),
    ("JavaScript", ("js", "jsx"), (".js", ".jsx")),
    ("Kotlin", ("kt",), (".kt", ".kts")),
    ("Lua", (), (".lua",)),
    ("Php", (), (".php",)),
    ("Python", ("py",), (".py", ".py3")),
    ("Ruby", ("rb",), (".rb",)),
    ("Rust", ("rs",), (".rs",)),
    ("Scala", (), (".scala",)),
    ("Swift", (), (".swift",)),
    ("TypeScript", ("ts",), (".ts",)),
    ("Tsx", (), (".tsx",)),
]


def test_shared_definitions_contain_only_the_confirmed_languages() -> None:
    assert set(LANGUAGE_DEFINITIONS) == {name for name, _, _ in _CONFIRMED_LANGUAGES}


@pytest.mark.parametrize(("name", "aliases", "extensions"), _CONFIRMED_LANGUAGES)
def test_shared_policy_preserves_extension_priority(
    name: str, aliases: tuple[str, ...], extensions: tuple[str, ...],
) -> None:
    assert LANGUAGE_DEFINITIONS[name] == {"aliases": aliases, "extensions": extensions}
    for spelling in (name, *aliases):
        assert language_name_for(f" {spelling.upper()} ") == name
    for extension in extensions:
        assert source_language_name_for(extension.upper()) == name


@pytest.mark.parametrize("name", ["shell", "C#", "Dart", "Hcl", "Scss", "Unknown", "", "Haskell", "hs", "Yaml", "yml", "Json", " JSON "])
def test_unlisted_names_do_not_become_shared_aliases(name: str) -> None:
    assert language_name_for(name) is None


@pytest.mark.parametrize("extension", [".bash", ".cc", ".cxx", ".ktm", ".mjs", ".pyi", ".tar.gz", "", ".hs", ".yaml", ".yml", ".json"])
def test_unlisted_extensions_do_not_become_shared_associations(extension: str) -> None:
    assert source_language_name_for(extension) is None


@pytest.mark.parametrize(("name", "extensions"), [
    (name, extensions) for name, _, extensions in _CONFIRMED_LANGUAGES
])
def test_shared_language_entries_enable_annotation_grammars_and_identity(
    name: str, extensions: tuple[str, ...],
) -> None:
    suffix = extensions[0]
    path = Path("sample" + suffix.upper())
    config = source_language_config_for(path)

    assert config is not None
    assert source_language_config_for(Path("sample" + suffix)) is config
    assert config.name == name == source_language_name_for(suffix)
    assert language_config_for(Path("sample.custom"), name) is config


@pytest.mark.parametrize("suffix", [".mjs", ".pyi", ".unknown", ".hs", ".yaml", ".yml", ".json"])
def test_unlisted_extensions_do_not_enable_annotation_discovery(suffix: str) -> None:
    assert source_language_config_for(Path("sample" + suffix)) is None


def test_json_annotation_language_is_rejected() -> None:
    with pytest.raises(ValueError, match="unsupported dynamic language"):
        language_config_for(Path("sample.json"), "Json")


def test_json_sources_remain_available_to_text_search(tmp_path: Path) -> None:
    from sagrep.string_search import PathSpec, SearchRule, StringSearcher

    (tmp_path / "sample.json").write_text('{"name":"needle"}', encoding="utf-8")
    results = StringSearcher().search([PathSpec(("*.json",), (SearchRule("needle"),))], tmp_path)
    assert len(results[0][0].matches) == 1
