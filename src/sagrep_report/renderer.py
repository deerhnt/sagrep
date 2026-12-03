"""Render a Report into one HTML document (data embedded as JSON)."""
from __future__ import annotations

import html
import json
import re
from collections import Counter
from datetime import datetime
from importlib.resources import files

from .model import SEVERITY_ORDER, JsonObject, Report


class HtmlRenderer:
    """Embed normalized report data in the packaged HTML template."""

    _PLACEHOLDER = re.compile(r"__(PAGE_TITLE|TITLE|DATA)__")

    def render(self, report: Report, title: str) -> str:
        page_title = f"{title} ({report.result})" if report.result else title
        values = {
            "PAGE_TITLE": html.escape(page_title),
            "TITLE": html.escape(title),
            "DATA": self._embed(self._payload(report)),
        }
        # One pass, so text inside a value (e.g. a title containing "__DATA__") is never re-substituted.
        return self._PLACEHOLDER.sub(lambda m: values[m.group(1)], self._template())

    def _template(self) -> str:
        return files(__package__).joinpath("templates").joinpath("report.html").read_text(encoding="utf-8")

    def _payload(self, report: Report) -> JsonObject:
        findings = report.findings
        counts = Counter(f["severity"] for f in findings)
        return {
            "result": report.result,
            "fixRequired": report.fix_required,
            "warnings": report.warnings,
            "total": len(findings),
            "fileCount": len({f["path"] for f in findings if f["path"]}),
            "ruleCount": len({f["rule"] for f in findings}),
            "counts": dict(counts),
            "severities": self._severities(counts),
            "languages": sorted({f["language"] for f in findings if f["language"]}),
            "hasNoLanguage": any(not f["language"] for f in findings),
            "findings": findings,
            "notes": report.notes,
            "generated": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }

    def _severities(self, counts: Counter[str]) -> list[str]:
        """The standard severities are always listed (even with 0 findings), then any others."""
        return SEVERITY_ORDER + sorted((s for s in counts if s not in SEVERITY_ORDER), key=str)

    def _embed(self, payload: JsonObject) -> str:
        """JSON safe for a <script type="application/json"> block."""
        # ensure_ascii: lone surrogates and U+2028/9 in the input cannot break encoding or the page.
        s = json.dumps(payload, ensure_ascii=True, separators=(",", ":"))
        return s.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
