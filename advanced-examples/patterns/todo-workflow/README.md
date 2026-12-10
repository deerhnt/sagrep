# Turn TODO comments into tracked work

## Goal

Unowned TODO comments become permanent background debt. This sample combines
two different Sagrep mechanisms:

1. a Raw rule requires an issue key after `TODO`;
2. a Comment `@todo` annotation records an explicit manual-review task.

They solve different problems:

| Form | Purpose |
| --- | --- |
| `TODO(PAY-123): ...` | Searchable implementation note linked to tracked work |
| `@todo: ...` | Sagrep message that appears in every configured scan |

## Rule: require a tracked issue

The Raw rule searches Python, JavaScript, and PHP:

```yaml
engine: raw
regex: '\bTODO(?!\([A-Z]+-\d+\))\s*:'
occurs:
  gte: 1
```

The negative lookahead rejects:

```text
TODO: Remove the fallback.
```

It accepts:

```text
TODO(PAY-123): Remove the fallback.
```

`occurs: {gte: 1}` reports each untracked marker accepted by the regex. The
rule does not verify that `PAY-123` exists in an external issue tracker. It
only enforces the stable handoff format.

## Message: keep manual review visible

Each bad source file also contains:

```text
@todo: Decide who owns the migration window.
```

The Comment Annotation emits one warning at the marker. Unlike the Raw rule,
it does not search source for a count. It is intentionally visible every time
the file is scanned until the team resolves and removes the annotation.

To focus on these messages, run:

```sh
sagrep --config advanced-examples/patterns/todo-workflow/ \
  --rule-filter='^@todo$' --json
```

## Bad run

```sh
sagrep --config advanced-examples/patterns/todo-workflow/ --json
```

The three language samples each have one untracked TODO and one `@todo`
message. Expected:

```json
{
  "result": "passed",
  "fix_required": 0,
  "warnings": 6,
  "summary": {
    "findings": 6,
    "files": 3
  }
}
```

Exit status is 0 because both routes use warnings. Change the Raw rule to
`error` when an untracked TODO must block CI. Keep `@todo` at warning when it is
an explicit human review request rather than an immediate failure.

## Passing run

All passing files use:

```text
TODO(PAY-123): Remove the fallback after the release record is updated.
```

They contain no `@todo` message:

```sh
sagrep --config advanced-examples/patterns/todo-workflow/passing.json --json
```

Expected:

```json
{"result":"passed","fix_required":0,"summary":{"findings":0,"files":0}}
```

## Operational workflow

A practical process is:

1. The developer writes an untracked TODO while implementing.
2. CI reports the missing ticket key.
3. The developer creates or links the issue and changes the marker to
   `TODO(PAY-123): ...`.
4. The Raw rule stops reporting, while the issue tracker owns the work.
5. If a decision truly needs review without a code change, use `@todo`.

Do not use `@todo` as a permanent substitute for issue tracking. It is useful
for a short-lived task that should remain visible in Sagrep reports.

## Cross-language notes

The regex is a raw text policy, so comment syntax is outside the rule:

| Language | Example |
| --- | --- |
| Python | `# TODO(PAY-123): ...` |
| JavaScript | `// TODO(PAY-123): ...` |
| PHP | `// TODO(PAY-123): ...` |

The same pattern can be extended for HTML comments, but use a clear project
scope so template documentation is not confused with executable work.
