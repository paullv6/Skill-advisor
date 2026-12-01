"""Command-line interface for `skill-advisor`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from skill_advisor import __version__
from skill_advisor.adapters import (
    Adapter,
    apply_overrides,
    detect_installed_clis,
    format_display_path,
    load_adapter_file,
    load_all_adapters,
)
from skill_advisor.installer import (
    ActionReport,
    StatusReport,
    enable_skills,
    get_status,
    install_cli,
    restore_all,
    sync_cli,
    uninstall_cli,
)


def _add_target_flags(parser: argparse.ArgumentParser, include_gate_overrides: bool = True) -> None:
    """Register common target selection and override flags on a subparser."""
    parser.add_argument(
        "--cli",
        default="auto",
        help="Target CLI adapter ID, 'auto' (detect installed), or 'all' (default: auto).",
    )
    parser.add_argument(
        "--adapter",
        type=Path,
        default=None,
        help="Path to a custom CLI adapter JSON file.",
    )
    parser.add_argument(
        "--skills-dir",
        default=None,
        help="Override the global skills directory.",
    )
    if include_gate_overrides:
        parser.add_argument(
            "--gate-file",
            default=None,
            help="Override the Step 1 Gate file path.",
        )
        parser.add_argument(
            "--gate-mode",
            choices=["file", "marker"],
            default=None,
            help="Override Step 1 Gate mode ('file' or 'marker').",
        )


def _resolve_targets(args: argparse.Namespace, home: Path | None = None) -> list[Adapter]:
    """Resolve one or more target adapters from CLI flags."""
    adapters = load_all_adapters(home=home)

    if getattr(args, "adapter", None) is not None:
        targets = [load_adapter_file(args.adapter)]
    elif args.cli == "auto":
        detected = detect_installed_clis(adapters, home=home)
        if detected:
            targets = detected
        else:
            print("No known CLI config detected; using 'generic' adapter.")
            targets = [adapters["generic"]]
    elif args.cli == "all":
        targets = [adapters[k] for k in sorted(adapters) if k != "generic"]
    elif args.cli in adapters:
        targets = [adapters[args.cli]]
    else:
        known = ", ".join(sorted(adapters))
        raise ValueError(f"Unknown CLI '{args.cli}'. Available adapters: {known}")

    skills_dir = getattr(args, "skills_dir", None)
    gate_file = getattr(args, "gate_file", None)
    gate_mode = getattr(args, "gate_mode", None)

    if len(targets) > 1 and any(v is not None for v in (skills_dir, gate_file, gate_mode)):
        raise ValueError("Cannot use --skills-dir, --gate-file, or --gate-mode with multiple target CLIs.")

    return [
        apply_overrides(target, skills_dir=skills_dir, gate_file=gate_file, gate_mode=gate_mode)
        for target in targets
    ]


def _print_action_report(action: str, report: ActionReport, dry_run: bool = False) -> None:
    """Format an `ActionReport` cleanly for terminal output."""
    prefix = "[dry-run] " if dry_run else ""
    gate_state = "updated" if report.gate_changed else "unchanged"
    skill_state = "updated" if report.skill_changed else "unchanged"
    cat_state = "updated" if report.catalog_changed else "unchanged"
    if action == "uninstall":
        gate_state = "removed" if report.gate_changed else "absent"
        skill_state = "removed" if report.skill_changed else "absent"
        print(
            f"{prefix}[{report.cli_id}] Uninstalled {report.display_name}: "
            f"gate={gate_state} ({format_display_path(report.gate_path)}), "
            f"skill={skill_state}, restored_skills={report.modified_skills}."
        )
    elif action == "install":
        print(
            f"{prefix}[{report.cli_id}] Installed {report.display_name}: "
            f"skills={report.total_skills}, gate={gate_state} ({format_display_path(report.gate_path)}), "
            f"SKILL.md={skill_state}, catalog={cat_state}, modified_skills={report.modified_skills}."
        )
    else:
        print(
            f"{prefix}[{report.cli_id}] {action.capitalize()} ({report.display_name}): "
            f"skills={report.total_skills}, catalog={cat_state}, modified_skills={report.modified_skills}."
        )
    for warn in report.warnings:
        print(f"  warning: {warn}", file=sys.stderr)
    for note in report.notes:
        print(f"  {note}")


def _print_status_report(status: StatusReport) -> None:
    """Format a `StatusReport` cleanly for terminal output."""
    freshness = "fresh" if status.catalog_fresh else ("stale" if status.catalog_exists else "missing")
    print(f"[{status.cli_id}] {status.display_name}")
    print(f"  skills_dir : {format_display_path(status.skills_dir)} ({status.total_skills} skills)")
    print(
        f"  gate       : {'installed' if status.gate_installed else 'missing'} "
        f"[{status.gate_mode}] ({format_display_path(status.gate_path)})"
    )
    print(f"  skill-md   : {'installed' if status.skill_installed else 'missing'}")
    print(f"  catalog    : {freshness}")
    if status.supports_disable_auto:
        print(
            f"  auto-invoc : {status.disabled_auto_count} disabled, "
            f"{status.enabled_auto_count} enabled"
        )
    else:
        print("  auto-invoc : not supported by this CLI")
    for warn in status.warnings:
        print(f"  warning    : {warn.path}: {warn.reason}")


def _cmd_list_clis(home: Path | None = None) -> int:
    adapters = load_all_adapters(home=home)
    detected_ids = {a.id for a in detect_installed_clis(adapters, home=home)}
    for cli_id in sorted(adapters):
        adapter = adapters[cli_id]
        marker = " [detected]" if cli_id in detected_ids else ""
        print(
            f"{cli_id:12s} {adapter.display_name}{marker}\n"
            f"             skills={adapter.skills_dir} | gate={adapter.gate.mode}:{adapter.gate.path}"
        )
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level `skill-advisor` argument parser."""
    parser = argparse.ArgumentParser(
        prog="skill-advisor",
        description="Modular two-step skill router and compact catalog generator for coding agent CLIs.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list-clis", help="List supported CLI adapters and detected installations.")

    p_install = sub.add_parser("install", help="Install Step 1 Gate, Step 2 SKILL.md, and catalog.")
    _add_target_flags(p_install, include_gate_overrides=True)
    p_install.add_argument(
        "--disable-auto",
        action="store_true",
        help="Set disable-model-invocation: true on other global skills (if CLI supports it).",
    )
    p_install.add_argument("--force", action="store_true", help="Overwrite an existing unmanaged gate file.")
    p_install.add_argument("--dry-run", action="store_true", help="Preview changes without modifying files.")

    p_sync = sub.add_parser("sync", help="Rebuild references/catalog.md from installed skills.")
    _add_target_flags(p_sync, include_gate_overrides=False)
    p_sync.add_argument(
        "--disable-auto",
        action="store_true",
        help="Set disable-model-invocation: true on other global skills (if CLI supports it).",
    )
    p_sync.add_argument("--dry-run", action="store_true", help="Preview changes without modifying files.")

    p_enable = sub.add_parser("enable", help="Re-enable model auto-invocation on specific skills.")
    p_enable.add_argument("skills", nargs="+", metavar="SKILL", help="Skill name(s) to re-enable.")
    _add_target_flags(p_enable, include_gate_overrides=False)
    p_enable.add_argument("--dry-run", action="store_true", help="Preview changes without modifying files.")

    p_restore = sub.add_parser("restore", help="Remove disable-model-invocation from all global skills.")
    _add_target_flags(p_restore, include_gate_overrides=False)
    p_restore.add_argument("--dry-run", action="store_true", help="Preview changes without modifying files.")

    p_status = sub.add_parser("status", aliases=["doctor"], help="Inspect installation health and catalog freshness.")
    _add_target_flags(p_status, include_gate_overrides=True)

    p_uninstall = sub.add_parser("uninstall", help="Remove skill-advisor gate, skill files, and optionally restore flags.")
    _add_target_flags(p_uninstall, include_gate_overrides=True)
    p_uninstall.add_argument(
        "--keep-auto-flags",
        action="store_true",
        help="Do not restore disable-model-invocation flags during uninstall.",
    )
    p_uninstall.add_argument("--dry-run", action="store_true", help="Preview changes without modifying files.")

    return parser


def main(argv: list[str] | None = None, home: Path | None = None) -> int:
    """CLI entry point returning an integer exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "list-clis":
            return _cmd_list_clis(home=home)

        targets = _resolve_targets(args, home=home)

        if args.command == "install":
            for target in targets:
                rep = install_cli(
                    target,
                    disable_auto=args.disable_auto,
                    force=args.force,
                    dry_run=args.dry_run,
                    home=home,
                )
                _print_action_report("install", rep, dry_run=args.dry_run)
        elif args.command == "sync":
            for target in targets:
                rep = sync_cli(
                    target,
                    disable_auto=args.disable_auto,
                    dry_run=args.dry_run,
                    home=home,
                )
                _print_action_report("sync", rep, dry_run=args.dry_run)
        elif args.command == "enable":
            for target in targets:
                rep = enable_skills(target, args.skills, dry_run=args.dry_run, home=home)
                _print_action_report("enable", rep, dry_run=args.dry_run)
        elif args.command == "restore":
            for target in targets:
                rep = restore_all(target, dry_run=args.dry_run, home=home)
                _print_action_report("restore", rep, dry_run=args.dry_run)
        elif args.command in ("status", "doctor"):
            for target in targets:
                _print_status_report(get_status(target, home=home))
        elif args.command == "uninstall":
            for target in targets:
                rep = uninstall_cli(
                    target,
                    restore_auto=not args.keep_auto_flags,
                    dry_run=args.dry_run,
                    home=home,
                )
                _print_action_report("uninstall", rep, dry_run=args.dry_run)
        return 0
    except (ValueError, FileExistsError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
