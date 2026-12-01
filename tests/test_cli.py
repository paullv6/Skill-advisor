"""End-to-end CLI tests and template drift verification."""

from __future__ import annotations

import os
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

from skill_advisor.cli import main
from skill_advisor.templates import render_generic_standalone_skill_md

REPO_ROOT = Path(__file__).resolve().parent.parent


class CliTests(unittest.TestCase):
    def test_standalone_skill_md_matches_template(self) -> None:
        standalone = REPO_ROOT / "skills" / "skill-advisor" / "SKILL.md"
        self.assertTrue(standalone.is_file())
        self.assertEqual(standalone.read_text(encoding="utf-8"), render_generic_standalone_skill_md())

    def test_cli_end_to_end_in_isolated_home(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            claude_skills = home / ".claude" / "skills"
            (claude_skills / "brainstorming").mkdir(parents=True)
            (claude_skills / "brainstorming" / "SKILL.md").write_text(
                "---\nname: brainstorming\ndescription: Explore ideas before coding.\n---\n\n# Brainstorming\n",
                encoding="utf-8",
            )

            self.assertEqual(main(["list-clis"], home=home), 0)
            self.assertEqual(main(["install", "--cli", "auto"], home=home), 0)
            self.assertEqual(main(["status", "--cli", "claude-code"], home=home), 0)
            self.assertEqual(main(["doctor", "--cli", "claude-code"], home=home), 0)
            self.assertEqual(main(["sync", "--cli", "claude-code", "--disable-auto"], home=home), 0)
            self.assertIn(
                "disable-model-invocation: true",
                (claude_skills / "brainstorming" / "SKILL.md").read_text(encoding="utf-8"),
            )
            self.assertEqual(main(["enable", "brainstorming", "--cli", "claude-code"], home=home), 0)
            self.assertNotIn(
                "disable-model-invocation",
                (claude_skills / "brainstorming" / "SKILL.md").read_text(encoding="utf-8"),
            )
            self.assertEqual(main(["restore", "--cli", "claude-code"], home=home), 0)
            self.assertEqual(main(["uninstall", "--cli", "claude-code"], home=home), 0)
            self.assertFalse((home / ".claude" / "rules" / "skill-gate.md").exists())
            self.assertFalse((claude_skills / "skill-advisor").exists())

    def test_cli_error_cases(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            self.assertEqual(main(["install", "--cli", "nonexistent"], home=home), 1)
            self.assertEqual(main(["install", "--cli", "all", "--skills-dir", "/tmp/x"], home=home), 1)

    def test_install_sh_dry_run_smoke(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = os.environ.copy()
            env["HOME"] = tmp
            proc = subprocess.run(
                [str(REPO_ROOT / "install.sh"), "--cli", "claude-code", "--dry-run"],
                cwd=str(REPO_ROOT),
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            self.assertIn("[dry-run] [claude-code] Installed Claude Code", proc.stdout)
            self.assertFalse((Path(tmp) / ".claude").exists())

    def test_install_sh_piped_archive_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            home = tmp_path / "home"
            home.mkdir()
            archive = tmp_path / "skill-advisor.tar.gz"
            with tarfile.open(archive, "w:gz") as tf:
                tf.add(REPO_ROOT / "src", arcname="Skill-advisor-main/src")

            env = os.environ.copy()
            env["HOME"] = str(home)
            env["SKILL_ADVISOR_ARCHIVE_URL"] = archive.as_uri()
            env.pop("PYTHONPATH", None)

            install_script = (REPO_ROOT / "install.sh").read_text(encoding="utf-8")
            proc = subprocess.run(
                ["bash", "-s", "--", "--cli", "claude-code"],
                input=install_script,
                cwd=str(tmp_path),
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            wrapper = home / ".local" / "bin" / "skill-advisor"
            self.assertTrue(wrapper.is_file())
            self.assertTrue(os.access(wrapper, os.X_OK))
            self.assertTrue((home / ".claude" / "rules" / "skill-gate.md").is_file())
            self.assertTrue((home / ".claude" / "skills" / "skill-advisor" / "SKILL.md").is_file())

            status_proc = subprocess.run(
                [str(wrapper), "status", "--cli", "claude-code"],
                cwd=str(tmp_path),
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(status_proc.returncode, 0, msg=status_proc.stderr)
            self.assertIn("catalog    : fresh", status_proc.stdout)


if __name__ == "__main__":
    unittest.main()
