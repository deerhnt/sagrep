# Python correctness policy

## Goal

This project demonstrates Python-specific runtime and type-safety problems in
a CSV importer:

- mutable default state shared across calls;
- `eval` on imported values;
- a swallowed broad exception;
- an explicit `Any` annotation;
- `assert` used for external-input validation.

The fixture is executable-shaped rather than a syntax catalog. Each bad rule
can cause a user-visible result: stale rows, arbitrary expression evaluation,
invisible import failure, weakened typing, or validation removed under
optimized Python.

## Rules

| Rule ID | Route | Check |
| --- | --- | --- |
| `python-correctness-mutable-default` | Raw | Python function signature with `=[]` |
| `python-correctness-dynamic-eval` | Python AST | `eval(...)` |
| `python-correctness-silent-exception` | Python AST | `try/except Exception/pass` |
| `python-correctness-explicit-any` | Raw | `Any` outside an import statement |
| `python-correctness-assert-input-validation` | Python AST | `assert ...` |

AST rules avoid finding the same strings inside comments or literals. The Raw
rules are intentionally signature/token checks where the current policy is a
single concrete source form.

## Bad case

`bad_csv_importer.py` parses active product rows. A reused default list can leak
state, `eval` accepts more than an integer, the importer hides every failure,
and the public helper accepts an `Any` options value.

Run:

```sh
sagrep --config advanced-examples/quality/python-correctness/ --json
```

Expected: **5 findings in 1 file**, one per rule.

## Good case

The passing importer:

- copies or creates its pending list per call;
- parses with `int` and raises a contextual `ValueError`;
- declares a concrete `TypedDict`;
- validates the file explicitly;
- reads text with `encoding="utf-8"`.

Run:

```sh
sagrep --config advanced-examples/quality/python-correctness/passing.json --json
```

Expected: **0 findings**.

## Adoption

Prefer narrow exception and parser rules first. If `assert` is allowed inside a
test directory, restrict the rule to `src/` with `files`. Treat `Any` as a
migration budget rather than a permanent ban when an incremental type-checking
rollout must preserve existing code.