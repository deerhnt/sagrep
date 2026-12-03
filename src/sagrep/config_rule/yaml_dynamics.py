"""Prepare typed YAML dynamic search inputs."""

from dataclasses import dataclass
from pathlib import Path
from collections.abc import Iterable

from ..annotation.directive_syntax import DirectiveSyntaxParser
from ..annotation.directive_interpreter import AnnotationDirectiveInterpreter
from ..annotation.models import AnnotationDirective, AnnotationFindRule
from ..extended_directive.directives import DispatchStatement, YamlAnnotationRule
from ..string_search.preparation import FileSelector
from .rule_converter import FileExtensionsConverter, FilePathConverter
from .rule_models import RuleFile


class YamlDynamicRuleParser:
    """Adapt decoded YAML directives to shared interpretation with YAML error context."""

    def __init__(self, *, syntax_parser: DirectiveSyntaxParser | None = None) -> None:
        self._syntax_parser = syntax_parser if syntax_parser is not None else DirectiveSyntaxParser()
        self._interpreter = AnnotationDirectiveInterpreter(self._syntax_parser)

    def parse(self, annotation: YamlAnnotationRule) -> tuple[AnnotationDirective, AnnotationFindRule]:
        """Validate decoded values without comment cleaning or string coercion."""
        directive, rule = self._interpreter.interpret_yaml(annotation)
        if rule is None:
            raise ValueError(f"{annotation.source_location}: dynamic preparation requires a search directive")
        return directive, rule


@dataclass(frozen=True, slots=True)
class YamlDynamicInputs:
    """Keep one directive/language instance and its candidate files with YAML provenance."""

    origin: YamlAnnotationRule
    language: str
    directive: AnnotationDirective
    find_rule: AnnotationFindRule
    path_globs: tuple[str, ...]
    target_files: tuple[Path, ...]

    @property
    def identity(self) -> tuple[Path | None, int, int, str]:
        """Identify an ID-less directive independently of target count or filtering."""
        return (self.origin.source_path, self.origin.document_ordinal,
                self.origin.directive_ordinal, self.language)


class YamlDynamicRulePreparer:
    """Prepare per-language YAML dynamic search inputs over the effective dispatch scope."""

    def __init__(
        self, path_converter: FilePathConverter,
        extensions_converter: FileExtensionsConverter | None = None,
        file_selector: FileSelector | None = None,
        *, rule_parser: YamlDynamicRuleParser | None = None,
    ) -> None:
        self._path_converter = path_converter
        self._extensions_converter = (
            extensions_converter if extensions_converter is not None else FileExtensionsConverter()
        )
        self._file_selector = file_selector if file_selector is not None else FileSelector(preserve_rule_aliases=True)
        self._rule_parser = rule_parser if rule_parser is not None else YamlDynamicRuleParser()

    def prepare(self, statement: DispatchStatement, rule_file: RuleFile) -> list[YamlDynamicInputs]:
        """Return ordered inputs; apply entries never become dynamic search inputs."""
        return self._prepare(statement, rule_file, {})

    def prepare_batch(
        self, statements: Iterable[tuple[DispatchStatement, RuleFile]],
    ) -> tuple[YamlDynamicInputs, ...]:
        """Discover each resolved scope once for this ordered preparation batch."""
        targets_by_scope: dict[tuple[str, ...], tuple[Path, ...]] = {}
        return tuple(
            inputs for statement, rule_file in statements
            for inputs in self._prepare(statement, rule_file, targets_by_scope)
        )

    def _prepare(
        self, statement: DispatchStatement, rule_file: RuleFile,
        targets_by_scope: dict[tuple[str, ...], tuple[Path, ...]],
    ) -> list[YamlDynamicInputs]:
        """Validate each directive and reuse discovery in the fixed sgconfig coordinate."""
        annotations = statement.dynamic_yaml_annotations
        normalized = [(annotation, *self._rule_parser.parse(annotation)) for annotation in annotations]
        if not normalized:
            return []
        try:
            path_globs = self._path_globs(statement, rule_file)
            if path_globs not in targets_by_scope:
                targets_by_scope[path_globs] = self._target_files(path_globs)
            target_files = targets_by_scope[path_globs]
        except (ValueError, OSError) as exc:
            raise ValueError(f"{annotations[0].source_location}: {exc}") from exc
        return [
            YamlDynamicInputs(annotation, language, directive, find_rule, path_globs, target_files)
            for annotation, directive, find_rule in normalized
            for language in statement.languages
        ]

    def _path_globs(self, statement: DispatchStatement, rule_file: RuleFile) -> tuple[str, ...]:
        """Resolve root and explicit Scan scopes in the sgconfig coordinate."""
        if not rule_file.is_scan_rule or rule_file.base_path is None:
            raise ValueError("YAML dynamics require a Scan rule-file base path")
        patterns = self._extensions_converter.convert_search_file_scopes(
            statement.files, statement.file_extensions or (),
        ) or ("",)
        return tuple(self._path_converter.resolve_pattern(pattern, rule_file.base_path) for pattern in patterns)

    def _target_files(self, path_globs: tuple[str, ...]) -> tuple[Path, ...]:
        """Enumerate deduplicated candidates without reading source contents."""
        return tuple(Path(path) for path in self._file_selector.select_files(
            path_globs, self._path_converter.sgconfig_base_path,
        ))
