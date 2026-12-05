"""Exercise annotation support across the confirmed language set.

Run all: python -m pytest tests/annotation/test_all_language_support.py -q -m "detailed or not detailed"
Select cases: python -m pytest tests/annotation/test_all_language_support.py -q -k alias -m "detailed or not detailed"
"""

from pathlib import Path
import json

import pytest
from tree_sitter import Parser

from sagrep.annotation import AnnotationFindRule, AnnotationMatcher
from sagrep.annotation.comment_markers import CommentMarkerDiscovery
from sagrep.annotation.languages import language_config_for, source_language_config_for
from sagrep.annotation.comment_annotation import CommentAnnotationRuleExtractor
from sagrep.languages import LANGUAGE_DEFINITIONS
from sagrep.config_rule.config_loader import ConfigLoader
from sagrep.config_rule.yaml_dynamics import YamlDynamicInputs, YamlDynamicRuleParser
from sagrep.extended_directive.directives import YamlAnnotationRule
from sagrep.annotation.models import CommentDynamicInputs
from tests.annotation.support import ObservedRunner


_SAMPLES = Path(__file__).parents[1] / "testdata" / "annotation_languages"
_TESTED_LANGUAGES = {
    name: definition for name, definition in LANGUAGE_DEFINITIONS.items() if name != "Bash"
}


@pytest.mark.parametrize("name", _TESTED_LANGUAGES)
def test_every_confirmed_language_has_a_registered_grammar(name: str) -> None:
    suffix = _TESTED_LANGUAGES[name]["extensions"][0]

    config = language_config_for(Path("sample" + suffix), name)

    assert config.name == name
    assert source_language_config_for(Path("sample" + suffix.upper())) is config


@pytest.mark.parametrize(("name", "alias"), [
    (name, alias) for name, definition in _TESTED_LANGUAGES.items()
    for alias in definition["aliases"]
])
def test_explicit_alias_uses_the_canonical_registered_grammar(name: str, alias: str) -> None:
    assert language_config_for(Path("sample.txt"), f" {alias.upper()} ") is language_config_for(
        Path("sample.txt"), name,
    )


@pytest.mark.parametrize(("name", "suffix"), [
    (name, suffix) for name, definition in _TESTED_LANGUAGES.items()
    for suffix in definition["extensions"]
])
def test_each_confirmed_extension_parses_and_matches(
    tmp_path: Path, name: str, suffix: str,
) -> None:
    primary = _TESTED_LANGUAGES[name]["extensions"][0]
    fixture_suffix = suffix if suffix == ".scss" else primary
    source = (_SAMPLES / (name.lower() + fixture_suffix)).read_bytes()
    path = tmp_path / ("source" + suffix)
    path.write_bytes(source)
    config = language_config_for(path)

    assert config.name == name
    assert not Parser(config.language).parse(source).root_node.has_error
    results = AnnotationMatcher().find_matches(path, [AnnotationFindRule("needle", False)])

    assert [match.text for match in results[0].found_matches] == ["needle"]
    assert source[results[0].found_matches[0].start_byte:results[0].found_matches[0].end_byte] == b"needle"
    markers = CommentMarkerDiscovery().discover_bytes(path, source)
    assert len(markers) == 1
    if markers:
        directives, rules = CommentAnnotationRuleExtractor().extract(path, markers)
        assert directives[0].directive_name == "fire"
        assert rules[0].search_pattern == "needle"
        scoped = AnnotationMatcher().find_matches(path, rules)
        assert [match.text for match in scoped[0].found_matches] == ["needle"]


@pytest.mark.parametrize("name", [
    pytest.param("C", marks=pytest.mark.detailed),
    pytest.param("Css", marks=pytest.mark.detailed),
    pytest.param("Java", marks=pytest.mark.detailed),
    "JavaScript",
    pytest.param("Php", marks=pytest.mark.detailed),
    "Python",
    pytest.param("Rust", marks=pytest.mark.detailed),
    pytest.param("TypeScript", marks=pytest.mark.detailed),
])
def test_yaml_explicit_language_parses_an_unlisted_extension(tmp_path: Path, name: str) -> None:
    suffix = LANGUAGE_DEFINITIONS[name]["extensions"][0]
    path = tmp_path / "selected.custom"
    path.write_bytes((_SAMPLES / (name.lower() + suffix)).read_bytes())

    results = AnnotationMatcher().find_matches(
        path, [AnnotationFindRule("needle", False)], language=name,
    )

    assert results[0].language == name
    assert [match.text for match in results[0].found_matches] == ["needle"]


@pytest.mark.parametrize("name", [
    pytest.param("C", marks=pytest.mark.detailed),
    pytest.param("Css", marks=pytest.mark.detailed),
    pytest.param("Java", marks=pytest.mark.detailed),
    "JavaScript",
    pytest.param("Php", marks=pytest.mark.detailed),
    "Python",
    pytest.param("Rust", marks=pytest.mark.detailed),
    pytest.param("TypeScript", marks=pytest.mark.detailed),
])
@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["lf", "crlf"])
def test_regex_capture_preserves_unicode_positions(
    tmp_path: Path, name: str, newline: str,
) -> None:
    suffix = LANGUAGE_DEFINITIONS[name]["extensions"][0]
    text = (_SAMPLES / (name.lower() + suffix)).read_text(encoding="utf-8")
    source = text.replace("\n", newline).encode("utf-8")
    path = tmp_path / ("source" + suffix)
    path.write_bytes(source)

    result = AnnotationMatcher().find_matches(
        path, [AnnotationFindRule("é (needle)", True)],
    )[0]

    assert len(result.found_matches) == 1
    match = result.found_matches[0]
    assert match.groups == ("needle",)
    assert source[match.start_byte:match.end_byte] == "é needle".encode("utf-8")
    assert text.splitlines()[match.line - 1][match.column - 1:].startswith("é needle")


@pytest.mark.parametrize(("suffix", "comment"), [
    (".lua", "--[[ @fire: needle ]]"),
    (".lua", "--[=[\n@fire: needle\n]=]"),
    (".rb", "=begin\n@fire: needle\n=end"),
])
def test_block_comment_delimiters_are_removed_from_directive_values(
    tmp_path: Path, suffix: str, comment: str,
) -> None:
    path = tmp_path / ("source" + suffix)
    path.write_bytes((comment + '\nvalue = "needle"\n').encode("utf-8"))
    markers = CommentMarkerDiscovery().discover(path)
    directives, rules = CommentAnnotationRuleExtractor().extract(path, markers)

    assert len(directives) == 1
    assert rules[0].search_pattern == "needle"
    assert len(AnnotationMatcher().find_matches(path, rules)[0].found_matches) == 1


@pytest.mark.parametrize(("suffix", "statement"), [
    (".rs", 'const VALUE: &str = "é needle";'),
    (".scala", 'val value = "é needle"'),
    (".swift", 'let value = "é needle"'),
    (".kt", 'val value = "é needle"'),
])
@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["lf", "crlf"])
def test_nested_comments_do_not_duplicate_marker_or_search_spans(
    tmp_path: Path, suffix: str, statement: str, newline: str,
) -> None:
    path = tmp_path / ("nested" + suffix)
    source = ('/* outer /* @fire: needle */ outer */\n' + statement + '\n').replace("\n", newline)
    path.write_bytes(source.encode("utf-8"))
    markers = CommentMarkerDiscovery().discover(path)

    assert len(markers) == 1
    assert markers[0].start_byte == 0
    assert markers[0].end_byte == len(b"/* outer /* @fire: needle */ outer */")
    matches = AnnotationMatcher().find_matches(path, [AnnotationFindRule("needle", False)])[0].found_matches
    assert len(matches) == 1
    assert matches[0].start_byte == source.encode("utf-8").rindex(b"needle")
    assert matches[0].line == 2
    assert matches[0].column == statement.index("needle") + 1
    assert matches[0].lines == statement


def test_unconfigured_grammar_nodes_are_not_silently_declared_as_scopes() -> None:
    for name, definition in _TESTED_LANGUAGES.items():
        config = language_config_for(Path("source" + definition["extensions"][0]), name)
        grammar = config.language
        available = {grammar.node_kind_for_id(index) for index in range(grammar.node_kind_count)}
        assert config.class_node_types <= available, name
        assert config.method_node_types <= available, name
        assert config.function_node_types <= available, name
        assert config.class_method_parent_node_types <= available, name


@pytest.mark.parametrize(("suffix", "declaration"), [
    (".c", "struct Target { int needle; };"),
    (".cpp", 'class Target { const char *value = "needle"; };'),
    (".cs", 'class Target { string Value = "needle"; }'),
    (".go", "type Target struct { needle string }"),
    (".java", 'interface Target { String VALUE = "needle"; }'),
    (".java", 'enum Target { ITEM; String value = "needle"; }'),
    (".java", "record Target(String needle) {}"),
    (".kt", 'class Target {\n val value = "needle"\n}\n'),
    (".rb", 'class Target\n  VALUE = "needle"\nend'),
    (".rs", "struct Target { needle: i32 }"),
    (".scala", 'class Target { val value = "needle" }'),
    (".swift", 'class Target { let value = "needle" }'),
    (".ts", 'class Target { value: string = "needle"; }'),
    (".tsx", 'class Target { value: string = "needle"; }'),
])
def test_new_language_type_scopes_exclude_sibling_types(
    tmp_path: Path, suffix: str, declaration: str,
) -> None:
    marker = "#" if suffix == ".rb" else "//"
    prefix = "package main\n" if suffix == ".go" else ""
    source = prefix + f"{marker} @fire: needle\n" + declaration + "\n" + declaration.replace("Target", "Other") + "\n"
    path = tmp_path / ("scope" + suffix)
    path.write_bytes(source.encode("utf-8"))
    config = language_config_for(path)
    assert not Parser(config.language).parse(source.encode()).root_node.has_error
    _, rules = CommentAnnotationRuleExtractor().extract(path, CommentMarkerDiscovery().discover(path))

    matches = AnnotationMatcher().find_matches(path, rules)[0].found_matches

    assert len(matches) == 1
    assert matches[0].start_byte == source.encode().index(b"needle", source.index(declaration))


@pytest.mark.parametrize(("suffix", "body"), [
    (".cpp", 'const char *target() { return "needle"; }'),
    (".cs", 'string Target() { return "needle"; }'),
    (".kt", 'fun target(): String { return "needle" }'),
    (".rb", 'def target\n  "needle"\nend'),
    (".rs", 'fn target(&self) -> &str { "needle" }'),
    (".scala", 'def target: String = "needle"'),
    (".swift", 'func target() -> String { return "needle" }'),
    (".ts", 'target(): string { return "needle"; }'),
    (".tsx", 'target(): string { return "needle"; }'),
])
def test_new_language_method_scopes_exclude_sibling_methods(
    tmp_path: Path, suffix: str, body: str,
) -> None:
    marker = "#" if suffix == ".rb" else "//"
    members = f"{marker} @fire: needle\n{body}\n{body.replace('target', 'other').replace('Target', 'Other')}"
    if suffix == ".rb":
        source = "class Example\n" + members + "\nend\n"
    elif suffix == ".rs":
        source = "struct Example {}\nimpl Example {\n" + members + "\n}\n"
    else:
        source = "class Example {\n" + members + "\n}" + (";" if suffix == ".cpp" else "")
    path = tmp_path / ("scope" + suffix)
    path.write_bytes(source.encode("utf-8"))
    config = language_config_for(path)
    assert not Parser(config.language).parse(source.encode()).root_node.has_error
    _, rules = CommentAnnotationRuleExtractor().extract(path, CommentMarkerDiscovery().discover(path))

    matches = AnnotationMatcher().find_matches(path, rules)[0].found_matches

    assert len(matches) == 1
    assert matches[0].start_byte == source.encode().index(b"needle", source.index(body))


def test_mixed_dialect_batch_reuses_each_sources_actual_grammar(tmp_path: Path) -> None:
    sources = []
    comments = []
    for suffix in (".css", ".scss"):
        path = tmp_path / ("source" + suffix)
        path.write_bytes((_SAMPLES / ("css" + suffix)).read_bytes())
        sources.append(path)
        directives, rules = CommentAnnotationRuleExtractor().extract(
            path, CommentMarkerDiscovery().discover(path),
        )
        comments.append(CommentDynamicInputs(path, tuple(directives), tuple(rules)))
    origin = YamlAnnotationRule("fire", "needle", 1, 1, source_path=tmp_path / "rules.yml")
    directive, rule = YamlDynamicRuleParser().parse(origin)
    plans = (YamlDynamicInputs(origin, "Css", directive, rule, (), tuple(sources)),)
    matcher = AnnotationMatcher()
    selected_paths = {tuple(sources): tuple(path.resolve() for path in sources)}

    work = matcher._batch_work(plans, tuple(comments), selected_paths)

    assert len(work) == 2
    assert all(len(rules) == 2 for _language, rules in work.values())
    for path, config in work:
        assert config is language_config_for(path, "Css")
    results = matcher.search_batch(plans, tuple(comments), (tmp_path,))
    assert [len(result.matches) for result in results] == [2, 1, 1]


def test_yaml_batch_preserves_target_order_after_resolution_and_filtering(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    first = tmp_path / "first.txt"
    second = tmp_path / "second.txt"
    excluded = tmp_path / "excluded.txt"
    for path, value in ((first, "needle"), (second, "needle needle"), (excluded, "needle")):
        path.write_bytes(f'const value = "{value}";'.encode())
    origin = YamlAnnotationRule("fire", "needle", 1, 1, source_path=tmp_path / "rules.yml")
    directive, rule = YamlDynamicRuleParser().parse(origin)
    targets = (Path("second.txt"), first, second, excluded, Path("first.txt"))
    plan = YamlDynamicInputs(origin, "js", directive, rule, (), targets)

    results = AnnotationMatcher().search_batch((plan,), (), (tmp_path,), (excluded,))

    assert len(results) == 1
    assert results[0].language == "js"
    assert [path for path, _match in results[0].matches] == [
        second.resolve(), second.resolve(), first.resolve(),
    ]


def test_normal_scan_executes_all_languages_through_both_annotation_routes(tmp_path: Path) -> None:
    sources = tmp_path / "source"
    sources.mkdir()
    common = tmp_path / ".rules"
    common.mkdir()
    dispatches = sources / ".rules"
    dispatches.mkdir()
    (common / "control.yml").write_text(
        'id: control\nlanguage: JavaScript\nmessage: Control\nseverity: warning\n'
        'rule: {kind: string, regex: never-present}\n', encoding="utf-8",
    )
    documents = []
    for name, definition in _TESTED_LANGUAGES.items():
        filename = name.lower() + definition["extensions"][0]
        (sources / filename).write_bytes((_SAMPLES / filename).read_bytes())
        documents.append(
            f'dispatch:\n  language: {name}\n  files: [./{filename}]\n  fire(=1): needle\n'
        )
    (dispatches / "all.yml").write_text("---\n".join(documents), encoding="utf-8")
    (tmp_path / "sgconfig.yml").write_text("ruleDirs: [.gen]\n", encoding="utf-8")
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({
        "env_path": str(tmp_path), "scan_paths": [str(sources)],
    }), encoding="utf-8")
    loader = ConfigLoader()
    config = loader.load(str(settings))
    runner = ObservedRunner(config, loader.initialize(config, working_path=tmp_path))

    output = runner.run()

    assert output["summary"]["findings"] == 2 * len(_TESTED_LANGUAGES)
    assert len(runner.annotation_matches) == 2 * len(_TESTED_LANGUAGES)
    assert {result.language for result in runner.annotation_matches[:len(_TESTED_LANGUAGES)]} == set(_TESTED_LANGUAGES)
    assert all(len(result.matches) == 1 for result in runner.annotation_matches)
