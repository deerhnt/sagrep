# Extended Raw Regex Rules

Run from the `sagrep` project directory with ast-grep installed for Scan:

```console
$ sagrep --config examples/engines/raw-extended/ --json
```

The sample reports 19 findings in three files and exits 1 (`ext-match-reset-host` is an error finding).

- [extended.yml](.rules/extended.yml) demonstrates variable-length lookbehind, recursive balanced parentheses, possessive quantifiers, `\K` match start reset, and Unicode properties (`\p{Lu}\p{Ll}+`, `\p{Greek}+`).
- [fuzzy.yml](.rules/fuzzy.yml) demonstrates fuzzy matching edit constraints: insertion (`i<=1`), deletion (`d<=1`), substitution (`s<=1`), and any edit (`e<=1`).

Filter to only the fuzzy matching rules:

```console
$ sagrep --config examples/engines/raw-extended/ --rule-filter='^fuzzy-' --json
```

Or run any expression directly without ast-grep using Direct Raw:

```console
$ sagrep --raw --regex='\b(?:color){e<=1:[0-9a-z]}\b' examples/engines/raw-extended/source/notes.txt
$ sagrep --raw --regex='host\s*=\s*\K"[^"]+"' examples/engines/raw-extended/source/config.ini
```

See [Raw Rules — Extended regex features](../../../docs/rules/raw.md#extended-regex-features) for details.
