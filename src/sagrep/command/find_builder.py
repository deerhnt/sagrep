"""Build optional find/xargs pipelines for ast-grep scans."""

from __future__ import annotations

from pathlib import Path
import shlex

from ..constant import CMD_FIND_OPTIONS
from ..shared.module import PathResolver

FindOptions = list[str]


class FindBuilder:
    """Build GNU find arguments and a pipeline preview for native Scan selection."""

    XARGS_SIZE = "4096"

    def __init__(
        self,
        scan_paths: list[Path],
        options: list[str],
        *,
        working_path: Path,
        bin_path: Path | None = None,
    ) -> None:
        if not scan_paths:
            raise ValueError("find requires at least one scan path")

        self.scan_paths = list(scan_paths)
        self.working_path = working_path
        self.bin_path = bin_path
        self.options = self._validate(options)

    def _validate(
        self,
        options: list[str],
    ) -> FindOptions:
        """Validate find option names in a normalized option sequence."""
        if not isinstance(options, list) or not all(isinstance(item, str) for item in options):
            raise ValueError("find options must be a list of strings")
        for item in options:
            name, separator, _ = item.partition("=")
            if name not in CMD_FIND_OPTIONS:
                raise ValueError(f"unsupported find option: {name!r}")
            if name in {"name", "path"} and not separator:
                raise ValueError(f"find option '{name}' requires a value: use {name}=PATTERN")
        if options and options[-1] == "not":
            raise ValueError("find option 'not' requires a following predicate")
        return list(options)

    def build_find_command(self) -> str:
        """Build the find command that emits null-delimited matching paths."""
        return shlex.join(self.build_arguments())

    def build_arguments(self) -> list[str]:
        """Return literal GNU find arguments for execution without a shell."""
        conditions: list[str] = ["-type", "f"]
        for item in self.options:
            name, separator, value = item.partition("=")
            conditions.append(f"-{name}")
            if separator:
                conditions.append(value)

        return [
            str(self.bin_path) if self.bin_path is not None else "find",
            *(self._to_path(path) for path in self.scan_paths),
            *conditions,
            "-print0",
        ]

    def _to_path(self, path: Path) -> str:
        value = PathResolver.relative_path(path, self.working_path)
        return f"./{value}" if value.startswith("-") or value in {"!", "(", ")"} else value

    def build(self, command: str) -> str:
        """Wrap the given command in a find/xargs pipeline."""
        return (
            f"{self.build_find_command()} | "
            f"xargs -0 -r -s {self.XARGS_SIZE} {command}"
        )
