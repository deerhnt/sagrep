# YAML Annotations

[Documentation](../README.md) / [Annotation guide](overview.md)

YAML Annotation declares lint requirements for selected source files. Choose it when source comments should stay unchanged, when one requirement covers several files, or when component selection belongs to project configuration. Dynamic values are literal/regex text within parsed source; `apply` selects AST rules. See [Annotation meanings and options](overview.md) for the shared syntax.

Follow the [sagrep installation guide](../getting-started.md#install). Commands using repository samples run from the **sagrep repository root**. If you edit a sample while following the change examples, use a copy and restore that copy's input between experiments.

For a quick example, run `sagrep --config=examples/basics/yaml/ --color`. The scan reports an error at the forbidden text `return 1` in the selected Python file.

```text
[Error] Annotation (@deny / yaml)
  Disallowed raw "return 1" was found in path "examples/basics/yaml/source/".
  at examples/basics/yaml/source/example.py:2:5
```

## Prepare the sample project

Use YAML to add lint requirements without changing the source. The runnable project is [annotation_yaml/scan](../../examples/annotations/yaml/scan/):

```text
scan/
  sag-config.json
  sgconfig.yml
  source/
    sample.txt
    calls.js
    .rules/
      dispatch.yml
      components.yml
```

Its `sag-config.json` selects `source`, keeps the rule environment beside the settings, and disables Comment processing so only YAML behavior is shown:

```json
{
  "env_path": ".",
  "scan_paths": ["source"],
  "no_annotations": true
}
```

`sgconfig.yml` contains `ruleDirs: [.gen]`. The dispatch belongs in `source/.rules/dispatch.yml`, a **Scan rule file** associated with `source`. Do not put `dispatch` in the top-level Common `.rules/` directory.

The native configuration is a separate file, not another document inside the dispatch YAML:

```yaml
ruleDirs: [.gen]
```

The settings enable source discovery; the dispatch says what each selected source should be checked for. `no_annotations: true` disables only Comment Annotation and does not turn off this YAML route.

## Understand each declaration

The complete sample dispatch is:

```yaml
base:
  language: JavaScript
  files: [./sample.txt]
---
dispatch:
  items:
    - fire: TOKEN
    - fire(warning): '/token/i'
    - require(info): MISSING
    - deny: TOKEN
---
dispatch:
  files: [./calls.js]
  apply: sample-emit
```

`base` supplies defaults to later documents in this physical YAML file. Here the relative dispatch paths start at `source`, the owning Scan root. The second dispatch replaces `files` and inherits the language. `items` keeps each directive explicit and makes repeated directives easy to read. It accepts one directive per item; do not mix `items` with direct directive keys in one dispatch.

Although named `sample.txt`, the input contains JavaScript:

```javascript
emit("TOKEN");
const label = "token";
// TOKEN in a comment is excluded from dynamics.
```

The declared language tells Annotation which grammar to use. YAML dynamic directives can explicitly parse a file whose extension differs from that language. `TOKEN` in the comment does not count; the ordinary string value does.

Run the project:

```console
$ sagrep --config=examples/annotations/yaml/scan/ --json=pretty
```

To see the same findings as a terminal report, run:

```console
$ sagrep --config=examples/annotations/yaml/scan/
```

The command exits `1` because `deny: TOKEN` produces an error. The full report shows the location of each reported match. The table below explains why the missing value has no finding in this run.

```text
Result: FAILED (1 error to fix, 4 warnings)

Summary: 5 findings in 2 files
  Error: 1 / Warning: 4 / Info: 0 / Hint: 0

---
[Warning] sample-emit
  Emit call selected by apply
  at examples/annotations/yaml/scan/source/calls.js:1:1

  1 | emit("selected by YAML apply");

[Warning] Annotation (@fire / yaml)
  Found raw "TOKEN" in path "examples/annotations/yaml/scan/source/".
  at examples/annotations/yaml/scan/source/sample.txt:1:7

  1 | emit("TOKEN");

[Warning] Annotation (@fire / yaml)
  Matched regex "token" in path "examples/annotations/yaml/scan/source/".
  at examples/annotations/yaml/scan/source/sample.txt:1:7

  1 | emit("TOKEN");

[Warning] Annotation (@fire / yaml)
  Matched regex "token" in path "examples/annotations/yaml/scan/source/".
  at examples/annotations/yaml/scan/source/sample.txt:2:16

  2 | const label = "token";

[Error] Annotation (@deny / yaml)
  Disallowed raw "TOKEN" was found in path "examples/annotations/yaml/scan/source/".
  at examples/annotations/yaml/scan/source/sample.txt:1:7

  1 | emit("TOKEN");


Completed.
```

The result has **five findings in two files**:

| Declaration | Reported finding |
| --- | --- |
| `fire: TOKEN` | One match in `sample.txt`. |
| `fire(warning): '/token/i'` | Two case-insensitive matches: `TOKEN` and `token`. |
| `require(info): MISSING` | The value is absent. Its origin is under `.rules` and is omitted. |
| `deny: TOKEN` | One error at the forbidden match in `sample.txt`. |
| `apply: sample-emit` | One AST component finding in `calls.js`. |

The AST component definition appears in [Apply components](overview.md#apply-components). Files generated under this sample's `.gen/` are executable AST rules; the authored dispatch remains the input you maintain.

Dynamic result messages identify the directory searched. A positive result can read `Found raw "TOKEN" in path "source/".` A regex result names the regex in the same way. A zero-match result also retains its configured directory scope; when several directories are configured, the message lists each distinct directory, such as `Required raw "MISSING" was not found in paths "src/a/", "src/b/".` The text report header identifies YAML dynamic results with `/ yaml`.

For your own dispatch, set `language` explicitly or inherit it from `base`. With no `files`, it inherits Base files, or selects the owning Scan root when there is no inherited scope. `files: []` selects that root and clears an inherited file scope. Counts aggregate over the selected files **per directive and language**. Message-only dispatch has no language requirement.

## Try two directives and change the input

For a smaller first experiment, replace the copied `dispatch.yml` with this complete document. Keep the project's existing settings and source files:

```yaml
dispatch:
  language: JavaScript
  files: [./sample.txt]
  items:
    - fire: TOKEN
    - require: MISSING
```

Run the same command against your copied project's configuration. This returns **one finding in one file**, the `TOKEN` match in `sample.txt`. The reusable component still exists in `components.yml`, but without `apply` it is not executed.

Try one change at a time:

| Change to the example | Result |
| --- | --- |
| Change `require: MISSING` to `require: TOKEN` | One finding in one file: fire still matches; the required value is present. |
| Remove `TOKEN` from the string in the source, leaving only its comment occurrence | Zero findings. Fire ignores the comment, and the missing-value origin is under `.rules`. |
| Change `fire: TOKEN` to `fire(warning): '/token/i'` | Two case-insensitive matches in one file. |

Missing-value findings use `location.kind: origin` when their declaration is outside `.rules`. Source matches use `location.kind: match`. See [Reports](../reports/output.md#locations-and-missing-values).

## Count across two selected files

Starting from the original source contents, add `source/second.txt`:

```javascript
const second = "TOKEN";
```

Use this dispatch in the copied project:

```yaml
dispatch:
  language: JavaScript
  files: [./sample.txt, ./second.txt]
  items:
    - fire(=2): TOKEN
    - require: MISSING
```

It returns two `TOKEN` matches in two files because the aggregate count is two. If the count condition is `=1`, it returns zero findings. The missing-value origin is under `.rules` in both cases.

## File scope, language, and declaration order

| Setting | Meaning |
| --- | --- |
| `language: JavaScript` | Parse selected sources with the JavaScript grammar, even for `.txt`. |
| `languages: [JavaScript, Python]` | Prepare each dynamic directive for each declared grammar; choose this only when the selected content is suitable for both. |
| `files: [./sample.txt]` | Search that file under this Scan rule's owning source root. |
| Omitted `files` | Inherit Base files, or search the owning root if no Base scope exists. |
| `files: []` | Clear inherited files and use the owning root. |
| Base `file_extensions` | Restrict candidates by extension; set via `base` only (or use extension globs in `files`). |

YAML dynamic directives use whole selected files, not Comment method scopes. Targets must be real files within configured source roots, are deduplicated in declaration order, and exclude generated output. An unknown explicit `language` fails even if no files match.

For repeated directives, prefer `items` with one directive per item. The direct form is also valid:

```yaml
dispatch:
  language: JavaScript
  files: [./sample.txt]
  fire: TOKEN
  require: MISSING
```

Both forms preserve declaration order. Do not mix direct keys and `items` in one dispatch. Use `---` to start another dispatch document. A `base` document applies only to later documents in the same physical file, and a later Base replaces the defaults snapshot rather than merging with the previous one.

YAML quoting protects YAML syntax; it does not force a literal slash pattern. For example, `fire: '/token/i'` still selects regex matching. To understand the different Comment quoting rule, read [shared dynamic syntax](overview.md#dynamic-directives).

## Select AST components and include messages

The original sample's `apply: sample-emit` selects the AST component in `components.yml`. The component is defined and explained in [Apply components](overview.md#apply-components). The selected rule retains its own language; a dynamic directive's text value does not become an AST pattern.

For a note that should appear without searching, use a message-only dispatch:

```yaml
dispatch:
  items:
    - info: Review this project's deployment checklist.
    - todo: Record the manual review result.
```

With a custom `rules_dir` outside `.rules`, this emits one info and one warning at the YAML declarations. It needs no `language` or target match and still requires a valid Scan project. Messages mixed with search/apply keep those directives' language requirements. See [message annotations](overview.md#output-a-message).

## Check common setup errors

- A dispatch belongs in a Scan rule file such as `source/.rules/dispatch.yml`, not the Common `.rules/` directory at the environment root.
- Each dispatch must be the sole top-level key of its YAML document. Use `---` between Base, dispatch, and ordinary rule documents.
- Search/apply needs a language declaration or inherited language; messages alone do not.
- Use `--rule-yml` to load selected YAML files and include their eligible annotations. Add `--rule-id=@fire` to select only `fire` directives from those files. See [rule and annotation selectors](../search/filtering.md#select-rules-and-annotations).
- Use `--verbose=2` to inspect selection and counts. `--no-annotations` does not disable YAML Annotation.

For a version with shared components in the Common rule directory, see the [YAML sample guide](../../examples/annotations/yaml/README.md). The dispatch itself remains in Scan scope.

For independently runnable examples of each directive, including explicit count conditions, message origins, and component selection by ID or filename group, see [Directive patterns](../../examples/annotations/yaml/README.md#directive-patterns).
