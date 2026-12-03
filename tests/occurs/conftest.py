"""Copy permanent occurrence fixtures before tests may generate rules."""

from pathlib import Path

import pytest

from tests.occurs.support import make_project


@pytest.fixture
def occurs_project(tmp_path: Path) -> Path:
    """Return a project root that is private to one test invocation."""
    make_project(tmp_path)
    return tmp_path
