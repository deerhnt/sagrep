"""Shared exceptions for configuration loading and native command execution."""

from __future__ import annotations

class SaGrepError(Exception):
    """Base class for sagrep configuration and native command errors."""


class SaGrepNotFoundError(SaGrepError):
    """The ast-grep executable could not be located or invoked."""


class SaGrepGrammarMissingError(SaGrepError):
    """A required Tree-sitter grammar package is not installed."""


class SaGrepExecutionError(SaGrepError):
    """ast-grep ran but exited with an error not related to findings.

    Attributes:
        returncode: The process exit code.
        stderr: The captured stderr text from the process.
    """

    def __init__(self, message: str, returncode: int, stderr: str = "") -> None:
        super().__init__(message)
        self.returncode = returncode
        self.stderr = stderr


class SaGrepOutputParseError(SaGrepError):
    """stdout could not be parsed as the expected JSON shape.

    Attributes:
        raw_output: The unparsed stdout text that failed to parse.
    """

    def __init__(self, message: str, raw_output: str | None = None) -> None:
        super().__init__(message)
        self.raw_output = raw_output
