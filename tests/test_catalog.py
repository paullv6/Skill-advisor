"""Tests for dynamic taxonomy, skill discovery, active-only pairs, and adaptive catalog."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from skill_advisor.catalog import (
    classify_skill,
    discover_skills,
    filter_active_pairs,
    load_taxonomy,
    render_catalog,
)


def _write_skill(root: Path, folder: str, name: str, desc: str, extra_fm: str = "") -> Path:
    skill_dir = root / folder
    skill_dir.mkdir(parents=True, exist_ok=True)
    fm = f"---\nname: {name}\ndescription: {desc}\n{extra_fm}---\n\n# {name}\n"
    (skill_dir / "SKILL.md").write_text(fm, encoding="utf-8")
    return skill_dir


class CatalogTests(unittest.TestCase):
    def test_empty_catalog_0_skills(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            skills_dir = home / "skills"
            skills_dir.mkdir()
            config = load_taxonomy(skills_dir=skills_dir, home=home)
            skills, warnings = discover_skills([skills_dir], config)
            self.assertEqual(skills, [])
            self.assertEqual(warnings, [])
            text = render_catalog(skills, [], config)
            self.assertIn("(0 skills)", text)
            self.assertIn("skill-advisor sync", text)
            self.assertNotIn("Competing Pairs", text)

    def test_small_catalog_flat_layout_and_140_char_summaries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            skills_dir = home / "skills"
            long_desc = "Build clean APIs and validate edge cases across every microservice boundary " + ("x" * 120)
            _write_skill(skills_dir, "alpha", "alpha-plan", "Plan multi-step feature implementations carefully.")
            _write_skill(skills_dir, "beta", "beta-review", "Review diffs for correctness and security.")
            _write_skill(skills_dir, "gamma", "gamma-api", long_desc)

            config = load_taxonomy(skills_dir=skills_dir, home=home)
            skills, _ = discover_skills([skills_dir], config)
            text = render_catalog(skills, [], config)
            self.assertIn("(3 skills)", text)
            self.assertIn("- **alpha-plan** [Process]:", text)
            self.assertIn("- **beta-review** [Quality]:", text)
            self.assertIn("- **gamma-api** [Domain]:", text)
            self.assertNotIn("## Process", text)
            gamma_line = [ln for ln in text.splitlines() if "**gamma-api**" in ln][0]
            summary = gamma_line.split(": ", 1)[1]
            self.assertLessEqual(len(summary), 140)

    def test_medium_and_large_catalog_scaling(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            skills_dir = home / "skills"
            long_desc = "Word " * 40
            for i in range(25):
                _write_skill(skills_dir, f"skill-{i:03d}", f"skill-{i:03d}", long_desc)

            config = load_taxonomy(skills_dir=skills_dir, home=home)
            skills, _ = discover_skills([skills_dir], config)
            med_text = render_catalog(skills, [], config)
            self.assertIn("(25 skills)", med_text)
            self.assertIn("## Domain (25)", med_text)
            self.assertNotIn("## Process", med_text)
            first_med = [ln for ln in med_text.splitlines() if ln.startswith("- **")][0].split(": ", 1)[1]
            self.assertLessEqual(len(first_med), 115)

            for i in range(25, 120):
                _write_skill(skills_dir, f"skill-{i:03d}", f"skill-{i:03d}", long_desc)
            skills_large, _ = discover_skills([skills_dir], config)
            large_text = render_catalog(skills_large, [], config)
            self.assertIn("(120 skills)", large_text)
            first_large = [ln for ln in large_text.splitlines() if ln.startswith("- **")][0].split(": ", 1)[1]
            self.assertLessEqual(len(first_large), 95)

    def test_active_only_competing_pairs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            config = load_taxonomy(home=home)
            self.assertEqual(filter_active_pairs(set(), config.competing_pairs), [])
            self.assertEqual(filter_active_pairs({"tdd"}, config.competing_pairs), [])

            active_two = filter_active_pairs({"tdd", "test-driven-development", "brainstorming"}, config.competing_pairs)
            self.assertEqual(len(active_two), 1)
            self.assertEqual(active_two[0][0], ["tdd", "test-driven-development"])

            active_three = filter_active_pairs(
                {"skill-creator", "writing-skills", "writing-for-agents"},
                config.competing_pairs,
            )
            self.assertEqual(len(active_three), 1)
            self.assertEqual(active_three[0][0], ["skill-creator", "writing-skills", "writing-for-agents"])

    def test_role_overrides_frontmatter_hint_warnings_and_symlink_loop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            skills_dir = home / "skills"
            _write_skill(skills_dir, "s1", "custom-one", "Does something generic")
            _write_skill(skills_dir, "s2", "hinted-skill", "Generic description", extra_fm="role: Quality\n")
            (skills_dir / "broken").mkdir(parents=True)
            (skills_dir / "broken" / "SKILL.md").write_text("# Missing frontmatter", encoding="utf-8")
            (skills_dir / "skill-advisor").mkdir(parents=True)
            (skills_dir / "skill-advisor" / "SKILL.md").write_text("---\nname: skill-advisor\ndescription: self\n---\n", encoding="utf-8")

            # Symlink loop guard
            loop_link = skills_dir / "loop-dir"
            os.symlink(skills_dir, loop_link)

            cfg_dir = home / ".config" / "skill-advisor"
            cfg_dir.mkdir(parents=True)
            (cfg_dir / "config.json").write_text(
                json.dumps(
                    {
                        "roles": {"custom-one": "Process"},
                        "competing_pairs": [{"skills": ["custom-one", "hinted-skill"], "note": "custom overlap"}],
                    }
                ),
                encoding="utf-8",
            )

            config = load_taxonomy(skills_dir=skills_dir, home=home)
            self.assertEqual(classify_skill("custom-one", "Does something generic", "", config), "Process")
            skills, warnings = discover_skills([skills_dir], config)
            by_name = {s.name: s for s in skills}
            self.assertEqual(set(by_name.keys()), {"custom-one", "hinted-skill"})
            self.assertEqual(by_name["custom-one"].role, "Process")
            self.assertEqual(by_name["hinted-skill"].role, "Quality")
            self.assertEqual(len(warnings), 1)

            active = filter_active_pairs(set(by_name.keys()), config.competing_pairs)
            rendered = render_catalog(skills, active, config)
            self.assertIn("## Competing Pairs (do not combine)", rendered)
            self.assertIn("`custom-one` vs `hinted-skill`: custom overlap", rendered)


if __name__ == "__main__":
    unittest.main()
