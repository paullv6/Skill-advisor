"""YAML frontmatter parser and newline-preserving editor."""

from __future__ import annotations

import re
from pathlib import Path

FRONTMATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n(---(?:\r?\n|\Z))", re.DOTALL)
_TOP_KEY_RE = re.compile(r"^[A-Za-z0-9_-]+\s*:")


def parse_frontmatter(text: str) -> tuple[str, str, str] | None:
    """Return (frontmatter_body, closing_delim, markdown_body) or None if absent."""
    match = FRONTMATTER_RE.match(text)
    if not match:
        return None
    return match.group(1), match.group(2), text[match.end() :]


def _unquote_scalar(value: str) -> str:
    """Strip matching outer quotes and unescape standard YAML scalar escapes."""
    if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
        return value[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    if len(value) >= 2 and value[0] == "'" and value[-1] == "'":
        return value[1:-1].replace("''", "'")
    return value


def _collect_scalar(lines: list[str], start_idx: int, raw: str) -> str:
    """Collect single-line, multi-line plain, or block scalar text into one line."""
    is_block = bool(re.match(r"^[>|][+-]?\d*$", raw))
    collected = [] if is_block else ([raw] if raw else [])
    for next_line in lines[start_idx + 1 :]:
        if _TOP_KEY_RE.match(next_line):
            break
        if next_line.strip() == "":
            if collected:
                collected.append("")
            continue
        if next_line.startswith((" ", "\t")):
            collected.append(next_line.strip())
        else:
            break
    joined = " ".join(part for part in collected if part != "").strip()
    return re.sub(r"\s+", " ", _unquote_scalar(joined)).strip()


def extract_field(fm: str, key: str) -> str:
    """Extract a top-level YAML scalar as normalized single-line text."""
    lines = fm.splitlines()
    pattern = re.compile(rf"^{re.escape(key)}\s*:\s*(.*)$")
    for idx, line in enumerate(lines):
        match = pattern.match(line)
        if match:
            return _collect_scalar(lines, idx, match.group(1).strip())
    return ""


def extract_nested_field(fm: str, parent: str, key: str) -> str:
    """Extract an indented YAML scalar under a top-level mapping key."""
    lines = fm.splitlines()
    parent_re = re.compile(rf"^{re.escape(parent)}\s*:\s*$")
    key_re = re.compile(rf"^[ \t]+{re.escape(key)}\s*:\s*(.*)$")
    in_parent = False
    for line in lines:
        if not in_parent:
            if parent_re.match(line):
                in_parent = True
            continue
        if line.strip() == "":
            continue
        if not line.startswith((" ", "\t")):
            break
        match = key_re.match(line)
        if match:
            return re.sub(r"\s+", " ", _unquote_scalar(match.group(1).strip())).strip()
    return ""


def has_disable_auto(fm: str) -> bool:
    """Return True when `disable-model-invocation: true` is set."""
    return extract_field(fm, "disable-model-invocation").lower() == "true"


def set_disable_auto(skill_md: Path, disable: bool, dry_run: bool = False) -> bool:
    """Set or remove `disable-model-invocation: true`. Returns True if content changed."""
    raw = skill_md.read_bytes().decode("utf-8")
    newline = "\r\n" if "\r\n" in raw else "\n"
    parsed = parse_frontmatter(raw)
    if not parsed:
        raise ValueError(f"Invalid YAML frontmatter in {skill_md}")
    fm, closing, body = parsed
    fm_lines = fm.splitlines()

    if disable:
        if any(re.match(r"^disable-model-invocation\s*:\s*true\s*$", line, re.IGNORECASE) for line in fm_lines):
            return False
        replaced = False
        new_lines: list[str] = []
        for line in fm_lines:
            if re.match(r"^disable-model-invocation\s*:", line):
                new_lines.append("disable-model-invocation: true")
                replaced = True
            else:
                new_lines.append(line)
        if not replaced:
            new_lines.append("disable-model-invocation: true")
    else:
        new_lines = [line for line in fm_lines if not re.match(r"^disable-model-invocation\s*:", line)]
        if len(new_lines) == len(fm_lines):
            return False

    new_fm = newline.join(new_lines)
    updated = f"---{newline}{new_fm}{newline}{closing}{body}"
    if updated == raw:
        return False
    if not dry_run:
        skill_md.write_bytes(updated.encode("utf-8"))
    return True
