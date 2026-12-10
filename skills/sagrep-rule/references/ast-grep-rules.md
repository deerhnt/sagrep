# ast-grep Rules

Recipes for the ast-grep rule format: `pattern`, `kind`, `regex`, `constraints`, and the relational
and composite rules. Examples use JavaScript and Python; tree-sitter node names differ between
languages, so confirm them in the [playground](https://ast-grep.github.io/playground).

**Official references:**

- [Pattern syntax](https://ast-grep.github.io/guide/pattern-syntax) and [rule
  essentials](https://ast-grep.github.io/guide/rule-config)
- [Atomic rule](https://ast-grep.github.io/guide/rule-config/atomic-rule), [relational
  rule](https://ast-grep.github.io/guide/rule-config/relational-rule), and [composite
  rule](https://ast-grep.github.io/guide/rule-config/composite-rule)
- [Rule object reference](https://ast-grep.github.io/reference/rule) and [rule config (YAML)
  reference](https://ast-grep.github.io/reference/yaml)
- [Rule cheat sheet](https://ast-grep.github.io/cheatsheet/rule), [rule examples
  catalog](https://ast-grep.github.io/catalog), and [FAQ](https://ast-grep.github.io/advanced/faq)

## Rule file skeleton

```yaml
id: no-eval
language: Python
severity: error
message: Avoid eval.
rule:
  pattern: eval($A)
constraints:       # optional: filter captured variables
  A:
    not:
      kind: string
```

`rule` holds the matching condition; the examples below show only that part unless noted. Several
keys in one rule object must all match the same node (an implicit `all`). A match targets exactly
one node, and relational or composite rules only narrow which nodes qualify.

## Pick the narrowest rule

| Need | Use | Note |
| --- | --- | --- |
| A call or expression shape | `pattern` | Code with `$A` / `$$$ARGS` placeholders. Comments and strings never match. |
| A snippet the parser reads ambiguously | `pattern` object (`context` + `selector`) | Gives the parser surrounding code, then picks the node to match. |
| A node type without listing its syntax | `kind` | Tree-sitter node names; look them up in the playground. |
| The text of a node | `regex` | Rust regex over the node's full text. Combine with `kind` or `pattern`. |
| A value captured by a placeholder | `constraints` | Filters one captured variable instead of the whole node. |
| Position among sibling nodes | `nthChild` | 1-based, counts named nodes only. |
| Context around the node | `inside`, `has`, `follows`, `precedes` | Add `stopBy: end` to look beyond the nearest neighbor. |
| Boolean logic on one node | `all`, `any`, `not` | `not` needs a positive condition beside it. |

## `pattern`

Docs: [pattern syntax](https://ast-grep.github.io/guide/pattern-syntax), [atomic rule:
pattern](https://ast-grep.github.io/guide/rule-config/atomic-rule#pattern).

A pattern is valid code that tree-sitter can parse. `$NAME` matches one node and `$$$NAME` matches
zero or more (uppercase letters, digits, `_`). Patterns also match nested code, never comments or
strings.

```yaml
# Exact single argument: matches eval(x), not eval() or eval(a, b)
rule:
  pattern: eval($A)
```

Common `pattern` shapes:

| Goal | Language | `pattern` |
| --- | --- | --- |
| Zero or more arguments (including none) | JavaScript | `console.log($$$ARGS)` |
| Any method call on any receiver | JavaScript | `$OBJ.$METHOD($$$ARGS)` |
| Keyword argument alongside any other arguments | Python | `subprocess.run($$$ARGS, shell=True)` |
| Function declaration with any params and body | JavaScript | `function $FUNC($$$PARAMS) { $$$ }` |
| `if` statement with a block body | JavaScript | `if ($COND) { $$$BODY }` |
| `var` declaration with initializer | JavaScript | `var $NAME = $VALUE` |
| Deep copy via JSON | JavaScript | `JSON.parse(JSON.stringify($A))` |
| Type cast to `any` | TypeScript | `$EXPR as any` |
| Comparison with `None` (prefer `is None`) | Python | `$X == None` |
| Repeated metavariable (both sides must match) | Any | `$A == $A` |
| Non-capturing placeholders (leading `_` allows different matches) | Any | `$_FUNC($_ARG)` |

`$$VAR` also captures unnamed nodes (operators, keywords); see [core
concepts](https://ast-grep.github.io/advanced/core-concepts).

### Ambiguous snippets: pattern objects

Docs: [pattern object](https://ast-grep.github.io/guide/rule-config/atomic-rule#pattern-object).

Give the parser surrounding context and pick the target node when a snippet parses ambiguously (for
example, `$FIELD = $INIT` parses as an assignment instead of a class field):

```yaml
rule:
  pattern:
    context: class A { $FIELD = $INIT }
    selector: field_definition
```

### Strictness

Docs: [strictness](https://ast-grep.github.io/guide/rule-config/atomic-rule#strictness), [match
algorithm](https://ast-grep.github.io/advanced/match-algorithm).

By default (`smart`), unnamed nodes are skipped so `function $A() {}` also matches
`async function`. Levels from strictest to loosest: `cst`, `smart`, `ast`, `relaxed`, `signature`.

```yaml
rule:
  pattern:
    context: function $A() {}
    strictness: cst
```

## `kind`

Docs: [atomic rule: kind](https://ast-grep.github.io/guide/rule-config/atomic-rule#kind), [ESQuery
style kind](https://ast-grep.github.io/reference/rule/esquery).

Use `kind` when a node type is the requirement. Combine with `regex` to filter nodes of one type by
text.

| Language | Common kinds |
| --- | --- |
| JavaScript / TypeScript | `call_expression`, `arrow_function`, `function_declaration`, `if_statement`, `for_statement`, `string`, `number`, `identifier`, `comment` |
| Python | `call`, `function_definition`, `class_definition`, `return_statement`, `string`, `integer`, `identifier`, `comment` |

`kind` and `pattern` in one rule are checked independently against the same node (use a pattern
object to change parsing). ast-grep v0.39.1+ also supports ESQuery selectors such as
`kind: call_expression > identifier`.

## `regex`

Docs: [atomic rule: regex](https://ast-grep.github.io/guide/rule-config/atomic-rule#regex), [Rust
regex syntax](https://docs.rs/regex/latest/regex/).

`regex` tests a node's full text with Rust regex syntax (no look-around or backreferences). Pair it
with `kind` or `pattern` for indexing, anchor with `^`/`$` for exact text (`'eval'` matches
`my_eval_helper`, whereas `'^eval$'` does not), and single-quote YAML strings. Inline flags: `(?i)`,
`(?m)`, `(?s)`, `(?x)`. Express "does not contain" with `not` around `regex`.

```yaml
# String literals mentioning credentials (any case)
rule:
  kind: string
  regex: '(?i)(password|secret|token)'
```

```yaml
# Python: identifiers that are not snake_case
rule:
  kind: identifier
  not:
    regex: '^[a-z_][a-z0-9_]*$'
```

```yaml
# JavaScript: functions containing a SQL-looking string
rule:
  kind: function_declaration
  has:
    kind: string
    regex: '(?i)^.\s*(select|insert|update|delete)\b'
    stopBy: end
```

## `constraints`

Docs: [rule config reference](https://ast-grep.github.io/reference/yaml).

`constraints` is a sibling of `rule`. Keys omit `$` and each value is a full rule object (`regex`,
`kind`, `not`, etc.) applied to the captured metavariable:

```yaml
# JavaScript: console.log/debug/info only
rule:
  pattern: console.$METHOD($$$ARGS)
constraints:
  METHOD:
    regex: '^(log|debug|info)$'
```

## Composite rules: `all`, `any`, `not`

Docs: [composite rule](https://ast-grep.github.io/guide/rule-config/composite-rule).

Always pair `not` with a positive condition (`pattern` or `kind`):

```yaml
# emit calls except emit("skip")
rule:
  all:
    - pattern: emit($A)
    - not:
        pattern: emit("skip")
```

```yaml
# Named or arrow function containing eval
rule:
  any:
    - kind: function_declaration
    - kind: arrow_function
  has:
    pattern: eval($A)
    stopBy: end
```

## Relational rules: `inside`, `has`, `follows`, `precedes`

Docs: [relational rule](https://ast-grep.github.io/guide/rule-config/relational-rule).

By default, relations inspect only the nearest neighbor (direct parent for `inside`, direct child
for `has`). Add `stopBy: end` to search all ancestors/descendants, or pass a boundary rule to
`stopBy`. Use `field` to target a child by role (such as `field: body`).

```yaml
# JavaScript: await inside a for loop within the same function (use stopBy: end for any ancestor)
rule:
  pattern: await $EXPR
  inside:
    kind: for_statement
    stopBy:
      kind: function_declaration
```

```yaml
# Python: functions without a return statement (note: stopBy: end includes nested functions)
rule:
  kind: function_definition
  not:
    has:
      kind: return_statement
      stopBy: end
```

```yaml
# JavaScript: function declarations with a block body (match child by AST field role)
rule:
  kind: function_declaration
  has:
    kind: statement_block
    field: body
```

```yaml
# JavaScript: console.log immediately following `let x = 10;`
rule:
  pattern: console.log($A)
  follows:
    pattern: let x = 10;
```

## `nthChild` and `range`

Docs: [atomic rule: nthChild](https://ast-grep.github.io/guide/rule-config/atomic-rule#nthchild).

`nthChild` selects 1-based position among named siblings: a number (`2`), an `An+B` formula
(`2n+1`), or an object with `position`, `reverse`, and optional `ofRule`:

```yaml
# JavaScript: the last number in an array literal
rule:
  kind: number
  nthChild:
    position: 1
    reverse: true
```

`range` matches 0-based line/column spans (rarely needed by hand).

## Try a rule with the ast-grep CLI

Docs: [CLI reference](https://ast-grep.github.io/reference/cli), [rule
testing](https://ast-grep.github.io/guide/test-rule).

```sh
ast-grep run -p 'eval($A)' -l python src/              # try a pattern
ast-grep run -p 'eval($A)' -l python --debug-query=ast # show how the pattern is parsed
ast-grep scan -r rule.yml src/                          # run a rule file
```

Check the flags against `ast-grep --help` for the installed version. Quote patterns with single
quotes so the shell does not expand `$A`.

## Common mistakes

- **Invalid pattern code:** the pattern must parse as the target language; use a pattern object or
  `kind` when the snippet is ambiguous.
- **Lowercase placeholders:** `$name` is not a metavariable; use `$NAME`.
- **`kind` plus `pattern` to re-parse:** they are independent checks; use `context` and `selector`.
- **Unanchored `regex`:** it matches anywhere in the node's text; add `^` and `$` for exact matches.
- **`regex` alone:** pair it with `kind` or `pattern` so it runs on the intended node type.
- **Relations that stop early:** `inside` and `has` look only at the nearest neighbor unless
  `stopBy: end` is set.
- **`not` alone:** add a positive condition.
- **Sharing one `kind` across languages:** node names differ, so write one rule per language.
- **Unverified examples:** node names and parsing vary by language and ast-grep version, so test
  each rule on a matching and a nonmatching snippet.
