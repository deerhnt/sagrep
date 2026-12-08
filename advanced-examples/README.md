# Practical sagrep projects

These projects are larger, narrative examples for advanced sagrep usage.
Each directory is a self-contained project with:

- a bad input and a passing profile;
- authored rules under `.rules/`;
- a detailed explanation of the rule design;
- commands that produce the documented OK/NG behavior; and
- an automated test in `tests/test_public_site_examples.py`.

| Project | Demonstrated feature |
| --- | --- |
| [size-guard](size-guard/) | AST span limits for Python, JavaScript, and PHP classes and methods |
| [required-comments](required-comments/) | Required file-level comments with aggregate `occurs: {eq: 0}` checks |
| [css-policy](css-policy/) | Inline style prohibition and lowercase HTML/stylesheet class naming |
| [tailwind-css](tailwind-css/) | Tailwind HTML allow-list, dense non-utility styles, and `@apply` layout example |
| [frontend-quality](frontend-quality/) | React/TSX, test-suite, and CSS/SCSS quality checks for one order screen |
| [python-correctness](python-correctness/) | Runtime and type-safety checks in a CSV importer |
| [java-lifecycle](java-lifecycle/) | Spring-style service injection, failure, and executor lifecycle checks |
| [annotation-python](annotation-python/) | Python file-sync and archive library using Comment (`@require`/`@deny`/`@fire`/`@apply`/`@todo`) and YAML `dispatch` annotations |
| [occurs-works](occurs-works/) | Copy-ready `occurs` gates for Python, TypeScript/React, PHP, and SCSS (ratchets, singletons, required hooks, windows) |
| [todo-workflow](todo-workflow/) | Ticketed TODO text rules combined with `@todo` review messages |

Run a bad example:

```sh
sagrep --config advanced-examples/size-guard/ --json
```

Run its passing profile:

```sh
sagrep --config advanced-examples/size-guard/passing.json --json
```

The sample directories are intentionally separate from the package's basic
examples. They demonstrate production-like patterns in runnable projects.

