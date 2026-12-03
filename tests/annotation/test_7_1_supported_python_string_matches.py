"""Verify the accepted searchable Python string forms.

Run: python -m pytest tests/annotation/test_7_1_supported_python_string_matches.py -q -rx
Select cases: python -m pytest tests/annotation/test_7_1_supported_python_string_matches.py -q -k python
"""

import ast
from pathlib import Path

import pytest

from sagrep.annotation import (
    AnnotationFindRule,
    AnnotationMatcher,
)


@pytest.mark.parametrize(
    "docstring",
    ['"token" " documentation"', '("token documentation")'],
    ids=["adjacent-string-docstring", "parenthesized-docstring"],
)
def test_adjacent_and_parenthesized_python_strings_remain_searchable(
    tmp_path: Path, docstring: str,
) -> None:
    source = f'{docstring}\nvalue = "token"\n'
    assert ast.get_docstring(ast.parse(source)) == "token documentation"
    source_path = tmp_path / "source.py"
    source_path.write_text(source, encoding="utf-8")

    results = AnnotationMatcher().find_matches(
        source_path, [AnnotationFindRule("token", False)],
    )

    assert [match.line for match in results[0].found_matches] == [1, 2]


