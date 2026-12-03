# Annotation Language Fixtures

These fixtures exercise all 20 shared languages with real Tree-sitter parsers.
The test suite also copies the primary fixtures to every registered secondary
extension and parses each resulting source without syntax errors.

Each fixture contains one searchable `needle` after a Unicode character. Where
the language provides comments, one actual comment contains `@fire: needle`.
Marker-like strings remain data and must not create additional markers.

Extension-specific grammar fixtures share their canonical language identity.
Scope tests additionally build class/type and method sources to verify that
sibling declarations do not enter the selected scope.

Run from `sagrep` after installing its dependencies:

```console
python -m pytest tests/annotation/test_all_language_support.py -q -m "detailed or not detailed"
python -m pytest tests/annotation/test_all_language_support.py -q -k scope -m "detailed or not detailed"
python -m pytest tests/annotation/test_language_marker_detection.py -q -m "detailed or not detailed"
```

The tests cover aliases, every listed extension, comment delimiters, plain and
regex matching, Unicode byte positions, LF/CRLF, source-specific batch grouping,
and a normal Scan through preparation, matching, occurrence evaluation, and output.

Nested-comment regressions cover Scala, Rust, Swift, and Kotlin with LF/CRLF.
They verify one outer marker and unchanged byte, line, and column positions.

The marker-detection suite reuses representative C, CSS, Java, JavaScript, PHP,
Python, Rust, and TypeScript sources with supported comment forms. It checks
`@fire`, `@require`, `@deny`, and
`@apply`, separate and mixed directives, quoted marker text, and original byte
spans. Extracted dynamic rules search real code while ignoring annotation text.
Negative cases keep all four marker names inside strings and ordinary comments.
