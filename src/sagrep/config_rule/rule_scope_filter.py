"""Filter resolved source paths through converted AST rule file scopes."""

import fnmatch
import re

from ..shared.types import JsonObject


class RuleScopeFilter:
    """Intersect explicit sources with AST globs without filesystem discovery.

    Conversion supplies sgconfig-relative patterns and paths. Native ignores
    remain on the generated rule and are enforced by ast-grep.
    """

    def select_sources(self, document: JsonObject, source_paths: list[str]) -> list[str]:
        """Return sources allowed by the document's converted files list."""
        files = document.get("files")
        if files is None:
            return source_paths
        if not isinstance(files, list) or not all(isinstance(pattern, str) for pattern in files):
            raise ValueError("files must contain only strings")
        patterns = [self._compile_pattern(pattern) for pattern in files]
        selected = []
        for path in source_paths:
            encoded_path = path.encode("utf-8")
            if any(pattern.fullmatch(encoded_path) for pattern in patterns):
                selected.append(path)
        return selected

    def literal_pattern(self, source_path: str) -> str:
        """Escape glob characters so the generated target remains one exact file."""
        return "".join(f"[{character}]" if character in "*?[]{}" else character for character in source_path)

    def _compile_pattern(self, pattern: str) -> re.Pattern[bytes]:
        """Translate brace alternatives and optional recursive directories.

        AST globs let ordinary wildcards match separators. Character classes
        are kept intact so literal brackets and braces are not reinterpreted.
        Byte matching preserves ast-grep's single-byte wildcard semantics.
        """
        parts = re.split(r"(\[!?\]?[^\]]*\]|\*\*/|\{[^{}]*\})", pattern)
        expressions = []
        for part in parts:
            if part == "**/":
                expressions.append("(?:.*/)?")
            elif part.startswith("{") and part.endswith("}"):
                expressions.append("(?:" + "|".join(self._translate(part) for part in part[1:-1].split(",")) + ")")
            else:
                expressions.append(self._translate(part))
        return re.compile("".join(expressions).encode("utf-8"), re.DOTALL)

    def _translate(self, pattern: str) -> str:
        """Remove the end anchor so standard wildcard/class fragments compose."""
        return fnmatch.translate(pattern).removesuffix("\\Z").removesuffix("\\z")
