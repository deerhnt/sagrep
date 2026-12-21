"""Pure syntax parsing for annotation directives."""

from __future__ import annotations

import re
from dataclasses import dataclass

APPLY_DIRECTIVE_NAME = "apply"
IGNORE_DIRECTIVE_NAME = "ignore"
DYNAMIC_DIRECTIVE_NAMES = frozenset({"fire", "require", "deny"})
MESSAGE_SEVERITIES = {"doc": "info", "info": "info", "warning": "warning", "error": "error", "todo": "warning"}
ANNOTATION_NAMES = DYNAMIC_DIRECTIVE_NAMES | MESSAGE_SEVERITIES.keys() | {APPLY_DIRECTIVE_NAME, IGNORE_DIRECTIVE_NAME}
ANNOTATION_MARKER_PATTERN = re.compile(rb"@(?:" + b"|".join(name.encode() for name in sorted(ANNOTATION_NAMES)) + rb")\b")


@dataclass(frozen=True, slots=True)
class DirectiveSyntax:
    """Parsed directive name, options, and value."""

    name: str
    options: tuple[str, ...]
    value: str
    value_is_quoted: bool = False


@dataclass(frozen=True, slots=True)
class DynamicOptions:
    """Validated options for a dynamic annotation directive."""

    severity: str
    uses_regex: bool
    occurrence_options: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class RegexValue:
    """Parsed regex pattern and its literal metadata."""

    pattern: str
    flags: str
    is_literal: bool


@dataclass(frozen=True, slots=True)
class ApplySelector:
    """Validated component or group selector."""

    target: str
    is_group: bool


class DirectiveSyntaxError(ValueError):
    """Raised when directive syntax or syntax-level values are invalid."""


class DirectiveCommentHelper:
    """Provide comment normalization and quote-aware directive scanning."""

    _NAME_PATTERN = re.compile(r"@[A-Za-z_][A-Za-z0-9_]*")

    def clean_comment_text(self, text: str, preserve_marker: bool = False) -> str:
        """Normalize comment markers in a value and its continuation lines."""
        lines = (
            self._clean_line(line, line_index, preserve_marker)
            for line_index, line in enumerate(text.splitlines())
        )
        return " ".join(line for line in lines if line).strip()

    def scan_directive_texts(self, comment_text: str) -> list[str]:
        """Split comment text into individual directive tokens."""
        comment_text = self._unwrap_block_comment(comment_text)
        starts = self._directive_starts(comment_text)
        return [
            comment_text[start:next_start]
            for start, next_start in zip(starts, [*starts[1:], len(comment_text)])
        ]

    def _unwrap_block_comment(self, comment_text: str) -> str:
        """Remove a known outer delimiter without stripping search-value brackets."""
        stripped = comment_text.strip()
        lua_open = re.match(r"--\[(=*)\[", stripped)
        if lua_open is not None:
            closing = "]" + lua_open.group(1) + "]"
            if stripped.endswith(closing):
                return stripped[lua_open.end():-len(closing)]
        if stripped.startswith("=begin") and stripped.endswith("=end"):
            return stripped[len("=begin"):-len("=end")]
        return comment_text

    def _clean_line(
        self,
        line: str,
        line_index: int,
        preserve_marker: bool,
    ) -> str:
        return self._strip_markers(
            line.strip(),
            strip_leading=line_index > 0 or not preserve_marker,
        )

    def _strip_markers(self, line: str, strip_leading: bool) -> str:
        # Strip closers first so the Lua line prefix cannot consume HTML's -->.
        if line.endswith("*/"):
            line = line[:-2].rstrip()
        if line.endswith("-->"):
            line = line[:-3].rstrip()
        for marker in ("'''", '\"\"\"'):
            if line == marker:
                return ""
            if line.endswith(marker):
                line = line[: -len(marker)].rstrip()
                break
        if strip_leading:
            if line.startswith("//"):
                line = line[2:].strip()
            elif line.startswith("--"):
                line = line[2:].strip()
            elif line.startswith("#") and (len(line) == 1 or line[1].isspace()):
                line = line[1:].strip()
            elif line.startswith("/*"):
                line = line[2:].strip()
            elif line.startswith("<!--"):
                line = line[4:].strip()
            elif line == "*" or line.startswith("* "):
                line = line[1:].strip()
        return line

    def _directive_starts(self, comment_text: str) -> list[int]:
        starts: list[int] = []
        quoted = False
        escaped = False
        for position, character in enumerate(comment_text):
            if quoted:
                quoted, escaped = self._advance_quoted(
                    character,
                    escaped,
                )
                continue
            if character == '"':
                quoted = True
                continue
            if character != "@":
                continue
            if position > 0 and (
                comment_text[position - 1].isalnum()
                or comment_text[position - 1] == "_"
            ):
                continue
            if self._NAME_PATTERN.match(comment_text, position):
                starts.append(position)
        return starts

    def _advance_quoted(self, character: str, escaped: bool) -> tuple[bool, bool]:
        if escaped:
            return True, False
        if character == "\\":
            return True, True
        if character == '"':
            return False, False
        return True, False


class DirectiveSyntaxHelper:
    """Provide common value validation for directive parsing."""

    _SEVERITIES = frozenset({"info", "warning", "error"})
    _OCCURRENCE_PATTERN = re.compile(r"(?:<=|>=|!=|==|=|<|>)\d+|\d+=>|\d+-\d+|\d+-")
    _REGEX_FLAG_VALUES = {"i": re.IGNORECASE, "m": re.MULTILINE, "s": re.DOTALL}
    _INVALID_SELECTOR_CHARACTERS = re.compile(r"[\s{}]")

    def parse_dynamic_options(
        self, options: tuple[str, ...], *, default_severity: str = "error",
    ) -> DynamicOptions:
        """Validate dynamic options and return their semantic values."""
        severities = [
            option for option in options if option in self._SEVERITIES
        ]
        if len(severities) > 1:
            raise DirectiveSyntaxError("multiple severity options are not allowed")

        occurrence_options: list[str] = []
        supported = self._SEVERITIES | {"regex"}
        for option in options:
            if option in supported:
                continue
            if not self._OCCURRENCE_PATTERN.fullmatch(option):
                if any(character in option for character in "<>=-"):
                    raise DirectiveSyntaxError(
                        f"invalid occurrence option: {option}"
                    )
                raise DirectiveSyntaxError(f"unknown option: {option}")
            if option in occurrence_options:
                raise DirectiveSyntaxError(f"duplicate option: {option}")
            occurrence_options.append(option)

        return DynamicOptions(
            severity=severities[0] if severities else default_severity,
            uses_regex="regex" in options,
            occurrence_options=tuple(occurrence_options),
        )

    def parse_regex_value(self, value: str, validate: bool = False) -> RegexValue:
        """Parse a regex literal or return the ordinary value as its pattern."""
        closing = (
            self._find_closing_slash(value)
            if value.startswith("/") and not value.startswith("//") else None
        )
        if closing is None:
            result = RegexValue(value, "", False)
        else:
            flags = value[closing + 1 :]
            if any(flag not in "ims" for flag in flags) or len(set(flags)) != len(flags):
                raise DirectiveSyntaxError("invalid regular expression literal flags")
            result = RegexValue(value[1:closing], flags, True)

        if validate or result.is_literal:
            self._validate_regex(result.pattern, result.flags)
        return result

    def parse_apply_selector(self, value: str) -> ApplySelector:
        """Validate and classify a component or group selector."""
        is_group = value.startswith("{") or value.endswith("}")
        if is_group:
            if (
                not value.startswith("{")
                or not value.endswith("}")
                or value.count("{") != 1
                or value.count("}") != 1
            ):
                raise DirectiveSyntaxError("invalid apply selector")
            target = value[1:-1]
        else:
            target = value
        if not target or self._INVALID_SELECTOR_CHARACTERS.search(
            target
        ):
            raise DirectiveSyntaxError("invalid apply selector")
        return ApplySelector(target, is_group)

    def parse_ignore_targets(self, value: str) -> tuple[bool, frozenset[str]]:
        """Validate comma-separated ignore targets or the case-insensitive 'all' keyword."""
        tokens: list[str] = []
        for raw_token in value.split(","):
            token = raw_token.strip()
            if not token:
                raise DirectiveSyntaxError("empty ignore target is not allowed")
            if self._INVALID_SELECTOR_CHARACTERS.search(token):
                raise DirectiveSyntaxError(f"invalid ignore target: {token!r}")
            tokens.append(token)
        if any(token.lower() == "all" for token in tokens):
            if len(tokens) > 1:
                raise DirectiveSyntaxError("'all' cannot be combined with specific rule IDs")
            return True, frozenset()
        return False, frozenset(tokens)

    def _find_closing_slash(self, value: str) -> int | None:
        escaped = False
        for position in range(1, len(value)):
            character = value[position]
            if escaped:
                escaped = False
                continue
            if character == "\\":
                escaped = True
                continue
            if character == "/":
                return position
        return None

    def _validate_regex(self, pattern: str, flags: str) -> None:
        flag_bits = sum(
            self._REGEX_FLAG_VALUES[flag] for flag in flags
        )
        try:
            re.compile(pattern, flag_bits)
        except re.error as error:
            raise DirectiveSyntaxError(f"invalid regular expression: {error}") from error


class DirectiveSyntaxParser:
    """Parse directive grammar and delegate common values to syntax helpers."""

    _NAME_PATTERN = re.compile(r"@(?P<name>[A-Za-z_][A-Za-z0-9_]*)")

    def __init__(self) -> None:
        self._comments = DirectiveCommentHelper()
        self._values = DirectiveSyntaxHelper()

    def parse(self, directive_text: str) -> DirectiveSyntax:
        """Parse one directive into its name, options, and raw value."""
        text = directive_text.lstrip()
        name, position = self._parse_name(text)
        position = self._skip_spaces(text, position)
        options, position = self._parse_options(text, position)
        position = self._skip_spaces(text, position)
        if self._peek(text, position) == ":":
            position += 1
        elif name != IGNORE_DIRECTIVE_NAME:
            raise DirectiveSyntaxError("directive must contain ':' before its value")

        value, value_is_quoted = self._parse_value(text[position:])
        if not value:
            raise DirectiveSyntaxError("directive value is required")
        return DirectiveSyntax(name, options, value, value_is_quoted=value_is_quoted)

    def parse_yaml(self, directive_key: str, value: str) -> DirectiveSyntax:
        """Parse a YAML key using the shared grammar, preserving its decoded value."""
        text = "@" + directive_key.strip()
        name, position = self._parse_name(text)
        if name not in DYNAMIC_DIRECTIVE_NAMES and name not in MESSAGE_SEVERITIES:
            raise DirectiveSyntaxError(f"unsupported dynamic directive: {name}")
        position = self._skip_spaces(text, position)
        options, position = self._parse_options(text, position)
        if text[position:].strip():
            raise DirectiveSyntaxError("malformed dynamic directive key")
        if not value:
            raise DirectiveSyntaxError("directive value is required")
        return DirectiveSyntax(name, options, value)

    def clean(self, text: str, preserve_marker: bool = False) -> str:
        """Normalize comment markers through the comment helper."""
        return self._comments.clean_comment_text(text, preserve_marker)

    def directive_texts(self, comment_text: str) -> list[str]:
        """Split comment text through the comment helper."""
        return self._comments.scan_directive_texts(comment_text)

    def unwrap_quoted_source(self, detected_text: str) -> str:
        """Return the body of a triple-quoted detection, or the text unchanged."""
        stripped = detected_text.strip()
        if stripped[:1] in {"r", "R", "u", "U"}:
            stripped = stripped[1:]
        for quote in ('"""', "'''"):
            if stripped.startswith(quote) and stripped.endswith(quote):
                return stripped[len(quote) : -len(quote)]
        return detected_text

    def parse_dynamic_options(
        self, options: tuple[str, ...], *, default_severity: str = "error",
    ) -> DynamicOptions:
        """Validate dynamic options through the common helper."""
        return self._values.parse_dynamic_options(options, default_severity=default_severity)

    def parse_regex_value(self, value: str, validate: bool = False) -> RegexValue:
        """Parse a regex value through the common helper."""
        return self._values.parse_regex_value(value, validate)

    def parse_apply_selector(self, value: str) -> ApplySelector:
        """Parse an apply selector through the common helper."""
        return self._values.parse_apply_selector(value)

    def parse_ignore_targets(self, value: str) -> tuple[bool, frozenset[str]]:
        """Parse ignore targets through the common helper."""
        return self._values.parse_ignore_targets(value)

    def _parse_name(self, text: str) -> tuple[str, int]:
        match = self._NAME_PATTERN.match(text)
        if match is None:
            raise DirectiveSyntaxError("malformed directive syntax")
        return match.group("name"), match.end()

    def _parse_options(
        self,
        text: str,
        position: int,
    ) -> tuple[tuple[str, ...], int]:
        """Read optional parentheses and return options with the next text position."""
        if self._peek(text, position) != "(":
            return (), position
        close = text.find(")", position + 1)
        if close < 0:
            raise DirectiveSyntaxError("malformed option syntax")
        option_text = text[position + 1 : close]
        if "(" in option_text or ")" in option_text:
            raise DirectiveSyntaxError("malformed option syntax")
        if not option_text.strip():
            return (), close + 1

        options: list[str] = []
        for raw_option in option_text.split(","):
            option = raw_option.strip()
            if not option:
                raise DirectiveSyntaxError("empty option is not allowed")
            if option in options:
                raise DirectiveSyntaxError(f"duplicate option: {option}")
            options.append(option)
        return tuple(options), close + 1

    def _parse_value(self, value_text: str) -> tuple[str, bool]:
        """Decode a Comment value while retaining whether its outer quotes were syntax."""
        value_text = value_text.lstrip()
        if value_text.startswith('"'):
            return self._parse_quoted_value(value_text), True
        return self.clean(value_text, preserve_marker=True), False

    def _parse_quoted_value(self, value_text: str) -> str:
        characters: list[str] = []
        position = 1
        while position < len(value_text):
            character = value_text[position]
            if character == '"':
                if self.clean(value_text[position + 1 :]):
                    raise DirectiveSyntaxError("malformed text after quoted value")
                return "".join(characters)
            if character == "\\":
                position += 1
                if position >= len(value_text) or value_text[position] not in {'"', "\\"}:
                    raise DirectiveSyntaxError("quoted value contains an invalid escape")
                characters.append(value_text[position])
            else:
                characters.append(character)
            position += 1
        raise DirectiveSyntaxError("quoted value is not closed")

    def _peek(self, text: str, position: int) -> str | None:
        return text[position] if position < len(text) else None

    def _skip_spaces(self, text: str, position: int) -> int:
        while position < len(text) and text[position].isspace():
            position += 1
        return position
