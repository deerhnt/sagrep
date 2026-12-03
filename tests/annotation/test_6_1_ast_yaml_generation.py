"""Verify ast yaml generation 6 1.

Run: python -m pytest tests/annotation/test_6_1_ast_yaml_generation.py -q
Select cases: python -m pytest tests/annotation/test_6_1_ast_yaml_generation.py -q -k scope
"""

from pathlib import Path
import re

import pytest
import yaml

from tests.annotation.support import make_converter, make_generator
from sagrep.config_rule.rule_converter import MetadataStamper
from sagrep.extended_directive.component import ComponentRegistry
from sagrep.config_rule.rule_generator import (
    RuleGenerationError,
    RuleOutputPathResolver,
    YamlRuleWriter,
)
from sagrep.config_rule.rule_models import RuleEntry, RuleFile, RuleGroup


class SingleRuleLoader:
    def load_group(self, rule_file: RuleFile) -> RuleGroup:
        return RuleGroup(
            rule_file=rule_file,
            rule_entries=[
                RuleEntry({
                    "id": rule_file.file_path.stem,
                    "language": "Python",
                    "rule": {},
                })
            ],
        )


class EmptyRuleLoader:
    def load_group(self, rule_file: RuleFile) -> RuleGroup:
        return RuleGroup(rule_file=rule_file)


class MultipleRuleLoader:
    def load_group(self, rule_file: RuleFile) -> RuleGroup:
        return RuleGroup(
            rule_file=rule_file,
            rule_entries=[
                RuleEntry(
                    {"id": "security-sql", "language": "Python", "rule": {}}
                ),
                RuleEntry(
                    {"id": "style-name", "language": "Python", "rule": {}}
                ),
            ],
        )


class TestRuleGeneratorMetadata:
    def test_yaml_writer_uses_utf8_and_lf(self, tmp_path: Path) -> None:
        output_file = tmp_path / "generated.yml"
        YamlRuleWriter().write(
            [{"id": "example", "language": "Python", "message": "café", "rule": {}}],
            output_file,
        )

        raw = output_file.read_bytes()
        assert b"\r\n" not in raw
        assert "café".encode("utf-8") in raw
        assert raw.endswith(b"\n")

    def test_yaml_writer_serializes_id_first(self, tmp_path: Path) -> None:
        output_file = tmp_path / "generated.yml"

        YamlRuleWriter().write(
            [{"language": "Php", "id": "example", "rule": {}}],
            output_file,
        )

        assert output_file.read_text(encoding="utf-8").splitlines()[1] == "id: example"

    @staticmethod
    def stamper() -> MetadataStamper:
        return MetadataStamper()

    def test_skips_rule_file_without_active_documents(self, tmp_path: Path) -> None:
        rule_path = tmp_path / "comment-test.yml"
        rule_path.write_text(
            "---\n"
            "# id: disabled-rule\n"
            "language: Html\n"
            "rule: comment\n",
            encoding="utf-8",
        )
        generator = make_generator(
            loader=EmptyRuleLoader(),
            converter=make_converter(tmp_path),
            component_registry=ComponentRegistry(),
            output_path=tmp_path / ".gen",
        )

        generated = generator.generate(
            [RuleFile(file_path=rule_path, root_path=tmp_path, base_path=None, is_root=True, is_scan_rule=False)],
            is_scan=False,
        )

        assert generated == []

    @pytest.mark.parametrize(
        "rule",
        [
            {"regex": "top-level"},
            {"all": [{"kind": "comment"}, {"regex": "nested"}]},
            {"any": [{"has": {"regex": "deep"}}]},
            {"not": [{"inside": [{"regex": "list-item"}]}]},
        ],
    )
    def test_appends_first_regex_to_metadata(
        self, tmp_path: Path, rule: dict
    ) -> None:
        document = {"id": "rule", "rule": rule}

        result = self.stamper().stamp(document)

        assert result["metadata"] == {"find": next(iter(self.regex_values(rule)))}

    @pytest.mark.parametrize("rule", [{}, {"kind": "identifier"}, {"all": []}])
    def test_does_not_add_metadata_without_regex(
        self, tmp_path: Path, rule: dict
    ) -> None:
        document = {"id": "rule", "rule": rule}

        result = self.stamper().stamp(document)

        assert result == document

    def test_filters_rule_entries_by_rule_id_before_writing(
        self, tmp_path: Path
    ) -> None:
        rule_path = tmp_path / ".rules" / "rules.yml"
        generator = make_generator(
            loader=MultipleRuleLoader(),
            converter=make_converter(tmp_path),
            component_registry=ComponentRegistry(),
            output_path=tmp_path / ".gen",
            rule_filter_ids=[re.compile("^security-")],
        )

        generated = generator.generate(
            [RuleFile(file_path=rule_path, root_path=tmp_path, base_path=None, is_root=True, is_scan_rule=False)],
            is_scan=False,
        )

        assert generated == [tmp_path / ".gen" / "rules.yml"]
        assert "security-sql" in generated[0].read_text(encoding="utf-8")
        assert "style-name" not in generated[0].read_text(encoding="utf-8")

    def test_prepared_writing_emits_only_normal_rule_entries(
        self, tmp_path: Path
    ) -> None:
        rule_file = RuleFile(
            file_path=tmp_path / "rules.yml",
            root_path=tmp_path,
            base_path=None,
            is_root=True,
            is_scan_rule=False,
        )
        rule_group = RuleGroup(
            rule_file=rule_file,
            rule_entries=[
                RuleEntry(
                    {"id": "normal", "language": "Python", "rule": {}}
                ),
                RuleEntry(
                    {
                        "id": "component",
                        "component": True,
                        "language": "Python",
                        "rule": {},
                    }
                ),
            ],
        )
        generator = make_generator(
            loader=EmptyRuleLoader(),
            converter=make_converter(tmp_path),
            component_registry=ComponentRegistry(),
            output_path=tmp_path / ".gen",
        )

        generated = generator.write_prepared_groups([rule_group], is_scan=False)

        assert generated == [tmp_path / ".gen" / "rules.yml"]
        assert [
            document["id"]
            for document in yaml.safe_load_all(generated[0].read_text(encoding="utf-8"))
        ] == ["normal"]

    def test_filters_rule_files_before_writing(self, tmp_path: Path) -> None:
        rule_directory = tmp_path / ".rules"
        matching_path = rule_directory / "security.yml"
        skipped_path = rule_directory / "style.yml"
        generator = make_generator(
            loader=SingleRuleLoader(),
            converter=make_converter(tmp_path),
            component_registry=ComponentRegistry(),
            output_path=tmp_path / ".gen",
            rule_filter_files=[re.compile("security")],
        )

        generated = generator.generate(
            [
                RuleFile(
                    file_path=matching_path,
                    root_path=tmp_path,
                    base_path=None,
                    is_root=True,
                    is_scan_rule=False,
                ),
                RuleFile(
                    file_path=skipped_path,
                    root_path=tmp_path,
                    base_path=None,
                    is_root=True,
                    is_scan_rule=False,
                ),
            ],
            is_scan=False,
        )

        assert generated == [tmp_path / ".gen" / "security.yml"]

    @staticmethod
    def regex_values(rule: object):
        if isinstance(rule, dict):
            if isinstance(rule.get("regex"), str):
                yield rule["regex"]
            for value in rule.values():
                yield from TestRuleGeneratorMetadata.regex_values(value)
        elif isinstance(rule, list):
            for value in rule:
                yield from TestRuleGeneratorMetadata.regex_values(value)


class TestRuleGeneratorFilenames:
    def test_output_name_comes_from_rule_file_with_yml_extension(
        self, tmp_path: Path
    ) -> None:
        rule_path = tmp_path / ".rules" / "components.yaml"
        rule_file = RuleFile(
            file_path=rule_path,
            root_path=tmp_path,
            base_path=None,
            is_root=True,
            is_scan_rule=False,
        )

        assert (
            RuleOutputPathResolver(".rules").resolve_batch(
                [(rule_file, tmp_path / "comps")]
            )[0]
            == tmp_path / "comps" / "components.yml"
        )

    def test_scan_rules_include_scoped_directories(self, tmp_path: Path) -> None:
        scan_root = tmp_path / "target"
        rule_path = scan_root / "src" / ".rules" / "check.yml"
        rule_path.parent.mkdir(parents=True)
        rule_path.write_text("ignored", encoding="utf-8")

        generated = make_generator(
            loader=SingleRuleLoader(),
            converter=make_converter(tmp_path),
            component_registry=ComponentRegistry(),
            output_path=tmp_path / ".gen",
        ).generate(
            [RuleFile(file_path=rule_path, root_path=scan_root, base_path=scan_root, is_root=True, is_scan_rule=True)],
            is_scan=True,
        )

        assert generated == [tmp_path / ".gen" / "scan" / "src~check.yml"]

    def test_duplicate_scan_output_is_rejected_across_generate_calls(
        self, tmp_path: Path
    ) -> None:
        first_path = tmp_path / "first" / ".rules" / "check.yml"
        second_path = tmp_path / "second" / ".rules" / "check.yml"
        first_root = first_path.parent.parent
        second_root = second_path.parent.parent
        first_path.parent.mkdir(parents=True)
        second_path.parent.mkdir(parents=True)
        first_path.write_text("ignored", encoding="utf-8")
        second_path.write_text("ignored", encoding="utf-8")
        generator = make_generator(
            loader=SingleRuleLoader(),
            converter=make_converter(tmp_path),
            component_registry=ComponentRegistry(),
            output_path=tmp_path / ".gen",
        )

        generator.generate(
            [
                RuleFile(
                    file_path=first_path,
                    root_path=first_root,
                    base_path=first_root,
                    is_root=True,
                    is_scan_rule=True,
                )
            ],
            is_scan=True,
        )

        with pytest.raises(RuleGenerationError, match="check.yml"):
            generator.generate(
                [
                    RuleFile(
                        file_path=second_path,
                        root_path=second_root,
                        base_path=second_root,
                        is_root=True,
                        is_scan_rule=True,
                    )
                ],
                is_scan=True,
            )

    def test_common_rules_omit_root_for_direct_rules(self, tmp_path: Path) -> None:
        config_root = tmp_path / "config"
        rule_path = config_root / ".rules" / "check.yml"
        rule_path.parent.mkdir(parents=True)
        rule_path.write_text("ignored", encoding="utf-8")

        generated = make_generator(
            loader=SingleRuleLoader(),
            converter=make_converter(tmp_path),
            component_registry=ComponentRegistry(),
            output_path=tmp_path / ".gen",
        ).generate(
            [RuleFile(file_path=rule_path, root_path=config_root, base_path=None, is_root=True, is_scan_rule=False)],
            is_scan=False,
        )

        assert generated == [tmp_path / ".gen" / "check.yml"]
