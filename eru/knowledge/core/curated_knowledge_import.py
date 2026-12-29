"""Import curated CBit catalogs into a persistent Eru workspace snapshot."""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Sequence

from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.general_knowledge import apply_general_knowledge
from eru.knowledge.core.humanities_knowledge import apply_humanities_knowledge


DEFAULT_WORKSPACE = Path("data/eru_workbench_workspace.json")


def import_curated_knowledge(
    interface: DeveloperInterface,
    catalogs: Sequence[str] = ("general", "humanities"),
):
    """Apply selected catalogs to an existing interface without promotion."""
    selected = tuple(catalogs)
    if not selected or any(item not in {"general", "humanities"} for item in selected):
        raise ValueError("catalogs must contain general and/or humanities")
    reports = []
    if "general" in selected:
        reports.append(apply_general_knowledge(interface))
    if "humanities" in selected:
        reports.append(apply_humanities_knowledge(interface))
    return tuple(reports)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Import curated CBit catalogs into a persistent Eru workspace."
    )
    parser.add_argument(
        "--workspace",
        type=Path,
        default=DEFAULT_WORKSPACE,
        help=f"workspace snapshot to load/update (default: {DEFAULT_WORKSPACE})",
    )
    parser.add_argument(
        "--catalog",
        choices=("general", "humanities"),
        action="append",
        dest="catalogs",
        help="catalog to import; repeat to select both (default: both)",
    )
    args = parser.parse_args(argv)
    workspace = args.workspace.expanduser()
    workspace.parent.mkdir(parents=True, exist_ok=True)

    if workspace.is_file():
        interface = DeveloperInterface.load(str(workspace))
        print(f"Loaded existing workspace: {workspace}")
    else:
        interface = DeveloperInterface()
        print(f"Creating new workspace: {workspace}")

    catalogs = tuple(args.catalogs or ("general", "humanities"))
    reports = import_curated_knowledge(interface, catalogs)
    interface.save(str(workspace))

    for report in reports:
        print(
            f"{report.knowledge_id}: {report.total_entries} entries; "
            f"{report.new_evidence} new evidence; "
            f"{report.reused_evidence} reused evidence"
        )
        for domain, count in report.domain_counts:
            print(f"  {domain}: {count}")
    total = sum(report.total_entries for report in reports)
    added = sum(report.new_evidence for report in reports)
    reused = sum(report.reused_evidence for report in reports)
    print(
        f"Saved workspace: {workspace}\n"
        f"Catalog entries: {total}; new evidence: {added}; "
        f"reused evidence: {reused}"
    )
    print("No propositions were promoted and no inference rules were activated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
