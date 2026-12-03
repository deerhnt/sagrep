"""Preserve annotation language selection during definition unification.

Run: python -m pytest tests/annotation/test_language_compatibility.py -q
Select cases: python -m pytest tests/annotation/test_language_compatibility.py -q -k discovery
"""

from pathlib import Path

import pytest

from sagrep.annotation.comment_markers import CommentMarkerDiscovery
from sagrep.annotation.languages import language_config_for, source_language_config_for


@pytest.mark.parametrize(("suffix", "language", "source"), [
    (".py", "Python", b"# @fire: token\nvalue = 'token'"),
    (".js", "JavaScript", b"// @fire: token\nconst value = 'token';"),
])
def test_discovery_uses_the_registered_language(
    suffix: str, language: str, source: bytes,
) -> None:
    path = Path("sample" + suffix.upper())
    config = source_language_config_for(Path("sample" + suffix))
    discovery = CommentMarkerDiscovery()

    assert config is not None
    assert config.name == language
    assert language_config_for(path) is config
    assert language_config_for(Path("sample.txt"), f" {language.upper()} ") is config
    assert discovery.supports_file(path)
    assert len(discovery.discover_bytes(path, source)) == 1


@pytest.mark.parametrize("suffix", [".mjs", ".pyi", ".unknown", ".txt", "", ".hs", ".yaml", ".yml"])
def test_discovery_skips_unconfigured_suffixes(suffix: str) -> None:
    path = Path("sample" + suffix)
    discovery = CommentMarkerDiscovery()

    assert not discovery.supports_file(path)
    assert discovery.discover_bytes(path, b"// @fire: token") == ()
    with pytest.raises(ValueError, match="unsupported source file extension"):
        language_config_for(path)


@pytest.mark.parametrize("language", ["shell", "C#", "Scss", "", "Unknown", "Haskell", "hs", "Yaml", "yml"])
def test_explicit_language_rejects_unconfigured_inputs(language: str) -> None:
    with pytest.raises(ValueError, match="unsupported dynamic language"):
        language_config_for(Path("sample.js"), language)
