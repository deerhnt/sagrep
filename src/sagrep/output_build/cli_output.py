"""Deliver CLI reports and command previews."""

from io import TextIOWrapper
import sys


class CliOutput:
    """Write UTF-8 CLI text to the requested destination."""

    def write(self, text: str, destination: str | None = None) -> None:
        """Open a requested file or use the current stdout stream."""
        if destination:
            with open(destination, "w", encoding="utf-8", newline="\n") as stream:
                stream.write(text)
            return
        stream = sys.stdout
        if isinstance(stream, TextIOWrapper):
            stream.reconfigure(encoding="utf-8", newline="\n")
        stream.write(text)
        stream.flush()
