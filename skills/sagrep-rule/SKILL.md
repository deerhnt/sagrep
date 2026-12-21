---
name: sagrep-rule
description: >-
  Create and adjust sagrep AST rules, Raw rules, sagrep YAML extensions (base, languages,
  file_extensions, occurs, component, dispatch), and YAML or Comment Annotations, with matching and
  nonmatching validation.
---

# sagrep Rules, YAML Extensions, and Annotations

## Overview

Create, modify, and validate AST rules, Raw rules, `sagrep` YAML extensions, and YAML or Comment
Annotations.

## When to use

Use this skill when adding or changing what `sagrep` detects, sharing or scoping rules with `sagrep`
YAML extensions, wiring reusable AST components, or debugging a rule that misses intended matches or
reports unexpected ones. Preserve existing rule behavior and project settings unless their
adjustment is part of the request.

## Rule locations and YAML document types

Authored YAML lives in `.rules/*.yml` (never inside `sag-config.json` or generated `.gen/`):

- **Common rules (`<env_path>/.rules/`):** Shared across the project; relative `files` / `ignores`
  resolve from the `sgconfig.yml` directory. `dispatch` is invalid here.
- **Scan rules (`<scan_root>/.rules/`):** Scoped to `<scan_root>/`; relative `files` / `ignores`
  (such as `./app.py`) resolve from `<scan_root>/`, and omitted/`[]` `files` defaults to
  `<scan_root>/`. Required for `dispatch`.
- **`.rules/` exclusion:** `sagrep` excludes matches and report `origin` locations inside any
  `.rules/` directory before `occurs` counting and report aggregation. A YAML `require`
  missing-value origin or YAML message appears in reports only when `rules_dir` uses a non-`.rules`
  name (such as `.checks`).

Separate multiple YAML documents in one file with `---`. Each document has one shape:

1. **Rule document:** Ordinary AST (`engine: ast` or omitted, condition under `rule`), reusable AST
   component (`component: true`), or Raw (`engine: raw`, top-level `pattern`/`regex`). Declared
   `id` values must be globally unique across all selected rule files before ID filtering.
2. **`base` document:** Sole top-level `base` key setting file-local `language`/`languages`,
   `files`, or `file_extensions` defaults for later documents in the same file (replaced, not
   merged, by a later `base`).
3. **`dispatch` document:** Sole top-level `dispatch` key in a Scan rule file that selects AST
   components (`apply`) or declares YAML Annotations.

## Choose the route

| Need | Use | Read |
| --- | --- | --- |
| Match code structure (calls, AST nodes, metavariables) | Native AST rule under `rule` | [AST rules](references/rules-ast.md), [ast-grep rules](references/ast-grep-rules.md) |
| Match raw file text, including comments or non-code files | `engine: raw` with top-level `pattern` / `regex` | [Raw rules](references/rules-raw.md) |
| Share defaults, expand languages/extensions, count matches, or register components | `base`, `languages`, `file_extensions`, `occurs`, `component`, `dispatch` | [YAML extensions](references/yaml-extensions.md) |
| Declare syntax-aware text checks or `apply` outside source | YAML `dispatch` in a Scan rule file | [Annotations (YAML)](references/annotations.md#yaml-route) |
| Keep a syntax-scoped requirement beside code | Comment `@fire` / `@require` / `@deny` / `@apply` | [Annotations (Comment)](references/annotations.md#comment-route) |
| Emit a manual review note without searching | `doc` / `info` / `warning` / `todo` / `error` | [Annotations (Messages)](references/annotations.md#messages) |
| Suppress validation for a whole file from source code | Comment `@ignore all` / `@ignore rule-id1, rule-id2` | [Annotations (Ignore)](references/annotations.md#ignore) |
| Apply production patterns (`occurs` gates, size guards, regex idioms, per-module `dispatch`) | Copy-ready recipes and AST vs. Raw trade-offs | [Practical recipes](references/recipes.md) |

### Key differences across engines

- **AST (`rule`):** Structural syntax matching via `ast-grep` (`$A` single node, `$$$ARGS` sequence)
  and native AST regex. Scan splits multi-match regex AST nodes before `occurs` counting by default
  (`separate: true`).
- **Raw (`engine: raw`):** Raw text search; `language`, `languages`, and `component` are rejected
  (though `base.languages` is safely ignored). Top-level `regex` runs **both** a raw-literal search
  and a Python third-party `regex` search (supporting extended features: variable-length lookbehind,
  `\p{...}`, `\K`, `(?R)`, possessive quantifiers, and fuzzy `{i,d,s,e}`; see
  [Raw rules](references/rules-raw.md)), and both count toward `occurs`.
- **Dynamic Annotations (`fire`, `require`, `deny`):** Syntax-scoped Python `re` or literal raw
  search (comments and qualifying Python docstrings excluded; strings searched; `$A` has no special
  meaning). Use `(regex)` or `/pattern/flags` for regex, and write count options for **when to
  report** (for example `require(<2): TOKEN` reports when fewer than two matches exist).
- **`occurs` (AST and Raw rules):** One total per rule across all selected files, not per file.
  Write it as the condition that should produce a finding: `gt: 2` reports a violation from the
  third match, and `eq: 0` reports a missing required pattern.

### Minimal examples

Authored AST rule with `base` and `occurs` in `.rules/checks.yml`:

```yaml
base:
  languages: [JavaScript, Python]
  files: [src/]
  file_extensions: [js, py]
---
id: no-print
severity: warning
message: Replace debug output.
rule:
  pattern: print($A)
occurs:
  gte: 1
```

`print("hello")` in `src/app.py` or `src/app.js` matches (`no-print-py` / `no-print-js`);
`log("hello")` and a Python comment `# print("hello")` do not.

Source-adjacent Comment Annotation:

```python
class Job:
    def run(self):
        # @require: validate
        print("work")
```

With Comment processing enabled in Scan, this reports an `error` origin at the marker because
`validate` is absent inside `run`; a call in another method does not satisfy `run`'s scope.

## Author and verify

1. Inspect existing `.rules/` files, declared IDs, `sag-config.json`, and `sgconfig.yml` (`ruleDirs`
   must match the generated `.gen` path).
2. Choose the route above and read its reference before combining syntax or moving a pattern across
   AST, Raw, and Annotation engines. Prototype an AST pattern with
   `sagrep --ast --pattern='print($A)' FILE --json` before saving it as a rule. For ast-grep rule
   recipes (`pattern`, `kind`, `regex`, relational rules), see [ast-grep
   rules](references/ast-grep-rules.md).
3. Write minimal conditions with clear `id`, `severity` (`error`, `warning`, `info`, `hint`), and
   `message`. Preserve unrelated rules and never edit `.gen/` directly.
4. Run a real Scan (requiring `sagrep` and `ast-grep` on `PATH` or at `ast_grep_bin_path`) without
   `--no-rules-generation` so `.gen/` regenerates, and inspect exit status, JSON stdout, and stderr
   separately.
5. Verify both a matching input (`bad` profile) and a nonmatching input (`passing` profile), plus
   any scope, `file_extensions`, `occurs` (including zero-match `location: null` and allowed
   positive counts for ratchets/windows such as `gt: 2` passing with 2 matches), quoting, or
   `apply` behavior.

Zero findings can mean no selected files, no match, an excluded `.rules/` origin, a file-level
`@ignore` comment, or a rejected `occurs` count. `--dry-run` does not validate native AST matching. Error findings exit `1`
(`result: "failed"`); warning/info/hint-only or empty reports exit `0` (`result: "passed"`);
execution errors also exit `1` with details on stderr; invalid CLI arguments exit `2`.

To trace rule selection, scope, and match counts with `--verbose=2`, see [Debug rules and
annotations](references/debug.md).
