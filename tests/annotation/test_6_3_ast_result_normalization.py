"""Verify ast result normalization 6 3.

Run: python -m pytest tests/annotation/test_6_3_ast_result_normalization.py -q
Select cases: python -m pytest tests/annotation/test_6_3_ast_result_normalization.py -q -k scope
"""

import re

import pytest

from sagrep.output_build.transformer import PreTransformer


class TestPreTransformer:
    @staticmethod
    def finding(
        text: str,
        *,
        rule_id: str = "rule-1",
        metadata: dict | None = None,
        labels: list[dict] | None = None,
        line: int = 1,
        column: int = 1,
        byte_start: int = 0,
    ) -> dict:
        return {
            "ruleId": rule_id,
            "text": text,
            "metadata": metadata,
            "range": {
                "byteOffset": {"start": byte_start, "end": byte_start + len(text.encode())},
                "start": {"line": line, "column": column},
                "end": {"line": line, "column": column + len(text)},
            },
            "labels": labels or [{"style": "secondary"}],
        }

    @pytest.mark.parametrize(
        ("text", "pattern", "expected"),
        [
            ("find find", "find", ["find", "find"]),
            ("alpha-1 alpha-22", r"alpha-\d+", ["alpha-1", "alpha-22"]),
            ("one two one", "one", ["one", "one"]),
        ],
    )
    def test_splits_multiple_metadata_matches(
        self, text: str, pattern: str, expected: list[str]
    ) -> None:
        result = PreTransformer().transform(
            [self.finding(text, metadata={"find": pattern})]
        )

        assert [finding["text"] for finding in result] == expected

    @pytest.mark.parametrize(
        ("rule_id", "text", "metadata", "pattern", "expected"),
        [
            pytest.param(
                "literal", "a.b aXb a.b", None, re.compile(re.escape("a.b")),
                ["a.b", "a.b"], id="escaped-literal",
            ),
            pytest.param(
                "regex", "item1 item22", None, re.compile(r"item\d+"),
                ["item1", "item22"], id="compiled-regex",
            ),
            pytest.param(
                "rule-1", "metadata metadata override override", {"find": "metadata"},
                re.compile(re.escape("override")), ["override", "override"], id="overrides-metadata",
            ),
        ],
    )
    def test_explicit_compiled_patterns(
        self, rule_id: str, text: str, metadata: dict | None, pattern: re.Pattern[str], expected: list[str],
    ) -> None:
        finding = self.finding(text, rule_id=rule_id, metadata=metadata)

        result = PreTransformer({rule_id: pattern}).transform([finding])

        assert [item["text"] for item in result] == expected

    def test_dense_split_advances_over_each_character_at_most_once(self, monkeypatch) -> None:
        """Dense findings must not rescan every prefix for every match."""
        scanned = 0
        advance = PreTransformer._advance

        def measured_advance(self, line: int, column: int, text: str) -> tuple[int, int]:
            nonlocal scanned
            scanned += len(text)
            return advance(self, line, column, text)

        monkeypatch.setattr(PreTransformer, "_advance", measured_advance)
        text = ("é" + "x" * 30 + "TOKEN\r\n") * 128
        finding = self.finding(text, metadata={"find": "TOKEN"}, line=4, column=9, byte_start=31)

        result = PreTransformer().transform([finding])

        assert len(result) == 128
        assert result[-1]["range"]["start"] == {"line": 131, "column": 31}
        assert scanned <= len(text)

    @pytest.mark.parametrize(("text", "pattern"), [
        ("é x é", "é"),
        ("x\ny x", "x"),
        ("éx\r\nx\rx", "x"),
        ("x😀x", r"(?=x)|x"),
        ("éstart\nend start\nend", r"start\nend"),
        ("é😀", r"(?=)"),
    ])
    def test_split_preserves_boundary_coordinates(self, text: str, pattern: str) -> None:
        finding = self.finding(text, metadata={"find": pattern}, line=3, column=7, byte_start=19)

        result = PreTransformer().transform([finding])
        matches = list(re.finditer(pattern, text))

        assert len(result) == len(matches)
        for piece, match in zip(result, matches, strict=True):
            for endpoint, offset in (("start", match.start()), ("end", match.end())):
                prefix = text[:offset]
                line = 3 + prefix.count("\n")
                column = offset - prefix.rfind("\n") - 1 if "\n" in prefix else 7 + offset
                assert piece["range"][endpoint] == {"line": line, "column": column}
                assert piece["range"]["byteOffset"][endpoint] == 19 + len(prefix.encode("utf-8"))
