"""Idempotent installer, catalog sync, flag management, status, and uninstaller."""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from skill_advisor import ADVISOR_NAME
from skill_advisor.adapters import Adapter, expand_path
from skill_advisor.catalog import (
    SkillEntry,
    SkillWarning,
    discover_skills,
    filter_active_pairs,
    load_taxonomy,
    render_catalog,
)
from skill_advisor.frontmatter import set_disable_auto
from skill_advisor.templates import (
    MANAGED_FILE_HEADER,
    MARKER_END,
    MARKER_START,
    render_gate_file,
    render_gate_marker_block,
    render_skill_md,
)

_MARKER_BLOCK_RE = re.compile(
    re.escape(MARKER_START) + r".*?" + re.escape(MARKER_END) + r"\r?\n?",
    re.DOTALL,
)


@dataclass
class ActionReport:
    """Summary of an install, sync, enable, restore, or uninstall action."""

    cli_id: str
    display_name: str
    skills_dir: Path
    gate_path: Path
    gate_mode: str
    total_skills: int = 0
    modified_skills: int = 0
    gate_changed: bool = False
    skill_changed: bool = False
    catalog_changed: bool = False
    warnings: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass
class StatusReport:
    """Diagnostic status of a `skill-advisor` installation for a given CLI."""

    cli_id: str
    display_name: str
    skills_dir: Path
    gate_path: Path
    gate_mode: str
    gate_installed: bool
    skill_installed: bool
    catalog_exists: bool
    catalog_fresh: bool
    total_skills: int
    disabled_auto_count: int
    enabled_auto_count: int
    supports_disable_auto: bool
    warnings: list[SkillWarning] = field(default_factory=list)


def _write_if_changed(path: Path, content: str, dry_run: bool = False) -> bool:
    """Write UTF-8 text to `path` only when it differs from existing content."""
    if path.is_file() and path.read_text(encoding="utf-8") == content:
        return False
    if not dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return True


def _validate_markers(text: str, gate_path: Path) -> tuple[bool, bool]:
    """Return (has_start, has_end) and raise ValueError on corrupted half-markers."""
    has_start = MARKER_START in text
    has_end = MARKER_END in text
    if has_start != has_end:
        raise ValueError(
            f"Corrupted skill-advisor marker in {gate_path}: found only one of "
            f"{MARKER_START!r} / {MARKER_END!r}. Remove the partial marker and retry."
        )
    return has_start, has_end


def install_gate(
    adapter: Adapter,
    home: Path | None = None,
    force: bool = False,
    dry_run: bool = False,
) -> bool:
    """Install or update the Step 1 Gate idempotently. Returns True if changed."""
    gate_path = expand_path(adapter.gate.path, home=home)

    if adapter.gate.mode == "file":
        if gate_path.is_file():
            existing = gate_path.read_text(encoding="utf-8")
            if MANAGED_FILE_HEADER not in existing and not force:
                raise FileExistsError(
                    f"Refusing to overwrite unmanaged file {gate_path}. "
                    "Pass --force to overwrite or --gate-mode marker to append safely."
                )
        content = render_gate_file(adapter, home=home)
        return _write_if_changed(gate_path, content, dry_run=dry_run)

    block = render_gate_marker_block(adapter, home=home)
    if not gate_path.is_file():
        return _write_if_changed(gate_path, block, dry_run=dry_run)

    existing = gate_path.read_text(encoding="utf-8")
    has_start, _ = _validate_markers(existing, gate_path)
    if has_start:
        updated = _MARKER_BLOCK_RE.sub(lambda _: block, existing, count=1)
    else:
        sep = "" if existing == "" else ("\n" if existing.endswith("\n") else "\n\n")
        updated = f"{existing}{sep}{block}"
    return _write_if_changed(gate_path, updated, dry_run=dry_run)


def uninstall_gate(
    adapter: Adapter,
    home: Path | None = None,
    dry_run: bool = False,
) -> bool:
    """Remove a managed Step 1 Gate file or marker block cleanly."""
    gate_path = expand_path(adapter.gate.path, home=home)
    if not gate_path.is_file():
        return False

    existing = gate_path.read_text(encoding="utf-8")
    if adapter.gate.mode == "file":
        if MANAGED_FILE_HEADER not in existing:
            return False
        if not dry_run:
            gate_path.unlink()
        return True

    has_start, _ = _validate_markers(existing, gate_path)
    if not has_start:
        return False
    stripped = _MARKER_BLOCK_RE.sub("", existing, count=1).rstrip()
    if not stripped:
        if not dry_run:
            gate_path.unlink()
    else:
        if not dry_run:
            gate_path.write_text(f"{stripped}\n", encoding="utf-8")
    return True


def _apply_auto_flag(
    skills: list[SkillEntry],
    disable: bool,
    dry_run: bool = False,
) -> int:
    """Toggle `disable-model-invocation: true` across discovered skills."""
    modified = 0
    for skill in skills:
        if set_disable_auto(skill.path, disable=disable, dry_run=dry_run):
            modified += 1
    return modified


def _build_and_write_catalog(
    adapter: Adapter,
    home: Path | None = None,
    dry_run: bool = False,
) -> tuple[list[SkillEntry], list[SkillWarning], bool]:
    """Discover skills, render `references/catalog.md`, and write if changed."""
    skills_dir = expand_path(adapter.skills_dir, home=home)
    config = load_taxonomy(skills_dir=skills_dir, home=home)
    skills, warnings = discover_skills([skills_dir], config, home=home)
    active_pairs = filter_active_pairs({s.name for s in skills}, config.competing_pairs)
    catalog_text = render_catalog(skills, active_pairs, config)
    catalog_path = skills_dir / ADVISOR_NAME / "references" / "catalog.md"
    changed = _write_if_changed(catalog_path, catalog_text, dry_run=dry_run)
    return skills, warnings, changed


def install_cli(
    adapter: Adapter,
    disable_auto: bool = False,
    force: bool = False,
    dry_run: bool = False,
    home: Path | None = None,
) -> ActionReport:
    """Install or update gate, `skill-advisor/SKILL.md`, and `references/catalog.md`."""
    skills_dir = expand_path(adapter.skills_dir, home=home)
    gate_path = expand_path(adapter.gate.path, home=home)
    report = ActionReport(
        cli_id=adapter.id,
        display_name=adapter.display_name,
        skills_dir=skills_dir,
        gate_path=gate_path,
        gate_mode=adapter.gate.mode,
    )

    report.gate_changed = install_gate(adapter, home=home, force=force, dry_run=dry_run)

    skill_md_path = skills_dir / ADVISOR_NAME / "SKILL.md"
    report.skill_changed = _write_if_changed(
        skill_md_path,
        render_skill_md(adapter, home=home),
        dry_run=dry_run,
    )

    config = load_taxonomy(skills_dir=skills_dir, home=home)
    skills, warnings = discover_skills([skills_dir], config, home=home)
    if disable_auto:
        if adapter.supports_disable_model_invocation:
            report.modified_skills = _apply_auto_flag(skills, disable=True, dry_run=dry_run)
            if report.modified_skills and not dry_run:
                skills, warnings = discover_skills([skills_dir], config, home=home)
        else:
            report.warnings.append(
                f"{adapter.display_name} does not support disable-model-invocation; leaving existing skills untouched."
            )

    active_pairs = filter_active_pairs({s.name for s in skills}, config.competing_pairs)
    catalog_text = render_catalog(skills, active_pairs, config)
    catalog_path = skills_dir / ADVISOR_NAME / "references" / "catalog.md"
    report.catalog_changed = _write_if_changed(catalog_path, catalog_text, dry_run=dry_run)
    report.total_skills = len(skills)

    for warn in warnings:
        report.warnings.append(f"Skipped {warn.path}: {warn.reason}")

    small_max = config.thresholds.get("small_max", 10)
    if not disable_auto and adapter.supports_disable_model_invocation and len(skills) > small_max:
        report.notes.append(
            f"Tip: {len(skills)} skills detected. Run 'skill-advisor sync --cli {adapter.id} --disable-auto' "
            "to keep only skill-advisor auto-invoked and reduce context load."
        )
    return report


def sync_cli(
    adapter: Adapter,
    disable_auto: bool = False,
    dry_run: bool = False,
    home: Path | None = None,
) -> ActionReport:
    """Rebuild `references/catalog.md` (and optionally disable auto-invocation on other skills)."""
    skills_dir = expand_path(adapter.skills_dir, home=home)
    gate_path = expand_path(adapter.gate.path, home=home)
    report = ActionReport(
        cli_id=adapter.id,
        display_name=adapter.display_name,
        skills_dir=skills_dir,
        gate_path=gate_path,
        gate_mode=adapter.gate.mode,
    )

    config = load_taxonomy(skills_dir=skills_dir, home=home)
    skills, warnings = discover_skills([skills_dir], config, home=home)
    if disable_auto:
        if adapter.supports_disable_model_invocation:
            report.modified_skills = _apply_auto_flag(skills, disable=True, dry_run=dry_run)
            if report.modified_skills and not dry_run:
                skills, warnings = discover_skills([skills_dir], config, home=home)
        else:
            report.warnings.append(
                f"{adapter.display_name} does not support disable-model-invocation; skipping --disable-auto."
            )

    active_pairs = filter_active_pairs({s.name for s in skills}, config.competing_pairs)
    catalog_text = render_catalog(skills, active_pairs, config)
    catalog_path = skills_dir / ADVISOR_NAME / "references" / "catalog.md"
    report.catalog_changed = _write_if_changed(catalog_path, catalog_text, dry_run=dry_run)
    report.total_skills = len(skills)
    for warn in warnings:
        report.warnings.append(f"Skipped {warn.path}: {warn.reason}")
    return report


def enable_skills(
    adapter: Adapter,
    skill_names: list[str],
    dry_run: bool = False,
    home: Path | None = None,
) -> ActionReport:
    """Re-enable model auto-invocation on named skills and refresh the catalog."""
    skills_dir = expand_path(adapter.skills_dir, home=home)
    gate_path = expand_path(adapter.gate.path, home=home)
    report = ActionReport(
        cli_id=adapter.id,
        display_name=adapter.display_name,
        skills_dir=skills_dir,
        gate_path=gate_path,
        gate_mode=adapter.gate.mode,
    )

    for name in skill_names:
        if name == ADVISOR_NAME:
            continue
        skill_md = skills_dir / name / "SKILL.md"
        if not skill_md.is_file():
            raise FileNotFoundError(f"Skill not found: {skill_md}")
        if set_disable_auto(skill_md, disable=False, dry_run=dry_run):
            report.modified_skills += 1

    skills, warnings, report.catalog_changed = _build_and_write_catalog(
        adapter,
        home=home,
        dry_run=dry_run,
    )
    report.total_skills = len(skills)
    for warn in warnings:
        report.warnings.append(f"Skipped {warn.path}: {warn.reason}")
    return report


def restore_all(
    adapter: Adapter,
    dry_run: bool = False,
    home: Path | None = None,
) -> ActionReport:
    """Remove `disable-model-invocation` from all discovered global skills."""
    skills_dir = expand_path(adapter.skills_dir, home=home)
    gate_path = expand_path(adapter.gate.path, home=home)
    report = ActionReport(
        cli_id=adapter.id,
        display_name=adapter.display_name,
        skills_dir=skills_dir,
        gate_path=gate_path,
        gate_mode=adapter.gate.mode,
    )

    config = load_taxonomy(skills_dir=skills_dir, home=home)
    skills, warnings = discover_skills([skills_dir], config, home=home)
    report.modified_skills = _apply_auto_flag(skills, disable=False, dry_run=dry_run)
    _, _, report.catalog_changed = _build_and_write_catalog(adapter, home=home, dry_run=dry_run)
    report.total_skills = len(skills)
    for warn in warnings:
        report.warnings.append(f"Skipped {warn.path}: {warn.reason}")
    return report


def get_status(adapter: Adapter, home: Path | None = None) -> StatusReport:
    """Inspect current installation health and catalog freshness for a CLI."""
    skills_dir = expand_path(adapter.skills_dir, home=home)
    gate_path = expand_path(adapter.gate.path, home=home)

    gate_installed = False
    if gate_path.is_file():
        text = gate_path.read_text(encoding="utf-8")
        if adapter.gate.mode == "file":
            gate_installed = MANAGED_FILE_HEADER in text
        else:
            gate_installed = MARKER_START in text and MARKER_END in text

    advisor_dir = skills_dir / ADVISOR_NAME
    skill_installed = (advisor_dir / "SKILL.md").is_file()
    catalog_path = advisor_dir / "references" / "catalog.md"
    catalog_exists = catalog_path.is_file()

    config = load_taxonomy(skills_dir=skills_dir, home=home)
    skills, warnings = discover_skills([skills_dir], config, home=home)
    active_pairs = filter_active_pairs({s.name for s in skills}, config.competing_pairs)
    expected_catalog = render_catalog(skills, active_pairs, config)
    catalog_fresh = catalog_exists and catalog_path.read_text(encoding="utf-8") == expected_catalog

    disabled_count = sum(1 for s in skills if s.disable_auto)
    enabled_count = len(skills) - disabled_count

    return StatusReport(
        cli_id=adapter.id,
        display_name=adapter.display_name,
        skills_dir=skills_dir,
        gate_path=gate_path,
        gate_mode=adapter.gate.mode,
        gate_installed=gate_installed,
        skill_installed=skill_installed,
        catalog_exists=catalog_exists,
        catalog_fresh=catalog_fresh,
        total_skills=len(skills),
        disabled_auto_count=disabled_count,
        enabled_auto_count=enabled_count,
        supports_disable_auto=adapter.supports_disable_model_invocation,
        warnings=warnings,
    )


def uninstall_cli(
    adapter: Adapter,
    restore_auto: bool = True,
    dry_run: bool = False,
    home: Path | None = None,
) -> ActionReport:
    """Uninstall gate and `skill-advisor`, restoring auto-invocation flags by default."""
    skills_dir = expand_path(adapter.skills_dir, home=home)
    gate_path = expand_path(adapter.gate.path, home=home)
    report = ActionReport(
        cli_id=adapter.id,
        display_name=adapter.display_name,
        skills_dir=skills_dir,
        gate_path=gate_path,
        gate_mode=adapter.gate.mode,
    )

    config = load_taxonomy(skills_dir=skills_dir, home=home)
    skills, warnings = discover_skills([skills_dir], config, home=home)
    report.total_skills = len(skills)
    if restore_auto:
        report.modified_skills = _apply_auto_flag(skills, disable=False, dry_run=dry_run)

    advisor_dir = skills_dir / ADVISOR_NAME
    if advisor_dir.exists():
        report.skill_changed = True
        if not dry_run:
            shutil.rmtree(advisor_dir)

    report.gate_changed = uninstall_gate(adapter, home=home, dry_run=dry_run)
    for warn in warnings:
        report.warnings.append(f"Skipped {warn.path}: {warn.reason}")
    return report
