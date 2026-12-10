# Tailwind CSS policy

## Goal

This project contains only Tailwind-specific policy:

1. HTML `class` values use a representative Tailwind utility allow-list.
2. An ordinary CSS or SCSS class with at least three common style declarations
   is reviewed as non-Tailwind density.
3. A passing SCSS fixture builds a realistic layout only with `@tailwind`
   directives and `@apply` utility tokens.

General conventions such as inline `style` and lowercase class names live in
the separate [Basic HTML and CSS policy](../css-policy/).

## Project layout

```text
.rules/
  tailwind-css.yml
source/
  bad/
    bad_checkout.html
    bad_checkout.css
    bad_checkout.scss
  good/
    good_checkout.html
    good_tailwind-utilities.scss
```

## HTML utility allow-list

Rule ID: `tailwind-css-html-class-allowlist`.

The bad HTML keeps the normal checkout layout and adds one custom token in four
independent locations:

```html
<header class="mb-6 checkout-heading">
<h1 class="text-2xl font-bold checkout-title">
<section class="rounded-xl custom-checkout-card bg-white shadow-sm p-6">
<button class="rounded custom-pay-button bg-blue-600 px-4 py-2 text-white">
```

The surrounding utility tokens are valid. The four bad tokens are
`checkout-heading`, `checkout-title`, `custom-checkout-card`, and
`custom-pay-button`. The rule reports the four complete `class` attributes.

The important contrast is:

```html
<section class="rounded-xl custom-checkout-card bg-white shadow-sm p-6">
```

BAD because the `class` value contains `custom-checkout-card`.

```html
<section class="rounded-xl bg-white shadow-sm p-6">
```

PASS because all class-list tokens are allowed.

The good HTML fixture is
[good_checkout.html](source/good/good_checkout.html). It uses the same checkout layout,
but every token in every `class` attribute is from the representative Tailwind
allow-list. The bad profile reports four `tailwind-css-html-class-allowlist`
findings; the good profile reports zero HTML findings.

The allow-list covers practical component families:

| Category | Examples |
| --- | --- |
| Layout | `flex`, `grid`, `items-center`, `justify-between`, `hidden` |
| Width/height | `w-full`, `h-auto`, `max-w-3xl` |
| Spacing | `mx-auto`, `p-6`, `px-4`, `space-y-4`, `gap-4` |
| Border | `border-t`, `rounded`, `rounded-xl` |
| Color | `bg-white`, `bg-blue-600`, `text-gray-500` |
| Typography | `text-sm`, `text-2xl`, `font-medium`, `font-bold` |
| Effects | `shadow`, `shadow-sm` |
| Variants | `hover:`, `focus:`, and responsive utility prefixes |

This is a representative policy, not a replacement for Tailwind's compiler.
Expand the allow-list when the project approves another utility family.

## Dense non-Tailwind CSS and SCSS

Rule IDs:

- `tailwind-css-dense-class`
- `tailwind-css-scss-dense-class`

The bad CSS is mostly representative utility-style classes such as `.bg-white`,
`.text-gray-500`, and `.p-6`. It has one semantic class with exactly three common
declarations:

```css
.legacy-card {
  background: white;
  font-size: 16px;
  margin: 0 auto;
}
```

The bad SCSS follows the same pattern and has one semantic class with four:

```scss
.account-summary {
  background-color: white;
  font-weight: 600;
  line-height: 1.5;
  padding: 1rem;
}
```

Three or more selected declarations in one ordinary class produce a warning.
The rule scope is the complete class block, and JSON `matched_text` shows the
selector plus its declarations.

Selected property families include:

- background and color;
- font family, size, weight, and line height;
- margin and padding;
- width and height;
- display and position;
- borders and border radius;
- flex/grid gap and grid columns.

Tailwind-like selector prefixes are excluded from this density check. A
selector beginning with `bg-`, `text-`, `font-`, `m-`, `p-`, `items-`,
`justify-`, and the other documented families is considered utility-style.
The surrounding utility-style CSS is intentionally retained in the fixture to
prove that the rule targets only the dense custom block.

## Passing `@apply` layout

The good fixture is
[good_tailwind-utilities.scss](source/good/good_tailwind-utilities.scss). It starts with
the standard Tailwind layers:

```scss
@tailwind base;
@tailwind components;
@tailwind utilities;
```

It then defines semantic layout classes with multiple utility tokens:

```scss
.checkout-page {
  @apply mx-auto min-h-screen max-w-3xl bg-gray-50 p-6;
}

.order-row {
  @apply flex items-center justify-between gap-4 py-2;
}

.checkout-button {
  @apply mt-6 w-full rounded bg-blue-600 px-4 py-3 font-medium text-white hover:bg-blue-700;
}
```

The file represents a realistic checkout component:

- centered page container;
- header and card spacing;
- order list and rows;
- total separator;
- primary action button;
- typography and color hierarchy;
- responsive page padding.

Every declaration is `@apply`. There are no ordinary `background`, `margin`,
`width`, `padding`, or `color` property declarations.

## Why semantic selectors still pass

The selectors `.checkout-page` and `.checkout-button` are semantic names, not
Tailwind utility names. They pass because the dense-style rule counts ordinary
CSS properties inside a block, and these blocks contain only `@apply`.

Do not change this into a “Tailwind prefix in every class name” rule for
`@apply`. The useful unit is the class's CSS declarations: utility composition
belongs in `@apply`, while arbitrary property bundles should be reviewed.

## Bad profile

Run:

```sh
sagrep --config advanced-examples/frontend/tailwind-css/ --json
```

Expected:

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

The findings are:

| Rule | Count |
| --- | ---: |
| `tailwind-css-html-class-allowlist` | 4 |
| `tailwind-css-dense-class` | 1 |
| `tailwind-css-scss-dense-class` | 1 |

Warning severity keeps the rollout non-blocking. Promote the rules to `error`
after the migration is complete.

## Passing profile

Run:

```sh
sagrep --config advanced-examples/frontend/tailwind-css/passing.json --json
```

Expected:

```json
{"result":"passed","fix_required":0,"summary":{"findings":0,"files":0}}
```

The utility-only SCSS is 40-50 lines, starts with the three Tailwind directives,
uses only `@apply`, and gives each semantic layout class at least two Tailwind
utilities.

## Adoption guidance

Keep Tailwind-specific configuration separate from base HTML/CSS conventions.
This allows teams to:

- require lowercase names without adopting Tailwind;
- enable the Tailwind allow-list in migrated component directories;
- measure dense non-utility CSS before enforcing an error;
- replace the representative allow-list with project-specific prefixes.

Always verify bad and good fixtures after changing the allow-list. A small
regex change can otherwise accept arbitrary custom classes or reject a newly
approved variant.
