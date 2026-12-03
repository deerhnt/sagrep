import json
from pathlib import Path
import pytest

from sagrep.arguments import AstGrepArgs
from sagrep.config_rule.config_loader import ConfigLoader, ConfigPathResolver
from sagrep.command.find_builder import FindBuilder
from sagrep.cli import build_arg_parser


@pytest.mark.parametrize("direct", [False, True])
def test_executable_paths_are_relative_to_the_settings_file(tmp_path: Path, direct: bool) -> None:
    settings_dir = tmp_path / "settings"
    settings_dir.mkdir()
    path = settings_dir / "sag-config.json"
    path.write_text(json.dumps({
        "find_bin_path": "../tools/find", "ast_grep_bin_path": "./ast-grep",
    }), encoding="utf-8")
    loader = ConfigLoader()

    settings = (loader.load_direct_run(str(path), paths=[], working_path=tmp_path)
                if direct else loader.load(str(path)))

    assert settings.find_bin_path == tmp_path / "tools" / "find"
    assert settings.ast_grep_bin_path == settings_dir / "ast-grep"


@pytest.mark.parametrize("direct", [False, True])
@pytest.mark.parametrize("name", ["find_bin_path", "ast_grep_bin_path"])
@pytest.mark.parametrize("value", ["", " ", True, 42, []])
def test_executable_settings_reject_invalid_path_values(tmp_path: Path, direct: bool, name: str, value) -> None:
    path = tmp_path / "sag-config.json"
    path.write_text(json.dumps({name: value}), encoding="utf-8")
    loader = ConfigLoader()

    with pytest.raises(ValueError, match=name):
        if direct:
            loader.load_direct_run(str(path), paths=[], working_path=tmp_path)
        else:
            loader.load(str(path))


@pytest.mark.parametrize("direct", [False, True])
def test_excerpt_line_limit_is_configurable_without_cli_option(tmp_path, direct):
    path = tmp_path / "sag-config.json"
    path.write_text(json.dumps({"output_excerpt_lines_max": 3}), encoding="utf-8")
    loader = ConfigLoader()
    settings = (loader.load_direct_run(str(path), paths=[], working_path=tmp_path)
                if direct else loader.load(str(path)))
    assert settings.output_excerpt_lines_max == 3
    if direct:
        assert "output_excerpt_lines_max" not in settings.ignored_settings


@pytest.mark.parametrize("direct", [False, True])
def test_color_setting_is_loaded_as_a_boolean(tmp_path, direct):
    path = tmp_path / "sag-config.json"
    path.write_text(json.dumps({"color": True}), encoding="utf-8")
    loader = ConfigLoader()
    settings = (loader.load_direct_run(str(path), paths=[], working_path=tmp_path)
                if direct else loader.load(str(path)))
    assert settings.color is True
    if direct:
        assert "color" not in settings.ignored_settings


@pytest.mark.parametrize("direct", [False, True])
@pytest.mark.parametrize("value", [None, 0, 1, "true"])
def test_color_setting_rejects_non_boolean_json_values(tmp_path, direct, value):
    path = tmp_path / "sag-config.json"
    path.write_text(json.dumps({"color": value}), encoding="utf-8")
    loader = ConfigLoader()
    with pytest.raises(ValueError, match="color must be a boolean"):
        if direct:
            loader.load_direct_run(str(path), paths=[], working_path=tmp_path)
        else:
            loader.load(str(path))


@pytest.mark.parametrize("value", [0, -1, True, 1.5, "5", None])
@pytest.mark.parametrize("direct", [False, True])
def test_excerpt_line_limit_rejects_non_positive_integers(tmp_path, value, direct):
    path = tmp_path / "sag-config.json"
    path.write_text(json.dumps({"output_excerpt_lines_max": value}), encoding="utf-8")
    loader = ConfigLoader()
    with pytest.raises(ValueError, match="output_excerpt_lines_max"):
        if direct:
            loader.load_direct_run(str(path), paths=[], working_path=tmp_path)
        else:
            loader.load(str(path))


class TestConfigPathResolver:
    def test_defaults_to_sag_json(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)

        assert ConfigPathResolver().resolve_config_file("") == tmp_path / "sag-config.json"

    def test_directory_appends_sag_json(self, tmp_path):
        conf_directory = tmp_path / "config"
        conf_directory.mkdir()

        assert ConfigPathResolver().resolve_config_file(str(conf_directory)) == conf_directory / "sag-config.json"

    def test_file_is_used_as_given(self, tmp_path):
        conf_file = tmp_path / "sag-config.json"
        conf_file.write_text("{}", encoding="utf-8")

        assert ConfigPathResolver().resolve_config_file(str(conf_file)) == conf_file

    def test_filename_uses_current_directory(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)

        assert ConfigPathResolver().resolve_config_file("sag-config.json") == tmp_path / "sag-config.json"


@pytest.mark.parametrize(("arguments", "attribute", "expected"), [
    ([], "config", None),
    (["--config", "../"], "config", "../"),
    (["--rule-filter", "occurs"], "filter", "occurs"),
    (["--find", "mtime=1", "--find", "not", "--find", "size=+10k"], "find_opts", ["mtime=1", "not", "size=+10k"]),
    (["--run", "ast"], "run", "ast"),
    ([], "no_rules_gen", None),
    (["--no-rules-generation"], "no_rules_gen", True),
    ([], "no_annotations", None),
    (["--no-annotations"], "no_annotations", True),
])
def test_cli_parser_options(arguments: list[str], attribute: str, expected: object) -> None:
    assert getattr(build_arg_parser().parse_args(arguments), attribute) == expected


def test_cli_rejects_timeout_flag() -> None:
    with pytest.raises(SystemExit):
        build_arg_parser().parse_args(["--timeout", "45"])


def test_cli_owns_run_options() -> None:
    args, extra_args = build_arg_parser().parse_known_args(
        ["--run", "ast", "--run-pattern", "foo()", "--run-lang", "python"]
    )

    assert args.run == "ast"
    assert extra_args == []
    assert args.run_pattern == "foo()"
    assert args.run_lang == "python"


def test_ast_grep_args_define_scan_allow_list() -> None:
    assert AstGrepArgs().allowed() == {"--strictness", "--no-ignore"}


@pytest.mark.parametrize(
    ("find_opts", "expected"),
    [
        ({"mtime": 1, "size": "+10k"}, ["mtime=1", "size=+10k"]),
        (
            {"path": "*/tests/*", "not": None, "iregex": r".*\.\(py\|js\)$"},
            ["path=*/tests/*", "not", r"iregex=.*\.\(py\|js\)$"],
        ),
        ({"not": None}, ["not"]),
        ({"mtime": "not-an-int"}, ["mtime=not-an-int"]),
        ({"name": "a=b c"}, ["name=a=b c"]),
        ({"size": ""}, ["size="]),
        (
            ["mtime=1", "mtime=2", "not", "name=a=b c"],
            ["mtime=1", "mtime=2", "not", "name=a=b c"],
        ),
        ({}, []),
        ([], []),
        (None, None),
    ],
)
def test_config_loads_find_options(tmp_path, find_opts, expected) -> None:
    config_file = tmp_path / "sag-config.json"
    config_file.write_text(
        json.dumps({"env_path": str(tmp_path), "find_opts": find_opts}),
        encoding="utf-8",
    )

    config = ConfigLoader().load(str(config_file))

    assert config.find_opts == expected


@pytest.mark.parametrize("find_opts", ["mtime=1", 1, True, [1], ["not", None], [{}]])
def test_config_loader_rejects_invalid_find_option_shapes(tmp_path, find_opts) -> None:
    config_file = tmp_path / "sag-config.json"
    config_file.write_text(json.dumps({"find_opts": find_opts}), encoding="utf-8")

    with pytest.raises(ValueError, match="find_opts"):
        ConfigLoader().load(str(config_file))


@pytest.mark.parametrize(("configured", "cli_find", "expected"), [
    (
        None,
        ["--find", r"path=*/tests/*", "--find", "not", "--find", r"iregex=.*\.\(py\|js\)$"],
        ["path=*/tests/*", "not", r"iregex=.*\.\(py\|js\)$"],
    ),
    ({"name": "*.py"}, ["--find", "mtime=1", "--find", "mtime=2"], ["mtime=1", "mtime=2"]),
    (None, ["--find", "mtime=1"], ["mtime=1"]),
])
def test_cli_find_options_override_configured_options(tmp_path, configured, cli_find, expected) -> None:
    config_file = tmp_path / "sag-config.json"
    values = {"env_path": str(tmp_path)}
    if configured is not None:
        values["find_opts"] = configured
    config_file.write_text(json.dumps(values), encoding="utf-8")
    args = build_arg_parser().parse_args(["--config", str(config_file), *cli_find])

    config = ConfigLoader().load(args.config, args=args)

    assert config.find_opts == expected


@pytest.mark.parametrize(
    "find_opts",
    [
        {"path": "*/tests/*", "not": None, "name": "a=b c.py"},
        ["path=*/tests/*", "not", "name=a=b c.py"],
    ],
)
def test_normalized_find_options_preserve_command_output(tmp_path, find_opts) -> None:
    config_file = tmp_path / "sag-config.json"
    config_file.write_text(
        json.dumps({"scan_paths": ["target"], "find_opts": find_opts}),
        encoding="utf-8",
    )
    config = ConfigLoader().load(str(config_file))
    assert config.find_opts is not None
    builder = FindBuilder(
        scan_paths=config.scan_paths, options=config.find_opts, working_path=tmp_path,
    )

    assert builder.build_find_command() == (
        "find target -type f -path '*/tests/*' -not -name 'a=b c.py' -print0"
    )


def test_config_loader_rejects_directory_without_config_file(tmp_path) -> None:
    with pytest.raises(FileNotFoundError, match="config file does not exist"):
        ConfigLoader().load(str(tmp_path))


def test_config_loader_rejects_scan_only_unsupported_arguments(tmp_path) -> None:
    config_file = tmp_path / "sag-config.json"
    config_file.write_text(json.dumps({"env_path": str(tmp_path)}), encoding="utf-8")
    args = build_arg_parser().parse_args([])

    with pytest.raises(ValueError, match="--pattern"):
        ConfigLoader().load(
            str(config_file),
            args=args,
            extra_args=["--pattern", "foo()"],
        )


@pytest.mark.parametrize(
    ("expression", "expected_ids", "expected_files"),
    [
        pytest.param("^security-", ["^security-"], [], id="rule-id"),
        pytest.param("{source}", [], ["source"], id="braced-filename"),
        pytest.param("file:source", [], ["source"], id="prefixed-filename"),
        pytest.param("source;security", ["source", "security"], [], id="multiple-ids"),
        pytest.param(
            "test1;test2,{test3},file:test4",
            ["test1", "test2"], ["test3", "test4"], id="mixed-filters",
        ),
    ],
)
def test_config_loads_rule_filters(tmp_path, expression, expected_ids, expected_files) -> None:
    config_file = tmp_path / "sag-config.json"
    config_file.write_text(
        json.dumps({"env_path": str(tmp_path), "filter": expression}),
        encoding="utf-8",
    )

    config = ConfigLoader().load(str(config_file))

    assert [pattern.pattern for pattern in config.rule_filter_ids] == expected_ids
    assert [pattern.pattern for pattern in config.rule_filter_files] == expected_files


def test_cli_generates_config_from_args(tmp_path) -> None:
    config_file = tmp_path / "sag-config.json"
    config_file.write_text(json.dumps({"env_path": str(tmp_path)}), encoding="utf-8")
    args = build_arg_parser().parse_args(["--config", str(config_file), "--rule-filter", "^security-"])

    config = ConfigLoader().load(args.config, args=args)

    assert config.rule_filter_files == []
    assert [pattern.pattern for pattern in config.rule_filter_ids] == ["^security-"]
    assert config.find_opts is None


def test_config_loads_output_limits(tmp_path) -> None:
    config_file = tmp_path / "sag-config.json"
    config_file.write_text(
        json.dumps({"env_path": str(tmp_path), "output_text_max": 50, "output_lines_max": 75}),
        encoding="utf-8",
    )

    config = ConfigLoader().load(str(config_file))

    assert config.output_text_max == 50
    assert config.output_lines_max == 75


def test_config_loader_defers_find_opts_validation_to_builder(tmp_path) -> None:
    config_file = tmp_path / "sag-config.json"
    config_file.write_text(
        json.dumps({"env_path": str(tmp_path), "find_opts": {"unknown": "value"}}),
        encoding="utf-8",
    )

    config = ConfigLoader().load(str(config_file))

    assert config.find_opts == ["unknown=value"]
    with pytest.raises(ValueError, match="unsupported find option"):
        FindBuilder(
            scan_paths=[tmp_path / "target"],
            options=config.find_opts,
            working_path=tmp_path,
        )


def test_config_loads_no_annotations(tmp_path) -> None:
    config_file = tmp_path / "sag-config.json"
    config_file.write_text(
        json.dumps({"env_path": str(tmp_path), "no_annotations": True}),
        encoding="utf-8",
    )

    config = ConfigLoader().load(str(config_file))

    assert config.no_annotations is True



@pytest.mark.parametrize(("values", "expected"), [({}, False), ({"legacy_path": False}, False), ({"legacy_path": True}, True)])
def test_legacy_path_is_a_typed_scan_setting(tmp_path, values, expected):
    # Request: one JSON boolean -> Test: omitted and explicit values reach Config unchanged.
    settings = tmp_path / "sag-config.json"
    settings.write_text(json.dumps(values))
    assert ConfigLoader().load(str(settings)).legacy_path is expected


@pytest.mark.parametrize("value", [None, 0, 1, 0.5, "false", "true", [], {}])
def test_legacy_path_rejects_non_booleans(tmp_path, value):
    # Request: boolean only -> Test: do not coerce other JSON types.
    settings = tmp_path / "sag-config.json"
    settings.write_text(json.dumps({"legacy_path": value}))
    with pytest.raises(ValueError, match="legacy_path must be a boolean"):
        ConfigLoader().load(str(settings))


@pytest.mark.parametrize("value", [False, True, "ignored-scan-setting"])
def test_direct_settings_ignore_legacy_path(tmp_path, value):
    # Request: Scan-only behavior -> Test: direct loading neither consumes nor validates this flag.
    settings = tmp_path / "sag-config.json"
    settings.write_text(json.dumps({"legacy_path": value}))
    direct = ConfigLoader().load_direct_run(str(settings), paths=[], working_path=tmp_path)
    assert direct.scan_paths == [tmp_path]
    assert direct.ignored_settings == ("legacy_path",)
