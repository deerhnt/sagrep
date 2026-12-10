# Basic HTML and CSS policy

## Goal

This project demonstrates framework-independent style policy:

- reject HTML inline `style` attributes;
- require lowercase class tokens in HTML;
- require lowercase class selectors in CSS and SCSS.

It does not decide whether a class is Tailwind, BEM, CSS Modules, or another
system. See the separate [Tailwind CSS project](../tailwind-css/) for
Tailwind utility and `@apply` policy.

## Files

```text
.rules/
  css-policy.yml
source/
  bad/
    bad_checkout.html
    bad_checkout.css
    bad_checkout.scss
  good/
    good_checkout.html
    good_checkout.css
    good_checkout.scss
```

The example deliberately keeps one policy per project. A failure in this
project cannot be mistaken for a missing Tailwind allow-list or a dense
stylesheet.

## Rule 1: prohibit inline styles

Rule ID: `css-policy-no-inline-style`.

Bad:

```html
<section style="padding: 24px">
```

Good:

```html
<section class="rounded-xl bg-white shadow-sm p-6">
```

Inline styles bypass shared review, responsive variants, design tokens, and
central theme changes. The rule is a Raw rule so it still reports quoted
`style="..."` attributes in incomplete or templated markup.

The rule reports the complete attribute in JSON. It does not inspect or
validate the CSS value; any inline style is outside policy.

## Rule 2: lowercase HTML class tokens

Rule ID: `css-policy-lowercase-html-class`.

Bad:

```html
class="rounded-xl CheckoutPanel legacy-card bg-white"
```

Good:

```html
class="rounded-xl bg-white shadow-sm p-6"
```

The rule searches only inside `class` values. Element names, IDs, attributes,
and ordinary text are not class-name violations. A class token containing at
least one uppercase character produces one finding for the full attribute.

Use a lowercase convention that matches the styling system. This sample uses
Tailwind syntax because it already appears in the project, but this rule does
not itself classify Tailwind utilities.

## Rule 3: lowercase stylesheet selectors

Rule ID: `css-policy-lowercase-stylesheet-class`.

Bad:

```css
.CheckoutPanel { ... }
```

```scss
.CheckoutSummary { ... }
```

Good:

```css
.checkout-panel { ... }
```

```scss
.checkout-summary { ... }
```

The rule covers `.css` and `.scss` class selectors beginning at a line. It does
not reject uppercase text in declaration values, custom properties, element
selectors, IDs, or comments.

## Bad profile

The bad profile scans three files:

| File | Violation |
| --- | --- |
| `bad_checkout.html` | One inline `style`; `CheckoutPanel` in a class list |
| `bad_checkout.css` | `.CheckoutPanel` selector |
| `bad_checkout.scss` | `.CheckoutSummary` selector |

Run:

```sh
sagrep --config advanced-examples/frontend/css-policy/ --json
```

Expected:

```json
{
  "result": "passed",
  "fix_required": 0,
  "warnings": 4,
  "summary": {
    "findings": 4,
    "files": 3
  }
}
```

Warnings do not make the process fail. Change the rule severity to `error`
after existing code is migrated.

## Passing profile

The passing profile scans HTML, CSS, and SCSS. Together they demonstrate:

- no `style` attributes;
- lowercase HTML class tokens only;
- lowercase `.checkout-panel` / `.checkout-summary` selectors.

Run:

```sh
sagrep --config advanced-examples/frontend/css-policy/passing.json --json
```

Expected:

```json
{"result":"passed","fix_required":0,"summary":{"findings":0,"files":0}}
```

## Why the projects are separate

This project answers “Are basic HTML/CSS class conventions respected?”

The Tailwind project answers:

- Are HTML tokens representative Tailwind utilities?
- Does a non-Tailwind CSS/SCSS class own too many common declarations?
- Is the `@apply` example built from Tailwind tokens instead of ordinary
  property declarations?

Keeping those checks separate makes a report easier to understand and lets a
team adopt the basic naming policy before adopting a Tailwind-specific policy.

## Adoption guidance

Start with warnings in `css-policy.yml`. Add a rule to an existing scan only
after confirming that templating syntax, generated markup, and legacy UI paths
are in the intended scope.

When CSS convention differs by directory, use separate profiles or `files`
patterns. Do not weaken a lowercase rule into a broad “contains lowercase”
test; the useful behavior is a direct warning on the offending token or
selector.
