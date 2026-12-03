"""Verify demand-driven grammar loading in fresh interpreter processes.

Run: python -m pytest tests/annotation/test_language_loading.py -q
Select cases: python -m pytest tests/annotation/test_language_loading.py -q -k concurrent
"""

import subprocess
import sys

import pytest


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
