"""Agent-optimized templates for Step 1 Gate and Step 2 SKILL.md."""

from __future__ import annotations

from pathlib import Path

from skill_advisor import ADVISOR_NAME
from skill_advisor.adapters import Adapter, expand_path, format_display_path

MANAGED_FILE_HEADER = "<!-- Managed by skill-advisor. Edit via skill-advisor or pass --force to overwrite. -->"
MARKER_START = "<!-- skill-advisor:start -->"
MARKER_END = "<!-- skill-advisor:end -->"


def _format_project_skill_paths(project_dirs: tuple[str, ...]) -> str:
    """Format project-local skill directories for agent instructions."""
    if not project_dirs:
        return "`.agents/skills/<name>/SKILL.md`"
    return " or ".join(f"`{d}/<name>/SKILL.md`" for d in project_dirs)


def render_gate_body(adapter: Adapter, home: Path | None = None) -> str:
    """Render the concise Step 1 routing gate instructions in English."""
    skills_root = format_display_path(expand_path(adapter.skills_dir, home=home), home=home)
    advisor_skill = f"{skills_root}/{ADVISOR_NAME}/SKILL.md"
    project_paths = _format_project_skill_paths(adapter.project_skills_dirs)

    return "\n".join(
        [
            "# Skill Gate (Step 1)",
            "",
            "Before acting on a user message, pick one path:",
            f"- **Explicit skill or slash command named**: read and follow `{advisor_skill.replace(ADVISOR_NAME, '<name>')}` or {project_paths} directly.",
            "- **Simple question, trivial edit, single command, or ongoing workflow**: answer directly.",
            f"- **New complex task** (feature, architecture, multi-file refactor, non-trivial bug, UI/design, audit/review, office docs PDF/DOCX/PPTX/XLSX, spec/plan, or ambiguous request): read `{advisor_skill}` before taking any other action.",
            "",
        ]
    )


def render_gate_file(adapter: Adapter, home: Path | None = None) -> str:
    """Render a standalone managed Step 1 gate file (including optional frontmatter)."""
    parts: list[str] = []
    if adapter.gate.frontmatter:
        parts.append(adapter.gate.frontmatter.rstrip("\n"))
        parts.append("")
    parts.append(MANAGED_FILE_HEADER)
    parts.append("")
    parts.append(render_gate_body(adapter, home=home).rstrip("\n"))
    parts.append("")
    return "\n".join(parts)


def render_gate_marker_block(adapter: Adapter, home: Path | None = None) -> str:
    """Render the idempotent Step 1 gate block wrapped in HTML comment markers."""
    return "\n".join(
        [
            MARKER_START,
            render_gate_body(adapter, home=home).rstrip("\n"),
            MARKER_END,
            "",
        ]
    )


def _render_ask_step(adapter: Adapter) -> list[str]:
    """Render Step 3 user confirmation instructions tailored to the CLI's UI tool."""
    lines = [
        "## 3. Propose and wait for confirmation",
        "- Present a concise summary with 1 line per selected skill (`**name**` — role — reason).",
    ]
    if adapter.ask_tool.name:
        hint = f" (`{adapter.ask_tool.multi_select_hint}`)" if adapter.ask_tool.multi_select_hint else ""
        lines.append(f"- Call `{adapter.ask_tool.name}`{hint} with these options:")
    else:
        lines.append("- Ask the user to reply with their choice using a numbered list:")

    lines.extend(
        [
            "  1. `(Recommended) Recommended pack: <skill1> + <skill2>...` (or the single skill when 1 suffices)",
            "  2. Each selected skill (and any noted alternative) individually",
            "  3. `No skill (proceed directly)`",
        ]
    )
    return lines


def render_skill_md(
    adapter: Adapter,
    home: Path | None = None,
    sync_command: str | None = None,
) -> str:
    """Render the CLI-tailored Step 2 `skill-advisor/SKILL.md`."""
    skills_root = format_display_path(expand_path(adapter.skills_dir, home=home), home=home)
    global_skill_tpl = f"{skills_root}/<name>/SKILL.md"
    project_paths = _format_project_skill_paths(adapter.project_skills_dirs)
    proj_dir_list = ", ".join(f"`{d}/`" for d in adapter.project_skills_dirs) or "`.agents/skills/`"
    maint_cmd = sync_command or f"skill-advisor sync --cli {adapter.id}"

    lines = [
        "---",
        f"name: {ADVISOR_NAME}",
        "description: Step 2 skill router. Load only on a new complex task (skip for simple questions or ongoing follow-ups) to propose complementary skills by role before acting.",
        "---",
        "",
        f"# Skill Advisor (Step 2 — {adapter.display_name})",
        "",
        "Run this workflow only when a new complex task arrives. Select the highest-signal skills without redundancy, then load only the skills confirmed by the user.",
        "",
        "## 1. Read the catalog",
        "- Read [`references/catalog.md`](references/catalog.md) in one call.",
        f"- If the current workspace has {proj_dir_list}, inspect `<name>/SKILL.md` entries to include project-local skills.",
        "",
        "## 2. Select complementary roles",
        "- Keep only **high-relevance** skills: 1 skill when sufficient, up to 4–5 max for multi-axis tasks.",
        "- Pick at most **1 primary skill per role**:",
        "  - **Process**: framing, specification, planning, debugging, research, delegation.",
        "  - **Domain**: UI/UX, documents (PDF/DOCX/PPTX/XLSX), code graph, API/MCP, writing.",
        "  - **Quality**: TDD, review/audit, minimalism, domain modeling, verification.",
        "- Follow the **Competing Pairs** section in `references/catalog.md` when present: pick the single best fit and mention the alternative in 1 line if helpful.",
        "",
        *_render_ask_step(adapter),
        "",
        "## 4. Load and execute",
        f"- After the user replies, read **only** the confirmed `SKILL.md` files ({global_skill_tpl} or {project_paths}), then apply them to the original request.",
        "",
        "## Maintenance",
        f"- After adding or removing skills in `{skills_root}/`, run:",
        f"  `{maint_cmd}`",
        "",
    ]
    return "\n".join(lines)


def render_generic_standalone_skill_md() -> str:
    """Render the standalone Agent Skills `SKILL.md` for `npx skills add` distribution."""
    lines = [
        "---",
        f"name: {ADVISOR_NAME}",
        "description: Step 2 skill router. Load only on a new complex task (skip for simple questions or ongoing follow-ups) to propose complementary skills by role before acting.",
        "---",
        "",
        "# Skill Advisor (Step 2)",
        "",
        "Run this workflow when a new complex task arrives. Select the highest-signal skills without redundancy, then load only the skills confirmed by the user.",
        "",
        "## 1. Read the catalog",
        "- Read [`references/catalog.md`](references/catalog.md) in one call if it exists.",
        "- If `references/catalog.md` is missing or stale, scan the active global skills directory and workspace `.agents/skills/` (or `.claude/skills/`) entries (`<name>/SKILL.md`) or prompt the user to run `skill-advisor sync`.",
        "",
        "## 2. Select complementary roles",
        "- Keep only **high-relevance** skills: 1 skill when sufficient, up to 4–5 max for multi-axis tasks.",
        "- Pick at most **1 primary skill per role**:",
        "  - **Process**: framing, specification, planning, debugging, research, delegation.",
        "  - **Domain**: UI/UX, documents (PDF/DOCX/PPTX/XLSX), code graph, API/MCP, writing.",
        "  - **Quality**: TDD, review/audit, minimalism, domain modeling, verification.",
        "- Follow the **Competing Pairs** section in `references/catalog.md` when present: pick the single best fit and mention the alternative in 1 line if helpful.",
        "",
        "## 3. Propose and wait for confirmation",
        "- Present a concise summary with 1 line per selected skill (`**name**` — role — reason).",
        "- Use your native multi-select question tool if available (or a numbered list in chat) with:",
        "  1. `(Recommended) Recommended pack: <skill1> + <skill2>...` (or the single skill when 1 suffices)",
        "  2. Each selected skill (and any noted alternative) individually",
        "  3. `No skill (proceed directly)`",
        "",
        "## 4. Load and execute",
        "- After the user replies, read **only** the confirmed `SKILL.md` files, then apply them to the original request.",
        "",
        "## Setup & Maintenance",
        "- To install the Step 1 Gate for your CLI and keep `references/catalog.md` up to date, run:",
        "  `skill-advisor install --cli auto` and `skill-advisor sync`",
        "",
    ]
    return "\n".join(lines)
