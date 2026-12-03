"""Select source paths once at the external find boundary."""

from pathlib import Path
import shlex
import shutil
import subprocess

from ..shared.exceptions import SaGrepExecutionError, SaGrepNotFoundError
from ..shared.module import PathResolver
from .find_builder import FindBuilder


class FindCommand:
    """Execute find and return validated, ordered source paths."""

    def __init__(self, builder: FindBuilder) -> None:
        self._builder = builder

    def execute(self) -> tuple[Path, ...]:
        """Reject failed or malformed selection without confusing it with no matches."""
        arguments = self._builder.build_arguments()
        executable = shutil.which(arguments[0])
        if executable is None:
            raise SaGrepNotFoundError(f"GNU find executable not found: {arguments[0]}")
        arguments[0] = executable
        try:
            result = subprocess.run(
                arguments, capture_output=True, text=True, encoding="utf-8",
                input=None, shell=False, cwd=self._builder.working_path, check=False,
            )
        except FileNotFoundError as exc:
            raise SaGrepNotFoundError(f"executable could not be invoked: {executable}") from exc
        command = shlex.join(arguments)
        if result.returncode != 0 or result.stderr:
            raise SaGrepExecutionError(
                f"find did not complete successfully: {command}",
                returncode=result.returncode, stderr=result.stderr,
            )
        if not result.stdout:
            return ()
        paths = result.stdout.split("\0")
        if paths[-1] or any(not path for path in paths[:-1]):
            raise SaGrepExecutionError(
                f"find did not return valid null-delimited paths: {command}",
                returncode=result.returncode, stderr=result.stderr,
            )
        return tuple(dict.fromkeys(self._source_path(path) for path in paths[:-1]))

    def _source_path(self, path: str) -> Path:
        """Retain the lexical path when resolving it would hide a .rules parent."""
        base_path = self._builder.working_path
        original = base_path / path
        resolved = original.resolve()
        return PathResolver.preserve_rule_directory(original, resolved)

