# Java lifecycle policy

## Goal

This project models one Spring-style report exporter. Its policy focuses on
lifecycle ownership and runtime failure handling:

- collaborators are injected through fields;
- one service creates two executors;
- worker threads are blocked with `Thread.sleep`;
- `Optional.get()` can throw without a stated policy;
- errors are printed or discarded instead of logged;
- there is no clear single executor owner.

## Rules

| Rule ID | Policy |
| --- | --- |
| `java-lifecycle-field-injection` | disallow `@Autowired` on fields |
| `java-lifecycle-print-stack-trace` | require application logging instead of `printStackTrace()` |
| `java-lifecycle-thread-sleep` | disallow blocking worker threads |
| `java-lifecycle-optional-get` | require checked or explicit `Optional` extraction |
| `java-lifecycle-empty-catch` | disallow empty catch blocks |
| `java-lifecycle-single-executor-owner` | require exactly one executor creation in the service |

The executor rule uses `occurs: {ne: 1}`. It reports both executors in the bad
service. A zero-match profile would produce one locationless finding instead.
This demonstrates exactly-once ownership without treating every executor in a
large application as one global total.

## Bad case

`bad_report_exporter.java` duplicates export work across primary and backup
executors. It blocks both workers, uses unchecked `Optional` extraction, and
loses failures through `printStackTrace` and an empty catch.

Run:

```sh
sagrep --config advanced-examples/quality/java-lifecycle/ --json
```

Expected: **7 findings in 1 file**. The executor-owner rule contributes two;
each other rule contributes one.

## Good case

`good_report_exporter.java` uses constructor injection, owns one executor, uses
`orElseThrow` as an explicit failure policy, shuts the executor down, and
restores the interrupt flag after cancellation.

Run:

```sh
sagrep --config advanced-examples/quality/java-lifecycle/passing.json --json
```

Expected: **0 findings**.

## Adoption

Scope the exactly-once executor rule to one service owner. In application code,
prefer an injected or centrally managed executor rather than finding every
`Executors` call repository-wide. Constructor injection and optional extraction
rules can be applied separately if the lifecycle policy is rolled out first.