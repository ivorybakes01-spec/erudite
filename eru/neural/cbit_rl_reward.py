"""Review-gated structural and reference-semantic rewards for CBIT outputs."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
import re
from typing import Mapping, Sequence

from eru.neural.cbit_flan_t5 import CURRICULUM_DATA, _format_generated_output
from eru.neural.cbit_pointer import (
    DEFAULT_CORPUS_DIR,
    QUANTITY_DATA,
    PointerRecord,
    RulebookAssembler,
    _make_schema,
    load_pointer_records,
    parse_pointer_target,
)


DEFAULT_REFERENCE_DATA = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "english_to_cbit_rl"
    / "reward_candidates_v1.jsonl"
)
DEFAULT_HELDOUT_BENCHMARK = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "english_to_cbit_benchmark"
    / "review_set_v1.jsonl"
)
_SECTION_HEADERS = ("ACT:", "FRAMES:", "CONNECTIONS:")


@dataclass(frozen=True)
class ReviewedReference:
    record_id: str
    english: str
    record: PointerRecord
    review_actor: str
    review_authority: str
    reviewed_at: str


@dataclass(frozen=True)
class ReviewedReferenceSet:
    references: tuple[ReviewedReference, ...]
    schema: dict[str, tuple[str, ...]]

    @property
    def by_english(self) -> dict[str, ReviewedReference]:
        return {reference.english: reference for reference in self.references}


@dataclass(frozen=True)
class CandidateReward:
    structural_valid: bool
    semantic_status: str
    reward: float
    issues: tuple[str, ...]


def _read_jsonl(path: Path) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, start=1):
            if not line.strip():
                continue
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValueError(f"{path}:{line_number}: expected a JSON object")
            rows.append(row)
    return rows


def load_english_inputs(path: Path) -> frozenset[str]:
    return frozenset(
        _normalize_english(str(row["english"]))
        for row in _read_jsonl(path)
        if isinstance(row.get("english"), str)
    )


def _normalize_english(english: str) -> str:
    return " ".join(english.split()).casefold()


def _schema_with_references(
    base_schema: Mapping[str, Sequence[str]],
    records: Sequence[PointerRecord],
) -> dict[str, tuple[str, ...]]:
    labels = {name: set(values) for name, values in base_schema.items()}
    for record in records:
        labels["acts"].add(record.act)
        for frame in record.frames:
            labels["predicates"].add(frame.predicate)
            labels["modifiers"].add(frame.modifier)
            if frame.fourth != "NOTAPPLICABLEPARTCBIT":
                labels["fourth_roles"].add(frame.fourth_role)
        for link in record.links:
            labels["links"].add(link.role)
    return {
        name: tuple(sorted(values))
        for name, values in labels.items()
    }


def _parse_record(record_id: str, english: str, target: str) -> PointerRecord:
    formatted = _validate_frame_wire_format(target)
    return parse_pointer_target(record_id, "train", record_id, english, formatted)


def load_reviewed_references(
    path: Path,
    *,
    base_schema: Mapping[str, Sequence[str]],
    forbidden_english: Sequence[str] = (),
) -> ReviewedReferenceSet:
    """Load only explicitly user-reviewed translation references."""
    rows = _read_jsonl(path)
    if not rows:
        raise ValueError(f"{path}: no reward references found")

    forbidden = {_normalize_english(english) for english in forbidden_english}
    references: list[ReviewedReference] = []
    seen_english: set[str] = set()
    seen_ids: set[str] = set()
    parsed_records: list[PointerRecord] = []
    required_strings = (
        "id",
        "english",
        "target",
        "review_status",
        "review_actor",
        "review_authority",
        "reviewed_at",
    )
    for index, row in enumerate(rows, start=1):
        if row.get("review_status") != "reviewed":
            record_id = row.get("id", f"row-{index}")
            raise ValueError(
                f"{record_id}: review_status must be 'reviewed' before RL use"
            )
        missing = [
            field
            for field in required_strings
            if not isinstance(row.get(field), str) or not str(row[field]).strip()
        ]
        if missing:
            raise ValueError(
                f"{path}: row {index} is missing required review fields: "
                + ", ".join(missing)
            )
        record_id = str(row["id"])
        english = str(row["english"]).strip()
        target = str(row["target"])
        if record_id in seen_ids:
            raise ValueError(f"{record_id}: duplicate reward reference id")
        seen_ids.add(record_id)
        if row["review_authority"] != "user":
            raise ValueError(
                f"{record_id}: reward references require review_authority='user'"
            )
        if row.get("expected_status") != "TRANSLATE":
            raise ValueError(
                f"{record_id}: only explicitly reviewed TRANSLATE references are supported"
            )
        try:
            reviewed_at = datetime.fromisoformat(
                str(row["reviewed_at"]).replace("Z", "+00:00")
            )
        except ValueError as exc:
            raise ValueError(
                f"{record_id}: reviewed_at must be an ISO-8601 timestamp"
            ) from exc
        if reviewed_at.tzinfo is None or reviewed_at.utcoffset() is None:
            raise ValueError(f"{record_id}: reviewed_at must include a timezone")
        normalized_english = _normalize_english(english)
        if normalized_english in forbidden:
            raise ValueError(f"{record_id}: English input overlaps a held-out or SFT set")
        if normalized_english in seen_english:
            raise ValueError(f"{record_id}: duplicate English reward input")
        seen_english.add(normalized_english)
        record = _parse_record(record_id, english, target)
        parsed_records.append(record)
        references.append(
            ReviewedReference(
                record_id,
                english,
                record,
                str(row["review_actor"]).strip(),
                str(row["review_authority"]),
                str(row["reviewed_at"]),
            )
        )

    schema = _schema_with_references(base_schema, parsed_records)
    validator = RulebookAssembler(schema)
    normalized_references: list[ReviewedReference] = []
    for reference in references:
        normalized = validator.validate_record(reference.record)
        normalized_references.append(
            ReviewedReference(
                reference.record_id,
                reference.english,
                normalized,
                reference.review_actor,
                reference.review_authority,
                reference.reviewed_at,
            )
        )
    return ReviewedReferenceSet(tuple(normalized_references), schema)


def _validate_frame_wire_format(raw: str) -> str:
    formatted = _format_generated_output(raw)
    lines = [line.strip() for line in formatted.splitlines() if line.strip()]
    if not lines or lines[0] != "ACT:":
        raise ValueError("output must start with the ACT section")
    headers = [line for line in lines if line in _SECTION_HEADERS]
    if tuple(headers) != _SECTION_HEADERS:
        raise ValueError("output must contain ACT, FRAMES, and CONNECTIONS once and in order")
    frame_start = lines.index("FRAMES:") + 1
    connections_start = lines.index("CONNECTIONS:")
    frame_numbers = [
        int(match.group(1))
        for line in lines[frame_start:connections_start]
        if (match := re.fullmatch(r"FRAME\s+(\d+)", line)) is not None
    ]
    if not frame_numbers or frame_numbers != list(range(1, len(frame_numbers) + 1)):
        raise ValueError("frame declarations must be numbered consecutively from FRAME 1")
    return formatted


def validate_candidate_output(
    english: str,
    raw: str,
    *,
    schema: Mapping[str, Sequence[str]],
    record_id: str = "candidate",
) -> PointerRecord:
    """Parse and rulebook-validate a complete FLAN-T5 multi-frame candidate."""
    record = _parse_record(record_id, english, raw)
    validator = RulebookAssembler(
        {name: tuple(values) for name, values in schema.items()}
    )
    record = validator.validate_record(record)
    _validate_link_semantics(record)
    return record


def _validate_link_semantics(record: PointerRecord) -> None:
    conditional_links: dict[int, set[str]] = {}
    for link in record.links:
        source = record.frames[link.source_frame]
        target = record.frames[link.target_frame]

        if link.role in {"PROPERTY_OF", "RELATION_OF", "RELATIVE"}:
            if link.target_endpoint == "NONE":
                raise ValueError(
                    f"{record.record_id}: {link.role} must target a frame argument"
                )
            target_value = getattr(target, link.target_endpoint.casefold())
            if source.subject != target_value:
                raise ValueError(
                    f"{record.record_id}: {link.role} source subject does not match "
                    "the linked participant"
                )
        elif link.role == "TIME":
            if source.predicate != "TIME" or link.target_endpoint != "NONE":
                raise ValueError(
                    f"{record.record_id}: TIME links must originate at a TIME frame "
                    "and target a whole frame"
                )
        elif link.role in {"CONDITION", "RESULT"}:
            if source.predicate != "CONDITIONAL" or link.target_endpoint != "NONE":
                raise ValueError(
                    f"{record.record_id}: conditional links must originate at a "
                    "CONDITIONAL frame and target a whole frame"
                )
            conditional_links.setdefault(link.source_frame, set()).add(link.role)

    for frame_index, frame in enumerate(record.frames):
        if frame.predicate == "CONDITIONAL":
            roles = conditional_links.get(frame_index, set())
            if roles != {"CONDITION", "RESULT"}:
                raise ValueError(
                    f"{record.record_id}: CONDITIONAL frame {frame_index + 1} "
                    "requires CONDITION and RESULT links"
                )


def _semantic_signature(record: PointerRecord) -> tuple[object, ...]:
    return (
        record.act,
        record.frames,
        frozenset(record.links),
    )


def score_candidate(
    english: str,
    raw: str,
    *,
    references: Mapping[str, ReviewedReference],
    schema: Mapping[str, Sequence[str]],
) -> CandidateReward:
    """Give reward only for valid output matching a reviewed reference exactly."""
    try:
        candidate = validate_candidate_output(english, raw, schema=schema)
    except ValueError as exc:
        return CandidateReward(False, "not_evaluated", 0.0, (str(exc),))

    reference = references.get(english)
    if reference is None:
        return CandidateReward(
            True,
            "unknown",
            0.0,
            ("no explicitly reviewed reference exists for this English input",),
        )
    matches = _semantic_signature(candidate) == _semantic_signature(reference.record)
    return CandidateReward(
        True,
        "match" if matches else "mismatch",
        1.0 if matches else 0.0,
        (),
    )


def load_sft_corpus_and_schema(
    *,
    corpus_dir: Path = DEFAULT_CORPUS_DIR,
    multiframe_data: Path = CURRICULUM_DATA,
    quantity_data: Path = QUANTITY_DATA,
) -> tuple[tuple[PointerRecord, ...], dict[str, tuple[str, ...]]]:
    records = tuple(load_pointer_records(corpus_dir, multiframe_data, quantity_data))
    return records, _make_schema(records)
