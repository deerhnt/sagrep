"""Tree-sitter grammar and node-kind configuration for supported files."""

from dataclasses import dataclass
import ctypes
from pathlib import Path
from collections.abc import Callable
from importlib import import_module
from threading import RLock
from types import ModuleType

from tree_sitter import Language, Node

from ..languages import language_name_for, source_language_name_for
from ..shared.exceptions import SaGrepGrammarMissingError
from .directive_syntax import ANNOTATION_MARKER_PATTERN


_TREE_SITTER_CAPSULE_NAME = b"tree_sitter.Language"


@dataclass(frozen=True, slots=True)
class LanguageConfig:
    """Grammar-specific syntax node kinds used by the analyzer."""

    language: Language
    comment_node_types: frozenset[str]
    class_node_types: frozenset[str]
    method_node_types: frozenset[str]
    function_node_types: frozenset[str] = frozenset()
    docstring_check: Callable[[Node], bool] | None = None
    directive_expression_check: Callable[[Node], bool] | None = None
    class_method_parent_node_types: frozenset[str] = frozenset()
    name: str = ""

    def is_search_excluded(self, node: Node) -> bool:
        """Return whether a syntax node is a comment or Python docstring."""
        return (
            node.type in self.comment_node_types
            or (self.docstring_check is not None and self.docstring_check(node))
            or self.is_directive_expression(node)
        )

    def is_directive_expression(self, node: Node) -> bool:
        """Return whether a Python standalone triple-quoted expression is a marker."""
        return (
            self.directive_expression_check is not None
            and self.directive_expression_check(node)
        )


class PythonSyntax:
    """Classify standalone strings, docstrings, and directive expressions in Python."""

    def _standalone_string(self, node: Node) -> Node | None:
        """Recognize plain standalone strings across the supported Python AST layouts."""
        literal = node
        if node.type == "expression_statement" and node.named_child_count == 1:
            literal = node.named_children[0]
        if literal.type != "string" or not literal.children:
            return None
        if node.parent is None or node.parent.type not in {"module", "block"}:
            return None
        prefix = literal.children[0].text.lower()
        if b"f" in prefix or b"b" in prefix:
            return None
        return literal

    def is_docstring(self, node: Node) -> bool:
        """Recognize the first statement of a module, class, or function."""
        if self._standalone_string(node) is None:
            return False
        parent = node.parent
        if parent is None:
            return False
        if parent.type == "block":
            owner = parent.parent
            if owner is None or owner.type not in {"function_definition", "class_definition"}:
                return False
        first_statement = next(
            (child for child in parent.named_children if child.type != "comment"),
            None,
        )
        return first_statement == node

    def is_directive_expression(self, node: Node) -> bool:
        """Recognize annotations in standalone triple-quoted strings."""
        literal = self._standalone_string(node)
        if literal is None:
            return False
        start = literal.children[0].text.lower()
        if not (start.endswith(b"'''") or start.endswith(b'"""')):
            return False
        return (
            not self.is_docstring(node)
            and ANNOTATION_MARKER_PATTERN.search(node.text) is not None
        )


class LanguageConfigRegistry:
    """Resolve and cache annotation grammars without importing unused languages."""

    def __init__(self) -> None:
        self._configs: dict[str, LanguageConfig] = {}
        self._lock = RLock()
        self._factories: dict[str, Callable[[], LanguageConfig]] = {
            "Bash": lambda: self._create_config("Bash", self._load_language("tree_sitter_bash")),
            "C": lambda: self._create_config("C", self._load_language("tree_sitter_c"), classes=("struct_specifier", "union_specifier", "enum_specifier")),
            "Cpp": lambda: self._create_config(
                "Cpp", self._load_language("tree_sitter_cpp"), classes=("class_specifier", "struct_specifier", "union_specifier"),
                methods=("function_definition",), functions=("lambda_expression",),
            ),
            "CSharp": lambda: self._create_config(
                "CSharp", self._load_language("tree_sitter_c_sharp"),
                classes=("class_declaration", "interface_declaration", "struct_declaration", "record_declaration", "enum_declaration"),
                methods=("method_declaration", "constructor_declaration", "destructor_declaration", "operator_declaration", "conversion_operator_declaration"),
            ),
            "Css": lambda: self._create_config("Css", self._load_language("tree_sitter_css")),
            "Elixir": lambda: self._create_config("Elixir", self._load_language("tree_sitter_elixir")),
            "Go": lambda: self._create_config("Go", self._load_language("tree_sitter_go"), classes=("type_spec",)),
            "Html": lambda: self._create_config("Html", self._load_language("tree_sitter_html")),
            "Java": lambda: self._create_config(
                "Java", self._load_language("tree_sitter_java"), classes=("class_declaration", "interface_declaration", "enum_declaration", "record_declaration"),
                methods=("method_declaration", "constructor_declaration"),
            ),
            "JavaScript": lambda: self._create_config(
                "JavaScript", self._load_language("tree_sitter_javascript"), classes=("class_declaration", "class"),
                methods=("method_definition",), method_parents=("class_body",),
            ),
            "Kotlin": lambda: self._create_config(
                "Kotlin", self._load_language("tree_sitter_kotlin"), classes=("class_declaration", "object_declaration", "companion_object"),
                methods=("function_declaration", "secondary_constructor"),
            ),
            "Lua": lambda: self._create_config("Lua", self._load_language("tree_sitter_lua")),
            "Php": lambda: self._create_config(
                "Php", self._load_language("tree_sitter_php", "language_php"), classes=("class_declaration", "interface_declaration", "trait_declaration", "enum_declaration"),
                methods=("method_declaration",),
            ),
            "Python": lambda: self._create_config(
                "Python", self._load_language("tree_sitter_python"), classes=("class_definition",), methods=("function_definition",),
                functions=("function_definition",),
            ),
            "Ruby": lambda: self._create_config(
                "Ruby", self._load_language("tree_sitter_ruby"), classes=("class", "module", "singleton_class"),
                methods=("method", "singleton_method"),
            ),
            "Rust": lambda: self._create_config(
                "Rust", self._load_language("tree_sitter_rust"), classes=("struct_item", "enum_item", "trait_item", "impl_item"),
                methods=("function_item", "function_signature_item"), functions=("closure_expression",),
            ),
            "Scala": lambda: self._create_config(
                "Scala", self._load_language("tree_sitter_scala"), classes=("class_definition", "object_definition", "trait_definition", "enum_definition"),
                methods=("function_definition", "function_declaration"),
            ),
            "Swift": lambda: self._create_config(
                "Swift", self._load_language("tree_sitter_swift"), classes=("class_declaration", "protocol_declaration"),
                methods=("function_declaration", "init_declaration", "deinit_declaration"),
            ),
            "TypeScript": lambda: self._create_typescript_config("TypeScript", self._load_language("tree_sitter_typescript", "language_typescript")),
            "Tsx": lambda: self._create_typescript_config("Tsx", self._load_language("tree_sitter_typescript", "language_tsx")),
            "Scss": lambda: self._create_config("Css", self._load_scss_language()),
        }

    def for_source(self, source_path: Path) -> LanguageConfig | None:
        """Resolve a shared source suffix, loading only its annotation grammar."""
        suffix = source_path.suffix.lower()
        name = source_language_name_for(suffix)
        return self._config_for("Scss" if suffix == ".scss" else name) if name is not None else None

    def resolve(self, source_path: Path, language: str | None = None) -> LanguageConfig:
        """Select an explicit language or infer it, preserving extension-specific dialects."""
        if language is not None:
            name = language_name_for(language)
            if name is None:
                raise ValueError(f"unsupported dynamic language: {language!r} in {source_path}")
            suffix = source_path.suffix.lower()
            return self._config_for("Scss" if suffix == ".scss" and name == "Css" else name)
        config = self.for_source(source_path)
        if config is None:
            extension = source_path.suffix.lower()
            raise ValueError(f"unsupported source file extension: {extension or '<none>'}")
        return config

    def _config_for(self, name: str) -> LanguageConfig:
        """Initialize each immutable configuration once, including concurrent first use."""
        with self._lock:
            if name not in self._configs:
                self._configs[name] = self._factories[name]()
            return self._configs[name]

    def _create_config(
        self, name: str, language: Language,
        *, classes: tuple[str, ...] = (), methods: tuple[str, ...] = (),
        functions: tuple[str, ...] = (), method_parents: tuple[str, ...] = (),
    ) -> LanguageConfig:
        """Register a grammar with its syntax-specific annotation settings."""
        comment_types = frozenset(
            kind for index in range(language.node_kind_count)
            if language.node_kind_is_named(index)
            and (kind := language.node_kind_for_id(index)) is not None
            and kind.endswith("comment")
        )
        python_syntax = PythonSyntax() if name == "Python" else None
        return LanguageConfig(
            language=language,
            comment_node_types=comment_types,
            class_node_types=frozenset(classes),
            method_node_types=frozenset(methods),
            function_node_types=frozenset(functions),
            docstring_check=python_syntax.is_docstring if python_syntax is not None else None,
            directive_expression_check=python_syntax.is_directive_expression if python_syntax is not None else None,
            class_method_parent_node_types=frozenset(method_parents),
            name=name,
        )

    def _create_typescript_config(self, name: str, language: Language) -> LanguageConfig:
        """Apply the syntax settings shared by TypeScript and TSX grammars."""
        return self._create_config(
            name, language,
            classes=("class_declaration", "class", "abstract_class_declaration", "interface_declaration", "enum_declaration"),
            methods=("method_definition", "method_signature", "abstract_method_signature"),
            method_parents=("class_body", "interface_body"),
        )

    def _import_grammar(self, module_name: str) -> ModuleType:
        """Import a grammar binding, converting its own missing-module error."""
        try:
            return import_module(module_name)
        except ModuleNotFoundError as exc:
            if exc.name != module_name:
                raise
            package_name = module_name.replace("_", "-")
            raise SaGrepGrammarMissingError(
                f"missing grammar package '{package_name}'. Install it with: pip install {package_name}"
            ) from exc

    def _load_language(self, module_name: str, function_name: str = "language") -> Language:
        """Import only the requested grammar binding and construct its language."""
        return Language(getattr(self._import_grammar(module_name), function_name)())

    def _load_scss_language(self) -> Language:
        """Adapt the SCSS binding's legacy pointer to the tree-sitter capsule API."""
        pointer = self._import_grammar("tree_sitter_scss").language()
        create_capsule = ctypes.PYFUNCTYPE(
            ctypes.py_object, ctypes.c_void_p, ctypes.c_char_p, ctypes.c_void_p,
        )(("PyCapsule_New", ctypes.pythonapi))
        return Language(create_capsule(pointer, _TREE_SITTER_CAPSULE_NAME, None))


_REGISTRY = LanguageConfigRegistry()


def source_language_config_for(source_path: Path) -> LanguageConfig | None:
    """Resolve a source file suffix to its annotation grammar, if supported."""
    return _REGISTRY.for_source(source_path)


def language_config_for(source_path: Path, language: str | None = None) -> LanguageConfig:
    """Resolve an explicit or inferred annotation grammar."""
    return _REGISTRY.resolve(source_path, language)
