"""Command-line entry point for sagrep.

Usage:
    python -m sagrep --config=sag-config.json
    python -m sagrep --config=sag-config.json --json=pretty
    python -m sagrep --config=sag-config.json --json --output=result.json
    python -m sagrep --config=examples/combined/
    python -m sagrep --run=ast --lang=JavaScript --pattern='foo($A)' src
    python -m sagrep --run=raw --regex='(?im)^needle$' src
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
import sys

from .arguments import ArgumentParserBuilder, CliArgumentParser
from .config_rule.config_loader import ConfigLoader
from .config_rule.config_models import Config, DirectRunSettings
from .config_rule.config_setup import ConfigSetup
from .config_rule.rule_generator import RuleGenerationError
from .constant import VERSION as VERSION
from .diagnostics import Diagnostics
from .output_build.cli_output import CliOutput
from .output_build.models import Report
from .output_build.renderers import JsonRenderer, ReportRenderer, TextRenderer
from .output_build.sarif_renderer import SarifRenderer
from .process.runner import SagrepRunner
from .shared.exceptions import SaGrepError, SaGrepExecutionError
from .raw_search.models import SearchRule


def build_arg_parser() -> argparse.ArgumentParser:
    return ArgumentParserBuilder().build()


class CliApplication:
    """Compose one CLI invocation and map its outcome to a process status."""

    def __init__(
        self, parser: CliArgumentParser | None = None, loader: ConfigLoader | None = None,
        output: CliOutput | None = None,
    ) -> None:
        self._parser = parser if parser is not None else CliArgumentParser()
        self._loader = loader if loader is not None else ConfigLoader()
        self._output = output if output is not None else CliOutput()

    def run(self, argv: list[str]) -> int:
        """Parse the invocation and configure its diagnostic context."""
        args, extra_args, raw_rule = self._parser.parse(argv)
        diagnostics = Diagnostics(log_output=args.log_output)
        with diagnostics.configure(args.verbose, args.log_level):
            diagnostics.log_mode(args.verbose, args.log_level)
            return self._run(args, extra_args, raw_rule, diagnostics)

    def _run(
        self, args: argparse.Namespace, extra_args: list[str],
        raw_rule: SearchRule | None, diagnostics: Diagnostics,
    ) -> int:
        """Resolve settings, run the selected workflow, and publish its report."""
        working_path = Path.cwd()

        def show_preview(command: str) -> None:
            diagnostics.log_dry_run()
            self._output.write(command + "\n")

        preview = show_preview if args.dryrun else None

        try:
            settings: Config | DirectRunSettings
            if args.run is None:
                settings, result = self._run_rule_scan(args, extra_args, working_path, diagnostics, preview)
            else:
                settings, result = self._run_direct(args, raw_rule, working_path, diagnostics, preview)
        except SaGrepExecutionError as exc:
            print(f"sagrep error: {exc} (return code: {exc.returncode})", file=sys.stderr)
            if exc.stderr:
                print(exc.stderr.rstrip(), file=sys.stderr)
            return 1
        except (SaGrepError, RuleGenerationError, ValueError, OSError) as exc:
            print(f"sagrep error: {exc}", file=sys.stderr)
            return 1
        if result is None:
            return 0
        return self._publish(result, settings, args, diagnostics, working_path)

    def _run_rule_scan(
        self, args: argparse.Namespace, extra_args: list[str], working_path: Path,
        diagnostics: Diagnostics, preview: Callable[[str], None] | None,
    ) -> tuple[Config, Report | None]:
        """Resolve configured Scan settings and run or preview the command."""
        config = ConfigSetup().load_scan_config(args, extra_args, diagnostics, self._loader)
        if config.verbose != args.verbose:
            config = replace(config, verbose=args.verbose)
        env = self._loader.initialize(config, working_path=working_path)
        diagnostics.log_detail("configuration", f"settings_path={diagnostics.format_path(config.config_file)}", min_level=1)
        if diagnostics.is_enabled(3):
            diagnostics.log_detail("configuration", f"cli_options={vars(args)}", min_level=3)
            diagnostics.log_detail("configuration", f"effective_settings={config}", min_level=3)
        for raw_target, target in zip(config.raw_scan_paths, config.scan_paths):
            diagnostics.log_detail("configuration", f"raw_target={raw_target!r} resolved_target={diagnostics.format_path(target)}")
        for target in config.scan_paths[len(config.raw_scan_paths):]:
            diagnostics.log_detail("configuration", f"resolved_target={diagnostics.format_path(target)}")
        runner = SagrepRunner(config=config, env=env, extra_args=extra_args, diagnostics=diagnostics)
        command = runner.get_command()
        diagnostics.log_command(command)
        if preview is not None:
            diagnostics.log_rule_generation_skipped()
            preview(command)
            return config, None
        return config, runner.run()

    def _run_direct(
        self, args: argparse.Namespace, raw_rule: SearchRule | None, working_path: Path,
        diagnostics: Diagnostics, preview: Callable[[str], None] | None,
    ) -> tuple[DirectRunSettings, Report | None]:
        """Resolve Direct Run settings and run or preview the specified condition."""
        settings = self._loader.load_direct_run(
            args.config, paths=args.paths, working_path=working_path,
            use_gitignore=args.use_gitignore,
            find_opts=args.find_opts,
        )
        if args.run == "ast":
            report = SagrepRunner.run_direct_ast(
                settings, working_path, diagnostics,
                args.run_lang, args.run_pattern, selector=args.selector, kind=args.kind,
                verbose=args.verbose, preview=preview,
            )
        else:
            assert raw_rule is not None
            report = SagrepRunner.run_direct_raw(settings, working_path, diagnostics, raw_rule, preview=preview)
        return settings, report

    def _publish(
        self, report: Report, settings: Config | DirectRunSettings,
        args: argparse.Namespace, diagnostics: Diagnostics, working_path: Path,
    ) -> int:
        """Apply output settings and preserve the CLI's delivery error status."""
        if settings.meta:
            report["meta"] = settings.meta
        renderer: ReportRenderer
        if args.sarif:
            renderer = SarifRenderer(working_path, VERSION, args.run)
        elif args.json is not None:
            renderer = JsonRenderer(
                pretty=args.json == "pretty", output_text_max=settings.output_text_max,
                output_lines_max=settings.output_lines_max, json_output=settings.json_output,
            )
        else:
            renderer = TextRenderer(
                output_lines_max=settings.output_lines_max,
                output_excerpt_lines_max=settings.output_excerpt_lines_max,
                color=args.color is True or settings.color,
            )
        try:
            text = renderer.render(report)
            if not args.output and args.verbose is not None:
                diagnostics.log_result_output()
            self._output.write(text, args.output)
        except (OSError, UnicodeError, TypeError, ValueError) as exc:
            print(f"sagrep error: {exc}", file=sys.stderr)
            return 1
        return 1 if report["fix_required"] else 0


def main(argv: list[str] | None = None) -> int:
    return CliApplication().run(sys.argv[1:] if argv is None else argv)


if __name__ == "__main__":
    raise SystemExit(main())
