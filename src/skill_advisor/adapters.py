"""Declarative CLI adapter loading, auto-detection, and path resolution."""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from importlib import resources
from pathlib import Path

VALID_GATE_MODES = {"file", "marker_block"}


@dataclass(frozen=True)
class AskToolSpec:
    """Interactive user-selection tool specification for an agent CLI."""

    name: str | None = None
    multi_select_hint: str | None = None


@dataclass(frozen=True)
class GateSpec:
    """Step 1 gate installation specification."""

    mode: str
    path: str
    frontmatter: str = ""
    fallback_mode: str | None = None
    fallback_path: str | None = None


@dataclass(frozen=True)
class Adapter:
    """Declarative configuration describing a supported coding agent CLI."""

    id: str
    display_name: str
    detect_paths: tuple[str, ...]
    skills_dir: str
    project_skills_dirs: tuple[str, ...]
    gate: GateSpec
    supports_disable_model_invocation: bool
    ask_tool: AskToolSpec


def resolve_home(home: Path | None = None) -> Path:
    """Return the effective home directory."""
    return (home if home is not None else Path.home()).resolve()


def expand_path(raw: str, home: Path | None = None) -> Path:
    """Expand leading `~` against `home` and resolve the resulting path."""
    effective_home = resolve_home(home)
    if raw == "~":
        return effective_home
    if raw.startswith("~/") or raw.startswith("~\\"):
        return effective_home / raw[2:]
    return Path(raw).expanduser()


def format_display_path(path: Path, home: Path | None = None) -> str:
    """Format `path` with `~/` prefix when inside `home`, otherwise POSIX string."""
    effective_home = resolve_home(home)
    try:
        rel = path.resolve().relative_to(effective_home)
        return f"~/{rel.as_posix()}" if rel.as_posix() != "." else "~"
    except ValueError:
        return path.as_posix()


def _parse_adapter_dict(data: object, source: str) -> Adapter:
    """Validate and convert raw JSON dict into an `Adapter`."""
    if not isinstance(data, dict):
        raise ValueError(f"Adapter {source} must be a JSON object")

    for req in ("id", "display_name", "skills_dir", "gate"):
        if not data.get(req):
            raise ValueError(f"Adapter {source} is missing required field '{req}'")

    gate_raw = data["gate"]
    if not isinstance(gate_raw, dict):
        raise ValueError(f"Adapter {source} field 'gate' must be an object")
    mode = gate_raw.get("mode")
    gate_path = gate_raw.get("path")
    if mode not in VALID_GATE_MODES:
        raise ValueError(f"Adapter {source} has invalid gate.mode: {mode!r}")
    if not isinstance(gate_path, str) or not gate_path.strip():
        raise ValueError(f"Adapter {source} is missing gate.path")

    ask_raw = data.get("ask_tool") or {}
    if not isinstance(ask_raw, dict):
        raise ValueError(f"Adapter {source} field 'ask_tool' must be an object")

    detect_raw = data.get("detect_paths", [])
    proj_raw = data.get("project_skills_dirs", [".agents/skills"])
    if not isinstance(detect_raw, list) or not isinstance(proj_raw, list):
        raise ValueError(f"Adapter {source} detect_paths/project_skills_dirs must be lists")

    return Adapter(
        id=str(data["id"]),
        display_name=str(data["display_name"]),
        detect_paths=tuple(str(p) for p in detect_raw),
        skills_dir=str(data["skills_dir"]),
        project_skills_dirs=tuple(str(p) for p in proj_raw),
        gate=GateSpec(
            mode=str(mode),
            path=gate_path,
            frontmatter=str(gate_raw.get("frontmatter", "")),
            fallback_mode=gate_raw.get("fallback_mode"),
            fallback_path=gate_raw.get("fallback_path"),
        ),
        supports_disable_model_invocation=bool(data.get("supports_disable_model_invocation", False)),
        ask_tool=AskToolSpec(
            name=ask_raw.get("name"),
            multi_select_hint=ask_raw.get("multi_select_hint"),
        ),
    )


def load_adapter_file(path: Path) -> Adapter:
    """Load and validate a single adapter JSON file."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in adapter {path}: {exc}") from exc
    return _parse_adapter_dict(raw, str(path))


def _load_bundled_adapters() -> dict[str, Adapter]:
    """Load built-in adapters packaged with `skill_advisor`."""
    adapters: dict[str, Adapter] = {}
    try:
        pkg_dir = resources.files("skill_advisor").joinpath("adapters")
        entries = sorted(
            (item for item in pkg_dir.iterdir() if item.name.endswith(".json")),
            key=lambda p: p.name,
        )
        for entry in entries:
            raw = json.loads(entry.read_text(encoding="utf-8"))
            adapter = _parse_adapter_dict(raw, entry.name)
            adapters[adapter.id] = adapter
        return adapters
    except Exception:
        fallback_dir = Path(__file__).parent / "adapters"
        for path in sorted(fallback_dir.glob("*.json")):
            adapter = load_adapter_file(path)
            adapters[adapter.id] = adapter
        return adapters


def load_all_adapters(
    user_adapters_dir: Path | None = None,
    home: Path | None = None,
) -> dict[str, Adapter]:
    """Load bundled adapters and overlay custom user adapters if present."""
    adapters = _load_bundled_adapters()
    custom_dir = (
        user_adapters_dir
        if user_adapters_dir is not None
        else resolve_home(home) / ".config" / "skill-advisor" / "adapters"
    )
    if custom_dir.is_dir():
        for path in sorted(custom_dir.glob("*.json")):
            adapter = load_adapter_file(path)
            adapters[adapter.id] = adapter
    return adapters


def detect_installed_clis(
    adapters: dict[str, Adapter],
    home: Path | None = None,
) -> list[Adapter]:
    """Return adapters whose `detect_paths` exist under `home`, sorted by ID."""
    detected: list[Adapter] = []
    for adapter_id in sorted(adapters):
        adapter = adapters[adapter_id]
        if any(expand_path(p, home=home).exists() for p in adapter.detect_paths):
            detected.append(adapter)
    return detected


def apply_overrides(
    adapter: Adapter,
    skills_dir: str | None = None,
    gate_file: str | None = None,
    gate_mode: str | None = None,
) -> Adapter:
    """Return a copy of `adapter` with CLI flag overrides applied."""
    normalized_mode: str | None = None
    if gate_mode is not None:
        normalized_mode = "marker_block" if gate_mode == "marker" else gate_mode
        if normalized_mode not in VALID_GATE_MODES:
            raise ValueError(f"Unsupported gate mode: {gate_mode}")

    new_gate = adapter.gate
    if normalized_mode is not None:
        new_path = new_gate.path
        if (
            normalized_mode == "marker_block"
            and gate_file is None
            and adapter.gate.mode != "marker_block"
            and adapter.gate.fallback_path
        ):
            new_path = adapter.gate.fallback_path
        new_frontmatter = "" if normalized_mode == "marker_block" else new_gate.frontmatter
        new_gate = replace(new_gate, mode=normalized_mode, path=new_path, frontmatter=new_frontmatter)

    if gate_file is not None:
        new_gate = replace(new_gate, path=gate_file)

    return replace(
        adapter,
        skills_dir=skills_dir if skills_dir is not None else adapter.skills_dir,
        gate=new_gate,
    )
