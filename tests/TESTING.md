# Testing

Run from the `sagrep` project directory with Python 3.10 or later. Install the
test dependencies and verify the CLI and native executable.

```console
python -m pip install -e ".[test]"
python -m sagrep --version
ast-grep --version
git --version
```

Install Git and ast-grep on `PATH`. Find tests also require GNU `find` and
`xargs`. On Windows, check that the GNU tools resolve before Windows `find.exe`.
[Installation guide](../docs/getting-started.md#install)

## Normal tests (default)

The default run excludes tests marked `detailed`:

```console
python -m pytest -q
```

Specifying the test directory also runs only normal tests:

```console
python -m pytest tests -q
```

## Detailed tests (full suite)

Run all tests, including the normal tests:

```console
python -m pytest -q -m "detailed or not detailed"
```

For only the additional detailed-marked cases, use `python -m pytest -q -m detailed`.

## Selecting individual tests

The default filter also applies to explicit files, node IDs, and `-k`.
An explicit `-m` replaces that filter; include `not detailed` in a custom
expression if detailed tests must stay excluded. For example:

```console
python -m pytest -q -m detailed "tests/test_cli_output.py::test_formats_are_identical_across_destinations[redirect-json-diagnostics3]"
```

## Classification

Mark a whole test directly:

```python
@pytest.mark.detailed
def test_additional_case():
    ...
```

For a parameterized test, mark only the additional cases:

```python
@pytest.mark.parametrize("language", [
    "python",
    pytest.param("php", marks=pytest.mark.detailed),
])
def test_language(language):
    ...
```

The marker on the test or parameter owns its classification; no registration
in `test_test_levels.py` is needed. That module checks pytest selection using
a small set of existing cases, not an inventory of detailed tests.

Normal tests retain supported-language smoke tests, unique regressions, errors,
boundaries, side effects, and representative native execution. Detailed tests
are additional variants whose principal behavior is covered in normal tests.

The three redirected JSON cases with verbosity levels 1, 2, and 3 in
`test_formats_are_identical_across_destinations` are detailed. Normal retains
redirected JSON without verbosity, all verbosity levels for stdout and file
output, and default/text output for every destination. No assertions were
removed.

Normal prioritizes JavaScript and Python for equivalent language variants.
Java/PHP AST occurrence variants and other language-specific alternatives for
message annotations and marker forms run in detailed. Small groups of
additional language variants have been removed from selected scope, fixture,
discovery, and explicit-language tests.
General annotation option matching uses JavaScript in normal; its equivalent PHP cases run in detailed.
Normal still retains supported-language grammar smoke checks, unique
language-specific regressions, representative AST/Text, YAML, Comment, and
combined examples, plus invalid, cache, and side-effect tests.
The shipped example projects' generated-rule reuse checks run in detailed;
normal retains generic generated-cache reuse checks.

Additional detailed cases cover cross-products of Gitignore modes, path forms,
find predicates, occurrence counts, output destinations, diagnostics, and
four-route annotation examples. The error-severity find-batching variant is
detailed; normal retains the same batching check with info severity. Normal
retains representative cases for each
route, both native path contracts, each supported grammar smoke test, and
independent error and side-effect checks. Exhaustive combinations and selected
language-specific message examples run in the complete suite.

The focused commands below use the default normal selection. Add
`-m "detailed or not detailed"` to include all matching cases.

## Measured results

On 2026-11-11, Python 3.11 on Windows with GNU `find` on `PATH`:

| Selection | Result | Duration |
| --- | --- | --- |
| Normal | 2,653 passed, 343 deselected, 1 warning | 107.69 s |
| Detailed-marked only | 343 passed, 2,653 deselected, 1 warning | 58.08 s |
| Detailed (full suite) | 2,996 passed, 1 warning | 164.14 s |

Detailed-marked tests account for 35.04% of normal plus detailed-marked time
and 35.38% of the independently measured full-suite time. These are individual
runs, not a statistically controlled benchmark; timings vary by environment.
Each run reported the existing Tree-sitter deprecation warning.

To inspect all test durations:

```console
python -m pytest -q -m "detailed or not detailed" --durations=0 --durations-min=0
```

## Defaults-only Scan and setup

```console
python -m pytest tests/test_configuration_setup.py tests/test_config.py tests/test_cli.py -q
python -m pytest tests/test_configuration_setup.py -q -k 'ignore_config or defaults_only or common_rules_keep_ownership'
```

These cover JSON bypass/preservation, YAML-only consent and creation, cwd roots
across all routes, dry run, reuse, CLI conflicts, and overlapping Common/Scan
discovery. Tests use temporary projects and do not modify checked-in settings.

## Example projects

```console
python -m pytest tests/test_examples_layout.py -q -m "detailed or not detailed"
```

The test runs each sample project from a temporary copy, verifies its report,
checks the intentional invalid cases and reusable caches, and runs the module
sample from a separate working directory.

## Message annotations

Message directives and representative language source samples:

```console
python -m pytest tests/annotation/test_message_annotations.py -q -m "detailed or not detailed"
python -m pytest tests/annotation/test_message_annotations.py -q -k language -m "detailed or not detailed"
```

These tests run real Scans for YAML and Comment messages, including literal
values, severity, origins, ordering, controls, and reports. The language
parameter covers C, CSS, Java, JavaScript, PHP, Python, Rust, and TypeScript.
Samples live in `examples/annotations/messages/`.

## Occurrence

```console
python -m pytest tests/occurs -q -m "detailed or not detailed"
```

## AST

```console
python -m pytest tests/occurs -q -k ast -m "detailed or not detailed"
python -m pytest tests/occurs/test_rule_pipeline.py -q -k ast -m "detailed or not detailed"
python -m pytest tests/occurs/test_cli_separate.py tests/test_pre_transformer_boundaries.py -q
```

## Native path compatibility

```console
python -m pytest tests/test_path_conversion.py tests/test_config.py tests/occurs/test_ast_in_memory.py -q
python -m pytest tests/annotation/test_path_pipeline.py -q -k 'native_path_fixtures or native_scope_alternatives or legacy_path_keeps'
```

These cover `legacy_path` booleans, final AST scope alternatives, canonical data,
Apply routes, target arguments, and read-only cache reuse. New contract tests use
fixtures and preparation without native execution; no executable version matrix
is required. Existing integration tests still use the installed ast-grep.

## Text Search

```console
python -m pytest tests/occurs/test_rule_pipeline.py -q -k string -m "detailed or not detailed"
python -m pytest tests/occurs/test_string_aggregation.py -q -m "detailed or not detailed"
```

## Gitignore

```console
python -m pytest tests/test_cli_gitignore.py tests/test_gitignore_matcher.py tests/test_string_search_gitignore.py tests/test_search_gitignore_integration.py -q -m "detailed or not detailed"
```

Real Git/ast-grep tests cover Scan/Run, Text/AST, literal/regex, ON/OFF/default,
nested rules, JSON/CLI precedence, and explicit targets. AST and Text retain their
own selection rules. [CLI options](../docs/configuration/cli.md) · [File and rule filtering](../docs/search/filtering.md)

## Conditions

```console
python -m pytest tests/occurs/test_conditions.py tests/occurs/test_dynamic_conditions.py -q -m "detailed or not detailed"
```

## Validation and metadata

```console
python -m pytest tests/occurs/test_validation.py tests/occurs/test_metadata.py -q -m "detailed or not detailed"
python -m pytest tests/occurs/test_metadata.py -q -k null -m "detailed or not detailed"
```

## Execution and CLI

```console
python -m pytest tests/occurs/test_execution_modes.py tests/occurs/test_cli_results.py tests/occurs/test_ast_cli.py -q -m "detailed or not detailed"
python -m pytest tests/occurs/test_ast_in_memory.py -q
```

The in-memory suite checks generated YAML, conditions, language/component selection,
cache validation and reuse, output order, and unchanged cached files.

## Annotation

Comment Annotation patterns and scope/count evaluation:

```console
python -m pytest tests/annotation/test_comment_annotation_patterns.py -q
python -m pytest tests/annotation/test_language_marker_detection.py -q -k discovery
python -m pytest tests/annotation/test_pipeline_usage_patterns.py -q -m "detailed or not detailed"
```

The pipeline usage suite checks four-route combinations with JavaScript/Python.

Comment pattern tests follow discovery through scoped matching, counts, and findings
for `@fire`, `@require`, and `@deny`, without ordinary AST/Text rules.
Coverage includes literal/regex and quoted patterns, flags/captures, Unicode/CRLF
positions, zero-width matches, excluded comments, scopes, counts, and errors.

YAML forms and YAML/Comment boundary cases:

```console
python -m pytest tests/annotation/test_yaml_comment_patterns.py -q
```

| Test area | Coverage |
| --- | --- |
| Comment patterns | `test_comment_annotation_patterns.py`: markers, literal/regex patterns, scopes, counts, and origins. |
| YAML patterns and route differences | `test_yaml_comment_patterns.py`: YAML forms/quotes, file/method scopes, multi-file counts, aliases, directive identity, zero origins, and errors. |
| Apply and dynamic pipeline | `test_yaml_comment_patterns.py`: ID/group selection, native components, and separate YAML/Comment results. |
| Preparation and association | `test_3_2_yaml_dynamic_preparation.py`, `test_2_2_yaml_component_association.py`, `test_5_2_comment_component_resolution.py`: validation and component selection. |

All supported Tree-sitter languages and fixtures:

```console
python -m pytest tests/annotation/test_all_language_support.py -q -m "detailed or not detailed"
python -m pytest tests/annotation/test_all_language_support.py -q -k scope -m "detailed or not detailed"
python -m pytest tests/annotation/test_language_marker_detection.py -q -m "detailed or not detailed"
python -m pytest tests/annotation/test_3_2_dynamic_batch_reuse.py tests/annotation/test_language_loading.py -q
```

Marker tests exercise four directives across representative C, CSS, Java,
JavaScript, PHP, Python, Rust, and TypeScript extensions and comment forms,
including routing, quotes, byte spans, extraction, and false positives.
All-language parsing and matching are covered separately by
`test_all_language_support.py`.

Batch tests check shared discovery, fresh inventories, scopes, directive results,
and path-resolution limits. Loading tests check lazy imports, language overrides,
concurrent loading, and dialect mappings in fresh Python processes.

Install dependencies with `python -m pip install -e .`. The pinned Tree-sitter
runtime and grammar packages are included; `tree-sitter-language-pack` is unnecessary.

Shared language policy and compatibility:

```console
python -m pytest tests/test_language_definitions.py tests/test_language_conversion.py tests/annotation/test_language_compatibility.py -q -m "detailed or not detailed"
```

```console
python -m sagrep --config tests/testdata/annotation1/
```

## Diagnostics (POSIX shell)

```console
python -m sagrep --config tests/testdata/annotation1/ --verbose=1 > /dev/null
python -m sagrep --config tests/testdata/annotation1/ --verbose=2 > /dev/null
python -m sagrep --config tests/testdata/annotation1/ --verbose=3 --log-output none > /dev/null
```

Levels: 1 summary, 2 decisions, 3 internal details and default raw native output.
`--log-output none` hides native responses. Use `--verbose=3` instead of removed `--debug`.

## References

Default rule messages and search hints across AST, Text, and Annotation routes:

```console
python -m pytest tests/occurs/test_search_hints.py -q
```

- [AST fixtures](testdata/occurs/ast/README.md)
- [Occurrence conditions and zero-match findings](../docs/rules/filters-and-counts.md#interpret-occurrence-conditions)

## Runnable CLI Samples

These examples run without pytest and include expected findings:

- General search examples in [AST](../examples/engines/ast/README.md) and [Text](../examples/engines/text/README.md)
- [Text regex rules](../docs/rules/text.md#literal-and-regex-conditions) and [occurrence checks](../examples/extends/README.md)
- Annotation examples in [YAML](../examples/annotations/yaml/README.md) and [comments](../examples/annotations/comments/README.md)
- [Configuration path bases](../examples/configuration/paths/README.md) and [Annotation path scopes](../examples/annotations/path-scopes/README.md)
- [YAML rule extensions](../examples/extends/README.md) and [Annotation inheritance](../examples/annotations/inheritance/README.md)

## Shared AST/Text occurrence counting

```console
python -m pytest tests/occurs/test_shared_counting.py -q
```

Checks AST/Text parity, repeated batches, zero results, unknown/duplicate IDs, and order.
