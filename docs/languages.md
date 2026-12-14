# Supported Languages

[Documentation](README.md) / Supported languages

sagrep supports projects using languages such as `C++`, `Python`, `Rust`, and `TypeScript`. Check files across languages in one Scan and review their findings together.

AST matching uses the languages supported by the installed ast-grep. Raw search works on text files without selecting a language. A shared AST rule can target several languages when its pattern is valid in each; use separate rules when syntax differs.

## AST engine language detection in Direct Run

The AST engine in Direct Run uses `--lang=auto` by default. For example, `sagrep --ast --pattern='print($A)' examples/basics/ast/source/example.py` detects Python. Bare `--run` is equivalent to `--run=ast`. ast-grep detects languages from file extensions using its native rules. Specify `--lang=LANGUAGE` to select a language explicitly.

## Annotation language names and extensions

sagrep supports annotations for 20 registered language entries. The table lists selected annotation names, aliases, and recognized extensions. `Css` covers both `CSS` and `SCSS`; `Tsx` is separate from `TypeScript`. Available class and method scopes vary by language. This catalog is not a limit on AST languages.

| Language | Aliases | Source extensions |
| --- | --- | --- |
| `C` | | `.c`, `.h` |
| `Cpp` | `c++` | `.cpp`, `.hpp` |
| `CSharp` | `cs` | `.cs` |
| `Css` | | `.css`, `.scss` |
| `Elixir` | `ex` | `.ex` |
| `Go` | `golang` | `.go` |
| `Html` | | `.html`, `.htm`, `.xhtml` |
| `Java` | | `.java` |
| `JavaScript` | `js`, `jsx` | `.js`, `.jsx` |
| `Kotlin` | `kt` | `.kt`, `.kts` |
| `Lua` | | `.lua` |
| `Php` | | `.php` |
| `Python` | `py` | `.py`, `.py3` |
| `Ruby` | `rb` | `.rb` |
| `Rust` | `rs` | `.rs` |
| `Scala` | | `.scala` |
| `Swift` | | `.swift` |
| `TypeScript` | `ts` | `.ts` |
| `Tsx` | | `.tsx` |

Annotation language names and aliases are case-insensitive. `Css` uses the SCSS grammar for `.scss` files, and `.tsx` files require `Tsx` (separate from `TypeScript`). YAML dynamics may explicitly select a language even when the target suffix differs. Comment discovery uses registered source extensions. JSON is outside the Annotation catalog; JSON settings and reports, Raw Search on JSON, and native AST Json selection remain available.

## Language examples

For reusable JavaScript, Python, and PHP AST checks, follow [AST Rules](rules/ast.md). For literal and regex checks across text files, see [Raw Rules](rules/raw.md). To try a single condition, see [Direct Run](workflows/run.md).

## Annotation examples by language

[Message samples](../examples/annotations/messages/source/) contain real comments for all 20 registered languages plus SCSS. Each emits `doc`, `info`, `warning`, `todo`, and `error`. The [sample guide](../examples/annotations/messages/README.md) provides runnable commands and checked report counts.

The [Comment sample](../examples/annotations/comments/scan/source/sample.js) uses JavaScript comments with `@fire`, `@require`, `@deny`, and `@apply`. Python and other language examples are in [examples/annotations/comments/languages/code](../examples/annotations/comments/languages/code/). Language support does not mean every language has the same class or method scope: where a supported narrower scope is not found, dynamic Comment directives use the whole file. See [Annotations](annotations/overview.md) for commands and expected findings.

YAML dynamics specify their language in a dispatch. For example, the [YAML sample](../examples/annotations/yaml/scan/source/.rules/dispatch.yml) uses `language: JavaScript` to parse a selected `.txt` file as JavaScript. This is separate from choosing `--lang` for direct AST search.
