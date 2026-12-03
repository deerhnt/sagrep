"""Directive models used while loading and converting rules."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
import re
from pathlib import Path
from typing import ClassVar

from ..shared.types import JsonObject
from ..annotation.directive_syntax import DYNAMIC_DIRECTIVE_NAMES, MESSAGE_SEVERITIES
from ..constant import OCCURS_COMPARISONS, OCCURS_OPERATOR
from ..shared.module import StrEnum




@dataclass(frozen=True)
class BaseDirective:
    """Represent one validated, file-local base defaults snapshot."""

    languages: tuple[str, ...] | None = None
    files: tuple[str, ...] | None = None
    file_extensions: tuple[str, ...] | None = None
    source_path: Path | None = field(default=None, compare=False)
    document_ordinal: int = field(default=0, compare=False)

    @classmethod
    def parse(
        cls,
        data: JsonObject,
        source_path: Path | None = None,
        document_ordinal: int = 0,
    ) -> BaseDirective:
        """Validate one base mapping and normalize its supported values."""
        allowed_keys = {"file_extensions", "language", "languages", "files"}
        unknown_keys = set(data) - allowed_keys
        if unknown_keys:
            raise ValueError(
                f"base contains unsupported keys: {sorted(unknown_keys)!r}"
            )

        languages: tuple[str, ...] | None = None
        if "language" in data or "languages" in data:
            languages = LanguagesDirective.parse(data, "base").languages

        files: tuple[str, ...] | None = None
        if "files" in data:
            value = data["files"]
            if (
                not isinstance(value, list)
                or not value
                or not all(isinstance(item, str) and item.strip() for item in value)
            ):
                raise ValueError("base files must be a non-empty list of strings")
            files = tuple(value)

        file_extensions: tuple[str, ...] | None = None
        if "file_extensions" in data:
            file_extensions = FileExtensionsDirective.parse(
                data["file_extensions"]
            ).extensions

        return cls(
            languages=languages,
            files=files,
            file_extensions=file_extensions,
            source_path=source_path,
            document_ordinal=document_ordinal,
        )


@dataclass(frozen=True)
class LanguagesDirective:
    """Represent normalized scalar and sequence language sources."""

    languages: tuple[str, ...]

    @classmethod
    def parse(
        cls,
        data: Mapping[str, object],
        source_name: str,
    ) -> LanguagesDirective:
        """Combine language sources in declaration order and remove duplicates."""
        languages: list[str] = []
        if "language" in data:
            language = data["language"]
            if not isinstance(language, str) or not language.strip():
                raise ValueError(
                    f"{source_name} language must be a non-empty string"
                )
            languages.append(language)
        if "languages" in data:
            values = data["languages"]
            if (
                not isinstance(values, list)
                or not values
                or not all(isinstance(value, str) and value.strip() for value in values)
            ):
                raise ValueError(
                    f"{source_name} languages must be a non-empty list of strings"
                )
            languages.extend(values)
        if not languages:
            raise ValueError(f"{source_name} requires language or languages")
        return cls(tuple(dict.fromkeys(languages)))


@dataclass(frozen=True)
class FileExtensionsDirective:
    """Represent normalized file_extensions for one rule document."""

    file_extensions: tuple[str, ...]

    @property
    def extensions(self) -> tuple[str, ...]:
        return self.file_extensions

    @classmethod
    def parse(cls, value: object) -> FileExtensionsDirective:
        """Parse and normalize an ``file_extensions`` value."""
        if (
            not isinstance(value, list)
            or not value
            or not all(isinstance(item, str) for item in value)
        ):
            raise ValueError("file_extensions must be a non-empty list of strings")

        normalized: list[str] = []
        for item in value:
            extension = item.strip()
            if extension.startswith("."):
                extension = extension[1:]
            if not extension or extension in {".", ".."}:
                raise ValueError("file_extensions must contain valid values")
            if any(character in extension for character in "/\\*?[]{}"):
                raise ValueError("file_extensions must not contain path or glob characters")
            if extension not in normalized:
                normalized.append(extension)

        return cls(tuple(normalized))


class OccursOperator(StrEnum):
    """Define how occurrence comparisons are combined."""

    AND = "and"
    OR = "or"


@dataclass
class OccursDirective:
    """Represent one validated, normalized occurs directive."""

    comparisons: tuple[tuple[str, int], ...]
    operator: OccursOperator

    _ALLOWED_KEYS: ClassVar[frozenset[str]] = frozenset(
        {*OCCURS_COMPARISONS, OCCURS_OPERATOR}
    )
    _OPERATORS: ClassVar[frozenset[OccursOperator]] = frozenset(OccursOperator)

    def __init__(
        self,
        comparisons: tuple[tuple[str, int], ...],
        operator: OccursOperator,
    ) -> None:
        try:
            normalized_operator = OccursOperator(operator)
        except (TypeError, ValueError) as error:
            raise ValueError(
                f"unsupported occurs operator: {operator!r}"
            ) from error
        self.comparisons = comparisons
        self.operator = normalized_operator

    @classmethod
    def from_options(cls, options: tuple[str, ...]) -> OccursDirective:
        """Normalize Annotation comparison options into one AND count condition."""
        comparisons: list[tuple[str, int]] = []
        operators = {"<": "lt", "<=": "lte", ">": "gt", ">=": "gte", "=": "eq", "==": "eq", "!=": "ne"}
        for option in options:
            comparison = re.fullmatch(r"(<=|>=|!=|==|=|<|>)(\d+)", option)
            if comparison is not None:
                comparisons.append((operators[comparison[1]], int(comparison[2])))
                continue
            minimum = re.fullmatch(r"(\d+)(?:=>|-)", option)
            if minimum is not None:
                comparisons.append(("gte", int(minimum[1])))
                continue
            interval = re.fullmatch(r"(\d+)-(\d+)", option)
            if interval is None or int(interval[1]) > int(interval[2]):
                raise ValueError(f"invalid occurrence option: {option}")
            comparisons.extend((("gte", int(interval[1])), ("lte", int(interval[2]))))
        if not comparisons:
            raise ValueError("occurrence options must contain a comparison")
        return cls(tuple(comparisons), OccursOperator.AND)

    @classmethod
    def parse(
        cls,
        value: object,
        source_path: Path | None = None,
    ) -> OccursDirective | None:
        """Parse and validate YAML occurs data into its canonical model."""
        if value is None:
            return None
        if not isinstance(value, Mapping):
            raise ValueError(f"occurs must be a mapping in rule file: {source_path}")
        if set(value) - cls._ALLOWED_KEYS:
            raise ValueError(f"occurs contains unsupported keys in: {source_path}")

        try:
            operator = OccursOperator(
                str(value.get(OCCURS_OPERATOR, OccursOperator.AND)).lower()
            )
        except ValueError as error:
            raise ValueError(
                f"occurs operator must be 'and' or 'or' in: {source_path}"
            ) from error

        comparisons = []
        for key in OCCURS_COMPARISONS:
            if key not in value:
                continue
            bound = value[key]
            if not isinstance(bound, int) or isinstance(bound, bool) or bound < 0:
                raise ValueError(
                    f"occurs {key} must be a non-negative integer in: {source_path}"
                )
            comparisons.append((key, bound))

        if not comparisons:
            raise ValueError(
                f"occurs must declare at least one of "
                f"{', '.join(OCCURS_COMPARISONS)} in: {source_path}"
            )

        return cls(tuple(comparisons), operator)


@dataclass(frozen=True)
class ApplyDirective:
    """Describe the location and optional file scope of an apply directive."""

    base_path: Path
    files: tuple[str, ...] = field(default_factory=tuple)
    file_extensions: tuple[str, ...] = field(default_factory=tuple)

    @classmethod
    def parse(
        cls,
        base_path: Path,
        files: list[str] | None = None,
        file_extensions: list[str] | None = None,
    ) -> ApplyDirective:
        """Parse and normalize path-scoped apply state."""
        normalized_files = tuple(files or ())

        if not all(isinstance(file, str) for file in normalized_files):
            raise ValueError("files must contain only strings")

        normalized_extensions: tuple[str, ...] = ()
        if file_extensions is not None:
            normalized_extensions = FileExtensionsDirective.parse(
                file_extensions
            ).extensions

        return cls(
            Path(base_path),
            normalized_files,
            normalized_extensions,
        )

@dataclass(frozen=True)
class YamlAnnotationRule:
    """Represent one normalized Yaml Annotation from a dispatch statement."""

    name: str
    value: object
    directive_ordinal: int
    document_ordinal: int
    source_path: Path | None = field(default=None, compare=False)
    source_line: int | None = field(default=None, compare=False)
    source_column: int | None = field(default=None, compare=False)
    source_byte_offset: int | None = field(default=None, compare=False)

    def apply_selectors(self) -> tuple[str, ...]:
        """Validate apply input and retain selector order as canonical strings."""
        values = self.value if isinstance(self.value, list) else [self.value]
        if not values:
            raise ValueError("apply selector list must not be empty")
        selectors: list[str] = []
        for value in values:
            if isinstance(value, str) and value.strip():
                selectors.append(value)
                continue
            if isinstance(value, Mapping) and len(value) == 1:
                group_id = next(iter(value))
                if isinstance(group_id, str) and group_id.strip():
                    selectors.append(f"{{{group_id}}}")
                    continue
            raise ValueError("apply must be a component ID, group mapping, or selector list")
        return tuple(selectors)

    @property
    def source_location(self) -> str:
        """Describe the physical YAML directive location for diagnostics."""
        return (f"{self.source_path} document {self.document_ordinal} "
                f"directive {self.directive_ordinal} line {self.source_line or 0} "
                f"column {self.source_column or 0}")


@dataclass(frozen=True)
class DispatchStatement:
    """Represent one effective dispatch context and ordered directives."""

    languages: tuple[str, ...]
    files: tuple[str, ...]
    file_extensions: tuple[str, ...] | None
    yaml_annotations: tuple[YamlAnnotationRule, ...]
    source_path: Path | None = field(default=None, compare=False)
    document_ordinal: int = field(default=0, compare=False)

    @property
    def dynamic_yaml_annotations(self) -> tuple[YamlAnnotationRule, ...]:
        """Return dynamic search directives in their original order."""
        return tuple(annotation for annotation in self.yaml_annotations
                     if annotation.name.partition("(")[0].strip() in DYNAMIC_DIRECTIVE_NAMES)

    @property
    def message_yaml_annotations(self) -> tuple[YamlAnnotationRule, ...]:
        """Return terminal message directives without routing them through search preparation."""
        return tuple(annotation for annotation in self.yaml_annotations
                     if annotation.name.partition("(")[0].strip() in MESSAGE_SEVERITIES)

    @property
    def apply_yaml_annotations(self) -> tuple[YamlAnnotationRule, ...]:
        """Return only component-selection Yaml Annotations."""
        return tuple(
            yaml_annotation
            for yaml_annotation in self.yaml_annotations
            if yaml_annotation.name == "apply"
        )
