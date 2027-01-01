"""Strict structural and core-model validation for isolated CBit candidate corpora.

This validator does not adjudicate truth or approve knowledge. It validates
stored CBit tuple structure, CandidateEnvelope v2 semantics, open-vocabulary
predicates, provenance links, and reports corpus-level duplicate identities.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from eru.knowledge.candidate_envelope import CandidateEnvelope
from eru.knowledge.core.triple_reasoner import TripleReasoner


_CBIT_TRIPLE = re.compile(
    r"^\\(([A-Z][A-Z0-9_]*) ([^()\\r\\n]+) ([A-Z][A-Z0-9_]*)\\)$"
)


class CandidateCorpusValidationError(ValueError):
    """Raised when a candidate corpus violates its structural contract."""


def parse_cbit_triple(value: str) -> tuple[str, str, str]:
    """Parse the stored three-component parenthesized CBit triple form.

    This is deliberately not the English language parser. It accepts only
    uppercase entity/predicate/entity tuple serialization.
    """
    if not isinstance(value, str):
        raise CandidateCorpusValidationError("CBit must be a string")
    match = _CBIT_TRIPLE.fullmatch(value.strip())
    if match is None:
        raise CandidateCorpusValidationError(
            f"unsupported or malformed stored CBit triple: {value!r}"
        )
    subject, predicate, obj = match.groups()
    if predicate != predicate.strip() or not predicate:
        raise CandidateCorpusValidationError(
            f"predicate must be non-empty and have no surrounding whitespace: {value!r}"
        )
    return subject, predicate, obj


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
    # CBit predicates are open vocabulary. RELATIONS supplies optional
    # metadata for predicates with registered inference semantics; absence
    # from that registry is not a structural or CBit validity failure.
    model = reasoner or TripleReasoner()
    model.create_cbit(model.entity(subject), predicate, model.entity(obj))
    return subject, predicate, obj


def validate_batch(
    batch_dir: Path,
    *,
    corpus_candidate_ids: set[str] | None = None,
    corpus_source_ids: set[str] | None = None,
    corpus_provenance_ids: set[str] | None = None,
) -> dict[str, Any]:
    """Validate one batch while allowing provenance to cite corpus-wide records.

    Candidate, source, and provenance identifiers are globally addressable.
    A source discovered in one batch may support a candidate stored in another;
    local-only validation remains available when the optional corpus sets are
    omitted.
    """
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
        parsed = validate_candidate_pair(
            candidate, envelope_by_id[candidate["candidate_id"]], reasoner
        )
        predicates[parsed[1]] += 1

    knowledge_root = batch_dir.parents[1]
    source_path = knowledge_root / "sources" / batch_id / "sources.jsonl"
    provenance_path = knowledge_root / "sources" / batch_id / "provenance.jsonl"
    sources = _read_jsonl(source_path)
    provenance = _read_jsonl(provenance_path)
    source_ids = corpus_source_ids or {record.get("source_id") for record in sources}
    candidate_id_set = corpus_candidate_ids or set(candidate_ids)
    provenance_ids = corpus_provenance_ids or {
        record.get("provenance_id") for record in provenance
    }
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
            if provenance_id not in provenance_ids:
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
    """Validate supported batches and scan all batches for exact CBit duplicates.

    Legacy candidate batches without CandidateEnvelope v2 are counted and
    reported as skipped rather than silently treated as validated.
    """
    candidate_root = knowledge_root / "candidates"
    batch_dirs = sorted(
        path for path in candidate_root.iterdir()
        if path.is_dir() and (path / "candidates.jsonl").is_file()
    )
    supported = [path for path in batch_dirs if (path / "candidate_envelopes.jsonl").is_file()]
    skipped = [path.name for path in batch_dirs if path not in supported]
    # Provenance links may legitimately connect a source record in one batch
    # to a candidate stored in another. Build corpus-wide identifier sets
    # before validating individual batch files.
    all_candidate_ids: set[str] = set()
    all_source_ids: set[str] = set()
    all_provenance_ids: set[str] = set()
    for path in batch_dirs:
        all_candidate_ids.update(
            record.get("candidate_id")
            for record in _read_jsonl(path / "candidates.jsonl")
        )
        batch_id = path.name
        all_source_ids.update(
            record.get("source_id")
            for record in _read_jsonl(
                knowledge_root / "sources" / batch_id / "sources.jsonl"
            )
        )
        all_provenance_ids.update(
            record.get("provenance_id")
            for record in _read_jsonl(
                knowledge_root / "sources" / batch_id / "provenance.jsonl"
            )
        )

    reports: list[dict[str, Any]] = []
    invalid_batches: list[dict[str, str]] = []
    for path in supported:
        try:
            reports.append(validate_batch(
                path,
                corpus_candidate_ids=all_candidate_ids,
                corpus_source_ids=all_source_ids,
                corpus_provenance_ids=all_provenance_ids,
            ))
        except CandidateCorpusValidationError as exc:
            invalid_batches.append({"batch_id": path.name, "error": str(exc)})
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
        "candidate_batches": len(batch_dirs),
        "validated_batches": len(reports),
        "skipped_legacy_batches_without_envelope_v2": skipped,
        "invalid_batches": invalid_batches,
        "validated_candidates": sum(r["candidates"] for r in reports),
        "validated_envelopes": sum(r["envelopes"] for r in reports),
        "validated_sources": sum(r["sources"] for r in reports),
        "validated_provenance": sum(r["provenance"] for r in reports),
        "duplicate_cbits_across_all_batches": duplicates,
        "deduplication_review_required": bool(duplicates),
        "structurally_valid": not skipped and not invalid_batches,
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
    report["structurally_valid"] = (
        not report["skipped_legacy_batches_without_envelope_v2"]
        and not report["invalid_batches"]
    )
    report["deduplication_review_required"] = bool(
        report["duplicate_cbits_across_all_batches"]
    )
    # Exact duplicate CBits are review warnings, not malformed propositions.
    # Keep them visible without blocking structural/core-model validation.
    report["valid"] = report["structurally_valid"]
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
