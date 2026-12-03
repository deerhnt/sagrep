"""Prepare missing Scan configuration with terminal consent and exclusive writes."""

from __future__ import annotations

from argparse import Namespace
from dataclasses import dataclass
import json
import os
from pathlib import Path
import stat
import sys

import yaml

from .config_loader import ConfigLoader, ConfigPathResolver
from .config_models import Config
from ..constant import CONFIG_SAG_DIR, CONFIG_SGCONFIG_FILENAME, DIR_GIT, DIR_RULES, DIR_RULES_GEN
from ..diagnostics import Diagnostics
from ..languages import source_language_name_for
from ..string_search.gitignore import GitIgnoreMatcher


@dataclass(frozen=True, slots=True)
class SetupPlan:
    """Carry one reviewed layout and only the configuration contents still missing."""

    scope: Path
    settings_path: Path | None
    native_path: Path
    settings_text: str | None
    native_text: str | None
    sources: tuple[Path, ...]
    rules_path: Path
    generated_path: Path

    @property
    def missing_files(self) -> tuple[tuple[Path, str], ...]:
        return tuple((path, text) for path, text in (
            (self.settings_path, self.settings_text), (self.native_path, self.native_text),
        ) if path is not None and text is not None)


class ConfigSetup:
    """Coordinate review and creation of missing Scan configuration files."""

    def load_scan_config(
        self, args: Namespace, extra_args: list[str], diagnostics: Diagnostics, loader: ConfigLoader,
    ) -> Config:
        """Keep complete settings on one normal load; ask before creating missing Scan files."""
        config_arg = None if args.ignore_config else args.config or str(Path.cwd())
        config = None
        try:
            config = loader.load(config_arg, args=args, extra_args=extra_args)
        except FileNotFoundError:
            if config_arg is None:
                raise
            settings = loader.path_resolver.resolve_config_file(config_arg)
            if settings.exists():
                raise
            native = settings.parent / CONFIG_SGCONFIG_FILENAME
        else:
            if config.sgconfig_path.is_file():
                return config
            settings, native = config.config_file, config.sgconfig_path
        missing = "missing configuration: " + ", ".join(
            diagnostics.format_path(path) for path in (settings, native) if path is not None and not path.is_file()
        )
        if args.no_rules_gen or (config is not None and config.no_rules_gen):
            raise FileNotFoundError("missing configuration cannot be created with --no-rules-generation")
        if not args.dryrun:
            self._confirm_creation(missing)
        plan = self.inspect_setup(args.config, args=args, extra_args=extra_args, config=config)
        if plan.missing_files:
            self._show_setup_plan(plan, diagnostics)
            if args.dryrun:
                raise FileNotFoundError(f"{missing}; dry run did not create files")
            self.write_setup(plan)
        return config if config is not None else loader.load(str(plan.settings_path), args=args, extra_args=extra_args)

    def _confirm_creation(self, missing: str) -> None:
        """Require terminal consent before inspecting or creating missing files."""
        if not sys.stdin.isatty() or not sys.stderr.isatty():
            raise FileNotFoundError(f"{missing}; rerun Scan in a terminal to review setup")
        print(missing, file=sys.stderr)
        print("Create missing configuration files? [y/N] ", end="", file=sys.stderr, flush=True)
        try:
            response = sys.stdin.readline().strip().lower()
        except EOFError:
            response = ""
        if response not in {"y", "yes"}:
            raise FileNotFoundError(f"{missing}; setup declined")

    def _show_setup_plan(self, plan: SetupPlan, diagnostics: Diagnostics) -> None:
        """Keep complete proposed contents and resolved paths on the diagnostic stream."""
        print(f"Configuration search scope: {diagnostics.format_path(plan.scope)}", file=sys.stderr)
        for path, contents in plan.missing_files:
            print(f"Create {diagnostics.format_path(path)}:\n{contents}", file=sys.stderr)
        for source in plan.sources:
            print(f"Source root: {diagnostics.format_path(source)}", file=sys.stderr)
        print(f"Common rules: {diagnostics.format_path(plan.rules_path)}", file=sys.stderr)
        print(f"Generated rules: {diagnostics.format_path(plan.generated_path)}", file=sys.stderr)
        print("Setup continues the original Scan and normal rule generation.", file=sys.stderr)

    def inspect_setup(
        self, config_arg: str | None, *, args: Namespace, extra_args: list[str], config: Config | None = None,
    ) -> SetupPlan:
        """Build a read-only proposal, reusing loaded settings when supplied."""
        resolver = ConfigPathResolver()
        selected = resolver.resolve_path(config_arg or ".", Path.cwd())
        scope = (selected if selected.is_dir() else selected.parent).resolve()
        if not scope.is_dir():
            raise FileNotFoundError(f"configuration search scope does not exist: {scope}")
        settings = None if args.ignore_config else resolver.resolve_config_file(str(selected))
        if config is None and args.ignore_config:
            config = ConfigLoader().load(None, args=args, extra_args=extra_args)
        if config is None:
            assert settings is not None
            try:
                config = ConfigLoader().load(str(settings), args=args, extra_args=extra_args)
            except FileNotFoundError:
                if self._file_exists(settings):
                    raise

        if config is not None:
            native = config.sgconfig_path
            generated = config.env_path / config.rules_gen_dir
            native_text = None if self._file_exists(native) else self._native_contents(generated, native.parent)
            plan = SetupPlan(scope, settings, native, None, native_text, tuple(config.scan_paths), config.rules_path, generated)
            protected = config.no_rules_gen
        else:
            assert settings is not None
            plan = self._infer_layout(scope, settings, self._inspect_layout(scope), args.use_gitignore)
            protected = bool(args.no_rules_gen)

        if plan.missing_files:
            if protected:
                raise FileNotFoundError("missing configuration cannot be created with --no-rules-generation")
            self._validate_plan(plan)
        return plan

    def _file_exists(self, path: Path) -> bool:
        """Distinguish absent files from inaccessible paths or non-file destinations."""
        try:
            mode = path.stat().st_mode
        except FileNotFoundError:
            return False
        if not stat.S_ISREG(mode):
            raise ValueError(f"configuration path is not a file: {path}")
        return True

    def _inspect_layout(self, scope: Path) -> tuple[Path, ...]:
        """Inventory relevant paths once without traversing links or generated/Git trees."""
        paths: list[Path] = []

        def fail(error: OSError) -> None:
            raise error

        for directory, children, files in os.walk(scope, topdown=True, followlinks=False, onerror=fail):
            parent = Path(directory)
            children[:] = sorted(name for name in children if name not in {DIR_GIT, DIR_RULES_GEN}
                                 and not self._is_link(parent / name))
            if DIR_RULES in children:
                paths.append(parent / DIR_RULES)
            for name in sorted(files):
                path = parent / name
                if self._is_link(path):
                    continue
                if source_language_name_for(path.suffix) is not None:
                    if not path.resolve().is_relative_to(scope):
                        raise ValueError(f"inferred path is outside configuration search scope: {path}")
                    paths.append(path)
        return tuple(paths)

    def _is_link(self, path: Path) -> bool:
        """Treat Windows junctions as links as well as ordinary symbolic links."""
        try:
            metadata = path.lstat()
        except FileNotFoundError:
            return False
        return stat.S_ISLNK(metadata.st_mode) or (
            # WINDOWS-ONLY: reparse points can redirect output just as POSIX symlinks do.
            os.name == "nt" and bool(metadata.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
        )

    def _unique_candidate(self, paths: tuple[Path, ...], description: str) -> Path | None:
        if len(paths) > 1:
            raise ValueError(f"multiple {description} candidates; supply explicit settings:\n" + "\n".join(map(str, paths)))
        return paths[0] if paths else None

    def _infer_layout(self, scope: Path, settings: Path, inventory: tuple[Path, ...], use_gitignore: bool | None) -> SetupPlan:
        """Infer deterministic source and environment roots without examining source contents."""
        native = settings.parent / CONFIG_SGCONFIG_FILENAME
        native_exists = self._file_exists(native)
        matcher = GitIgnoreMatcher() if use_gitignore is not False else None
        eligible = tuple(path for path in inventory if DIR_RULES not in path.relative_to(scope).parts
                         and (matcher is None or not matcher.is_ignored(str(path))))
        if native_exists:
            environment = self._native_environment(native, scope)
        else:
            preliminary = self._source_roots(eligible, scope, scope / CONFIG_SAG_DIR)
            common = tuple(path for path in inventory if path.name == DIR_RULES
                           and not any(path.is_relative_to(source) for source in preliminary))
            rules = self._unique_candidate(common, "Common rule directories")
            environment = rules.parent if rules is not None else settings.parent / CONFIG_SAG_DIR

        sources = self._source_roots(eligible, scope, environment) or (scope,)
        common = tuple(path for path in inventory if path.name == DIR_RULES
                       and not any(path.is_relative_to(source) for source in sources))
        expected_rules = environment / DIR_RULES
        if any(path != expected_rules for path in common):
            raise ValueError("conflicting Common rule directories; supply explicit settings:\n" + "\n".join(map(str, common)))
        generated = environment / DIR_RULES_GEN
        values = {
            "env_path": self._relative_path(environment, settings.parent),
            "sgconfig_path": self._relative_path(native, settings.parent),
            "scan_paths": [self._relative_path(source, settings.parent) for source in sources],
        }
        return SetupPlan(
            scope, settings, native, json.dumps(values, ensure_ascii=False, indent=2) + "\n",
            None if native_exists else self._native_contents(generated, native.parent),
            sources, expected_rules, generated,
        )

    def _source_roots(self, paths: tuple[Path, ...], scope: Path, environment: Path) -> tuple[Path, ...]:
        """Group eligible descendants under immediate children, retaining root-level files."""
        roots: set[Path] = set()
        for path in paths:
            if environment != scope and path.is_relative_to(environment):
                continue
            relative = path.relative_to(scope)
            roots.add(path if len(relative.parts) == 1 else scope / relative.parts[0])
        return tuple(sorted(roots))

    def _native_environment(self, native: Path, scope: Path) -> Path:
        """Reuse only a unique .gen relationship; preserve the native configuration bytes."""
        try:
            values = yaml.safe_load(native.read_text(encoding="utf-8"))
        except yaml.YAMLError as error:
            raise ValueError(f"invalid native YAML configuration {native}: {error}") from error
        if not isinstance(values, dict):
            raise ValueError(f"native YAML must contain a mapping: {native}")
        directories = values.get("ruleDirs")
        if not isinstance(directories, list) or not directories or not all(isinstance(value, str) and value.strip() for value in directories):
            raise ValueError(f"native YAML requires a nonempty ruleDirs list: {native}")
        resolver = ConfigPathResolver()
        candidates = tuple(resolver.resolve_path(value, native.parent) for value in directories
                           if Path(value).name == DIR_RULES_GEN)
        for candidate in candidates:
            if any(self._is_link(part) for part in (candidate, *candidate.parents)):
                raise ValueError(f"cannot infer generated output through a link: {candidate}")
        generated = tuple(path.resolve() for path in candidates)
        path = self._unique_candidate(generated, "native generated directories")
        if path is None:
            raise ValueError(f"cannot infer a generated .gen directory from {native}; supply explicit JSON settings")
        if not path.is_relative_to(scope):
            raise ValueError(f"inferred generated path is outside configuration search scope: {path}")
        return path.parent

    def _relative_path(self, path: Path, base: Path) -> str:
        """Use portable relative paths unless the filesystem roots differ."""
        try:
            return Path(os.path.relpath(path, base)).as_posix()
        except ValueError:
            return path.as_posix()

    def _native_contents(self, generated: Path, base: Path) -> str:
        return yaml.safe_dump({"ruleDirs": [self._relative_path(generated, base)]}, sort_keys=False)

    def _validate_directory(self, path: Path) -> None:
        """Reject files blocking a required directory before the first approved write."""
        for candidate in (path, *path.parents):
            try:
                mode = candidate.stat().st_mode
            except FileNotFoundError:
                continue
            if not stat.S_ISDIR(mode):
                raise NotADirectoryError(f"required directory is blocked by a file: {candidate}")

    def _validate_plan(self, plan: SetupPlan) -> None:
        for path, contents in ((plan.settings_path, plan.settings_text), (plan.native_path, plan.native_text)):
            if path is not None and contents is None and not self._file_exists(path):
                raise FileNotFoundError(f"configuration disappeared before setup: {path}")
        for path, _contents in plan.missing_files:
            if self._is_link(path) or self._file_exists(path):
                raise FileExistsError(f"configuration destination already exists: {path}")
            self._validate_directory(path.parent)
        self._validate_directory(plan.rules_path)
        self._validate_directory(plan.generated_path)
        for source in plan.sources:
            source.stat()

    def write_setup(self, plan: SetupPlan) -> None:
        """Exclusively create approved missing files; report partial writes without rollback."""
        created: list[Path] = []
        destination = plan.rules_path
        try:
            self._validate_plan(plan)
            plan.rules_path.mkdir(parents=True, exist_ok=True)
            for path, contents in plan.missing_files:
                destination = path
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("x", encoding="utf-8", newline="\n") as stream:
                    created.append(path)
                    stream.write(contents)
        except OSError as error:
            suffix = ", ".join(map(str, created)) or "none"
            raise OSError(f"configuration setup failed at {destination}: {error}; already created files: {suffix}") from error


def load_scan_config(
    args: Namespace, extra_args: list[str], diagnostics: Diagnostics, loader: ConfigLoader,
) -> Config:
    """Load Scan configuration and handle any required initial setup."""
    return ConfigSetup().load_scan_config(args, extra_args, diagnostics, loader)


def inspect_setup(
    config_arg: str | None, *, args: Namespace, extra_args: list[str], config: Config | None = None,
) -> SetupPlan:
    """Return a read-only proposal for the requested configuration."""
    return ConfigSetup().inspect_setup(config_arg, args=args, extra_args=extra_args, config=config)


def write_setup(plan: SetupPlan) -> None:
    """Write a previously reviewed plan."""
    ConfigSetup().write_setup(plan)
