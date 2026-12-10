import os

from pathspec import GitIgnoreSpec

from ..constant import DIR_GIT, FILENAME_GITIGNORE


class GitIgnoreMatcher:
    """Apply directory-scoped Gitignore rules with a cache owned by one selection call."""

    def __init__(self) -> None:
        self._directories: dict[str, tuple[tuple[int, GitIgnoreSpec], ...] | None] = {}

    def is_ignored(self, path: str) -> bool:
        """Load ancestor rules and test a real file path, including ignored parent directories."""
        specs = self._directory_specs(os.path.dirname(path))
        return specs is None or self._matches(path, specs)

    def _directory_specs(self, directory: str) -> tuple[tuple[int, GitIgnoreSpec], ...] | None:
        """Cache inherited rules; None marks a directory excluded by its ancestors."""
        if directory in self._directories:
            return self._directories[directory]

        specs: tuple[tuple[int, GitIgnoreSpec], ...] | None = ()
        parent = os.path.dirname(directory)
        if parent != directory and not os.path.exists(os.path.join(directory, DIR_GIT)):
            specs = self._directory_specs(parent)
            if specs is not None and self._matches(directory, specs, is_directory=True):
                specs = None

        if specs is not None:
            ignore_path = os.path.join(directory, FILENAME_GITIGNORE)
            if os.path.isfile(ignore_path):
                with open(ignore_path, encoding="utf-8", errors="replace") as handle:
                    # Offsets avoid rebuilding relative paths for every file and rule set.
                    specs = ((len(os.path.join(directory, "")), GitIgnoreSpec.from_lines(handle)),) + specs
        self._directories[directory] = specs
        return specs

    def _matches(
        self, path: str, specs: tuple[tuple[int, GitIgnoreSpec], ...], is_directory: bool = False,
    ) -> bool:
        """Return the first explicit decision from the deepest applicable rule file."""
        if not specs:
            return False
        path = path.replace(os.sep, "/") + ("/" if is_directory else "")
        for offset, spec in specs:
            state = spec.check_file(path[offset:]).include
            if state is not None:
                return state
        return False
