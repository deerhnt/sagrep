"""Input handling: read bytes, strip terminal noise, locate the JSON object."""
from __future__ import annotations

import codecs
import json
import re
import sys
from pathlib import Path

from .model import JsonObject


class InputError(Exception):
    """The input could not be read or contains no JSON object."""


class JsonLoader:
    """Loads the first JSON object from a file or stdin.

    Tolerates copy-pasted terminal output: shell prompts, ANSI colors (sagrep
    --color) and trailing noise (e.g. "(.venv)") around the JSON document.
    """

    _ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
    _MAX_START_CANDIDATES = 20

    def load(self, source: str) -> JsonObject:
        """`source` is a file path, or "-" for stdin."""
        return self._extract_object(self._strip_ansi(self._read_text(source)))

    def _read_text(self, source: str) -> str:
        try:
            raw = sys.stdin.buffer.read() if source == "-" else Path(source).read_bytes()
        except OSError as e:
            raise InputError(f"cannot read {source}: {e.strerror or e}") from e
        if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):  # e.g. PowerShell redirection
            return raw.decode("utf-16", errors="replace")
        return raw.decode("utf-8-sig", errors="replace")

    def _strip_ansi(self, text: str) -> str:
        return self._ANSI.sub("", text)

    def _extract_object(self, text: str) -> JsonObject:
        """Prefer the object that has a "findings" array; skip unrelated {...} in surrounding noise."""
        decoder = json.JSONDecoder()
        text = text.strip()
        if text.startswith("[") and text.endswith("]"):
            try:
                decoder.decode(text)
            except json.JSONDecodeError:
                pass
            else:
                raise InputError("top-level JSON value must be an object")
        first_error: json.JSONDecodeError | None = None
        fallback: JsonObject | None = None
        pos = -1
        for _ in range(self._MAX_START_CANDIDATES):
            pos = text.find("{", pos + 1)
            if pos < 0:
                break
            try:
                obj, end = decoder.raw_decode(text, pos)
            except json.JSONDecodeError as e:
                first_error = first_error or e
                continue
            if isinstance(obj, dict):
                if isinstance(obj.get("findings"), list):
                    return obj
                if fallback is None:
                    fallback = obj
            pos = end - 1  # do not look inside an object that is not the report
        if first_error:  # e.g. truncated output: report the real parse error, not a later fragment
            raise InputError(f"invalid JSON: {first_error}")
        if fallback is not None:
            return fallback
        raise InputError("no JSON object found in input")
