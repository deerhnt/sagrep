"""Verify pytest test-level selection using the project configuration."""

from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
NORMAL_CASES = [
    "tests/occurs/test_ast_languages.py::test_ast_language_occurrences[ast-python-positive]",
    "tests/occurs/test_ast_languages.py::test_ast_language_occurrences[ast-javascript-positive]",
    "tests/annotation/test_pipeline_usage_patterns.py::test_four_route_counts_origins_and_order[fire-1--True-Python]",
    "tests/annotation/test_message_annotations.py::test_representative_language_samples_emit_all_message_severities[python.py]",
    "tests/annotation/test_7_1_dynamic_language_scopes.py::test_language_fixtures_resolve_class_scope_and_preserve_utf8_positions[javascript]",
    "tests/annotation/test_7_dynamic_scope_and_matching.py::test_class_scope_comes_from_marker_position[python]",
    "tests/annotation/test_7_dynamic_scope_and_matching.py::test_method_scope_excludes_sibling_method_matches",
    "tests/annotation/test_7_to_9_existing_source_fixtures.py::test_existing_fixtures_preserve_scope_counts_origins_and_public_positions[tests/testdata/annotation-py]",
    "tests/annotation/test_7_to_9_existing_source_fixtures.py::test_existing_fixtures_preserve_scope_counts_origins_and_public_positions[tests/testdata/annotation-js]",
    "tests/annotation/test_annotation_options.py::test_case_insensitive_regex_forms_have_identical_spans[javascript]",
]
DETAILED_CASES = [
    "tests/test_cli_output.py::"
    "test_formats_are_identical_across_destinations[redirect-json-diagnostics3]",
    "tests/occurs/test_ast_languages.py::test_ast_language_occurrences[ast-php-zero]",
    "tests/test_run_reference.py::test_documented_run_command[ast-json]",
    "tests/test_examples_layout.py::test_example_project_generates_expected_report[annotations/comments/languages-sag-config.json-278-9]",
    "tests/annotation/test_path_pipeline.py::"
    "test_search_path_forms_select_only_the_expected_source[False-dot-child-common-ast]",
    "tests/test_run_reference.py::test_documented_run_command[text-regex-dot]",
    "tests/test_find_execution.py::test_cli_find_combines_native_batches[None-error]",
    "tests/test_examples_layout.py::test_messages_example_excludes_rule_origins_from_cli_output[True]",
    "tests/occurs/test_ast_languages.py::test_ast_language_occurrences[ast-java-positive]",
    "tests/occurs/test_ast_languages.py::test_ast_language_occurrences[ast-php-positive]",
    "tests/annotation/test_message_annotations.py::test_representative_language_samples_emit_all_message_severities[typescript.ts]",
    "tests/annotation/test_annotation_options.py::test_case_insensitive_regex_forms_have_identical_spans[php]",
]


@pytest.mark.parametrize("marker", [None, "detailed", "detailed or not detailed"])
def test_test_level_selection(marker: str | None) -> None:
    """Collect representative normal and detailed cases with each test-level selection."""
    command = [
        sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider",
        *NORMAL_CASES, *DETAILED_CASES,
    ]
    if marker is not None:
        command.extend(["-m", marker])
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")

    assert result.returncode == 0, result.stdout + result.stderr
    if marker is None:
        expected = NORMAL_CASES
    elif marker == "detailed":
        expected = DETAILED_CASES
    else:
        expected = NORMAL_CASES + DETAILED_CASES
    assert {line for line in result.stdout.splitlines() if "::" in line} == set(expected)


def test_detailed_node_alone_is_deselected_by_default() -> None:
    """Verify an explicit node does not bypass the default test level."""
    command = [
        sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider",
        DETAILED_CASES[0],
    ]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 5, result.stdout + result.stderr
    assert "1 deselected" in result.stdout
