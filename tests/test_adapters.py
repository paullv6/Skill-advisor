"""Tests for declarative CLI adapters, detection, and overrides."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from skill_advisor.adapters import (
    apply_overrides,
    detect_installed_clis,
    expand_path,
    format_display_path,
    load_adapter_file,
    load_all_adapters,
)


class AdapterTests(unittest.TestCase):
    def test_load_all_bundled_adapters(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            adapters = load_all_adapters(home=Path(tmp))
            self.assertEqual(
                set(adapters.keys()),
                {"antigravity", "claude-code", "codex", "gemini-cli", "cursor", "generic"},
            )
            self.assertEqual(adapters["claude-code"].ask_tool.name, "AskUserQuestion")
            self.assertEqual(adapters["antigravity"].ask_tool.name, "ask_question")
            self.assertTrue(adapters["cursor"].gate.frontmatter.startswith("---"))

    def test_user_adapter_overlay_and_addition(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            user_dir = home / ".config" / "skill-advisor" / "adapters"
            user_dir.mkdir(parents=True)
            custom = {
                "id": "windsurf",
                "display_name": "Windsurf",
                "detect_paths": ["~/.windsurf"],
                "skills_dir": "~/.windsurf/skills",
                "project_skills_dirs": [".windsurf/skills"],
                "gate": {"mode": "file", "path": "~/.windsurf/rules/skill-gate.md"},
                "supports_disable_model_invocation": False,
                "ask_tool": {"name": None},
            }
            (user_dir / "windsurf.json").write_text(json.dumps(custom), encoding="utf-8")

            adapters = load_all_adapters(home=home)
            self.assertIn("windsurf", adapters)
            self.assertEqual(adapters["windsurf"].display_name, "Windsurf")

    def test_invalid_adapter_schema_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text(json.dumps({"id": "bad", "gate": {"mode": "unknown"}}), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_adapter_file(bad)

    def test_detect_installed_clis_in_isolated_home(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / ".claude").mkdir()
            (home / ".gemini" / "config").mkdir(parents=True)
            adapters = load_all_adapters(home=home)
            detected = [a.id for a in detect_installed_clis(adapters, home=home)]
            self.assertEqual(detected, ["antigravity", "claude-code"])

    def test_apply_overrides_marker_fallback_and_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            adapters = load_all_adapters(home=home)
            claude = adapters["claude-code"]
            updated = apply_overrides(claude, gate_mode="marker")
            self.assertEqual(updated.gate.mode, "marker_block")
            self.assertEqual(updated.gate.path, "~/.claude/CLAUDE.md")

            custom = apply_overrides(
                claude,
                skills_dir="/tmp/custom-skills",
                gate_file="/tmp/CLAUDE.md",
                gate_mode="marker",
            )
            self.assertEqual(custom.skills_dir, "/tmp/custom-skills")
            self.assertEqual(custom.gate.path, "/tmp/CLAUDE.md")
            self.assertEqual(expand_path("~/.claude/skills", home=home), home / ".claude" / "skills")
            self.assertEqual(
                format_display_path(home / ".claude" / "skills", home=home),
                "~/.claude/skills",
            )


if __name__ == "__main__":
    unittest.main()
