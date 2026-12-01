# skill-advisor

A modular, zero-dependency two-step skill router and compact catalog generator for coding agent CLIs.

Instead of letting dozens of global skills bloat your agent's system prompt on every turn, `skill-advisor` splits discovery into two lightweight steps:

1. **Step 1 — Gate**: A tiny routing rule triggers `skill-advisor` only on genuinely complex tasks (simple questions run directly).
2. **Step 2 — Advisor & Compact Catalog**: Reads a size-adaptive `references/catalog.md` grouped by complementary roles (`Process`, `Domain`, `Quality`), flags competing skills, asks you which pack to activate, and loads **only** the selected `SKILL.md` files.

---

## Features

- **Multi-CLI out of the box**: Built-in adapters for **Antigravity**, **Claude Code**, **OpenAI Codex CLI**, **Gemini CLI**, **Cursor**, and **Generic** (`~/.agents/skills`), plus custom JSON adapters.
- **Scales to any skill count (`0` to `200+`)**:
  - `0` skills: helpful empty-state catalog.
  - `1–10` skills: compact flat tagged list (140-char summaries).
  - `11–60` skills: grouped by `Process` / `Domain` / `Quality` (115-char summaries).
  - `61+` skills: grouped with tighter 95-char summaries so the catalog still fits in one `read_file`.
- **Active-only competing pairs**: Competing-skill notes appear in `catalog.md` only when at least two members of a group are actually installed.
- **Safe by default**: Never modifies existing skills' `disable-model-invocation` unless you pass `--disable-auto`, and never overwrites unmanaged rule files without `--force`.
- **Zero dependencies**: Pure Python `>= 3.10` standard library.

---

## Quickstart

### Option A: Install via `uv` or `pipx`
```bash
uv tool install git+https://github.com/<your-username>/skill-advisor.git
# or: pipx install git+https://github.com/<your-username>/skill-advisor.git

skill-advisor install --cli auto
```

### Option B: Clone and run `./install.sh`
```bash
git clone https://github.com/<your-username>/skill-advisor.git
cd skill-advisor
./install.sh --cli auto
```

### Option C: Install the standalone skill via `npx skills add`
```bash
npx skills add <your-username>/skill-advisor
```
> Note: `npx skills add` installs the standalone `skills/skill-advisor/SKILL.md`. To also install your CLI's Step 1 Gate and build `references/catalog.md`, run `skill-advisor install --cli auto`.

---

## Supported CLIs

| Adapter ID | CLI | Global Skills Dir | Step 1 Gate | Interactive Picker | `disable-model-invocation` |
|---|---|---|---|---|---|
| `antigravity` | Antigravity | `~/.gemini/config/skills` | `~/.gemini/config/rules/skill-gate.md` | `ask_question` | Yes |
| `claude-code` | Claude Code | `~/.claude/skills` | `~/.claude/rules/skill-gate.md` (or `--gate-mode marker` -> `~/.claude/CLAUDE.md`) | `AskUserQuestion` | Yes |
| `codex` | OpenAI Codex CLI | `~/.agents/skills` | Marker block in `~/.codex/AGENTS.md` | Numbered list | No |
| `gemini-cli` | Gemini CLI | `~/.gemini/skills` | Marker block in `~/.gemini/GEMINI.md` | Numbered list | No |
| `cursor` | Cursor | `~/.cursor/skills` | `~/.cursor/rules/skill-gate.mdc` | Numbered list | Yes |
| `generic` | Generic Agent Skills | `~/.agents/skills` | Marker block in `~/.agents/AGENTS.md` | Numbered list | No |

---

## CLI Commands

```bash
# Detect and list available CLI adapters
skill-advisor list-clis

# Install for auto-detected CLIs (or target claude-code / antigravity / all)
skill-advisor install --cli claude-code
skill-advisor install --cli antigravity --disable-auto

# Claude Code using a marker block inside ~/.claude/CLAUDE.md instead of rules/
skill-advisor install --cli claude-code --gate-mode marker

# Rebuild references/catalog.md after adding or removing skills
skill-advisor sync --cli auto

# Re-enable auto-invocation on specific skills, or restore all skills
skill-advisor enable brainstorming tdd --cli claude-code
skill-advisor restore --cli claude-code

# Check gate, catalog freshness, and malformed SKILL.md warnings
skill-advisor status --cli auto   # alias: doctor

# Cleanly remove skill-advisor (and restore auto-invocation flags)
skill-advisor uninstall --cli auto
```

All mutating commands support `--dry-run` to preview changes safely.

---

## Customization

### User Config (`~/.config/skill-advisor/config.json`)
Override skill roles, add custom competing pairs, ignore skills, include extra directories, or tune scaling thresholds:

```json
{
  "roles": {
    "my-custom-skill": "Quality"
  },
  "competing_pairs": [
    {
      "skills": ["my-reviewer", "code-review"],
      "note": "custom project review vs general code review"
    }
  ],
  "thresholds": {
    "small_max": 10,
    "large_min": 61
  },
  "extra_skills_dirs": ["~/work/shared-skills"],
  "ignore_skills": ["experimental-draft"]
}
```

You can also annotate any individual `SKILL.md` frontmatter with `role: Process | Domain | Quality` (or `metadata:\n  role: Quality`).

### Custom CLI Adapter
Drop a JSON file in `~/.config/skill-advisor/adapters/my-cli.json` (or pass `--adapter path/to/adapter.json`). See [CONTRIBUTING.md](CONTRIBUTING.md) for the schema.

---

## Development

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## License

[MIT](LICENSE)
