# Require ownership comments

## Goal

Teams sometimes need a minimum ownership comment on source files that cannot
be inferred reliably from code. This project demonstrates a simple convention:

```text
# Owner: team-name
// Owner: team-name
```

PHP keeps the comment immediately after `<?php`. Python and JavaScript keep it
at the top of the file, before imports or declarations.

The pattern is deliberately narrow. It does not claim that one generic comment
replaces module docs, design docs, or code ownership systems. It works best for
small generated areas, regulated modules, or onboarding paths where an explicit
team label has operational value.

## Rule shape

Each language has an `engine: raw` rule. The regex represents the required
comment and `occurs: {eq: 0}` reports only when the pattern is absent.

```yaml
id: required-comments-python-owner
engine: raw
severity: error
files: ['source/**/*.py']
regex: '^(?:#![^\r\n]*\r?\n)?\s*#\s*Owner:\s*\S+'
occurs:
  eq: 0
```

This means:

1. Search the selected Python files.
2. Count top-level owner comments.
3. If the count is zero, emit one error with a null location.
4. If one or more owner comments exist, retain zero findings.

Use `occurs: {eq: 0}` for required patterns. Reversing the condition is a
common mistake: `gte: 1` reports matches, while the missing-comment policy
needs a report only when the count is zero.

## Bad profile

`source/bad/` has the same billing service in Python, JavaScript, and PHP, but no
owner comment.

Run:

```sh
sagrep --config advanced-examples/patterns/required-comments/ --json
```

Expected summary:

```json
{
  "result": "failed",
  "fix_required": 3,
  "summary": {
    "findings": 3,
    "files": 0,
    "by_severity": {
      "error": 3,
      "warning": 0,
      "info": 0,
      "hint": 0
    }
  }
}
```

`files` is 0 because an absent-pattern finding has no match location. The scan
still exits 1 because the findings have error severity. The missing condition
is aggregate across selected files, so this sample uses one source file per
language and treats the profile as a project-wide required header check.

## Passing profile

`source/good/` adds the owner comment:

```php
<?php
// Owner: payments-team
```

Run:

```sh
sagrep --config advanced-examples/patterns/required-comments/passing.json --json
```

Expected report:

```json
{"result":"passed","fix_required":0,"summary":{"findings":0,"files":0}}
```

## Per-file requirements

`occurs` counts all selected matches for a rule. It does not independently
evaluate every file. For a larger repository:

- use one scan profile per bounded component;
- use source-local rule files with narrow `files` lists;
- or use scoped Comment/YAML `@require` directives when the requirement belongs
  to an individual declaration.

Do not silently assume `occurs: {eq: 0}` is a per-file check.

## Maintenance advice

Keep the required token machine-checkable and allow a small, stable syntax:

```text
# Owner: team-name
# Owner: team@example.test
```

If comments are free-form, normalize whitespace carefully and avoid requiring
names that frequently change. For repository ownership, prefer an established
CODEOWNERS-style mechanism when it already satisfies the need.
