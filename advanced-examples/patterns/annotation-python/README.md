# Python file-sync, archive, and config annotations

## Goal

This project demonstrates **Comment Annotations** and **14 YAML `dispatch`
Annotations** using the default `.rules/` layout across a realistic Python
codebase (`requests`, `pathlib`, `zipfile`, `subprocess`, `tempfile`, `pickle`,
`yaml`, `hashlib`, `random`, `ssl`). Compliant and violating methods live in the
same modules without artificial `bad/` and `good/` directories.

## Project layout

```text
.rules/
  python-safety-components.yml    # reusable AST components (component: true)
source/
  .rules/
    dispatch.yml                  # 14 YAML dispatch rules across 3 module scopes
  sync/
    http_client.py                # Comment @apply, @require, @deny + YAML rules
    file_writer.py                # Comment @require, @fire, @todo + YAML count require
  archive/
    extractor.py                  # governed purely by YAML dispatch (5 rules)
  config/
    loader.py                     # governed purely by YAML dispatch (5 rules)
```

## Comment Annotations (method / file scope, 6 findings)

| File | Directive | Target | Behavior |
| --- | --- | --- | --- |
| `sync/http_client.py` | `@require(error)` | `timeout=` | Passes in `fetch_manifest`; fails in `download_blob` |
| `sync/http_client.py` | `@deny(error)` | `verify=False` | Flags disabled TLS verification in `download_blob` |
| `sync/http_client.py` | `@apply` | `py-no-broad-except` | Flags `except Exception: pass` via reusable AST component |
| `sync/file_writer.py` | `@require(error)` | `encoding=` | Passes in `write_text`; fails in `append_log` |
| `sync/file_writer.py` | `@fire(warning)` | `shutil.move` | Tracks remaining non-atomic move during `os.replace` migration |
| `sync/file_writer.py` | `@todo` | migration note | Emits an inline review reminder beside `shutil.move` |

## YAML Annotations (`source/.rules/dispatch.yml`, 14 rules)

| Scope | Directive | Target | Real-world risk |
| --- | --- | --- | --- |
| `./archive/extractor.py` | `apply` | `py-no-shell-true` | `subprocess(..., shell=True)` shell injection |
| `./archive/extractor.py` | `deny(error)` | `extractall(` | Unvalidated archive extraction (Zip Slip) |
| `./archive/extractor.py` | `fire(warning)` | `pickle.loads` | Unsafe binary deserialization |
| `./archive/extractor.py` | `deny(error)` | `/os\.system\s*\(/` | Unstructured shell execution |
| `./archive/extractor.py` | `fire(warning)` | `tempfile.mktemp` | Deprecated TOCTOU temp-path race |
| `./config/loader.py` | `apply` | `py-no-eval-exec` | `eval()` / `exec()` code injection |
| `./config/loader.py` | `deny(error)` | `/yaml\.load\s*\([^,)]+\)/` | Unsafe `yaml.load()` without explicit `Loader` |
| `./config/loader.py` | `deny(error)` | `/hashlib\.(?:md5\|sha1)\s*\(/` | Weak cryptographic hash algorithms |
| `./config/loader.py` | `fire(warning)` | `/random\.(?:choice\|randint\|random)\s*\(/` | Non-cryptographic PRNG (`secrets` recommended) |
| `./config/loader.py` | `deny(warning)` | `/os\.chmod\s*\([^,]+,\s*0o?777\s*\)/` | World-writable directory permissions |
| `./sync/*.py` | `require(error, <2)` | `encoding=` | Fewer than 2 `encoding=` usages across `sync/` |
| `./sync/*.py` | `deny(warning)` | `/http:\/\/(?!localhost)/` | Plaintext HTTP URL outside localhost |
| `./sync/*.py` | `fire(warning)` | `/logging\.(?:debug\|info\|warning)\s*\(\s*f["']/` | Eager f-string formatting in logger calls |
| `./sync/*.py` | `deny(error)` | `/ssl\._create_unverified_context/` | SSL certificate verification bypass |

## Running the scan

Comment + YAML Annotations:

```sh
sagrep --config advanced-examples/patterns/annotation-python/ --json
```

Expected: **20 findings in 4 files** (`12` errors, `8` warnings, exit status `1`).

YAML Annotations only (`--no-annotations` disables Comment Annotations):

```sh
sagrep --config advanced-examples/patterns/annotation-python/ --no-annotations --json
```

Expected: **14 findings in 4 files** (`8` errors, `6` warnings, exit status `1`).