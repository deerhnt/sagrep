"""Define and parse sagrep command-line arguments."""

import argparse
from collections.abc import Iterable
from pathlib import Path
import re
import shlex

import regex

from .annotation.directive_syntax import ANNOTATION_NAMES, APPLY_DIRECTIVE_NAME, IGNORE_DIRECTIVE_NAME
from .constant import CONFIG_DEFAULTS, LOG_LEVEL_CHOICES, VERBOSE_LEVEL_CHOICES, VERBOSE_LEVEL_COMPACT, VERSION
from .shared.types import JsonObject
from .raw_search.matching import RuleCompiler
from .raw_search.models import SearchRule

_TRUE_VALUES = frozenset({"1", "true", "t", "yes", "y", "on"})
_FALSE_VALUES = frozenset({"0", "false", "f", "no", "n", "off"})


def _parse_bool(value: str) -> bool:
    """Parse case-insensitive CLI boolean spellings."""
    normalized = value.lower()
    if normalized in _TRUE_VALUES:
        return True
    if normalized in _FALSE_VALUES:
        return False
    raise argparse.ArgumentTypeError(f"invalid truth value {value!r}")


def _parse_rule_regex(value: str) -> re.Pattern[str]:
    if not value.strip():
        raise argparse.ArgumentTypeError("operand must not be blank")
    try:
        return re.compile(value)
    except (re.error, OverflowError, RecursionError) as error:
        raise argparse.ArgumentTypeError(f"invalid regex {value!r}: {error}") from error


def _parse_rule_id(value: str) -> re.Pattern[str] | str:
    """Return a named-rule pattern or an exact finding directive name."""
    if not value.startswith("@"):
        return _parse_rule_regex(value)
    name = value[1:]
    if name == APPLY_DIRECTIVE_NAME:
        raise argparse.ArgumentTypeError("@apply binds component rules; select the component ID instead")
    if name == IGNORE_DIRECTIVE_NAME:
        raise argparse.ArgumentTypeError("@ignore suppresses rules and produces no findings")
    if name not in ANNOTATION_NAMES:
        raise argparse.ArgumentTypeError(f"unknown annotation selector {value!r}")
    return name


class AstGrepArgs:
    """Own the policies for accepting forwarded ast-grep Scan arguments."""

    SCAN = ("--strictness", "--no-ignore")

    def allowed(self) -> set[str]:
        return set(self.SCAN)

    def validate_forwarded(self, arguments: list[str]) -> None:
        """Reject options outside the Scan forwarding allow-list."""
        options = {argument.partition("=")[0] for argument in arguments if argument.startswith("-")}
        invalid = options - self.allowed()
        if invalid:
            raise ValueError(f"unsupported ast-grep arguments: {', '.join(sorted(invalid))}")

    def validate_managed_scan(self, arguments: list[str]) -> None:
        """Prevent options from replacing the managed config or rule source."""
        for argument in arguments:
            if argument == "--":
                break
            option = argument.partition("=")[0]
            if option in {"--rule", "--inline-rules", "--config"} or argument.startswith(("-r", "-c")):
                raise ValueError(f"Managed Scan does not support native override: {option}")


class CliConfigOverrides:
    def extract(self, args: argparse.Namespace | None) -> JsonObject:
        """Select explicit values for keys supported by Scan configuration."""
        if args is None:
            return {}
        values = vars(args)
        return {key: values[key] for key in CONFIG_DEFAULTS if values.get(key) is not None}


class DirectRawArguments:
    """Translate between a Direct Raw rule and its command-line condition."""

    def to_rule(self, pattern: str | None, regex_pattern: str | None) -> SearchRule:
        """Build a rule after the parser has required exactly one condition."""
        if regex_pattern is not None:
            return SearchRule(regex_pattern, is_regex=True)
        assert pattern is not None
        return SearchRule(pattern, is_regex=False)

    def preview(self, rule: SearchRule, paths: Iterable[Path], *, use_gitignore: bool) -> str:
        """Describe a Direct Raw invocation without accessing its targets."""
        condition = "--regex" if rule.is_regex else "--pattern"
        return shlex.join([
            "sagrep", "--run", "raw", f"{condition}={rule.search_value}",
            f"--gitignore={int(use_gitignore)}", "--", *(path.as_posix() for path in paths),
        ])


class DirectRunArgumentParser(argparse.ArgumentParser):
    """Resolve Direct Run selectors to one engine after argparse collects them."""

    def parse_known_args(
        self, args: list[str] | None = None, namespace: argparse.Namespace | None = None,
    ) -> tuple[argparse.Namespace, list[str]]:
        parsed, extras = super().parse_known_args(args, namespace)
        self.resolve_run_mode(parsed)
        return parsed, extras

    def resolve_run_mode(self, args: argparse.Namespace) -> None:
        selected = getattr(args, "run", None)
        for mode in vars(args).pop("run_modes", None) or ():
            if selected not in (None, mode):
                self.error(f"conflicting Direct Run engines: {selected} and {mode}")
            selected = mode
        args.run = selected


class ArgumentParserBuilder:
    """Own sagrep's CLI option schema independently of argument validation."""

    def build(self) -> DirectRunArgumentParser:
        parser = DirectRunArgumentParser(
            prog="sagrep",
            allow_abbrev=False,
            description="Lint and validate source code with AST engine rules, Raw engine rules, and annotations.",
        )
        parser.add_argument("--version", "-v", action="version", version=f"%(prog)s {VERSION}", help="Show sagrep version and exit.")
        self._add_configuration_arguments(parser)
        self._add_search_arguments(parser)
        self._add_output_arguments(parser)
        self._add_diagnostic_arguments(parser)
        return parser

    def _add_configuration_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--config",
            "-c",
            default=None,
            help="Settings file/directory (Scan default: sag-config.json; Run: explicit only).",
        )
        parser.add_argument(
            "--ignore-config", action="store_true",
            help="Scan with defaults and CLI overrides without reading or creating sag-config.json; sgconfig.yml is still required.",
        )

    def _add_search_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--rule-yml", action="append", type=_parse_rule_regex, metavar="PATTERN",
            help="Scan only. YAML filename regex (repeatable).",
        )
        parser.add_argument(
            "--rule-id", action="append", type=_parse_rule_id, metavar="SELECTOR",
            help="Scan only. Rule ID regex or exact @name (repeatable).",
        )
        parser.add_argument(
            "--find",
            dest="find_opts",
            action="append",
            default=None,
            help="Filter source files in Scan or Run (for example, --find name=*.py --find path=*/src/*; quote patterns if the shell expands them).",
        )
        parser.add_argument(
            "--run", "-R",
            action="append",
            dest="run_modes",
            choices=("ast", "raw"),
            nargs="?",
            const="ast",
            default=None,
            help="Select a Direct Run engine (bare: ast).",
        )
        parser.add_argument("--ast", action="append_const", const="ast", dest="run_modes",
                            help="Run a structural AST search.")
        parser.add_argument("--raw", action="append_const", const="raw", dest="run_modes",
                            help="Run a literal or regex text search.")
        parser.add_argument("-p", "--pattern", dest="run_pattern", metavar="PATTERN",
                            help="Direct Run only. Code pattern for AST or literal condition for Raw.")
        parser.add_argument("-l", "--lang", dest="run_lang", metavar="LANG",
                            help="For --ast only. Language name or auto (default: infer from file extension).")
        parser.add_argument("--selector", metavar="KIND",
                            help="For --ast only. Select a node kind within --pattern.")
        parser.add_argument("-k", "--kind", metavar="KIND",
                            help="For --ast only. Match a node kind.")
        parser.add_argument("-e", "--regex", dest="run_regex", metavar="EXPRESSION",
                            help="For --raw only. Search with a regular expression.")
        parser.add_argument("--strictness", help="Native AST strictness for Scan only.")
        parser.add_argument(
            "--separate", type=int, choices=(0, 1), default=None,
            help="Split Scan AST node results into pattern occurrences before counting (0=off, 1=on; default: JSON separate, otherwise 1).",
        )
        parser.add_argument("paths", nargs="*", metavar="PATH", help="Literal Run targets; default: configured paths or cwd.")
        parser.add_argument(
            "--no-rules-generation",
            dest="no_rules_gen",
            action="store_true",
            default=None,
            help="Validate and reuse generated rule configuration without writing it.",
        )
        parser.add_argument(
            "--no-annotations",
            dest="no_annotations",
            action="store_true",
            default=None,
            help="Disable Comment Annotation processing.",
        )
        parser.add_argument(
            "--gitignore",
            dest="use_gitignore",
            nargs="?",
            const=True,
            type=_parse_bool,
            metavar="BOOL",
            default=None,
            help="Apply .gitignore filtering to Raw and AST Search files (default: 1).",
        )

    def _add_output_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "-o", "--output",
            metavar="FILE",
            help="Write the report to this UTF-8 file instead of stdout.",
        )
        parser.add_argument("--write", dest="output", help=argparse.SUPPRESS)
        formats = parser.add_mutually_exclusive_group()
        formats.add_argument(
            "-j", "--json", nargs="?", const="compact", choices=("pretty", "compact"),
            help="Output JSON instead of text (bare: compact; -j=pretty: indent=2).",
        )
        formats.add_argument("--sarif", action="store_true", help="Output a SARIF 2.1.0 report instead of text.")
        parser.add_argument(
            "--color", action="store_true", default=None,
            help="Color Error, Warning, and Info finding titles in text output.",
        )

    def _add_diagnostic_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--verbose",
            nargs="?",
            const=VERBOSE_LEVEL_COMPACT,
            default=None,
            type=int,
            choices=VERBOSE_LEVEL_CHOICES,
            help="Enable diagnostics: 1 summary, 2 investigation, 3 system detail (bare: 1); does not change the result format.",
        )
        parser.add_argument(
            "--log-level",
            type=str.upper,
            choices=LOG_LEVEL_CHOICES,
            help="Minimum severity for sagrep diagnostic logs.",
        )
        parser.add_argument(
            "--log-output", choices=("none", "stdout", "stderr", "all"), default=None,
            help="Select raw native streams (default: none at verbose 1/2, all at verbose 3).",
        )
        parser.add_argument(
            "--dry-run",
            dest="dryrun",
            action="store_true",
            help="Validate settings and paths, then display the command without running it.",
        )


class CliArgumentParser:
    """Translate command-line tokens into validated search inputs."""

    def parse(self, arguments: list[str]) -> tuple[argparse.Namespace, list[str], SearchRule | None]:
        """Return CLI options, Scan forwarding arguments, and the Direct Raw rule if present."""
        parser = ArgumentParserBuilder().build()
        boundary = arguments.index("--") if "--" in arguments else len(arguments)
        # Bind the bare flag's default without consuming a following search path.
        options = ["--json=compact" if argument in {"--json", "-j"} else argument for argument in arguments[:boundary]]
        args, extra_args = parser.parse_known_intermixed_args(options)
        parser.resolve_run_mode(args)
        args.paths.extend(arguments[boundary + 1:])
        raw_rule = self._validate_search_arguments(parser, args, extra_args)
        if args.run is None:
            extra_args.extend(args.paths)
            if args.strictness is not None:
                extra_args.extend(["--strictness", args.strictness])
        return args, extra_args, raw_rule

    def _validate_search_arguments(
        self, parser: argparse.ArgumentParser, args: argparse.Namespace, extra_args: list[str],
    ) -> SearchRule | None:
        """Validate mode-specific options and return the rule for Direct Raw only."""
        if args.ignore_config and (args.config is not None or args.run is not None):
            parser.error("--ignore-config is Scan-only and cannot be combined with --config or --run")
        if args.run is None:
            if any(value is not None for value in (args.run_pattern, args.run_regex, args.run_lang, args.selector, args.kind)):
                parser.error("--pattern, --regex, --lang, --selector, and --kind require --run")
            try:
                AstGrepArgs().validate_forwarded(extra_args)
            except ValueError as error:
                parser.error(str(error))
            return None
        if extra_args:
            parser.error(f"unsupported direct-search arguments: {' '.join(extra_args)}")
        self._validate_scan_only_options(parser, args)
        if args.run_regex is not None and not args.run_regex:
            parser.error("--regex must not be empty")
        if args.run == "ast":
            if args.run_regex is not None:
                parser.error("--regex is only available with --run raw")
            for option, value in (("--pattern", args.run_pattern), ("--kind", args.kind), ("--selector", args.selector)):
                if value is not None and not value.strip():
                    parser.error(f"{option} must not be empty")
            if args.selector is not None and args.run_pattern is None:
                parser.error("--selector requires --pattern")
            if args.run_pattern is None and args.kind is None:
                parser.error("--run ast requires --pattern or --kind")
            if args.run_lang is None:
                args.run_lang = "auto"
            elif not args.run_lang.strip():
                parser.error("--lang must not be empty")
            return None
        return self._validate_raw_arguments(parser, args)

    def _validate_scan_only_options(self, parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
        for option, value in (("--rule-yml", args.rule_yml), ("--rule-id", args.rule_id)):
            if value is not None:
                parser.error(f"{option} is only available in Scan")
        if args.strictness is not None:
            parser.error("--strictness is only available in Scan")
        if args.separate is not None:
            parser.error("--separate is only available in Scan")

    def _validate_raw_arguments(self, parser: argparse.ArgumentParser, args: argparse.Namespace) -> SearchRule:
        for option, value in (("--lang", args.run_lang), ("--selector", args.selector), ("--kind", args.kind)):
            if value is not None:
                parser.error(f"{option} is only available with --run ast")
        if (args.run_pattern is None) == (args.run_regex is None):
            parser.error("--run raw requires exactly one of --pattern or --regex")
        try:
            rule = DirectRawArguments().to_rule(args.run_pattern, args.run_regex)
            if rule.is_regex:
                RuleCompiler().compile_rule(rule)
            return rule
        except (ValueError, regex.error) as error:
            parser.error(str(error))
