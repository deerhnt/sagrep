"""Shared utility classes for sagrep modules."""

from __future__ import annotations

from enum import Enum
import os
from pathlib import Path

from ..constant import DIR_RULES


class StrEnum(str, Enum):
	"""Provide string Enum behavior on Python versions before 3.11."""

	def __str__(self) -> str:
		return self.value

	def __format__(self, format_spec: str) -> str:
		return format(self.value, format_spec)


class PathResolver:
	"""Provide path operations that are independent of configuration loading."""

	@classmethod
	def is_rule_source(cls, path: Path, base_path: Path) -> bool:
		"""Check both the supplied and resolved file path for a .rules parent."""
		source_path = base_path / path
		if cls._has_rule_parent(source_path):
			return True
		try:
			resolved = source_path.resolve()
		except (OSError, RuntimeError, ValueError):
			return False  # Existing engine errors own invalid or unresolvable paths.
		return cls._has_rule_parent(resolved)

	@classmethod
	def preserve_rule_directory(cls, original: Path, resolved: Path) -> Path:
		"""Keep a source alias when resolving it would erase its .rules parent."""
		if (
			original != resolved
			and cls._has_rule_parent(original)
			and not cls._has_rule_parent(resolved)
		):
			return original
		return resolved

	@classmethod
	def _has_rule_parent(cls, path: Path) -> bool:
		parts = Path(os.path.normcase(os.path.normpath(path))).parts
		return os.path.normcase(DIR_RULES) in parts[:-1]

	@classmethod
	def relative_path(cls, path: Path, base_path: Path) -> str:
		"""Render a path relative to its explicit output base."""
		return Path(os.path.relpath(base_path / path, start=base_path)).as_posix()
