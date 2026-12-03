# Skills for AI Coding Assistants

The `skills/` directory contains instructions for AI coding assistants. Each skill has a `SKILL.md` entry point and supporting reference files. Give the assistant access to the skill directory and use the setup method supported by your assistant. The command examples assume sagrep is installed. See [Getting started](getting-started.md#install).

| Skill | When to use it |
| --- | --- |
| [sagrep](../skills/sagrep/SKILL.md) | Run a configured Scan or a one-off search, choose or troubleshoot project settings, and explain findings and exit status. |
| [sagrep-rule](../skills/sagrep-rule/SKILL.md) | Choose a rule or annotation for a requirement, set its scope and count conditions, and verify examples that should trigger a finding and examples that should stay clean. |

Example requests for an assistant:

- “Use the sagrep skill to scan this project and list the error findings with their file locations.”
- “Use the sagrep-rule skill to flag Python debug prints. Check that a real call matches and the same words in a comment do not.”
