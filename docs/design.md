# Design: `skill-advisor` (Modular Multi-CLI Skill Router)

## 1. Purpose & Scope
`skill-advisor` enables any developer to route agent skills in two lightweight steps (Step 1 Gate -> Compact Catalog -> User Selection -> Targeted Load), regardless of:
- which agent CLI they use (**Antigravity** and **Claude Code** first-class, plus **Codex**, **Gemini CLI**, **Cursor**, **Generic**, and custom JSON adapters);
- how many skills they have installed (from `0` to `200+`).

**Non-goals:**
- Zero LLM calls to build or classify the catalog (100% local, deterministic, instant).
- Zero third-party Python runtime dependencies (Python 3.10+ stdlib only).
- Non-destructive defaults: never mutate existing skills or unmanaged user files without explicit consent.

## 2. Repository Architecture
- `src/skill_advisor/adapters/*.json`: declarative CLI profiles. Adding a new CLI requires one JSON file and zero Python changes.
- `src/skill_advisor/data/taxonomy.json`: default role keywords (`Process`, `Domain`, `Quality`), adaptive scaling thresholds, and known competing-skill groups.
- `src/skill_advisor/frontmatter.py`: YAML frontmatter parser and newline-preserving `disable-model-invocation` editor.
- `src/skill_advisor/adapters.py`: adapter loading, user overrides (`~/.config/skill-advisor/adapters/*.json`), and CLI auto-detection.
- `src/skill_advisor/catalog.py`: symlink-safe skill discovery, priority-ordered role classification, active-only competing pairs, and size-adaptive catalog rendering.
- `src/skill_advisor/templates.py`: CLI-specific rendering for Step 1 Gate and Step 2 `SKILL.md`, plus standalone generic `SKILL.md`.
- `src/skill_advisor/installer.py`: idempotent `install`, `sync`, `enable`, `restore`, `status`, and `uninstall` operations.
- `skills/skill-advisor/SKILL.md`: standard Agent Skills entry point for `npx skills add <your-username>/skill-advisor`.

## 3. Declarative Multi-CLI Adapters
Each JSON adapter specifies:
- `id` & `display_name`
- `detect_paths`: paths checked by `--cli auto`
- `skills_dir` & `project_skills_dirs`
- `gate`:
  - `mode: "file"`: dedicated managed file with `<!-- Managed by skill-advisor -->` (plus optional `frontmatter`, e.g. Cursor `.mdc`)
  - `mode: "marker_block"`: idempotent `<!-- skill-advisor:start --> ... <!-- skill-advisor:end -->` block inside `CLAUDE.md`, `AGENTS.md`, or `GEMINI.md`
  - optional `fallback_mode` & `fallback_path` when users pass `--gate-mode marker`
- `supports_disable_model_invocation`: whether the CLI respects `disable-model-invocation: true`
- `ask_tool`: native interactive selection tool (`ask_question`, `AskUserQuestion`, or `null` for numbered text fallback)

## 4. Dynamic Classification & Adaptive Scaling
1. **Priority order for roles**: user `config.json` override -> skill frontmatter (`role:` / `category:` / `metadata.role:`) -> weighted keyword matching (`taxonomy.json`) -> `Domain`.
2. **Active-only competing pairs**: a pair/group is rendered in `references/catalog.md` only when at least 2 of its members are actually installed.
3. **Adaptive catalog layout**:
   - `N = 0`: empty-state catalog explaining how to run `skill-advisor sync`.
   - `1 <= N <= 10`: flat tagged list (`- **name** [Role]: summary`, max 140 chars).
   - `11 <= N <= 60`: role-grouped sections (`## Process`, `## Domain`, `## Quality`), max 115 chars.
   - `N >= 61`: role-grouped sections with tighter 95-char summaries to keep a single-read budget even at 200+ skills.

## 5. Safe-by-Default Lifecycle
- `install` does **not** alter other skills' `disable-model-invocation` unless `--disable-auto` is explicitly passed. When `N > 10` on a CLI that supports it, it suggests running `--disable-auto`.
- `install` refuses to overwrite an unmanaged gate file unless `--force` is passed.
- `uninstall` removes only managed gate files or marker blocks, removes `skill-advisor`, and restores auto-invocation flags by default (unless `--keep-auto-flags` is passed).
