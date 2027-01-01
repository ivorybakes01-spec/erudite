"""Strict structural and core-model validation for isolated CBit candidate corpora.

This validator does not adjudicate truth or approve knowledge. It validates
stored CBit tuple structure, CandidateEnvelope v2 semantics, registered
predicates, provenance links, and corpus-level duplicate identities.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

from eru.knowledge.candidate_envelope import CandidateEnvelope
from eru.knowledge.core.triple_reasoner import TripleReasoner
from eru.knowledge.graph.relations import RELATIONS


_CBIT_TRIPLE = re.compile(r"^\\(([A-Z][A-Z0-9_]*) ([A-Z][A-Z0-9_]*) ([A-Z][A-Z0-9_]*)\\)$")


class CandidateCorpusValidationError(ValueError):
    """Raised when a candidate corpus violates its structural contract."""


def parse_cbit_triple(value: str) -> tuple[str, str, str]:
    """Parse the repository's stored three-component parenthesized CBit form.

    This is intentionally not the English language parser. It accepts only
    the canonical uppercase entity/predicate/entity triple serialization.
    """
    if not isinstance(value, str):
        raise CandidateCorpusValidationError("CBit must be a string")
    match = _CBIT_TRIPLE.fullmatch(value.strip())
    if match is None:
        raise CandidateCorpusValidationError(
            f"unsupported or malformed stored CBit triple: {value!r}"
        )
    return match.group(1), match.group(2), match.group(3)


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        raise CandidateCorpusValidationError(f"missing required file: {path}")
    records: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise CandidateCorpusValidationError(
                f"{path}:{line_number}: invalid JSON: {exc}"
            ) from exc
        if not isinstance(value, dict):
            raise CandidateCorpusValidationError(
                f"{path}:{line_number}: each JSONL record must be an object"
            )
        records.append(value)
    return records


def validate_candidate_pair(
    candidate: dict[str, Any],
    envelope_record: dict[str, Any],
    reasoner: TripleReasoner | None = None,
) -> tuple[str, str, str]:
    """Validate one candidate/envelope pair against enums and the core CBit model."""
    if candidate.get("record_type") != "candidate_proposition":
        raise CandidateCorpusValidationError("candidate record_type is invalid")
    candidate_id = candidate.get("candidate_id")
    if not isinstance(candidate_id, str) or not candidate_id:
        raise CandidateCorpusValidationError("candidate_id must be a non-empty string")
    if candidate.get("status") not in {
        "DRAFT", "CANDIDATE", "NEEDS_REVIEW", "REJECTED", "APPROVED", "SUPERSEDED"
    }:
        raise CandidateCorpusValidationError(f"{candidate_id}: unknown lifecycle status")
    cbit = candidate.get("cbit")
    if envelope_record.get("candidate_id") != candidate_id:
        raise CandidateCorpusValidationError(f"{candidate_id}: envelope candidate_id mismatch")
    if envelope_record.get("cbit") != cbit:
        raise CandidateCorpusValidationError(f"{candidate_id}: envelope CBit mismatch")
    envelope = CandidateEnvelope.from_dict(envelope_record)
    if envelope.cbit != cbit:
        raise CandidateCorpusValidationError(f"{candidate_id}: envelope CBit mismatch")
    subject, predicate, obj = parse_cbit_triple(cbit)
    if predicate not in RELATIONS:
        raise CandidateCorpusValidationError(
            f"{candidate_id}: unregistered predicate {predicate}"
        )
    model = reasoner or TripleReasoner()
    model.create_cbit(model.entity(subject), predicate, model.entity(obj))
    return subject, predicate, obj


def validate_batch(batch_dir: Path) -> dict[str, Any]:
    """Validate one batch directory and its paired source/provenance records."""
    candidates = _read_jsonl(batch_dir / "candidates.jsonl")
    envelopes = _read_jsonl(batch_dir / "candidate_envelopes.jsonl")
    batch_id = batch_dir.name
    if len(candidates) != len(envelopes):
        raise CandidateCorpusValidationError(
            f"{batch_id}: {len(candidates)} candidates but {len(envelopes)} envelopes"
        )
    candidate_ids = [record.get("candidate_id") for record in candidates]
    envelope_ids = [record.get("candidate_id") for record in envelopes]
    if len(set(candidate_ids)) != len(candidate_ids):
        raise CandidateCorpusValidationError(f"{batch_id}: duplicate candidate IDs")
    if len(set(envelope_ids)) != len(envelope_ids):
        raise CandidateCorpusValidationError(f"{batch_id}: duplicate envelope IDs")
    if set(candidate_ids) != set(envelope_ids):
        raise CandidateCorpusValidationError(f"{batch_id}: candidate/envelope ID sets differ")
    envelope_by_id = {record["candidate_id"]: record for record in envelopes}
    reasoner = TripleReasoner()
    predicates: Counter[str] = Counter()
    for candidate in candidates:
        parse = validate_candidate_pair(
            candidate, envelope_by_id[candidate["candidate_id"]], reasoner
        )
        predicates[parse[1]] += 1

    root = batch_dir.parents[1]
    source_path = root / "sources" / batch_id / "sources.jsonl"
    provenance_path = root / "sources" / batch_id / "provenance.jsonl"
    sources = _read_jsonl(source_path)
    provenance = _read_jsonl(provenance_path)
    source_ids = {record.get("source_id") for record in sources}
    candidate_id_set = set(candidate_ids)
    for record in provenance:
        if record.get("candidate_id") not in candidate_id_set:
            raise CandidateCorpusValidationError(
                f"{batch_id}: provenance references unknown candidate"
            )
        if record.get("source_id") not in source_ids:
            raise CandidateCorpusValidationError(
                f"{batch_id}: provenance references unknown source"
            )
    for candidate in candidates:
        for provenance_id in candidate.get("provenance_ids", []):
            if provenance_id not in {record.get("provenance_id") for record in provenance}:
                raise CandidateCorpusValidationError(
                    f"{candidate['candidate_id']}: missing provenance record {provenance_id}"
                )
    return {
        "batch_id": batch_id,
        "candidates": len(candidates),
        "envelopes": len(envelopes),
        "sources": len(sources),
        "provenance": len(provenance),
        "predicates": dict(sorted(predicates.items())),
        "statuses": dict(sorted(Counter(r["status"] for r in candidates).items())),
    }


def validate_corpus(knowledge_root: Path) -> dict[str, Any]:
    """Validate all candidate batches and report exact duplicate CBit strings."""
    candidate_root = knowledge_root / "candidates"
    batch_dirs = sorted(
        path for path in candidate_root.iterdir()
        if path.is_dir() and (path / "candidates.jsonl").is_file()
    )
    reports = [validate_batch(path) for path in batch_dirs]
    seen: dict[str, str] = {}
    duplicates: list[dict[str, str]] = []
    for batch_dir in batch_dirs:
        for candidate in _read_jsonl(batch_dir / "candidates.jsonl"):
            cbit = candidate["cbit"]
            if cbit in seen:
                duplicates.append({
                    "cbit": cbit,
                    "first_batch": seen[cbit],
                    "second_batch": batch_dir.name,
                })
            else:
                seen[cbit] = batch_dir.name
    return {
        "batches": len(reports),
        "candidates": sum(r["candidates"] for r in reports),
        "envelopes": sum(r["envelopes"] for r in reports),
        "sources": sum(r["sources"] for r in reports),
        "provenance": sum(r["provenance"] for r in reports),
        "duplicate_cbits": duplicates,
        "batch_reports": reports,
    }


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "knowledge_root",
        nargs="?",
        type=Path,
        default=Path("knowledge"),
        help="knowledge directory (default: ./knowledge)",
    )
    args = parser.parse_args()
    try:
        report = validate_corpus(args.knowledge_root)
    except (CandidateCorpusValidationError, OSError, ValueError) as exc:
        print(json.dumps({"valid": False, "error": str(exc)}, indent=2))
        return 1
    report["valid"] = not report["duplicate_cbits"]
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
