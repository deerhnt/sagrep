"""Compare YAML and Comment occurrence decisions using real source matching.

Run all: python -m pytest tests/occurs/test_dynamic_conditions.py -q -m "detailed or not detailed"
Select cases: python -m pytest tests/occurs/test_dynamic_conditions.py -q -k origin -m "detailed or not detailed"
"""

import json
from pathlib import Path

import pytest

from sagrep.output_build.renderers import JsonRenderer, TextRenderer
from tests.occurs.support import FIXTURES, make_runner, write_rules


_CASES = [
    ("fire", "TOKEN", 2), ("fire", "ABSENT", 0),
    ("require", "TOKEN", 0), ("require", "ABSENT", 1),
    ("deny", "TOKEN", 2), ("deny", "ABSENT", 0),
    ("fire(=0)", "TOKEN", 0), ("fire(=0)", "ABSENT", 1),
    ("require(>=2)", "TOKEN", 2), ("require(>=2)", "ABSENT", 0),
    ("deny(<1)", "ABSENT", 1), ("fire(1-2)", "TOKEN", 2),
    ("fire(>2)", "TOKEN", 0), ("fire(<=2)", "TOKEN", 2),
    ("fire(!=2)", "TOKEN", 0), ("fire(>=1,<=2)", "TOKEN", 2),
    ("fire(2=>)", "TOKEN", 2), ("fire(2-)", "TOKEN", 2),
]


@pytest.mark.parametrize(("route", "directive", "pattern", "expected"), [
    pytest.param("yaml", *case, marks=pytest.mark.detailed if index >= 9 else ())
    for index, case in enumerate(_CASES)
] + [pytest.param("comment", *case, marks=pytest.mark.detailed) for case in _CASES[:11]])
def test_dynamic_counts_preserve_origin_roles(occurs_project: Path, route: str, directive: str, pattern: str, expected: int) -> None:
    """Zero-count findings point to directives; positives point to matched text."""
    source = (FIXTURES / "dynamic_source.js").read_text(encoding="utf-8")
    path = occurs_project / "source" / "dynamic.js"
    origin_path = "source/dynamic.js"
    if route == "yaml":
        write_rules(occurs_project, [{"dispatch": {"language": "JavaScript", "files": ["./dynamic.js"], directive: pattern}}], scan=True, rules_dir=".checks")
        origin_path = "source/.checks/cases.yml"
    else:
        source = f"// @{directive}: {pattern}\n" + source
    path.write_text(source, encoding="utf-8")

    report = make_runner(occurs_project, annotations=True, rules_dir=".checks").run()

    assert report["summary"]["findings"] == expected
    assert report["summary"]["files"] == int(expected > 0)
    name = directive.partition("(")[0]
    serialized = json.loads(JsonRenderer().render(report))
    assert [finding["annotation"] for finding in serialized["findings"]] == [name] * expected
    text = TextRenderer().render(report)
    assert text.count(f"Annotation (@{name} / ") == expected
    for finding in report["findings"]:
        assert finding["rule_id"] is None
        assert finding["severity"] == ("warning" if name == "fire" else "error")
        assert finding["location"] is not None
        if pattern == "ABSENT":
            assert finding["location"]["kind"] == "origin"
            assert finding["location"]["path"] == origin_path
            assert finding["matched_text"] == finding["source_excerpt"] == ""
        else:
            assert finding["location"]["kind"] == "match"
            assert finding["location"]["path"] == "source/dynamic.js"
            assert finding["matched_text"] == "TOKEN"
