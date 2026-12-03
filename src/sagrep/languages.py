"""Shared language identities, ordered source extensions, and rule-ID overrides."""


LANGUAGE_DEFINITIONS: dict[str, dict[str, tuple[str, ...]]] = {
    "Bash": {"aliases": (), "extensions": (".sh",)},
    "C": {"aliases": (), "extensions": (".c", ".h")},
    "Cpp": {"aliases": ("c++",), "extensions": (".cpp", ".hpp")},
    "CSharp": {"aliases": ("cs",), "extensions": (".cs",)},
    "Css": {"aliases": (), "extensions": (".css", ".scss")},
    "Elixir": {"aliases": ("ex",), "extensions": (".ex",)},
    "Go": {"aliases": ("golang",), "extensions": (".go",)},
    "Html": {"aliases": (), "extensions": (".html", ".htm", ".xhtml")},
    "Java": {"aliases": (), "extensions": (".java",)},
    "JavaScript": {"aliases": ("js", "jsx"), "extensions": (".js", ".jsx")},
    "Kotlin": {"aliases": ("kt",), "extensions": (".kt", ".kts")},
    "Lua": {"aliases": (), "extensions": (".lua",)},
    "Php": {"aliases": (), "extensions": (".php",)},
    "Python": {"aliases": ("py",), "extensions": (".py", ".py3")},
    "Ruby": {"aliases": ("rb",), "extensions": (".rb",)},
    "Rust": {"aliases": ("rs",), "extensions": (".rs",)},
    "Scala": {"aliases": (), "extensions": (".scala",)},
    "Swift": {"aliases": (), "extensions": (".swift",)},
    "TypeScript": {"aliases": ("ts",), "extensions": (".ts",)},
    "Tsx": {"aliases": (), "extensions": (".tsx",)},
}

LANGUAGE_ID_SUFFIXES: dict[str, str] = {
    "javascript": "js",
    "typescript": "ts",
    "python": "py",
    "rust": "rs",
    "golang": "go",
    "csharp": "cs",
    "c#": "cs",
    "c++": "cpp",
    "ruby": "rb",
    "kotlin": "kt",
    "bash": "sh",
    "shell": "sh",
    "elixir": "ex",
    "solidity": "sol",
}

_LANGUAGE_NAMES = {
    spelling.lower(): name
    for name, definition in LANGUAGE_DEFINITIONS.items()
    for spelling in (name, *definition["aliases"])
}

_SOURCE_LANGUAGE_NAMES = {
    extension: name
    for name, definition in LANGUAGE_DEFINITIONS.items()
    for extension in definition["extensions"]
}


def language_name_for(language: str) -> str | None:
    """Resolve a trimmed, case-insensitive canonical name or shared alias."""
    return _LANGUAGE_NAMES.get(language.strip().lower())


def source_language_name_for(extension: str) -> str | None:
    """Resolve a source suffix, including its leading dot, case-insensitively."""
    return _SOURCE_LANGUAGE_NAMES.get(extension.lower())
