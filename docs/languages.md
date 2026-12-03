# Supported Languages

[Documentation](README.md) / Supported languages

sagrep supports projects using languages such as `C++`, `Python`, `Rust`, and `TypeScript`. Check files across languages in one Scan and review their findings together.

AST matching uses the languages supported by the installed ast-grep. Text search works on text files without selecting a language. A shared AST rule can target several languages when its pattern is valid in each; use separate rules when syntax differs.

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

Annotation language names and aliases are case-insensitive. `Css` uses the SCSS grammar for `.scss` files, and `.tsx` files require `Tsx` (separate from `TypeScript`). YAML dynamics may explicitly select a language even when the target suffix differs. Comment discovery uses registered source extensions. JSON is outside the Annotation catalog; JSON settings and reports, Text Search on JSON, and native AST Json selection remain available.

## JavaScript and Python

For reusable **JavaScript, Python, and PHP YAML rules**, follow [AST Rules](rules/ast.md). It contains complete source/configuration files, the matching rules, and commands returning nine findings. The Direct Run commands below are useful when you only need one condition and do not want a Scan project.

Run from the repository root with sagrep and ast-grep installed:

```console
$ sagrep --run=ast --run-lang=JavaScript --run-pattern='emit($A)' examples/engines/ast/source/calls.js --json
$ sagrep --run=ast --run-lang=Python --run-pattern='print($A)' examples/basics/ast/source/example.py --json
```

The [JavaScript sample](../examples/engines/ast/source/calls.js) returns three findings; the [Python sample](../examples/basics/ast/source/example.py) returns one. Both exit 0. See the [example catalog](../examples/README.md) for more.

The JavaScript pattern matches calls structurally. A regex can further limit the matched node text:

```console
$ sagrep --run=ast --run-lang=JavaScript --run-pattern='emit($A)' --run-regex='^emit\([12]\)$' examples/engines/ast/source/calls.js --json
```

This returns two findings (`emit(1)` and `emit(2)`) rather than all three calls. For Text Search, an equivalent regex is evaluated as text and can also match comments. Native AST regex and Text regex have different supported syntax.

## Text examples

These commands use the [regex sample](../examples/engines/text/source/regex/first.txt) and do not require ast-grep. Run them from the repository root:

```console
$ sagrep --run=text --run-regex='(?im)^begin$' examples/engines/text/source/regex/first.txt --json
$ sagrep --run=text --run-regex='(?s)BEGIN.*?END' examples/engines/text/source/regex/first.txt --json
```

The first finds `BEGIN` on a line by itself; `i` ignores case and `m` makes anchors work per line. The second finds one span from `BEGIN` through `END`, across newlines; `s` lets dot match newlines. Both exit 0. Use `--json=pretty` to make JSON easier to read.

To search JSON as plain text, pass the file without selecting a language:

```console
$ sagrep --run=text --run-pattern=source examples/basics/text/sag-config.json --json
```

This finds `source` in the example's `scan_paths` value. For a reusable set of rules, see [Text rule examples](rules/text.md#literal-and-regex-conditions).

## Annotation examples by language

[Message samples](../examples/annotations/messages/source/) contain real comments for all 20 registered languages plus SCSS. Each emits `doc`, `info`, `warning`, `todo`, and `error`. The [sample guide](../examples/annotations/messages/README.md) provides runnable commands and checked report counts.

The [Comment sample](../examples/annotations/comments/scan/source/sample.js) uses JavaScript comments with `@fire`, `@require`, `@deny`, and `@apply`. Python and other language examples are in [examples/annotations/comments/languages/code](../examples/annotations/comments/languages/code/). Language support does not mean every language has the same class or method scope: where a supported narrower scope is not found, dynamic Comment directives use the whole file. See [Annotations](annotations/overview.md) for commands and expected findings.

YAML dynamics specify their language in a dispatch. For example, the [YAML sample](../examples/annotations/yaml/scan/source/.rules/dispatch.yml) uses `language: JavaScript` to parse a selected `.txt` file as JavaScript. This is separate from choosing `--run-lang` for direct AST search.
