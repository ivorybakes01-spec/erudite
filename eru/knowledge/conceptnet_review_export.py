"""Export bounded ConceptNet neighborhoods as audit records, never beliefs."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Iterable

from eru.knowledge.conceptnet_base import ConceptNetEnglish
from eru.knowledge.conceptnet_policy import review_assertion


def build_review_records(
    resource: ConceptNetEnglish,
    terms: Iterable[str],
    *,
    limit_per_term: int = 100,
    relation: str | None = None,
) -> tuple[dict, ...]:
    """Return deduplicated source review records for bounded exact-term queries."""
    if not 1 <= limit_per_term <= 1000:
        raise ValueError("limit_per_term must be between 1 and 1000")
    records: dict[str, dict] = {}
    for term in terms:
        normalized = " ".join(term.split())
        if not normalized:
            raise ValueError("terms must not contain empty values")
        for assertion in resource.lookup(
            normalized, limit=limit_per_term, relation=relation
        ):
            reviewed = review_assertion(assertion)
            uri = reviewed.get("assertion_uri")
            if not uri:
                continue
            records.setdefault(uri, reviewed)
    return tuple(records[key] for key in sorted(records))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export bounded ConceptNet source-review records as JSONL"
    )
    parser.add_argument("--term", action="append", required=True, help="Exact English term; repeatable")
    parser.add_argument("--relation", help="Optional ConceptNet relation filter")
    parser.add_argument("--limit-per-term", type=int, default=100)
    parser.add_argument("--database", type=Path, default=None)
    parser.add_argument("--output", type=Path, help="JSONL path; omit to write to stdout")
    args = parser.parse_args()

    resource = ConceptNetEnglish(args.database) if args.database else ConceptNetEnglish()
    records = build_review_records(
        resource, args.term, limit_per_term=args.limit_per_term, relation=args.relation
    )
    if args.output:
        if "approved" in args.output.parts:
            parser.error("audit exports must never be written under an approved directory")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        stream = args.output.open("w", encoding="utf-8")
    else:
        stream = sys.stdout
    try:
        for record in records:
            stream.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
    finally:
        if args.output:
            stream.close()
    print(
        json.dumps({
            "record_type": "conceptnet_review_export_summary",
            "records_exported": len(records),
            "truth_status": "NOT_ADJUDICATED",
            "candidate_records_created": 0,
            "approved_records_created": 0,
        }),
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
