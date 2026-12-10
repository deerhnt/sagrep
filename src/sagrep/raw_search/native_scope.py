"""Match authored Scan scopes against paths in the native command coordinate."""

import os
import re


class ScopePatternCompiler:
    """Compile authored file scope patterns with ast-grep wildcard rules."""

    _TOKEN = re.compile(r"(?<![^/{,])\*\*/|\*+|\[[!^]?\]?[^\]]*\]|\\.|.", re.DOTALL)


    def compile(self, pattern: str) -> re.Pattern[bytes]:
        """Translate AST scope wildcards, character classes, and brace alternatives."""
        parts: list[str] = []
        groups: list[tuple[list[str], list[str]]] = []
        for token in self._TOKEN.findall(pattern):
            if token == "{":
                groups.append((parts, []))
                parts = []
            elif token in {",", "}"} and groups:
                parent, alternatives = groups[-1]
                if parts:
                    alternatives.append("".join(parts))
                parts = []
                if token == "}":
                    groups.pop()
                    parts = parent
                    if alternatives:
                        parts.append("(?:" + "|".join(alternatives) + ")")
            else:
                parts.append(self._translate_token(token))
        if groups:
            raise ValueError(f"unclosed alternative in files glob: {pattern!r}")
        try:
            # Native glob wildcards operate on bytes, including single-byte '?'.
            return re.compile(os.fsencode("".join(parts)), re.DOTALL)
        except re.error as error:
            raise ValueError(f"invalid files glob: {pattern!r}") from error


    def _translate_token(self, token: str) -> str:
        if token == "**/":
            return "(?:.*/)?"
        if token.startswith("*"):
            return ".*"
        if token == "?":
            return "."
        if token.startswith("[") and len(token) > 1:
            body = token[1:-1]
            negated = body.startswith(("!", "^"))
            body = body[1:] if negated else body
            return "[" + ("^" if negated else "") + re.escape(body).replace(r"\-", "-") + "]"
        return re.escape(token[1:] if token.startswith("\\") and len(token) == 2 else token)
