# Annotation Path Settings

These JSON files share the same native configuration and component environment.
Each path is relative to this settings directory.

| File | Purpose |
| --- | --- |
| [yaml.json](yaml.json) | Evaluate YAML dispatch against the target tree. |
| [comment.json](comment.json) | Discover Comment Annotations under `comment-source`. |
| [comment-space.json](comment-space.json) | Scan `comment-source/space dir/`, which contains the marked `café[1].js` and the unmarked `decoy.js`. |

See the [sample overview](../README.md) for commands and expected counts.
