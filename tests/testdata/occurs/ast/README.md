# Native AST Occurrence Fixtures

These are actual AST rule declarations, not Text rules converted at test time.
Executable samples explicitly declare `engine: ast`. Sagrep accepts this
route and removes the discriminator before native YAML output; omitting it
continues to select AST. Dispatch control documents do not declare `method`.
`tests/occurs/ast_support.py` copies their bytes unchanged into temporary Common
or Scan rule directories. Tests run the real native search and report pipeline.
`metadata.test_expected` holds the expected finding count used by structural
and language tests; it does not change rule behavior.

## YAML Inventory

| YAML | Behavior and expected counts |
| --- | --- |
| [rules/conditions.yml](rules/conditions.yml) | Twenty native call-pattern rules. Each has a fixed accepted-count truth table for 0–4. All six comparisons, zero/nonzero bounds, missing/null conditions, implicit/explicit AND, OR, contradictory and combined conditions. |
| [rules/structural.yml](rules/structural.yml) | Thirteen rules: pattern, kind, all, any, not, inside, multiline, cross-file, ignores, rejected positives, accepted zeros, clean misses, and absent targets. Together emit 29 findings across three files. |
| [rules/languages.yml](rules/languages.yml) | Twenty native rules across JavaScript, Python, Java, and PHP. Each language has accepted positives, accepted zeros, rejected positives, a range, and a clean miss. |
| [rules/components.yml](rules/components.yml) | Selected positive component emits 3 findings; selected zero emits 1; rejected and unselected components emit none. |
| [rules/apply.yml](rules/apply.yml) | Scan dispatch selects three component declarations for calls.js. |
| [rules/splitting.yml](rules/splitting.yml) | Two native string nodes contain three TOKEN pieces. Automatic/explicit splitting and native-node counting have independent conditions. Pure call patterns stay unsplit. |
| [rules/metadata.yml](rules/metadata.yml) | Five real native rules check explicit/null precedence, fallback, accepted zeros, and disabled-zero behavior. Preserve unrelated metadata through regeneration/reuse. |
| [rules/cli.yml](rules/cli.yml) | Four selectable rules for positive (2), accepted zero (1), rejected (0), and clean (0) reports. |
| `rules/invalid/*.yml` | Six complete native declarations with invalid occurrence bounds, empty comparisons, an invalid operator, and an unknown key. |

## Source Inventory

- `source/calls.js`: three emit calls, one other call, one string decoy, one comment decoy.
- `source/more.js`: two additional emit calls.
- `source/multiline.js`: one multiline emit call containing Unicode.
- `source/calls.py`, `source/calls.java`, `source/calls.php`: two real calls each,
  plus comment/string decoys that must not count as calls.
- `source/chunks.js`: two native string nodes containing three TOKEN pieces.

Condition-boundary tests also create 0–4 real call statements in a temporary
source file; permanent YAML remains byte-identical. Common and Scan runs are
separate. The condition truth-table metadata contains independent expectations,
not conditions inferred from output.

## Test Modules

| Module | Cases |
| --- | ---: |
| `test_ast_conditions.py` | 10 runs (each checks 20 conditions; 5 counts × 2 discovery scopes) |
| `test_ast_patterns.py` | 15 (13 isolated shapes plus 2 combined identity/order checks) |
| `test_ast_languages.py` | 20 |
| `test_ast_components.py` | 12 (4 components × YAML/Comment/unselected) |
| `test_ast_splitting.py` | 8 |
| `test_ast_metadata.py` | 10 |
| `test_ast_cli.py` | 16 |
| `test_ast_validation.py` | 12 |
| **Total AST-only test cases** | **103** |

`test_ast_route.py` adds two focused checks for explicit/implicit AST equivalence
and removal of `method` from generated native YAML.

From the `sagrep` directory:

```console
# Run all occurrence tests, including detailed cases and existing shared coverage.
python -m pytest tests/occurs -q -m "detailed or not detailed"

# Run the dedicated native condition matrix.
python -m pytest tests/occurs/test_ast_conditions.py -q -m "detailed or not detailed"

# Select all AST-related cases across the occurrence suite.
python -m pytest tests/occurs -q -k ast -m "detailed or not detailed"
```

All native integration tests require ast-grep on PATH. Existing shared
AST/Text tests remain in place.
