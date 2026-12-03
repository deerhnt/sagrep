import json
import pickle
from dataclasses import FrozenInstanceError, fields, replace
from pathlib import Path

import pytest

from sagrep.config_rule.config_loader import ConfigParseError, ConfigLoader


def write_setting(path: Path, data: object) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def make_project(tmp_path: Path) -> tuple[Path, Path, Path]:
    project = tmp_path / "project"
    config = project / ".rules"
    target = project / "samples"
    config.mkdir(parents=True)
    target.mkdir()
    return project, config, target


def test_resolved_records_preserve_dataclass_operations(tmp_path: Path) -> None:
    setting = write_setting(tmp_path / "settings.json", {"filter": "needle"})
    loader = ConfigLoader()
    config = loader.load(str(setting))
    env = loader.initialize(config, working_path=tmp_path)
    direct = loader.load_direct_run(None, paths=[], working_path=tmp_path)
    for record in (config, env, direct):
        assert replace(record) == record
        assert pickle.loads(pickle.dumps(record)) == record
        with pytest.raises(FrozenInstanceError):
            setattr(record, fields(record)[0].name, None)


class TestSettings:
    def test_paths_resolve_from_setting_directory(self, tmp_path: Path, monkeypatch) -> None:
        project, config, target = make_project(tmp_path)
        runner = tmp_path / "lintorch"
        runner.mkdir()
        setting_path = write_setting(
            runner / "setting.json",
            {
                "env_path": "../project",
                "scan_paths": ["../project/samples"],
                "rules_gen_dir": ".generated",
            },
        )
        monkeypatch.chdir(runner)

        resolved = ConfigLoader().load(str(setting_path))

        assert resolved.env_path == project
        assert resolved.scan_paths == [target]
        assert resolved.rules_gen_dir == ".generated"

    def test_explicit_empty_append_paths_override_setting(self, tmp_path: Path) -> None:
        setting_path = write_setting(
            tmp_path / "setting.json",
            {
                "env_path": str(tmp_path),
                "append_rules_paths": [],
            },
        )

        resolved = ConfigLoader().load(str(setting_path))
        assert resolved.append_rules_paths == []

    def test_filter_empty_string_means_no_filter(self, tmp_path: Path) -> None:
        setting_path = write_setting(
            tmp_path / "setting.json",
            {"env_path": str(tmp_path), "filter": ""},
        )

        resolved = ConfigLoader().load(str(setting_path))

        assert resolved.rule_filter_ids == []
        assert resolved.rule_filter_files == []

    def test_invalid_filter_is_rejected(self, tmp_path: Path) -> None:
        setting_path = write_setting(
            tmp_path / "setting.json",
            {"env_path": str(tmp_path), "filter": "["},
        )

        with pytest.raises(ValueError, match="filter"):
            ConfigLoader().load(str(setting_path))

    def test_missing_append_directory_is_ignored(self, tmp_path: Path) -> None:
        setting_path = write_setting(
            tmp_path / "setting.json",
            {
                "env_path": str(tmp_path),
                "append_rules_paths": [str(tmp_path / "missing")],
            },
        )

        with pytest.raises(ValueError, match="append_rules_paths"):
            ConfigLoader().load(str(setting_path))

    def test_append_rule_directory_is_resolved(self, tmp_path: Path) -> None:
        append_root = tmp_path / "append"
        append_rules = append_root / ".rules"
        append_rules.mkdir(parents=True)
        setting_path = write_setting(
            tmp_path / "setting.json",
            {
                "env_path": str(tmp_path),
                "append_rules_paths": [str(append_root)],
            },
        )

        resolved = ConfigLoader().load(str(setting_path))

        assert resolved.append_rules_paths == [append_rules]

    def test_rejects_non_object(self, tmp_path: Path) -> None:
        setting_path = tmp_path / "setting.json"
        setting_path.write_text("[]", encoding="utf-8")

        with pytest.raises(ConfigParseError, match="JSON object"):
            ConfigLoader().load(str(setting_path))
