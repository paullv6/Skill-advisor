"""Dynamic skill discovery, classification, active competing pairs, and adaptive catalog rendering."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

from skill_advisor import ADVISOR_NAME
from skill_advisor.adapters import expand_path, resolve_home
from skill_advisor.frontmatter import (
    extract_field,
    extract_nested_field,
    has_disable_auto,
    parse_frontmatter,
)


@dataclass(frozen=True)
class SkillEntry:
    """Discovered skill metadata."""

    name: str
    description: str
    role: str
    path: Path
    disable_auto: bool


@dataclass(frozen=True)
class SkillWarning:
    """Non-fatal warning emitted while scanning a skill directory."""

    path: Path
    reason: str


@dataclass
class TaxonomyConfig:
    """Merged classification taxonomy, scaling thresholds, and user overrides."""

    roles: list[str]
    default_role: str
    thresholds: dict[str, int]
    summary_lengths: dict[str, int]
    keywords: dict[str, list[str]]
    competing_pairs: list[dict[str, object]]
    role_overrides: dict[str, str] = field(default_factory=dict)
    extra_skills_dirs: list[str] = field(default_factory=list)
    ignore_skills: set[str] = field(default_factory=set)


def _load_bundled_taxonomy() -> dict[str, object]:
    """Load built-in taxonomy JSON from package data."""
    try:
        data_file = resources.files("skill_advisor").joinpath("data", "taxonomy.json")
        return json.loads(data_file.read_text(encoding="utf-8"))
    except Exception:
        fallback = Path(__file__).parent / "data" / "taxonomy.json"
        return json.loads(fallback.read_text(encoding="utf-8"))


def _merge_user_config(config: TaxonomyConfig, cfg_path: Path) -> None:
    """Merge optional user `config.json` into `config`."""
    if not cfg_path.is_file():
        return
    try:
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {cfg_path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ValueError(f"Config {cfg_path} must be a JSON object")

    valid_roles = {r.lower(): r for r in config.roles}

    roles_map = raw.get("roles")
    if isinstance(roles_map, dict):
        for skill_name, role_val in roles_map.items():
            matched = valid_roles.get(str(role_val).strip().lower())
            if matched:
                config.role_overrides[str(skill_name)] = matched

    extra_pairs = raw.get("competing_pairs")
    if isinstance(extra_pairs, list):
        for item in extra_pairs:
            if isinstance(item, dict) and isinstance(item.get("skills"), list) and item.get("note"):
                config.competing_pairs.append(
                    {"skills": [str(s) for s in item["skills"]], "note": str(item["note"])}
                )

    thresholds = raw.get("thresholds")
    if isinstance(thresholds, dict):
        for key in ("small_max", "large_min"):
            if isinstance(thresholds.get(key), int):
                config.thresholds[key] = thresholds[key]

    summary_lengths = raw.get("summary_lengths")
    if isinstance(summary_lengths, dict):
        for key in ("small", "medium", "large"):
            if isinstance(summary_lengths.get(key), int):
                config.summary_lengths[key] = summary_lengths[key]

    extra_dirs = raw.get("extra_skills_dirs")
    if isinstance(extra_dirs, list):
        config.extra_skills_dirs.extend(str(d) for d in extra_dirs)

    ignore = raw.get("ignore_skills")
    if isinstance(ignore, list):
        config.ignore_skills.update(str(s) for s in ignore)


def load_taxonomy(
    skills_dir: Path | None = None,
    home: Path | None = None,
) -> TaxonomyConfig:
    """Load default taxonomy and overlay user/skill-dir config overrides."""
    raw = _load_bundled_taxonomy()
    config = TaxonomyConfig(
        roles=list(raw["roles"]),  # type: ignore[arg-type]
        default_role=str(raw["default_role"]),
        thresholds={k: int(v) for k, v in raw["thresholds"].items()},  # type: ignore[union-attr]
        summary_lengths={k: int(v) for k, v in raw["summary_lengths"].items()},  # type: ignore[union-attr]
        keywords={k: list(v) for k, v in raw["keywords"].items()},  # type: ignore[union-attr]
        competing_pairs=list(raw["competing_pairs"]),  # type: ignore[arg-type]
    )

    effective_home = resolve_home(home)
    _merge_user_config(config, effective_home / ".config" / ADVISOR_NAME / "config.json")
    if skills_dir is not None:
        _merge_user_config(config, skills_dir / ADVISOR_NAME / "config.json")
    return config


def classify_skill(
    name: str,
    description: str,
    fm: str,
    config: TaxonomyConfig,
) -> str:
    """Classify a skill into Process, Domain, or Quality."""
    if name in config.role_overrides:
        return config.role_overrides[name]

    valid_roles = {r.lower(): r for r in config.roles}
    for candidate in (
        extract_field(fm, "role"),
        extract_field(fm, "category"),
        extract_nested_field(fm, "metadata", "role"),
    ):
        matched = valid_roles.get(candidate.strip().lower())
        if matched:
            return matched

    name_lower = name.lower()
    desc_lower = description.lower()
    scores: dict[str, int] = {}
    for role in ("Quality", "Process"):
        kw_list = config.keywords.get(role, [])
        score = 0
        for kw in kw_list:
            kw_low = kw.lower()
            if kw_low in name_lower:
                score += 3
            if kw_low in desc_lower:
                score += 1
        scores[role] = score

    q_score = scores.get("Quality", 0)
    p_score = scores.get("Process", 0)
    if q_score == 0 and p_score == 0:
        return config.default_role
    return "Quality" if q_score >= p_score else "Process"


def discover_skills(
    skills_dirs: list[Path],
    config: TaxonomyConfig,
    home: Path | None = None,
) -> tuple[list[SkillEntry], list[SkillWarning]]:
    """Discover skills across directories, guarding against symlink loops and malformed files."""
    all_dirs = list(skills_dirs) + [expand_path(d, home=home) for d in config.extra_skills_dirs]
    seen_dirs: set[Path] = set()
    seen_names: set[str] = set()
    entries: list[SkillEntry] = []
    warnings: list[SkillWarning] = []

    for root in all_dirs:
        if not root.is_dir():
            continue
        resolved_root = root.resolve()
        seen_dirs.add(resolved_root)

        for child in sorted(root.iterdir(), key=lambda p: p.name):
            if child.name == ADVISOR_NAME or child.name in config.ignore_skills:
                continue
            if not child.is_dir():
                continue
            resolved_child = child.resolve()
            if resolved_child in seen_dirs:
                continue
            seen_dirs.add(resolved_child)

            skill_md = child / "SKILL.md"
            if not skill_md.is_file():
                continue

            try:
                raw_text = skill_md.read_text(encoding="utf-8")
            except OSError as exc:
                warnings.append(SkillWarning(path=skill_md, reason=f"unreadable file: {exc}"))
                continue

            parsed = parse_frontmatter(raw_text)
            if not parsed:
                warnings.append(SkillWarning(path=skill_md, reason="missing or invalid YAML frontmatter"))
                continue

            fm, _, _ = parsed
            name = extract_field(fm, "name") or child.name
            description = extract_field(fm, "description")
            if not description:
                warnings.append(SkillWarning(path=skill_md, reason="missing description in frontmatter"))
                continue

            if name in seen_names:
                continue
            seen_names.add(name)

            role = classify_skill(name, description, fm, config)
            entries.append(
                SkillEntry(
                    name=name,
                    description=description,
                    role=role,
                    path=skill_md,
                    disable_auto=has_disable_auto(fm),
                )
            )

    entries.sort(key=lambda s: s.name)
    return entries, warnings


def filter_active_pairs(
    installed_names: set[str],
    pairs: list[dict[str, object]],
) -> list[tuple[list[str], str]]:
    """Keep only competing-skill groups where at least two members are installed."""
    active: list[tuple[list[str], str]] = []
    for pair in pairs:
        skills_raw = pair.get("skills", [])
        note = str(pair.get("note", ""))
        present = [str(s) for s in skills_raw if str(s) in installed_names]
        if len(present) >= 2:
            active.append((present, note))
    return active


def truncate_summary(text: str, max_len: int) -> str:
    """Truncate text cleanly at a word boundary."""
    clean = re.sub(r"\s+", " ", text).strip()
    if len(clean) <= max_len:
        return clean
    if max_len <= 3:
        return clean[:max_len]
    cut = clean[: max_len - 3].rsplit(" ", 1)[0].rstrip(" ,;:-")
    if not cut:
        cut = clean[: max_len - 3]
    return f"{cut}..."


def render_catalog(
    skills: list[SkillEntry],
    active_pairs: list[tuple[list[str], str]],
    config: TaxonomyConfig,
) -> str:
    """Render `references/catalog.md` adapted to the total number of installed skills."""
    total = len(skills)
    if total == 0:
        return "\n".join(
            [
                "# Global Skill Catalog (0 skills)",
                "",
                "No global skills are installed yet.",
                "After adding skills to your skills directory, run `skill-advisor sync` to populate this catalog.",
                "",
            ]
        )

    small_max = config.thresholds.get("small_max", 10)
    large_min = config.thresholds.get("large_min", 61)
    if total <= small_max:
        max_len = config.summary_lengths.get("small", 140)
    elif total >= large_min:
        max_len = config.summary_lengths.get("large", 95)
    else:
        max_len = config.summary_lengths.get("medium", 115)

    lines = [
        f"# Global Skill Catalog ({total} skills)",
        "",
        "Format: `- **name**: summary` — load `SKILL.md` only for selected skills.",
        "",
    ]

    if total <= small_max:
        for skill in sorted(skills, key=lambda s: s.name):
            summary = truncate_summary(skill.description, max_len)
            lines.append(f"- **{skill.name}** [{skill.role}]: {summary}")
        lines.append("")
    else:
        grouped: dict[str, list[SkillEntry]] = {role: [] for role in config.roles}
        for skill in skills:
            grouped.setdefault(skill.role, []).append(skill)
        for role in config.roles:
            items = sorted(grouped.get(role, []), key=lambda s: s.name)
            if not items:
                continue
            lines.append(f"## {role} ({len(items)})")
            for skill in items:
                summary = truncate_summary(skill.description, max_len)
                lines.append(f"- **{skill.name}**: {summary}")
            lines.append("")

    if active_pairs:
        lines.append("## Competing Pairs (do not combine)")
        for present, note in active_pairs:
            joined = " vs ".join(f"`{name}`" for name in present)
            lines.append(f"- {joined}: {note}")
        lines.append("")

    return "\n".join(lines)
