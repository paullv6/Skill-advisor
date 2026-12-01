---
name: skill-advisor
description: Step 2 skill router. Load only on a new complex task (skip for simple questions or ongoing follow-ups) to propose complementary skills by role before acting.
---

# Skill Advisor (Step 2)

Run this workflow when a new complex task arrives. Select the highest-signal skills without redundancy, then load only the skills confirmed by the user.

## 1. Read the catalog
- Read [`references/catalog.md`](references/catalog.md) in one call if it exists.
- If `references/catalog.md` is missing or stale, scan the active global skills directory and workspace `.agents/skills/` (or `.claude/skills/`) entries (`<name>/SKILL.md`) or prompt the user to run `skill-advisor sync`.

## 2. Select complementary roles
- Keep only **high-relevance** skills: 1 skill when sufficient, up to 4–5 max for multi-axis tasks.
- Pick at most **1 primary skill per role**:
  - **Process**: framing, specification, planning, debugging, research, delegation.
  - **Domain**: UI/UX, documents (PDF/DOCX/PPTX/XLSX), code graph, API/MCP, writing.
  - **Quality**: TDD, review/audit, minimalism, domain modeling, verification.
- Follow the **Competing Pairs** section in `references/catalog.md` when present: pick the single best fit and mention the alternative in 1 line if helpful.

## 3. Propose and wait for confirmation
- Present a concise summary with 1 line per selected skill (`**name**` — role — reason).
- Use your native multi-select question tool if available (or a numbered list in chat) with:
  1. `(Recommended) Recommended pack: <skill1> + <skill2>...` (or the single skill when 1 suffices)
  2. Each selected skill (and any noted alternative) individually
  3. `No skill (proceed directly)`

## 4. Load and execute
- After the user replies, read **only** the confirmed `SKILL.md` files, then apply them to the original request.

## Setup & Maintenance
- To install the Step 1 Gate for your CLI and keep `references/catalog.md` up to date, run:
  `skill-advisor install --cli auto` and `skill-advisor sync`
