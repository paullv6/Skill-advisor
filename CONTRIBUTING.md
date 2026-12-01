# Contributing to `skill-advisor`

Thank you for contributing! Everything in `skill-advisor` uses Python `>= 3.10` standard library only.

## Adding a New CLI Adapter

You can add support for a new coding agent CLI with a single JSON file in `src/skill_advisor/adapters/<id>.json` (or locally in `~/.config/skill-advisor/adapters/<id>.json` for testing):

```json
{
  "id": "my-cli",
  "display_name": "My CLI",
  "detect_paths": ["~/.my-cli"],
  "skills_dir": "~/.my-cli/skills",
  "project_skills_dirs": [".my-cli/skills", ".agents/skills"],
  "gate": {
    "mode": "marker_block",
    "path": "~/.my-cli/AGENTS.md"
  },
  "supports_disable_model_invocation": false,
  "ask_tool": {
    "name": null
  }
}
```

### Fields
- `gate.mode`: `"file"` (creates a dedicated rule file with `<!-- Managed by skill-advisor -->`) or `"marker_block"` (injects an idempotent `<!-- skill-advisor:start --> ... <!-- skill-advisor:end -->` block into an existing instructions file).
- `gate.frontmatter` *(optional)*: YAML frontmatter prepended before the managed header when `mode` is `"file"` (used by Cursor `.mdc` rules).
- `gate.fallback_mode` / `gate.fallback_path` *(optional)*: target used when a user passes `--gate-mode marker`.
- `ask_tool.name`: exact interactive multi-select tool name for that CLI (e.g., `"AskUserQuestion"` or `"ask_question"`), or `null` to instruct the agent to use a numbered text list.

## Running Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 -m compileall -q src tests
```
