# skill-advisor

**Stop loading 50+ `SKILL.md` files on every prompt.** `skill-advisor` routes your coding agent's skills in two lightweight steps—cutting prompt bloat, preventing conflicting skill rules, and working across **any CLI** and **any number of skills (`0` to `200+`)**.

![Works with Claude Code](https://img.shields.io/badge/Claude_Code-supported-3FB950?style=flat-square)
![Works with Antigravity](https://img.shields.io/badge/Antigravity-supported-3FB950?style=flat-square)
![Works with Cursor](https://img.shields.io/badge/Cursor-supported-58A6FF?style=flat-square)
![Works with Codex](https://img.shields.io/badge/OpenAI_Codex-supported-58A6FF?style=flat-square)
![Works with Gemini CLI](https://img.shields.io/badge/Gemini_CLI-supported-58A6FF?style=flat-square)
![Agent Skills SKILL.md](https://img.shields.io/badge/Agent_Skills-SKILL.md-BC8CFF?style=flat-square)
![Python 3.10+ Zero Dependencies](https://img.shields.io/badge/Python-3.10%2B_Zero_Deps-blue?style=flat-square)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=flat-square)](LICENSE)

---

## Install in 1 Line

Auto-detects your installed agent CLI(s), installs the Step 1 Gate, generates a tailored Step 2 `SKILL.md`, and builds your compact `references/catalog.md`:

```bash
curl -fsSL https://raw.githubusercontent.com/paullv6/Skill-advisor/main/install.sh | bash -s -- --cli auto
```

Or install via **`vercel-labs/skills`** / **`uv`** / **`pipx`**:

```bash
# Standard Agent Skills manager (installs standalone skills/skill-advisor/SKILL.md)
npx skills add paullv6/Skill-advisor

# Or install the CLI tool globally with uv / pipx
uv tool install git+https://github.com/paullv6/Skill-advisor.git && skill-advisor install --cli auto
```

> **Tip for 10+ skills:** Add `--disable-auto` (on CLIs that support `disable-model-invocation`, such as **Claude Code**, **Antigravity**, and **Cursor**) so only `skill-advisor` stays auto-invoked and every other skill is loaded on demand.

---

## See It in Action

![skill-advisor Before vs After demo](assets/demo.gif)

---

## Real Example: Before vs After

### Prompt 1 — Simple question (no overhead)
> *"What does `git rebase --onto` do?"*

- **Without `skill-advisor`**: Dozens of skill descriptions stay loaded in context (`pdf`, `docx`, `frontend-design`, `tdd`, `brainstorming`, etc.).
- **With `skill-advisor`**: The Step 1 Gate sees a simple question and **answers directly**—zero catalog reads, zero extra turns.

### Prompt 2 — Complex task
> *"Add OAuth2 PKCE login and role-based access control to our FastAPI service."*

<details>
<summary><b>Before (without skill-advisor):</b> bloated context + competing skills collide</summary>

- Every turn pays for all installed skill descriptions (`~14,000` tokens with 88 skills).
- Overlapping skills fire together with contradictory rules:
  - `brainstorming` + `grill-me` both try to lead discovery.
  - `tdd` + `test-driven-development` prescribe conflicting test loops.
  - `code-review` + `ponytail-review` duplicate review checklists.

</details>

<details open>
<summary><b>After (with skill-advisor):</b> exact agent output on Claude Code / Antigravity</summary>

1. **Step 1 Gate** triggers `skill-advisor/SKILL.md`, which reads `references/catalog.md` in one call.
2. **Exact agent response**:
   ```text
   Here are the highest-signal skills for adding OAuth2 PKCE + RBAC:

   - **brainstorming** — Process — frame auth flows, token lifecycle, and RBAC edge cases before coding (skipping `grill-me`).
   - **fastapi-auth** — Domain — FastAPI OAuth2 PKCE, JWT verification, and dependency guards.
   - **tdd** — Quality — test-first RBAC route protection (skipping `test-driven-development`).

   Which skills would you like to activate?
   1. (Recommended) Recommended pack: brainstorming + fastapi-auth + tdd
   2. brainstorming (Process)
   3. fastapi-auth (Domain)
   4. tdd (Quality)
   5. No skill (proceed directly)
   ```
3. You pick option `1` -> the agent loads **only those 3 `SKILL.md` files** and starts executing immediately.

</details>

---

## Supported Tools & CLIs

Works out of the box with every major `SKILL.md` / Agent Skills runtime, plus custom JSON adapters:

| CLI / Tool | Adapter ID | Global Skills Directory | Step 1 Gate Location | Native Picker | `disable-model-invocation` |
|---|---|---|---|---|---|
| **Claude Code** | `claude-code` | `~/.claude/skills` | `~/.claude/rules/skill-gate.md` *(or `--gate-mode marker` -> `~/.claude/CLAUDE.md`)* | `AskUserQuestion` | Yes |
| **Antigravity** | `antigravity` | `~/.gemini/config/skills` | `~/.gemini/config/rules/skill-gate.md` | `ask_question` | Yes |
| **Cursor** | `cursor` | `~/.cursor/skills` | `~/.cursor/rules/skill-gate.mdc` | Numbered list | Yes |
| **OpenAI Codex CLI** | `codex` | `~/.agents/skills` | Marker block in `~/.codex/AGENTS.md` | Numbered list | No |
| **Gemini CLI** | `gemini-cli` | `~/.gemini/skills` | Marker block in `~/.gemini/GEMINI.md` | Numbered list | No |
| **Generic (`SKILL.md`)** | `generic` | `~/.agents/skills` | Marker block in `~/.agents/AGENTS.md` | Numbered list | No |

---

## Adapts to Any Skill Count (`0` to `200+`)

No hardcoded skill lists. Every catalog is built dynamically from what you actually have installed:

| Installed Skills | Catalog Layout | Summary Budget | Competing Pairs Section |
|---|---|---|---|
| **`0`** | Empty-state helper with `sync` hint | — | Hidden |
| **`1 – 10`** | Flat tagged list (`- **name** [Role]: ...`) | 140 chars | Shown only if ≥ 2 members installed |
| **`11 – 60`** | Grouped by `Process` / `Domain` / `Quality` | 115 chars | Shown only if ≥ 2 members installed |
| **`61+`** | Grouped by role with tight summaries | 95 chars | Shown only if ≥ 2 members installed |

---

## CLI Commands

```bash
# Inspect detected CLIs and adapter paths
skill-advisor list-clis

# Install or update for a specific CLI (safe: leaves other skills untouched by default)
skill-advisor install --cli claude-code
skill-advisor install --cli claude-code --disable-auto
skill-advisor install --cli claude-code --gate-mode marker

# Rebuild references/catalog.md after adding or removing skills
skill-advisor sync --cli auto

# Keep specific skills always auto-invoked, or restore all skills
skill-advisor enable brainstorming tdd --cli claude-code
skill-advisor restore --cli claude-code

# Check gate status, catalog freshness, and malformed SKILL.md warnings
skill-advisor status --cli auto   # alias: doctor

# Remove gate + skill-advisor cleanly (restores auto-invocation flags by default)
skill-advisor uninstall --cli auto
```

All mutating commands support `--dry-run` to preview changes safely.

---

## Customization

### Per-User Config (`~/.config/skill-advisor/config.json`)
Override role classifications, add custom competing pairs, ignore drafts, include extra directories, or tune scaling thresholds:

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

You can also set `role: Process | Domain | Quality` (or `metadata:\n  role: Quality`) directly inside any skill's YAML frontmatter.

### Custom CLI Adapter
Add any new agent CLI with one JSON file in `~/.config/skill-advisor/adapters/my-cli.json` (or pass `--adapter path/to/adapter.json`). See [CONTRIBUTING.md](CONTRIBUTING.md) for the schema.

---

## Development

```bash
git clone https://github.com/paullv6/Skill-advisor.git
cd Skill-advisor
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## License

[MIT](LICENSE)
