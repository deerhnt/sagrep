from __future__ import annotations

from argparse import Namespace
import json
import os
import re
from pathlib import Path

from ..arguments import AstGrepArgs, CliConfigOverrides
from ..shared.types import JsonObject
from ..constant import (
    CONFIG_SAG_DIR,
    CONFIG_FILENAME,
    CONFIG_SGCONFIG_FILENAME,
    DIR_RULES,
    DIR_RULES_GEN,
    CONFIG_FILTER,
    CONFIG_DEFAULTS
)
from ..shared.exceptions import SaGrepError
from .config_models import Config, DirectRunSettings, Env


class ConfigParseError(SaGrepError):
    """Raised when a configuration file cannot be parsed or is malformed."""


class ConfigPathResolver:
    """Resolve configuration files and values relative to their owning paths."""

    def resolve_config_file(self, env_path: str) -> Path:
        value = env_path.strip()
        if not value:
            value = CONFIG_FILENAME

        path = Path(value).expanduser()

        if not path.is_absolute():
            path = Path.cwd() / path

        path = Path(os.path.normpath(path))

        if path.is_dir():
            candidate_path = path / CONFIG_FILENAME

            if candidate_path.is_file():
                return candidate_path

            nested_path = path / CONFIG_SAG_DIR / CONFIG_FILENAME

            if nested_path.is_file():
                return nested_path

            return candidate_path

        return path

    def resolve_append_rules_paths(
        self,
        paths: list[Path],
        rules_dir: str,
    ) -> list[Path]:
        """Resolve `dir/` or `dir/{rules_dir}` inputs to `dir/{rules_dir}`."""
        resolved: list[Path] = []
        for path in paths:
            if path.is_dir() and path.name == rules_dir:
                resolved.append(path)
            elif (path / rules_dir).is_dir():
                resolved.append(path / rules_dir)
            else:
                raise ValueError(
                    f"append_rules_paths entry is not a {rules_dir!r} directory "
                    f"and does not contain one: {path}"
                )
        return resolved

    def resolve_path(self, value: str, base_dir: Path) -> Path:
        """Normalize one path relative to a base directory."""
        expanded = Path(value.strip()).expanduser()
        if not expanded.is_absolute():
            expanded = base_dir / expanded
        return Path(os.path.normpath(expanded))

    def resolve_paths(self, values: list[str], base_dir: Path) -> list[Path]:
        """Normalize a path list relative to a base directory."""
        return [self.resolve_path(item, base_dir) for item in values]

    def resolve_name(self, value: str | None, default: str) -> str:
        """Normalize a directory name and apply its default when missing."""
        return str(value or default).strip().strip("/\\")

    def resolve_regex(self, value: str | None, name: str = "filter") -> str | None:
        """Validate and return an optional regular-expression filter."""
        if value is None or value == "":
            return None
        try:
            re.compile(value)
        except re.error as exc:
            raise ValueError(f"{name} is not a valid regex: {value!r}") from exc
        return value


class ConfigLoader:
    """Resolve Scan and direct settings from their selected configuration sources."""

    def __init__(self, path_resolver: ConfigPathResolver | None = None) -> None:
        self.path_resolver = path_resolver if path_resolver is not None else ConfigPathResolver()

    def load_direct_run(
        self, config_arg: str | None, *, paths: list[str], working_path: Path,
        use_gitignore: bool | None = None,
        find_opts: list[str] | None = None,
    ) -> DirectRunSettings:
        """Load explicit direct settings and resolve literal targets without Scan validation."""
        config_file = self.path_resolver.resolve_config_file(config_arg) if config_arg is not None else None
        values = self._read_config(config_file) if config_file is not None else {}
        raw_paths = tuple(paths) if paths else tuple(self._get_str_list(values, "scan_paths"))
        base = working_path if paths or config_file is None else config_file.parent
        targets = (
            [self._literal_direct_path(value, working_path) for value in paths]
            if paths else self.path_resolver.resolve_paths(list(raw_paths), base)
        ) or [working_path]
        for target in targets:
            if not target.is_file() and not target.is_dir():
                raise FileNotFoundError(f"search target does not exist or is not a file/directory: {target}")
        ignore = values.get("use_gitignore", CONFIG_DEFAULTS["use_gitignore"]) if use_gitignore is None else use_gitignore
        if not isinstance(ignore, bool):
            raise ValueError("use_gitignore must be a boolean")
        consumed = {"output_text_max", "output_lines_max", "output_excerpt_lines_max", "color", "json_output",
                    "find_bin_path", "ast_grep_bin_path", "meta"}
        if find_opts is None:
            consumed.add("find_opts")
        if not paths:
            consumed.add("scan_paths")
        if use_gitignore is None:
            consumed.add("use_gitignore")
        return DirectRunSettings(
            targets, ignore, self._direct_limit(values, "output_text_max"),
            self._direct_limit(values, "output_lines_max"), config_file, raw_paths,
            tuple(sorted(set(values) - consumed)),
            output_excerpt_lines_max=self._excerpt_line_limit(values),
            color=self._boolean_setting(values, "color"),
            json_output=self._json_output_settings(values),
            meta=self._report_meta(values),
            find_opts=list(find_opts) if find_opts is not None else self._normalize_find_options(values),
            find_bin_path=self._executable_path(values, "find_bin_path", config_file.parent if config_file else working_path),
            ast_grep_bin_path=self._executable_path(values, "ast_grep_bin_path", config_file.parent if config_file else working_path),
        )

    def _executable_path(self, values: JsonObject, name: str, base: Path) -> Path | None:
        """Resolve an optional executable path without probing it during loading."""
        value = values.get(name)
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} must be a nonempty executable path or null")
        return self.path_resolver.resolve_path(value, base)

    def _literal_direct_path(self, value: str, base: Path) -> Path:
        """Resolve a CLI path while preserving whitespace in the filename."""
        path = Path(value).expanduser()
        return Path(os.path.normpath(path if path.is_absolute() else base / path))

    def _direct_limit(self, values: JsonObject, name: str) -> int:
        """Reject invalid consumed output limits instead of coercing JSON values."""
        value = values.get(name, CONFIG_DEFAULTS[name])
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValueError(f"{name} must be an integer")
        return value

    def _excerpt_line_limit(self, values: JsonObject) -> int:
        value = self._direct_limit(values, "output_excerpt_lines_max")
        if value <= 0:
            raise ValueError("output_excerpt_lines_max must be a positive integer")
        return value

    def _boolean_setting(self, values: JsonObject, name: str) -> bool:
        value = values.get(name, CONFIG_DEFAULTS[name])
        if not isinstance(value, bool):
            raise ValueError(f"{name} must be a boolean")
        return value

    def _report_meta(self, values: JsonObject) -> dict[str, str]:
        """Read known metadata strings and omit blank values."""
        meta = values.get("meta", {})
        if not isinstance(meta, dict):
            raise ValueError("meta must be an object")
        report_meta: dict[str, str] = {}
        if title := self._meta_string(meta, "title"):
            report_meta["title"] = title
        return report_meta

    def _meta_string(self, meta: JsonObject, name: str) -> str:
        value = meta.get(name, "")
        if not isinstance(value, str):
            raise ValueError(f"meta.{name} must be a string")
        return value if value.strip() else ""

    def _json_output_settings(self, values: JsonObject) -> dict[str, bool]:
        """Validate optional JSON finding-field switches."""
        output = values.get("json_output", {})

        if not isinstance(output, dict):
            raise ValueError("json_output must be an object")

        allowed = {"filters_hint", "search_hint", "found_hint", "matched_text", "source_excerpt"}
        result: dict[str, bool] = {}

        for key, value in output.items():
            if key not in allowed:
                raise ValueError(f"unknown json_output field: {key!r}")
            if not isinstance(value, bool):
                raise ValueError(f"json_output.{key} must be a boolean")

            result[key] = value

        return result

    def load(
        self,
        config_arg: str | None,
        args: Namespace | None = None,
        extra_args: list[str] | None = None,
    ) -> Config:
        """Resolve JSON settings, or cwd defaults without JSON when config_arg is None."""
        AstGrepArgs().validate_forwarded(extra_args or [])

        config_file = self.path_resolver.resolve_config_file(config_arg) if config_arg is not None else None
        values = self._read_config(config_file) if config_file is not None else {"scan_paths": ["."]}

        config_item = {**CONFIG_DEFAULTS, **values}
        config_item.update(CliConfigOverrides().extract(args))
        legacy_path = config_item["legacy_path"]
        if not isinstance(legacy_path, bool):
            raise ValueError("legacy_path must be a boolean")

        config_dir_path = config_file.parent if config_file is not None else Path.cwd()

        env_path = self._resolve_env_path(config_item.get("env_path"), config_dir_path)

        sgconfig_path = self._detect_sgconfig_path(config_item.get("sgconfig_path"), config_dir_path)

        raw_scan_paths = tuple(self._get_str_list(config_item, "scan_paths"))
        scan_paths = self.path_resolver.resolve_paths(list(raw_scan_paths), base_dir=config_dir_path)

        file_patterns = getattr(args, "rule_yml", None) or []
        id_selectors = getattr(args, "rule_id", None) or []
        cli_rule_selection = bool(file_patterns or id_selectors)
        if cli_rule_selection:
            rule_filter_ids = [selector for selector in id_selectors if isinstance(selector, re.Pattern)]
            rule_filter_files = file_patterns
            rule_filter_annotations = frozenset(selector for selector in id_selectors if isinstance(selector, str))
        else:
            rule_filter_ids, rule_filter_files, rule_filter_annotations = self._parse_filter(config_item.get(CONFIG_FILTER))

        find_opts = self._normalize_find_options(config_item)

        rules_dir = self.path_resolver.resolve_name(config_item.get("rules_dir"), DIR_RULES)

        rules_gen_dir = self.path_resolver.resolve_name(config_item.get("rules_gen_dir"), DIR_RULES_GEN)
        
        append_rules_paths = self.path_resolver.resolve_append_rules_paths(
            self.path_resolver.resolve_paths(self._get_str_list(config_item, "append_rules_paths"), base_dir=config_dir_path),
            rules_dir
        )

        return Config(
            env_path=env_path,
            scan_paths=scan_paths,

            rules_dir=rules_dir,
            rules_gen_dir=rules_gen_dir,
            rules_path=env_path / rules_dir,
            append_rules_paths=append_rules_paths,
            
            sgconfig_path=sgconfig_path,
            
            rule_filter_ids=rule_filter_ids,
            rule_filter_files=rule_filter_files,
            rule_filter_annotations=rule_filter_annotations,
            cli_rule_selection=cli_rule_selection,
            find_opts=find_opts,
            find_bin_path=self._executable_path(config_item, "find_bin_path", config_dir_path),
            ast_grep_bin_path=self._executable_path(config_item, "ast_grep_bin_path", config_dir_path),
            output_text_max=int(config_item["output_text_max"]),
            output_lines_max=int(config_item["output_lines_max"]),
            output_excerpt_lines_max=self._excerpt_line_limit(config_item),
            color=self._boolean_setting(config_item, "color"),
            json_output=self._json_output_settings(config_item),
            meta=self._report_meta(config_item),
            no_rules_gen=bool(config_item["no_rules_gen"]),
            no_annotations=bool(config_item["no_annotations"]),
            use_gitignore=bool(config_item["use_gitignore"]),

            separate=bool(config_item["separate"]),
            legacy_path=legacy_path,
            config_file=config_file,
            raw_scan_paths=raw_scan_paths,
        )

    def _resolve_env_path(self, value: str | None, base_dir: Path) -> Path:
        if value is None:
            value = CONFIG_SAG_DIR
        
        return self.path_resolver.resolve_path(value, base_dir=base_dir)

    def initialize(self, config: Config, *, working_path: Path) -> Env:
        """Derive environment paths from a loaded Config."""
        sgconfig_base_path = config.sgconfig_path.parent
        rules_paths = [config.rules_path, *config.append_rules_paths]
        gen_path = config.env_path / config.rules_gen_dir

        return Env(
            sgconfig_base_path=sgconfig_base_path,
            working_path=working_path,
            rules_paths=rules_paths,
            gen_path=gen_path,
        )

    def _detect_sgconfig_path(self, value: str | None, config_dir_path: Path) -> Path:
        if value is None:
            value = CONFIG_SGCONFIG_FILENAME
    
        path = self.path_resolver.resolve_path(value.strip(), base_dir=config_dir_path)

        return path

    def _get_str_list(self, config_item: JsonObject, key: str) -> list[str]:
        value = config_item.get(key)
        if value is None:
            return []
        
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ValueError(f"{key} must be a list of strings: {value!r}")

        return value

    def _normalize_find_options(self, config_item: JsonObject) -> list[str] | None:
        """Normalize external find options while preserving disabled and empty inputs."""
        value = config_item.get("find_opts")
        if value is None:
            return None
        if isinstance(value, dict):
            return [
                name if option_value is None else f"{name}={option_value}"
                for name, option_value in value.items()
            ]
        return self._get_str_list(config_item, "find_opts")

    def _parse_filter(
        self, value: str | None
    ) -> tuple[list[re.Pattern[str]], list[re.Pattern[str]], frozenset[str]]:
        if not value:
            return [], [], frozenset()

        rule_filter_ids = []
        rule_filter_files = []
        rule_filter_annotations = set[str]()

        for item in re.split(r"[;,]", value):
            item = item.strip()
            if not item:
                continue
            if item.startswith("@"):
                name = item[1:]
                if not re.fullmatch(r"[a-z][a-z0-9_-]*", name):
                    raise ValueError(f"filter contains an invalid annotation selector: {item!r}")
                rule_filter_annotations.add(name)
                continue
            match = re.fullmatch(
                r"(?P<file>file:|(?P<brace>\{))?(?P<pattern>[^{}]+)(?(brace)\})",
                item,
            )
            if match is None:
                raise ValueError(f"filter contains an invalid value: {item!r}")

            pattern = match.group("pattern")
            is_file_filter = match.group("file") is not None

            compiled = re.compile(self.path_resolver.resolve_regex(pattern, CONFIG_FILTER))
            (rule_filter_files if is_file_filter else rule_filter_ids).append(compiled)

        return rule_filter_ids, rule_filter_files, frozenset(rule_filter_annotations)

    def _read_config(self, config_file: Path) -> JsonObject:
        """Read one settings object without adding defaults for unused values."""
        if not config_file.is_file():
            raise FileNotFoundError(f"config file does not exist: {config_file}")

        try:
            with open(config_file, "r", encoding="utf-8") as f:
                raw = json.load(f)
        except json.JSONDecodeError as exc:
            raise ConfigParseError(f"config file was not valid JSON: {config_file}: {exc}") from exc

        if not isinstance(raw, dict):
            raise ConfigParseError(f"config file must contain a JSON object at the top level: {config_file}")

        return raw
