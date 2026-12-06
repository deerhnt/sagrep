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

A pattern is code that tree-sitter can parse. `$NAME` matches one node and `$$$NAME` matches zero or
more. Names use uppercase letters, digits, and `_` (`$invalid` and `$123` are invalid). Patterns
also match nested code, such as an argument inside another call.

```yaml
# Python: eval with exactly one argument
rule:
  pattern: eval($A)
```

Matches `eval(x)` and `eval(a + b)`. It does not match `eval()`, `eval(a, b)`, or `eval(x)` inside a
comment or string.

```yaml
# JavaScript: console.log with any number of arguments (including none)
rule:
  pattern: console.log($$$ARGS)
```

```yaml
# JavaScript: save() on any receiver with one argument
rule:
  pattern: $OBJ.save($ARG)
```

```yaml
# JavaScript: any method call on any object
rule:
  pattern: $OBJ.$METHOD($$$ARGS)
```

```yaml
# JavaScript: function declarations with any parameters and body
rule:
  pattern: function $FUNC($$$PARAMS) { $$$ }
```

```yaml
# JavaScript: if statements whose body is a block
rule:
  pattern: if ($COND) { $$$BODY }
```

```yaml
# JavaScript: var declarations with an initializer
rule:
  pattern: var $NAME = $VALUE
```

```yaml
# JavaScript: deep copy through JSON
rule:
  pattern: JSON.parse(JSON.stringify($A))
```

```yaml
# TypeScript: casts to any
rule:
  pattern: $EXPR as any
```

```yaml
# Python: comparison with None (prefer `is None`)
rule:
  pattern: $X == None
```

```yaml
# Python: subprocess call with shell=True and any other arguments
rule:
  pattern: subprocess.run($$$ARGS, shell=True)
```

A repeated name must match the same code each time:

```yaml
# Both operands are identical
rule:
  pattern: $A == $A
```

Matches `a == a` and `1 + 1 == 1 + 1`, not `a == b`. Names that start with `_` are not captured, so
repeating them does not force equality:

```yaml
# Any call with exactly one argument
rule:
  pattern: $_FUNC($_ARG)
```

`$$VAR` also captures unnamed nodes such as operators or keywords when that matters; see [core
concepts](https://ast-grep.github.io/advanced/core-concepts) for named versus unnamed nodes.

### Ambiguous snippets: pattern objects

Docs: [pattern object](https://ast-grep.github.io/guide/rule-config/atomic-rule#pattern-object).

A snippet without context can parse as a different node. In JavaScript, `$FIELD = $INIT` is an
assignment, not a class field. Give the parser context and name the node to match:

```yaml
rule:
  pattern:
    context: class A { $FIELD = $INIT }
    selector: field_definition
```

### Strictness

Docs: [strictness](https://ast-grep.github.io/guide/rule-config/atomic-rule#strictness), [match
algorithm](https://ast-grep.github.io/advanced/match-algorithm).

By default, unnamed nodes in the target code are skipped, so `function $A() {}` also matches
`async function`. Set `strictness: cst` to require every node to match:

```yaml
rule:
  pattern:
    context: function $A() {}
    strictness: cst
```

The levels from strictest to loosest are `cst`, `smart` (default), `ast`, `relaxed`, and
`signature`.

## `kind`

Docs: [atomic rule: kind](https://ast-grep.github.io/guide/rule-config/atomic-rule#kind), [ESQuery
style kind](https://ast-grep.github.io/reference/rule/esquery).

Use `kind` when a pattern is hard to write or the node type is the requirement.

```yaml
# JavaScript: every class property declaration
rule:
  kind: field_definition
```

```yaml
# JavaScript: every arrow function
rule:
  kind: arrow_function
```

```yaml
# Python: every class definition
rule:
  kind: class_definition
```

Several fields in one rule object must all match the same node, so `kind` plus `regex` selects nodes
of one type by their text (see the next section).

Frequently used node names:

| Language | Kinds |
| --- | --- |
| JavaScript / TypeScript | `call_expression`, `arrow_function`, `function_declaration`, `if_statement`, `for_statement`, `string`, `number`, `identifier`, `comment` |
| Python | `call`, `function_definition`, `class_definition`, `return_statement`, `string`, `integer`, `identifier`, `comment` |

`kind` and `pattern` in one rule do not change how the pattern is parsed; each is checked
independently against the same node. To change parsing, use a pattern object (see [the
FAQ](https://ast-grep.github.io/advanced/faq)). ast-grep v0.39.1 and later also accept ESQuery-style
selectors such as `kind: call_expression > identifier`.

## `regex`

Docs: [atomic rule: regex](https://ast-grep.github.io/guide/rule-config/atomic-rule#regex), [Rust
regex syntax](https://docs.rs/regex/latest/regex/).

`regex` tests the node's full text, including its children, with Rust regex syntax. A match anywhere
in the text is enough, so anchor with `^` and `$` to match the whole text. It has no look-around or
backreferences, and it is slower than `kind` or `pattern` because it cannot be indexed by node type,
so pair it with one of them. Write patterns in single-quoted YAML so backslashes stay literal.

```yaml
# Python: identifiers that start with tmp_
rule:
  kind: identifier
  regex: '^tmp_'
```

```yaml
# JavaScript: SCREAMING_SNAKE_CASE identifiers
rule:
  kind: identifier
  regex: '^[A-Z][A-Z0-9_]+$'
```

```yaml
# Comments that contain TODO, FIXME, or HACK as whole words, any case
rule:
  kind: comment
  regex: '(?i)\b(todo|fixme|hack)\b'
```

```yaml
# String literals that mention credentials, any case
rule:
  kind: string
  regex: '(?i)(password|secret|token)'
```

```yaml
# String literals containing an insecure URL
rule:
  kind: string
  regex: 'http://'
```

```yaml
# JavaScript: numeric literals with four or more digits (magic numbers)
rule:
  kind: number
  regex: '^\d{4,}$'
```

```yaml
# Python: identifiers that are not snake_case
rule:
  kind: identifier
  not:
    regex: '^[a-z_][a-z0-9_]*$'
```

```yaml
# JavaScript: functions that contain a SQL-looking string anywhere in their body
rule:
  kind: function_declaration
  has:
    kind: string
    regex: '(?i)^.\s*(select|insert|update|delete)\b'
    stopBy: end
```

Anchors change the meaning. For a node whose text is `my_eval_helper`, `regex: 'eval'` matches,
while `regex: '^eval$'` does not. Inline flags go at the start of the expression: `(?i)` ignores
case, `(?m)` makes `^` and `$` match at line boundaries, `(?s)` lets `.` match newlines, and `(?x)`
ignores whitespace in the expression. Without look-around, express "does not contain" with `not`
around a `regex` rule instead of a negative look-ahead.

## `constraints`

Docs: [rule config reference](https://ast-grep.github.io/reference/yaml).

`constraints` is a sibling of `rule`. It filters a variable captured by `pattern`; its keys omit the
`$`, and each value is itself a rule.

```yaml
# Python: calls to eval or exec, not to other functions
rule:
  pattern: $FUNC($$$ARGS)
constraints:
  FUNC:
    regex: '^(eval|exec)$'
```

```yaml
# JavaScript: only the console methods log, debug, and info
rule:
  pattern: console.$METHOD($$$ARGS)
constraints:
  METHOD:
    regex: '^(log|debug|info)$'
```

```yaml
# JavaScript: setTimeout with a delay of five or more digits
rule:
  pattern: setTimeout($CALLBACK, $MS)
constraints:
  MS:
    regex: '^\d{5,}$'
```

```yaml
# Python: eval on something other than a string literal
rule:
  pattern: eval($A)
constraints:
  A:
    not:
      kind: string
```

## Composite rules: `all`, `any`, `not`

Docs: [composite rule](https://ast-grep.github.io/guide/rule-config/composite-rule).

```yaml
# JavaScript: either console method
rule:
  any:
    - pattern: console.log($$$ARGS)
    - pattern: console.error($$$ARGS)
```

```yaml
# emit calls except the one that passes "skip"
rule:
  all:
    - pattern: emit($A)
    - not:
        pattern: emit("skip")
```

```yaml
# JavaScript: a named function or an arrow function that calls eval
rule:
  any:
    - kind: function_declaration
    - kind: arrow_function
  has:
    pattern: eval($A)
    stopBy: end
```

Always give `not` a positive partner such as `pattern` or `kind`; a rule that only excludes nodes
has nothing to select.

## Relational rules: `inside`, `has`, `follows`, `precedes`

Docs: [relational rule](https://ast-grep.github.io/guide/rule-config/relational-rule).

Relations look at the target node's surroundings. By default they check only the nearest neighbor
(the direct parent for `inside`, direct children for `has`). Add `stopBy: end` to search all
ancestors or descendants, or give `stopBy` a rule to stop at a boundary.

```yaml
# JavaScript: await inside a for loop
rule:
  pattern: await $EXPR
  inside:
    kind: for_statement
    stopBy: end
```

```yaml
# JavaScript: await inside a for loop of the same function
rule:
  pattern: await $EXPR
  inside:
    kind: for_statement
    stopBy:
      kind: function_declaration
```

```yaml
# JavaScript: console.log inside a catch clause
rule:
  pattern: console.log($$$ARGS)
  inside:
    kind: catch_clause
    stopBy: end
```

```yaml
# Python: functions that call eval anywhere in their body
rule:
  kind: function_definition
  has:
    pattern: eval($A)
    stopBy: end
```

```yaml
# Python: functions without any return statement
rule:
  kind: function_definition
  not:
    has:
      kind: return_statement
      stopBy: end
```

With `stopBy: end`, a `return` in a nested function also counts, so check the result on sample code.
Add `field` to match a child by its role instead of its type:

```yaml
# JavaScript: function declarations that have a block body
rule:
  kind: function_declaration
  has:
    kind: statement_block
    field: body
```

`follows` and `precedes` compare siblings:

```yaml
# JavaScript: a console.log directly after `let x = 10;`
rule:
  pattern: console.log($A)
  follows:
    pattern: let x = 10;
```

## `nthChild` and `range`

Docs: [atomic rule: nthChild](https://ast-grep.github.io/guide/rule-config/atomic-rule#nthchild).

`nthChild` selects by position among named siblings, counting from 1. It accepts a number, an `An+B`
formula such as `2n+1`, or an object with `position`, `reverse`, and `ofRule`.

```yaml
# JavaScript: the second number in an array literal
rule:
  kind: number
  nthChild: 2
```

```yaml
# JavaScript: the last number in an array literal
rule:
  kind: number
  nthChild:
    position: 1
    reverse: true
```

```yaml
# JavaScript: every odd-positioned number
rule:
  kind: number
  nthChild: 2n+1
```

`range` matches a node by its 0-based line and column span (start inclusive, end exclusive). It is
meant for integrating external tools and is rarely needed in hand-written rules.

## A complete rule

```yaml
id: eval-dynamic
language: Python
severity: error
message: Review eval on a non-literal value.
rule:
  pattern: eval($A)
constraints:
  A:
    not:
      kind: string
```

`eval(user_input)` is reported; `eval("1 + 1")` is not.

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
