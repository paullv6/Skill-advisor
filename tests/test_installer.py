"""Tests for idempotent installation, sync, status, enable, restore, and uninstall."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from skill_advisor.adapters import apply_overrides, load_all_adapters
from skill_advisor.installer import (
    enable_skills,
    get_status,
    install_cli,
    restore_all,
    sync_cli,
    uninstall_cli,
)


def _create_skills(root: Path, count: int) -> None:
    for i in range(count):
        _create_single_skill(root, f"skill-{i:02d}", f"Helper skill number {i}")


def _create_single_skill(root: Path, name: str, desc: str) -> None:
    d = root / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: {desc}\n---\n\n# {name}\n",
        encoding="utf-8",
    )


class InstallerTests(unittest.TestCase):
    def test_antigravity_and_claude_code_full_lifecycle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            adapters = load_all_adapters(home=home)

            for cli_id in ("antigravity", "claude-code"):
                adapter = adapters[cli_id]
                skills_root = home / adapter.skills_dir[2:]
                _create_skills(skills_root, 12)

                # Dry-run writes nothing
                dry = install_cli(adapter, disable_auto=True, dry_run=True, home=home)
                self.assertEqual(dry.total_skills, 12)
                self.assertFalse((skills_root / "skill-advisor").exists())

                # Real install without --disable-auto gives tip
                report = install_cli(adapter, disable_auto=False, home=home)
                self.assertEqual(report.total_skills, 12)
                self.assertTrue(any("--disable-auto" in note for note in report.notes))
                self.assertTrue((skills_root / "skill-advisor" / "SKILL.md").is_file())
                self.assertTrue((skills_root / "skill-advisor" / "references" / "catalog.md").is_file())

                gate_path = home / adapter.gate.path[2:]
                self.assertTrue(gate_path.is_file())
                skill_md_text = (skills_root / "skill-advisor" / "SKILL.md").read_text(encoding="utf-8")
                expected_tool = "ask_question" if cli_id == "antigravity" else "AskUserQuestion"
                self.assertIn(expected_tool, skill_md_text)

                # Status is healthy
                status = get_status(adapter, home=home)
                self.assertTrue(status.gate_installed)
                self.assertTrue(status.skill_installed)
                self.assertTrue(status.catalog_exists)
                self.assertTrue(status.catalog_fresh)
                self.assertEqual(status.disabled_auto_count, 0)

                # Sync with --disable-auto disables auto-invocation on all 12 skills
                sync_rep = sync_cli(adapter, disable_auto=True, home=home)
                self.assertEqual(sync_rep.modified_skills, 12)
                status = get_status(adapter, home=home)
                self.assertEqual(status.disabled_auto_count, 12)

                # Enable 2 skills
                en_rep = enable_skills(adapter, ["skill-00", "skill-01"], home=home)
                self.assertEqual(en_rep.modified_skills, 2)
                status = get_status(adapter, home=home)
                self.assertEqual(status.disabled_auto_count, 10)

                # Add a new skill -> catalog becomes stale
                _create_single_skill(skills_root, "skill-12", "Helper skill number 12")
                status = get_status(adapter, home=home)
                self.assertFalse(status.catalog_fresh)

                # Restore all and uninstall cleanly
                un_rep = uninstall_cli(adapter, restore_auto=True, home=home)
                self.assertEqual(un_rep.modified_skills, 10)
                self.assertFalse(gate_path.exists())
                self.assertFalse((skills_root / "skill-advisor").exists())

    def test_marker_block_preserves_existing_user_content(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            adapters = load_all_adapters(home=home)
            codex = adapters["codex"]
            agents_md = home / ".codex" / "AGENTS.md"
            agents_md.parent.mkdir(parents=True)
            agents_md.write_text("# My Personal Rules\n\nAlways run tests.\n", encoding="utf-8")

            install_cli(codex, disable_auto=True, home=home)
            # Re-install is idempotent
            rep2 = install_cli(codex, disable_auto=True, home=home)
            self.assertTrue(any("does not support disable-model-invocation" in w for w in rep2.warnings))

            content = agents_md.read_text(encoding="utf-8")
            self.assertIn("# My Personal Rules", content)
            self.assertEqual(content.count("<!-- skill-advisor:start -->"), 1)
            self.assertEqual(content.count("<!-- skill-advisor:end -->"), 1)

            uninstall_cli(codex, home=home)
            after_uninstall = agents_md.read_text(encoding="utf-8")
            self.assertEqual(after_uninstall.strip(), "# My Personal Rules\n\nAlways run tests.")
            self.assertNotIn("skill-advisor:start", after_uninstall)

    def test_claude_marker_mode_and_cursor_frontmatter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            adapters = load_all_adapters(home=home)
            claude_marker = apply_overrides(adapters["claude-code"], gate_mode="marker")
            install_cli(claude_marker, home=home)
            claude_md = home / ".claude" / "CLAUDE.md"
            self.assertTrue(claude_md.is_file())
            self.assertIn("<!-- skill-advisor:start -->", claude_md.read_text(encoding="utf-8"))
            uninstall_cli(claude_marker, home=home)
            self.assertFalse(claude_md.exists())

            cursor = adapters["cursor"]
            install_cli(cursor, home=home)
            mdc = (home / ".cursor" / "rules" / "skill-gate.mdc").read_text(encoding="utf-8")
            self.assertTrue(mdc.startswith("---\ndescription:"))
            self.assertIn("<!-- Managed by skill-advisor", mdc)

    def test_unmanaged_gate_file_protected_without_force(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            adapters = load_all_adapters(home=home)
            claude = adapters["claude-code"]
            gate_path = home / ".claude" / "rules" / "skill-gate.md"
            gate_path.parent.mkdir(parents=True)
            gate_path.write_text("# User custom gate\n", encoding="utf-8")

            with self.assertRaises(FileExistsError):
                install_cli(claude, force=False, home=home)

            install_cli(claude, force=True, home=home)
            self.assertIn("Managed by skill-advisor", gate_path.read_text(encoding="utf-8"))

            restore_all(claude, home=home)

    def test_corrupted_half_marker_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            adapters = load_all_adapters(home=home)
            codex = adapters["codex"]
            agents_md = home / ".codex" / "AGENTS.md"
            agents_md.parent.mkdir(parents=True)
            agents_md.write_text("# Header\n<!-- skill-advisor:start -->\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                install_cli(codex, home=home)


if __name__ == "__main__":
    unittest.main()
