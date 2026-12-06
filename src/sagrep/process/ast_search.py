"""Run ast-grep and prepare its AST matches."""

import json
from pathlib import Path

from ..command import AstGrepCommand, FindBuilder, FindCommand
from ..config_rule.config_models import Config, DirectRunSettings
from ..config_rule.rule_models import RuleEntry
from ..diagnostics import Diagnostics
from ..output_build.transformer import PreTransformer
from ..shared.types import JsonObject


class AstSearch:
    """Prepare ast-grep commands and return eligible matches on each workflow's terms."""

    def __init__(self, diagnostics: Diagnostics) -> None:
        self._diagnostics = diagnostics

    def command_for_config(
        self, config: Config, working_path: Path, extra_args: list[str],
        *, command: AstGrepCommand | None = None,
    ) -> AstGrepCommand:
        """Validate configured targets before using an injected or default command."""
        for path in config.scan_paths:
            if not path.exists():
                raise FileNotFoundError(f"scan_path does not exist: {path}")
        if command is not None:
            return command

        find_builder = None
        if config.find_opts is not None:
            find_builder = FindBuilder(
                config.scan_paths, config.find_opts, working_path=working_path, bin_path=config.find_bin_path,
            )
        return AstGrepCommand(
            env_path=config.sgconfig_path, scan_paths=config.scan_paths, extra_args=extra_args,
            find_builder=find_builder, run_mode=False, working_path=working_path,
            diagnostics=self._diagnostics, verbose=config.verbose, use_gitignore=config.use_gitignore,
            ast_grep_bin_path=config.ast_grep_bin_path,
        )

    def command_for_pattern(
        self, settings: DirectRunSettings, working_path: Path, language: str, pattern: str | None,
        verbose: int | None, find_builder: FindBuilder | None, *, selector: str | None, kind: str | None,
    ) -> AstGrepCommand:
        """Build a direct AST command with literal targets."""
        arguments: list[str] = []
        inline_rule = None
        if kind is not None and language != "auto":
            # Older supported ast-grep releases expose kind only through rules.
            rule: JsonObject = {"kind": kind}
            if pattern is not None:
                rule["pattern"] = pattern if selector is None else {"context": pattern, "selector": selector}
            inline_rule = json.dumps({
                "id": "sagrep-direct", "language": language, "severity": "info", "rule": rule,
            }, ensure_ascii=False)
        else:
            arguments.extend(
                f"--{name}={value}" for name, value in (
                    ("lang", language if language != "auto" else None), ("pattern", pattern),
                    ("selector", selector), ("kind", kind),
                ) if value is not None
            )
        arguments.append("--")
        return AstGrepCommand(
            env_path=working_path, scan_paths=settings.scan_paths, extra_args=arguments,
            find_builder=find_builder, run_mode=True, working_path=working_path,
            diagnostics=self._diagnostics, verbose=verbose, use_gitignore=settings.use_gitignore,
            inline_rule=inline_rule,
            ast_grep_bin_path=settings.ast_grep_bin_path,
        )

    def select_paths(self, command: AstGrepCommand, use_find: bool) -> tuple[Path, ...] | None:
        """Execute find once and preserve an empty selection."""
        if not use_find:
            return None
        assert command.find_builder is not None
        return FindCommand(command.find_builder).execute()

    def search(
        self, command: AstGrepCommand, transformer: PreTransformer,
        selected_paths: tuple[Path, ...] | None, *, multiple_arrays: bool, separate: bool | None = None,
        rule_entries: list[RuleEntry] | None = None,
    ) -> list[JsonObject]:
        """Exclude rule-directory sources, then normalize matches when required."""
        response = command.execute(selected_paths=selected_paths) if selected_paths is not None else command.execute()
        raw = transformer.parse_json(response.stdout, multiple_arrays=multiple_arrays)
        raw = transformer.exclude_rules_sources(raw, command.working_path)
        if separate is None:
            return raw
        matches = transformer.transform(raw, separate=separate, rule_entries=rule_entries)
        self._diagnostics.log_stage("matching.ast", raw=len(raw), normalized=len(matches))
        return matches
