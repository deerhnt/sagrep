"""


LangsConverter:
This module converts a "shorthand" ast-grep rule config — one that allows
a non-standard `languages: [...]` list on a single rule document — into
the *formal* ast-grep rule format, where every rule document must declare
exactly one language via the singular `language:` field.

When a rule uses the `languages:` shorthand, it is expanded into one
formal rule document per language. Each expanded document's `id` gets a
language-specific suffix, e.g.::

    id: tailwind-inline-style-attribute
    languages: [JavaScript, TypeScript, Tsx]

becomes three documents with ids:

    tailwind-inline-style-attribute-js
    tailwind-inline-style-attribute-ts
    tailwind-inline-style-attribute-tsx

Documents that already use the singular `language:` field (the formal
format) are passed through completely verbatim. Even for expanded
documents, every original key's position and value is preserved as-is
except for the two fields that must change (`id` and
`languages` -> `language`); nothing is reordered or dropped.

The module holds three converters with distinct reasons to change:

* `LangsConverter` -- expands the `languages:` shorthand.
* `FileExtensionsConverter` -- applies the `file_extensions` directive to a
    document.
* `FilePathConverter` -- resolves shorthand `files:` path bases for
    Common and Scan rules, and renders finding paths.
* `RuleConverter` -- facade composing the conversion stages behind one
    `convert`.
"""

from __future__ import annotations

import glob
import os
import re
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

from ..shared.types import JsonObject
from ..constant import (
    META_FIND,
    META_OCCURS,
    RULE_COMPONENT,
    RULE_FILE_EXTENSIONS,
    RULE_FILE_RELATIVE_PATH_KEEP,
    RULE_OCCURS,
)
from ..shared.module import PathResolver
from ..languages import LANGUAGE_ID_SUFFIXES
from .rule_models import RuleEntry, RuleFile
from ..extended_directive.directives import FileExtensionsDirective, LanguagesDirective

class LangsConverter:
    """Converts a custom multi-language ast-grep rule config into the
    formal, single-language-per-document ast-grep rule format.
    """

    def convert(
        self, documents: list[JsonObject]
    ) -> list[JsonObject]:
        """Parses the original config and returns the fully expanded list
        of formal ast-grep rule documents (as plain dicts)."""
        expanded: list[JsonObject] = []
        for document in documents:
            expanded.extend(self._expand_rule(document))
        return expanded

    def _expand_rule(self, rule: JsonObject) -> list[JsonObject]:
        """Expands a single rule document into one or more formal
        ast-grep rule documents.

        - If the document uses the shorthand `languages:` list, one
          document per language is produced, each with a suffixed `id`
          and a singular `language` field.
        - Otherwise the document is assumed to already be in the formal
          single-language format and is validated + normalized as-is.
        """
        if "languages" in rule:
            return self._expand_multi_language_rule(rule)

        self._validate_single_language_rule(rule)
        # Already in formal shape: pass through verbatim, no field
        # reordering, so nothing about the original document is altered.
        return [rule]

    def _expand_multi_language_rule(
        self, rule: JsonObject
    ) -> list[JsonObject]:
        """Expands a `languages: [...]` rule into per-language formal
        rule documents, each with a language-suffixed `id`."""
        base_id = rule.get("id")
        if not isinstance(base_id, str) or not base_id:
            raise ValueError("Rule with 'languages' is missing required 'id' field")

        language_values = LanguagesDirective.parse(
            rule, f"Rule '{base_id}'"
        ).languages

        variants: list[JsonObject] = []
        for language in language_values:
            suffix = self._resolve_language_suffix(language)
            new_id = f"{base_id}-{suffix}"
            variants.append(
                self._substitute_language_field(rule, language, new_id)
            )
        return variants

    def _substitute_language_field(
        self, rule: JsonObject, language: str, new_id: str
    ) -> JsonObject:
        """Rebuilds a rule dict, preserving the ORIGINAL key order exactly.    """
        variant: JsonObject = {}
        for key, value in rule.items():
            if key == "id":
                variant["id"] = new_id
            elif key == "languages":
                variant["language"] = language
            elif key == "language":
                continue
            else:
                variant[key] = value
        return variant

    def _resolve_language_suffix(self, language: str) -> str:
        """Converts an ast-grep language name (e.g. 'JavaScript') into its
        short id suffix (e.g. 'js'). Falls back to the lower-cased
        language name if it isn't in the known map."""
        key = language.strip().lower()
        return LANGUAGE_ID_SUFFIXES.get(key, key)

    def _validate_single_language_rule(self, rule: JsonObject) -> None:
        """Ensures a rule that isn't using the 'languages' shorthand
        already conforms to the formal schema's required fields."""
        missing = [f for f in ("id", "language", "rule") if f not in rule]
        if missing:
            raise ValueError(
                f"Rule {rule.get('id', '<unknown>')!r} is missing required "
                f"field(s): {missing}"
            )


class FileExtensionsConverter:
    """Apply an `file_extensions` directive to one rule document."""

    def convert_file_scopes(
        self,
        files: tuple[str, ...],
        file_extensions: tuple[str, ...],
    ) -> list[str]:
        """Convert normalized apply scopes without building a rule mapping."""
        if not file_extensions:
            return list(files)

        directive = FileExtensionsDirective.parse(list(file_extensions))
        return self._compose_files(directive, files)

    def convert_search_file_scopes(
        self, files: tuple[str, ...], file_extensions: tuple[str, ...],
    ) -> tuple[str, ...]:
        """Produce Python glob scopes without ast-grep's brace alternation syntax."""
        if not file_extensions:
            return files
        extensions = FileExtensionsDirective.parse(list(file_extensions)).extensions
        directives = tuple(FileExtensionsDirective((extension,)) for extension in extensions)
        return tuple(dict.fromkeys(
            self._compose_file(scope, directive)
            for scope in (files or ("",))
            for directive in directives
        ))

    def convert(self, document: JsonObject) -> JsonObject:
        """Return a document with its file_extensions scope converted to `files`."""
        if RULE_FILE_EXTENSIONS not in document:
            return document

        directive = FileExtensionsDirective.parse(document[RULE_FILE_EXTENSIONS])

        raw_files = document.get("files")
        if raw_files is None:
            files = None
        elif isinstance(raw_files, list) and all(
            isinstance(scope, str) for scope in raw_files
        ):
            files = raw_files
        else:
            raise ValueError("files must be a list of path scopes when extensions is used")

        rewritten = self.remove_file_extensions(document)
        rewritten["files"] = self._compose_files(directive, files)
        return rewritten

    def remove_file_extensions(self, document: JsonObject) -> JsonObject:
        """Return a copy of the document without its file_extensions scope."""
        return {
            key: value
            for key, value in document.items()
            if key != RULE_FILE_EXTENSIONS
        }

    def _has_extension(self, scope: str) -> bool:
        normalized = scope.strip().replace(os.sep, "/")
        return re.search(r"(?:^|/)[^/]+\.[^./]+$", normalized) is not None

    def _compose_files(
        self,
        directive: FileExtensionsDirective,
        files: Sequence[str] | None,
    ) -> list[str]:
        if not files:
            scopes = ("",)
        else:
            scopes = files

        return [
            self._compose_file(scope, directive)
            for scope in scopes
        ]

    def _compose_file(self, scope: str, directive: FileExtensionsDirective) -> str:
        return scope if self._has_extension(scope) else self._compose_scope(scope, directive)

    def _compose_scope(
        self,
        scope: str,
        directive: FileExtensionsDirective,
    ) -> str:
        normalized = scope.strip().replace(os.sep, "/")
        extension_pattern = self._extension_pattern(directive)
        recursive = True

        if normalized.endswith("/**/*"):
            normalized = normalized[:-5]
        elif normalized.endswith("/*"):
            normalized = normalized[:-2]
            recursive = False

        prefix = normalized.rstrip("/")
        self._validate_path_prefix(prefix)

        scope_pattern = (
            f"**/{extension_pattern}" if recursive else extension_pattern
        )
        return f"{prefix}/{scope_pattern}" if prefix else scope_pattern

    def _extension_pattern(self, directive: FileExtensionsDirective) -> str:
        if len(directive.file_extensions) == 1:
            return f"*.{directive.file_extensions[0]}"

        return f"*.{{{','.join(directive.file_extensions)}}}"

    def _validate_path_prefix(self, prefix: str) -> None:
        if any(character in prefix for character in "*?[]{}"):
            raise ValueError("files must use a directory path scope when file_extensions is used")

        last_segment = prefix.rsplit("/", 1)[-1]
        if last_segment not in {".", ".."} and "." in last_segment:
            raise ValueError("files must use a path scope without a filename extension")


class FilePathConverter:
    """Resolve rule path patterns from their owner to a requested output base.

    Common inputs use `sgconfig_base_path`; Scan inputs use the discovered
    `RuleFile.base_path`. Native AST, intermediate, and Python-search scopes
    use the sgconfig base. Public finding paths use the invocation base.

    Keep-relative patterns strip the leading `=` without base conversion.
    Absolute paths are normalized relative to the requested output base. Bare
    filenames and file globs without a directory component remain unchanged.
    Finding paths use the configured working
    coordinate and explicit input coordinates where needed.
    """

    def __init__(
        self,
        sgconfig_base_path: Path,
        working_path: Path | None = None,
    ) -> None:
        self.sgconfig_base_path = sgconfig_base_path
        self.working_path = (
            working_path if working_path is not None else sgconfig_base_path
        )

    def source_globs(self, source_paths: list[Path]) -> tuple[str, ...]:
        """Convert configured files/directories to escaped globs in the existing coordinate."""
        patterns: list[str] = []
        for path in source_paths:
            pattern = glob.escape(self.resolve_pattern(path.as_posix(), self.sgconfig_base_path))
            patterns.append(pattern + "/**/*" if path.is_dir() else pattern)
        return tuple(patterns)

    def convert_common_rule_path(
        self,
        document: JsonObject,
        output_base_path: Path | None = None,
    ) -> JsonObject:
        """Resolve Common AST paths from the sgconfig directory."""
        output_base = (
            output_base_path
            if output_base_path is not None
            else self.sgconfig_base_path
        )
        return self._convert_path_fields(
            document,
            self.sgconfig_base_path,
            output_base,
            ("files", "ignores"),
        )

    def convert_scan_rule_path(
        self,
        document: JsonObject,
        source_base_path: Path,
        output_base_path: Path | None = None,
    ) -> JsonObject:
        """Resolve Scan AST paths from their RuleFile source base."""
        output_base = (
            output_base_path
            if output_base_path is not None
            else self.sgconfig_base_path
        )
        files = document.get("files")
        patterns = [""] if files in (None, []) else self._as_pattern_list(files)

        rewritten = self._convert_path_fields(
            document, source_base_path, output_base, ("ignores",),
        )
        if rewritten is document:
            rewritten = dict(document)
        rewritten["files"] = [
            self.resolve_pattern(pattern, source_base_path, output_base, escape_owner=True)
            for pattern in patterns
        ]
        return rewritten

    def convert_finding_path(
        self,
        file_path: str,
        input_base_path: Path | None = None,
    ) -> str:
        """Render a finding path in the configured working coordinate."""
        return self._convert_path(
            Path(file_path),
            input_base_path if input_base_path is not None else self.working_path,
            self.working_path,
        )

    def finding_identity(
        self,
        file_path: str,
        input_base_path: Path | None = None,
    ) -> str:
        """Normalize a finding path for identity comparisons across bases."""
        return Path(os.path.normcase(
            self.convert_finding_path(file_path, input_base_path)
        )).as_posix()

    def scope_pattern(self, base_path: Path) -> str:
        """Returns the `files` glob matching everything under `base_path`."""
        return self.resolve_pattern("*", base_path)

    def resolve_pattern(
        self,
        pattern: str,
        input_base_path: Path,
        output_base_path: Path | None = None,
        *, escape_owner: bool = False,
    ) -> str:
        """Resolve one pattern, defaulting to the sgconfig coordinate."""
        output_base = (
            output_base_path
            if output_base_path is not None
            else self.sgconfig_base_path
        )
        text = pattern.strip() or "**"

        # b. Keep relative path
        if self._is_keep_path(text):
            return self._normalize_keep_path(text)

        # c. Absolute path
        if self._is_absolute(text):
            return self._normalize_absolute(text, output_base)

        # d. Bare file pattern
        if self._is_file_pattern(text):
            return text

        # a. Relative path
        return self._convert_path(
            Path(text),
            input_base_path,
            output_base,
            escape_owner=escape_owner,
        )

    def _convert_path_fields(
        self,
        document: JsonObject,
        input_base_path: Path,
        output_base_path: Path,
        fields: tuple[str, ...],
    ) -> JsonObject:
        """Convert valid path-pattern fields without changing malformed native fields."""
        rewritten = document
        for field in fields:
            values = document.get(field)
            if field == "files":
                if values is None:
                    continue
                patterns = self._as_pattern_list(values)
            elif isinstance(values, list) and all(isinstance(value, str) for value in values):
                patterns = values
            else:
                continue
            if not patterns:
                continue
            if rewritten is document:
                rewritten = dict(document)
            rewritten[field] = [
                self.resolve_pattern(pattern, input_base_path, output_base_path)
                for pattern in patterns
            ]
        return rewritten

    def format_native_document(
        self, document: JsonObject, *, legacy_path: bool, legacy_globs: bool = False,
    ) -> JsonObject:
        """Add native-only scope alternatives without rebasing or changing the source document."""
        if not (legacy_path or legacy_globs):
            return document
        rewritten = dict(document)
        for field in ("files", "ignores"):
            patterns = document.get(field)
            if isinstance(patterns, list) and all(isinstance(pattern, str) for pattern in patterns):
                if legacy_globs:
                    patterns = list(dict.fromkeys(item for pattern in patterns for item in self._flatten_nested_glob(pattern)))
                rewritten[field] = self._legacy_patterns(patterns) if legacy_path else patterns
        return rewritten

    def _flatten_nested_glob(self, pattern: str) -> list[str]:
        """Expand nested brace groups into flat glob alternatives."""
        opens: list[int] = []
        for token in re.finditer(r"\\.|\[[^\]]*\]|[{}]", pattern):
            if token.group() == "{":
                opens.append(token.start())
            elif token.group() == "}" and opens:
                start = opens.pop()
                if opens:
                    alternatives = [part for part in pattern[start + 1:token.start()].split(",") if part] or [""]
                    return [
                        item for value in alternatives
                        for item in self._flatten_nested_glob(pattern[:start] + value + pattern[token.end():])
                    ]
        return [pattern]

    def _legacy_patterns(self, patterns: list[str]) -> list[str]:
        """Retain original order, then add missing dot-prefixed relative alternatives."""
        expanded = dict.fromkeys(patterns)
        for pattern in patterns:
            if not pattern.startswith("./") and not self._is_absolute(pattern) and not Path(pattern).drive:
                expanded[f"./{pattern}"] = None
        return list(expanded)

    def _as_pattern_list(self, files: object) -> list[str]:
        """Validates that `files` is a list of strings."""
        if isinstance(files, list) and all(isinstance(p, str) for p in files):
            return files
        raise ValueError("files must contain only strings")

    def _is_keep_path(self, pattern: str) -> bool:
        return pattern.startswith(RULE_FILE_RELATIVE_PATH_KEEP)

    def _is_absolute(self, pattern: str) -> bool:
        return Path(pattern).is_absolute() or pattern.startswith("/")

    def _is_file_pattern(self, pattern: str) -> bool:
        return re.fullmatch(r"[^=/]+\.[^./]+", pattern.replace(os.sep, "/")) is not None

    def _convert_path(
        self,
        path: Path,
        input_base_path: Path,
        output_base_path: Path,
        *, escape_owner: bool = False,
    ) -> str:
        """Convert coordinates without constructing an absolute target path."""
        if path.is_absolute():
            return PathResolver.relative_path(path, output_base_path)

        if (
            input_base_path.anchor
            and output_base_path.anchor
            and os.path.normcase(input_base_path.anchor)
            != os.path.normcase(output_base_path.anchor)
        ):
            return PathResolver.relative_path(
                input_base_path,
                output_base_path,
            )

        target_parts = self._normalized_path_parts(input_base_path, path)
        base_parts = self._normalized_path_parts(output_base_path, Path())
        common_length = 0
        for target_part, base_part in zip(target_parts, base_parts):
            if os.path.normcase(target_part) != os.path.normcase(base_part):
                break
            common_length += 1

        relative_parts = [".."] * (len(base_parts) - common_length)
        if escape_owner:
            # Only the path segments supplied by the filesystem are literal.
            authored = self._normalized_path_parts(Path(), path)
            authored_length = sum(part != ".." for part in authored)
            owner_end = max(common_length, len(target_parts) - authored_length)
            relative_parts.extend(
                re.sub(r"[*?\[\]{}]", lambda match: f"[{match[0]}]", part)
                for part in target_parts[common_length:owner_end]
            )
            relative_parts.extend(target_parts[owner_end:])
        else:
            relative_parts.extend(target_parts[common_length:])
        return "/".join(relative_parts) if relative_parts else "."

    def _normalized_path_parts(
        self,
        base_path: Path,
        path: Path,
    ) -> tuple[str, ...]:
        """Reduce path components against a base without building a target Path."""
        parts = list(base_path.parts)
        root_length = 1 if base_path.anchor else 0
        for part in path.parts:
            if part in {"", "."}:
                continue
            if part == "..":
                if len(parts) > root_length and parts[-1] != "..":
                    parts.pop()
                elif root_length == 0:
                    parts.append(part)
                continue
            parts.append(part)

        return tuple(parts)

    def _normalize_keep_path(self, pattern: str) -> str:
        """Strips the keep marker and normalizes; no base conversion."""
        rest = pattern[len(RULE_FILE_RELATIVE_PATH_KEEP):]
        return Path(os.path.normpath(rest)).as_posix()

    def _normalize_absolute(self, pattern: str, output_base_path: Path) -> str:
        """Render an absolute pattern relative to the requested output base."""
        return self._convert_path(Path(pattern), self.sgconfig_base_path, output_base_path)


class MetadataStamper:
    """Preserve the regex needed to split native AST matches before counting."""

    def stamp(self, document: JsonObject) -> JsonObject:
        """Add a split pattern without replacing author-provided metadata.find."""
        existing_metadata = document.get("metadata")
        if isinstance(existing_metadata, dict) and META_FIND in existing_metadata:
            return document
        rule = document.get("rule")
        regex = self._find_regex(rule) if isinstance(rule, dict) else None
        if regex is None:
            return document
        metadata = dict(document.get("metadata") or {})
        metadata.setdefault(META_FIND, regex)
        document["metadata"] = metadata
        return document

    def _find_regex(self, rule: JsonObject) -> str | None:
        """Recursively search a rule condition tree for the first `regex`.

        Covers `regex` nested at any depth under combinators such as
        `all`/`any`/`not`/`inside`/`has`, since a rule may place
        its `regex` condition anywhere in that tree.
        """
        regex_value = rule.get("regex")
        if isinstance(regex_value, str):
            return regex_value

        for value in rule.values():
            children = value if isinstance(value, list) else [value]
            for child in children:
                if not isinstance(child, dict):
                    continue
                found = self._find_regex(child)
                if found is not None:
                    return found

        return None


class RuleConverter:
    """Facade for the full rule-document conversion pipeline."""

    def __init__(
        self,
        path_converter: FilePathConverter,
        langs_converter: LangsConverter | None = None,
        file_extensions_converter: FileExtensionsConverter | None = None,
        
        stamper: MetadataStamper | None = None,
    ) -> None:
        self.path_converter = path_converter
        self.langs_converter = langs_converter if langs_converter is not None else LangsConverter()
        self.file_extensions_converter = (
            file_extensions_converter
            if file_extensions_converter is not None
            else FileExtensionsConverter()
        )
        self.stamper = stamper if stamper is not None else MetadataStamper()

    def convert(
        self,
        documents: list[JsonObject],
        rule_file: RuleFile,
    ) -> list[JsonObject]:
        """Runs the full pipeline over the given rule documents."""
        return [
            self._convert_expanded_document(document, rule_file)
            for document in self.langs_converter.convert(documents)
        ]

    def _convert_expanded_document(self, document: JsonObject, rule_file: RuleFile) -> JsonObject:
        return self._to_native_document(
            self.convert_file_scope(document, rule_file, self.path_converter.sgconfig_base_path)
        )

    def convert_file_scope(
        self,
        document: JsonObject,
        rule_file: RuleFile,
        output_base_path: Path | None = None,
    ) -> JsonObject:
        """Convert only file scopes for selection before full rule generation."""
        document = self.file_extensions_converter.convert(document)
        if rule_file.is_scan_rule:
            if rule_file.base_path is None:
                raise ValueError("scan rule conversion requires a base path")
            return self.path_converter.convert_scan_rule_path(
                document, rule_file.base_path, output_base_path,
            )
        return self.path_converter.convert_common_rule_path(document, output_base_path)

    def convert_entries(
        self, entries: list[RuleEntry], rule_file: RuleFile,
        *, matches_id: Callable[[str], bool] | None = None,
    ) -> list[RuleEntry]:
        """Keep typed conditions and declaration context on final native rule variants."""
        executable: list[RuleEntry] = []
        for entry in entries:
            authored_match = matches_id is None or matches_id(entry.rule_id)
            for document in self.langs_converter.convert([entry.to_dict()]):
                if not authored_match and matches_id is not None:
                    variant_id = document.get("id")
                    if not isinstance(variant_id, str) or not matches_id(variant_id):
                        continue
                native = self._convert_expanded_document(document, rule_file)
                variant = replace(
                    entry,
                    data=native,
                    associated_apply_directives=[],
                    authored_id=entry.authored_id or entry.rule_id,
                )
                variant.occurs = entry.occurs
                executable.append(variant)
        return executable

    def _strip_extended_fields(self, document: JsonObject) -> JsonObject:
        """Strip sagrep-only fields before serializing ast-grep rules."""
        native = {
            key: value
            for key, value in document.items()
            if key not in {RULE_COMPONENT, RULE_FILE_EXTENSIONS, RULE_OCCURS, "engine"}
        }
        metadata = native.get("metadata")
        if isinstance(metadata, dict):
            metadata = {key: value for key, value in metadata.items() if key != META_OCCURS}
            if metadata:
                native["metadata"] = metadata
            else:
                native.pop("metadata")
        return native

    def _to_native_document(self, document: JsonObject) -> JsonObject:
        """Finalize one document for native ast-grep serialization."""
        stamped_document = self.stamper.stamp(document)
        return self._strip_extended_fields(stamped_document)
