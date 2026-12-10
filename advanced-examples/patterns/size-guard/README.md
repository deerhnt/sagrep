# Guard long methods and fat controllers

## Goal

Large declarations hide several reasons to change in one place. This sample
adds early warning limits before a controller becomes difficult to review.
The same policy is shown for Python, JavaScript, and PHP.

The rule is intentionally a warning, not an automatic correctness claim.
A framework adapter, generated file, or complex state machine can legitimately
exceed a line limit. The rule gives teams a repeatable review signal and should
not be used as a substitute for naming and responsibility review.

## What the rules detect

The `.rules/python.yml`, `.rules/javascript.yml`, and `.rules/php.yml` files
define two AST rules each. Rule IDs use language suffixes:

- `size-guard-long-method-py`, `size-guard-fat-controller-py`
- `size-guard-long-method-js`, `size-guard-fat-controller-js`
- `size-guard-long-method-php`, `size-guard-fat-controller-php`

| Language | Method threshold | Class threshold |
| --- | --- | --- |
| Python | 12 physical lines | 28 physical lines |
| JavaScript | 12 physical lines | 28 physical lines |
| PHP | 12 physical lines | 28 physical lines |

The method rule first selects a method-shaped syntax node. Python also requires
the function to be inside a class. The class rule selects the complete class
node. A native AST `regex` then checks the node's source span:

```yaml
regex: '(?:[^\r\n]*(?:\r?\n)){11,}'
```

The repeated group counts line breaks. Eleven or more breaks mean at least 12
physical lines. The same idea uses 27 breaks for a 28-line class.

This is more reliable than searching the rendered text because comments and
strings are not mistaken for standalone methods. It is also format-independent:
indentation and language syntax can differ without changing the policy.

## Bad case

`source/bad/` contains `FatOrderController` in all three languages. Its
`create` method owns validation, inventory reservation, totals, tax, payment,
persistence, events, and email. The class also accumulates helper methods.

```python
class FatOrderController:
    def create(self, request):
        customer = request["customer"]
        items = request["items"]
        address = request["address"]
        # validation, charging, persistence, events, email...
        return order
```

Run:

```sh
sagrep --config advanced-examples/patterns/size-guard/ --json
```

Expected summary:

```json
{
  "result": "passed",
  "warnings": 6,
  "fix_required": 0,
  "summary": {
    "findings": 6,
    "files": 3
  }
}
```

The six findings are one long method and one fat class per language. Warning
severity means the scan completes with exit status 0.

## Good case

`source/good/` separates transport coordination from the application use case.
The controller delegates. The use case contains short validation and persistence
steps. The sample is deliberately small; production code could introduce more
services without increasing controller size.

```python
class OrderController:
    def create(self, request):
        return self.create_order.execute(request)
```

Run:

```sh
sagrep --config advanced-examples/patterns/size-guard/passing.json --json
```

Expected:

```json
{"summary":{"findings":0,"files":0}}
```

The full report also contains `result: passed` and zero counts for every
severity.

## How to tune the threshold

Choose thresholds from review friction, not an abstract ideal:

1. Start in warning mode and inspect real findings.
2. Exclude generated code with `files` or `ignores` when needed.
3. Set a threshold high enough that normal framework declarations are accepted.
4. Lower it only when teams can state the refactoring outcome they expect.

Do not delete a warning merely because it is inconvenient. Prefer splitting by
use case, moving validation to a domain object, and keeping controllers limited
to input/output adaptation.

## Practical next rule

After line limits stabilize, add independent rules for excessive parameters,
deep nesting, or service collaborators. These signals are easier to act on
than a single broad “complex code” rule.

