# YAML preparation pattern fixtures

These fixtures cover pipeline stages 1.1-3.2. Each file in `patterns/` represents
one input pattern. Shared component declarations and sources live in `common/`
and `sources/`. Tests copy them into temporary Common/Scan roots before discovery.
Repository fixtures are never modified during a test.

Run from `sagrep/`:

```text
python -m pytest tests/annotation/test_1_to_3_yaml_pattern_fixtures.py -q
python -m pytest tests/annotation/test_1_to_3_yaml_pattern_fixtures.py -q -k dynamic
```

| Stage | Pattern files / directories | Assertions |
| --- | --- | --- |
| 1.1 Discovery / parsing | `discovery/`, `ordinary_sequence` | Common/Scan ownership, nested roots, `.yml`/`.yaml`, generated-directory exclusion, repeated-root deduplication, empty documents, nested sequences, declaration marks. |
| 1.2 Route classification | `mixed_routes`, `dispatch_direct`, `dispatch_items` | Separate AST/Text/apply/dynamic outputs; ordered repeated directives; Common dispatch rejection. |
| 2.1 AST retention | `ordinary_ast` | Original scopes, nested rule data, metadata, occurrence conditions, and declaration location retained before conversion. |
| 2.2 Component association | `apply_id`, `apply_group`, `apply_list`, `apply_repeated` | Canonical component identity, component-only group selection, scope ownership, duplicate association suppression, unchanged component language. |
| 3.1 Text preparation | `string_literal`, `string_regex`, `string_combined`, `string_regex_first`, `string_omitted_files`, `string_empty_files` | Condition order, literal/regex expansion, real source matches, fallback versus explicit root selection. |
| 3.2 Dynamic preparation | `dynamic_options`, `dynamic_regex_flags`, `dynamic_lossless_value`, `dynamic_empty_targets`, `dynamic_multiple_languages` | Options, regex flags, decoded whitespace/comment-like values, empty target plans, target deduplication, directive/language identity. |
| Shared Base context | `base_inheritance`, `base_reset`, `base_override`, `dispatch_empty_scope` | Route-specific inheritance, reset, explicit overrides, extension composition, explicit empty scopes. |
| Validation | Remaining invalid pattern files | Source-aware errors; no partial registry updates with either an empty or existing registry. |

There are 24 valid and 23 invalid YAML patterns. A collection test checks that
every pattern file has a corresponding preparation case. Repeated-directive
fixtures are also tested with LF/CRLF and with/without a UTF-8 BOM; their origin
offsets must point to directive keys in the original bytes.

These tests cover preparation and real Text matching. Native AST execution,
Comment routing, dynamic matching, and final output have separate stage tests.
