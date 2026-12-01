"""Tests for YAML frontmatter parsing and disable-model-invocation editing."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from skill_advisor.frontmatter import (
    extract_field,
    extract_nested_field,
    has_disable_auto,
    parse_frontmatter,
    set_disable_auto,
)


class FrontmatterTests(unittest.TestCase):
    def test_parse_and_extract_single_line_and_quoted(self) -> None:
        text = (
            "---\n"
            "name: my-skill\n"
            'description: "Use when \\"testing\\" features"\n'
            "---\n"
            "\n# Body\n"
        )
        parsed = parse_frontmatter(text)
        self.assertIsNotNone(parsed)
        fm, _, body = parsed  # type: ignore[misc]
        self.assertEqual(extract_field(fm, "name"), "my-skill")
        self.assertEqual(extract_field(fm, "description"), 'Use when "testing" features')
        self.assertEqual(body, "\n# Body\n")

    def test_extract_single_quoted_and_block_scalars(self) -> None:
        text = (
            "---\n"
            "name: 'quoted''name'\n"
            "description: >-\n"
            "  First line of summary\n"
            "  second line here.\n"
            "---\n"
            "Body\n"
        )
        parsed = parse_frontmatter(text)
        self.assertIsNotNone(parsed)
        fm, _, _ = parsed  # type: ignore[misc]
        self.assertEqual(extract_field(fm, "name"), "quoted'name")
        self.assertEqual(extract_field(fm, "description"), "First line of summary second line here.")

    def test_extract_nested_field(self) -> None:
        fm = (
            "name: custom\n"
            "metadata:\n"
            "  author: jane\n"
            '  role: "Quality"\n'
            "description: Checks code\n"
        )
        self.assertEqual(extract_nested_field(fm, "metadata", "role"), "Quality")
        self.assertEqual(extract_nested_field(fm, "metadata", "missing"), "")

    def test_has_disable_auto(self) -> None:
        self.assertTrue(has_disable_auto("name: a\ndisable-model-invocation: true\n"))
        self.assertTrue(has_disable_auto("name: a\ndisable-model-invocation: TRUE\n"))
        self.assertFalse(has_disable_auto("name: a\ndisable-model-invocation: false\n"))
        self.assertFalse(has_disable_auto("name: a\n"))

    def test_set_disable_auto_crlf_and_idempotency(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill_md = Path(tmp) / "SKILL.md"
            original = "---\r\nname: demo\r\ndescription: Demo skill\r\n---\r\n\r\n# Hello\r\n"
            skill_md.write_bytes(original.encode("utf-8"))

            changed = set_disable_auto(skill_md, disable=True)
            self.assertTrue(changed)
            raw_after = skill_md.read_bytes().decode("utf-8")
            self.assertIn("\r\n", raw_after)
            self.assertIn("disable-model-invocation: true\r\n", raw_after)
            self.assertTrue(raw_after.endswith("\r\n\r\n# Hello\r\n"))

            # Idempotent second call
            self.assertFalse(set_disable_auto(skill_md, disable=True))

            # Dry run on disable=False leaves file untouched
            self.assertTrue(set_disable_auto(skill_md, disable=False, dry_run=True))
            self.assertIn("disable-model-invocation: true", skill_md.read_text(encoding="utf-8"))

            # Real disable=False removes the line
            self.assertTrue(set_disable_auto(skill_md, disable=False))
            self.assertEqual(skill_md.read_bytes().decode("utf-8"), original)
            self.assertFalse(set_disable_auto(skill_md, disable=False))

    def test_invalid_frontmatter_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "SKILL.md"
            bad.write_text("# No frontmatter\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                set_disable_auto(bad, disable=True)


if __name__ == "__main__":
    unittest.main()
