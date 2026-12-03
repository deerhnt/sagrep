import json
import os
from pathlib import Path

import pytest

from sagrep.config_rule.config_loader import ConfigLoader, ConfigPathResolver


class TestConfigResolverPaths:
    @pytest.mark.parametrize(
        ("value", "expected_name"),
        [
            ("rules", "rules"),
            ("./rules", "rules"),
            ("rules/", "rules"),
            ("rules//", "rules"),
            ("./rules/./nested", "nested"),
            ("rules/../rules", "rules"),
            ("nested/rules", "rules"),
            (" nested/rules ", "rules"),
            ("../rules", "rules"),
            ("../../rules", "rules"),
            ("./../rules/", "rules"),
            ("rules/.", "rules"),
            ("rules/./", "rules"),
            ("rules//nested//", "nested"),
            ("a/../../rules", "rules"),
            ("a/../rules/./", "rules"),
        ],
    )
    def test_normalize_config_path(
        self,
        tmp_path: Path,
        value: str,
        expected_name: str,
    ) -> None:
        resolved = ConfigPathResolver().resolve_path(value, tmp_path)

        assert resolved is not None
        assert resolved.name == expected_name
        assert resolved == Path(os.path.normpath(tmp_path / value.strip()))

    @pytest.mark.parametrize(
        ("env_value", "scan_value", "expected_env", "expected_scan"),
        [
            pytest.param("../.sg/", "./components/", ".sg", "settings/components", id="parent-env-dot-target"),
            pytest.param("../project", "./target", "project", "settings/target", id="parent-project-dot-target"),
            pytest.param("../project/.sg", "target", "project/.sg", "settings/target", id="nested-env-bare-target"),
            pytest.param("../project/.sg", "../code_samples", "project/.sg", "code_samples", id="parent-target"),
            pytest.param("absolute", "absolute", "rules", "target", id="absolute-paths"),
        ],
    )
    def test_loader_resolves_paths_relative_to_settings_file(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        env_value: str,
        scan_value: str,
        expected_env: str,
        expected_scan: str,
    ) -> None:
        expected_env_path = tmp_path / expected_env
        expected_scan_path = tmp_path / expected_scan
        (expected_env_path / ".rules").mkdir(parents=True)
        expected_scan_path.mkdir(parents=True)
        setting_path = tmp_path / "settings" / "setting.json"
        setting_path.parent.mkdir(parents=True, exist_ok=True)
        setting_path.write_text(
            json.dumps({
                "env_path": str(expected_env_path) if env_value == "absolute" else env_value,
                "scan_paths": [str(expected_scan_path) if scan_value == "absolute" else scan_value],
            }),
            encoding="utf-8",
        )
        invocation = tmp_path / "invocation"
        invocation.mkdir()
        monkeypatch.chdir(invocation)

        resolved = ConfigLoader().load(str(setting_path))
        env = ConfigLoader().initialize(resolved, working_path=invocation)

        assert resolved.env_path == expected_env_path
        assert resolved.rules_path == expected_env_path / ".rules"
        assert resolved.scan_paths == [expected_scan_path]
        assert env.gen_path == expected_env_path / ".gen"

    def test_initialize_uses_supplied_working_path(
        self,
        tmp_path: Path,
        monkeypatch,
    ) -> None:
        setting_path = tmp_path / "settings" / "sag-config.json"
        setting_path.parent.mkdir()
        setting_path.write_text(
            json.dumps(
                {
                    "env_path": "../config/.sag",
                    "sgconfig_path": "../config/.sag/sgconfig.yml",
                }
            ),
            encoding="utf-8",
        )
        working_path = tmp_path / "invocation"
        working_path.mkdir()
        config = ConfigLoader().load(str(setting_path))
        monkeypatch.chdir(working_path)

        env = ConfigLoader().initialize(config, working_path=working_path)

        assert env.sgconfig_base_path == tmp_path / "config" / ".sag"
        assert env.working_path == working_path