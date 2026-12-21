"""Serialize shared findings as a SARIF 2.1.0 log."""

from __future__ import annotations

from codecs import BOM_UTF8
import json
import os
from pathlib import Path
from urllib.parse import quote, quote_from_bytes

from ..shared.types import JsonObject
from .models import Finding, FindingLocation, Report
from .renderers import ReportRenderer


_SCHEMA = "https://docs.oasis-open.org/sarif/sarif/v2.1.0/errata01/os/schemas/sarif-schema-2.1.0.json"
_WORKDIR = "WORKDIR"
_LEVELS = {"error": "error", "warning": "warning", "info": "note", "hint": "note"}


class SarifLocationMapper:
    """Map report coordinates to SARIF artifact URIs and source points."""

    def __init__(self, working_path: Path) -> None:
        self._working_path = working_path
        self._bom_by_path: dict[Path, bool] = {}
        self._uses_workdir = False

    def uri_bases(self) -> dict[str, dict[str, str]]:
        if not self._uses_workdir:
            return {}
        uri = self._working_path.as_uri()
        if not uri.endswith("/"):
            uri += "/"
        return {_WORKDIR: {"uri": uri}}

    def map(self, location: FindingLocation | None) -> list[JsonObject]:
        if location is None:
            return []
        path = Path(location["path"])
        if path.is_absolute():
            artifact = {"uri": path.as_uri()}
        else:
            self._uses_workdir = True
            uri = quote_from_bytes(os.fsencode(path.as_posix()), safe="/")
            artifact = {"uri": uri, "uriBaseId": _WORKDIR}
        column = location["column"]
        if location["line"] == 1 and column > 1 and self._has_bom(self._working_path / path):
            column -= 1
        return [{"physicalLocation": {
            "artifactLocation": artifact,
            "region": {"startLine": location["line"], "startColumn": column, "endColumn": column},
        }}]

    def _has_bom(self, path: Path) -> bool:
        if path not in self._bom_by_path:
            with path.open("rb") as source:
                self._bom_by_path[path] = source.read(len(BOM_UTF8)) == BOM_UTF8
        return self._bom_by_path[path]


class SarifRenderer(ReportRenderer):
    """Convert shared findings to a SARIF log without mutating the report."""

    def __init__(self, working_path: Path, version: str, direct_mode: str | None) -> None:
        self._working_path = working_path
        self._version = version
        self._kind = "fail" if direct_mode is None else "informational"
        self._fallback_rule_id = f"sagrep/direct-{direct_mode}" if direct_mode else "sagrep/scan"

    def render(self, report: Report) -> str:
        locations = SarifLocationMapper(self._working_path)
        rule_indexes: dict[str, int] = {}
        rules: list[dict[str, str]] = []
        results: list[JsonObject] = []
        for finding in report["findings"]:
            authored_id = finding["rule_id"]
            rule_id = self._rule_id(authored_id)
            if rule_id not in rule_indexes:
                rule_indexes[rule_id] = len(rules)
                descriptor = {"id": rule_id}
                if authored_id:
                    descriptor["name"] = self._unicode_text(authored_id)
                rules.append(descriptor)
            results.append(self._result(finding, rule_id, rule_indexes[rule_id], locations))

        run: JsonObject = {
            "tool": {"driver": {"name": "sagrep", "version": self._version, "rules": rules}},
            "columnKind": "unicodeCodePoints",
            "results": results,
        }
        if uri_bases := locations.uri_bases():
            run["originalUriBaseIds"] = uri_bases
        return json.dumps({"$schema": _SCHEMA, "version": "2.1.0", "runs": [run]}, ensure_ascii=False, indent=2) + "\n"

    def _rule_id(self, authored_id: str | None) -> str:
        if not authored_id:
            return self._fallback_rule_id
        return "rules/" + quote(authored_id, safe="", errors="surrogatepass")

    def _result(
        self, finding: Finding, rule_id: str, rule_index: int, locations: SarifLocationMapper,
    ) -> JsonObject:
        message = self._unicode_text(finding["message"] or "Triggered.")
        return {
            "ruleId": rule_id,
            "ruleIndex": rule_index,
            "kind": self._kind,
            "level": _LEVELS[finding["severity"]] if self._kind == "fail" else "none",
            "message": {"text": message.replace("{", "{{").replace("}", "}}")},
            "locations": locations.map(finding["location"]),
        }

    def _unicode_text(self, text: str) -> str:
        """Preserve Unicode characters while replacing unpaired surrogates."""
        return text.encode("utf-16-le", errors="surrogatepass").decode("utf-16-le", errors="replace")
