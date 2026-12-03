# Annotation Inheritance

From the `sagrep` project directory with ast-grep installed:

```console
sagrep --config examples/annotations/inheritance/ --json
```

The project reports 10 findings (eight warnings and two hints) in four files and exits 0. Its
[Scan rules](source/.rules/) demonstrate Base inheritance, dispatch context,
and component selection; [shared components](.rules/shared_components.yml)
provide reusable AST checks. [YAML Annotation guide](../../../docs/annotations/yaml.md)
