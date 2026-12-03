"""Convert sagrep JSON into HTML.

    sagrep-report result.json
    sagrep --json | python -m sagrep_report
"""
from __future__ import annotations

import argparse
import errno
import os
import stat
import sys
from pathlib import Path

from .loader import InputError, JsonLoader
from .model import FormatError, Report, ReportBuilder
from .renderer import HtmlRenderer


class Cli:
    """Coordinate HTML conversion through the command line."""

    def __init__(self) -> None:
        self._loader = JsonLoader()
        self._builder = ReportBuilder()
        self._renderer = HtmlRenderer()

    def run(self, argv: list[str] | None = None) -> int:
        parser = self._build_parser()
        args = parser.parse_args(argv)
        if args.input == "-" and sys.stdin.isatty():
            parser.error("no input: give a JSON file or pipe `sagrep --json` into this tool")

        try:
            report = self._builder.build(self._loader.load(args.input))
            doc = self._renderer.render(report, args.title if args.title is not None else report.title)
        except (InputError, FormatError, OSError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1

        self._print_notes(report)
        return self._write(doc, None if args.output == "-" else args.output)

    def _build_parser(self) -> argparse.ArgumentParser:
        p = argparse.ArgumentParser(
            prog="sagrep-report",
            description="Convert sagrep --json output into a single HTML report.",
            epilog="examples:\n  sagrep-report result.json\n"
            "  sagrep --json | sagrep-report",
            formatter_class=argparse.RawDescriptionHelpFormatter,
            allow_abbrev=False,
        )
        p.add_argument("input", nargs="?", default="-", help="JSON file (default: stdin)")
        p.add_argument("-o", "--output", default="report.html", help="output HTML file (default: %(default)s, use - for stdout)")
        p.add_argument("--title", help="override the HTML report title")
        return p

    def _print_notes(self, report: Report) -> None:
        for note in report.notes:
            print(f"warning: {note}", file=sys.stderr)

    def _write(self, doc: str, output: str | None) -> int:
        """Write UTF-8 to the selected destination and report I/O failures."""
        data = doc.encode("utf-8", errors="replace")
        try:
            if output is not None:
                Path(output).write_bytes(data)
            else:
                sys.stdout.buffer.write(data)
                sys.stdout.buffer.flush()
        except OSError as exc:
            if output is not None or not self._is_closed_stdout_pipe(exc):
                destination = output if output is not None else "stdout"
                print(f"error: cannot write {destination}: {exc.strerror or exc}", file=sys.stderr)
                return 1
            with open(os.devnull, "wb") as sink:
                os.dup2(sink.fileno(), sys.stdout.fileno())
        return 0

    def _is_closed_stdout_pipe(self, exc: OSError) -> bool:
        """Recognize the Windows CRT error for writes to a closed pipe."""
        if isinstance(exc, BrokenPipeError):
            return True
        return os.name == "nt" and exc.errno == errno.EINVAL and stat.S_ISFIFO(os.fstat(sys.stdout.fileno()).st_mode)


def main(argv: list[str] | None = None) -> int:
    return Cli().run(argv)
