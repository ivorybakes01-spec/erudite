"""Token-span pointer network for multi-frame English-to-CBit translation.

The model copies participant values by predicting source token boundaries. It
classifies canonical labels (predicate, act, modifier, and fourth-component
role) and predicts typed links between proposition frames. Frame indices are
utterance-local positions; persistent CBit IDs are assigned outside the model.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import random
import re
from typing import Sequence

import torch
from torch import nn


NA = "NOTAPPLICABLEPARTCBIT"
MAX_FRAMES = 4
LINK_TYPES = (
    "NONE", "CONTENT", "RELATIVE", "COORDINATION", "CAUSE", "CONDITION", "TIME",
    "RESULT", "PROPERTY_OF", "RELATION_OF",
)
ENDPOINTS = ("NONE", "SUBJECT", "OBJECT", "FOURTH")
TOKEN_RE = re.compile(r"[\w'-]+|[^\w\s]", re.UNICODE)
CHECKPOINT = (
    Path(__file__).with_name("checkpoints")
    / "english_to_cbit_pointer_predicate_grouped_120k.pt"
)
STRUCTURED_CHECKPOINT = (
    Path(__file__).with_name("checkpoints")
    / "english_to_cbit_pointer_structured_v2.pt"
)
QUANTITY_CHECKPOINT = (
    Path(__file__).with_name("checkpoints")
    / "english_to_cbit_pointer_quantity_v1.pt"
)
PROJECT_DATA = Path(__file__).resolve().parents[2] / "data"
MULTIFRAME_DATA = PROJECT_DATA / "english_to_cbit_pointer" / "pairs_structured_v2.jsonl"
QUANTITY_DATA = PROJECT_DATA / "english_to_cbit_pointer" / "pairs_quantity_v1.jsonl"
DEFAULT_CORPUS_DIR = PROJECT_DATA / "english_to_cbit_corpus_predicate_grouped"
PEOPLE = (
    "Avery", "Bailey", "Casey", "Dakota", "Emery", "Finley", "Gray", "Harper",
    "Indigo", "Jordan", "Kai", "Logan", "Morgan", "Nico", "Oakley", "Parker",
    "Quinn", "Riley", "Sage", "Taylor", "Uma", "Val", "Wren", "Zion",
)
_KNOWN_PROPER_NAMES = frozenset(
    name.casefold()
    for name in (
        *PEOPLE, "Amari", "Briar", "Cameron", "Drew", "Ellis", "Frankie",
        "Hayden", "Jules", "Kendall", "Lane", "Micah", "Noel", "Reese",
        "Shiloh", "Toby", "Winter",
    )
)
_IRREGULAR_SINGULARS = {
    "canvases": "canvas",
    "children": "child",
    "clothes": "clothing",
    "feet": "foot",
    "geese": "goose",
    "men": "man",
    "mice": "mouse",
    "people": "person",
    "teeth": "tooth",
    "women": "woman",
}
_INVARIANT_NOUNS = frozenset(
    {"canvas", "fish", "mathematics", "news", "series", "species"}
)
_NUMBER_WORDS = frozenset(
    "zero one two three four five six seven eight nine ten eleven twelve "
    "thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty "
    "thirty forty fifty sixty seventy eighty ninety hundred thousand".split()
)


def tokenize_with_spans(text: str) -> tuple[tuple[str, int, int], ...]:
    """Tokenize while retaining source offsets; punctuation cannot be pointed to."""
    return tuple((match.group(), match.start(), match.end()) for match in TOKEN_RE.finditer(text))


def split_english_document(text: str) -> tuple[str, ...]:
    """Split prose into approximate sentence-sized inputs for the sentence model."""
    without_headings = re.sub(r"(?m)^\s*={2,}.*?={2,}\s*$", "", text)
    sentences = []
    for paragraph in re.split(r"\n\s*\n", without_headings):
        sentences.extend(
            sentence.strip()
            for sentence in re.split(r'(?<=[.!?])\s+(?=[A-Z0-9"“])', paragraph)
            if sentence.strip()
        )
    return tuple(sentences)


def _norm(value: str) -> str:
    return " ".join(re.findall(r"[\w'-]+", value.replace("_", " ").casefold(), re.UNICODE))


def _symbol(value: str) -> str:
    normalized = re.sub(r"[^\w]", "_", value.upper(), flags=re.UNICODE)
    normalized = re.sub(r"_+", "_", normalized).strip("_")
    return normalized or "UNRESOLVED"


def _singularize_noun(value: str) -> str:
    word = value.casefold()
    if word in _IRREGULAR_SINGULARS:
        return _IRREGULAR_SINGULARS[word]
    if word in _INVARIANT_NOUNS or word in _KNOWN_PROPER_NAMES:
        return word
    if len(word) > 3 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith(("ches", "shes", "sses", "xes", "zes")):
        return word[:-2]
    if len(word) > 2 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def _singularize_phrase(value: str) -> str:
    words = _norm(value).split()
    if not words:
        return ""
    words[-1] = _singularize_noun(words[-1])
    return " ".join(words)


def _is_plural_surface(value: str) -> bool:
    words = _norm(value).split()
    return bool(words) and _singularize_noun(words[-1]) != words[-1]


def _normalize_quantity_value(value: str, field: str, predicate: str) -> str:
    if field == "object" and predicate == "AMOUNTNUM":
        normalized = _norm(value)
        if normalized in _NUMBER_WORDS or re.fullmatch(r"\d+", normalized):
            return _symbol(value)
        if normalized == "multiple" or _is_plural_surface(value):
            return "MULTIPLE"
    return _symbol(_singularize_phrase(value))


def _find_span(
    value: str, tokens: Sequence[str], *, quantity_aware: bool = False
) -> tuple[int, int] | None:
    wanted = _norm(value)
    if not wanted or wanted == NA.casefold():
        return None
    for start in range(len(tokens)):
        if not re.search(r"[\w]", tokens[start], re.UNICODE):
            continue
        for end in range(start + 1, len(tokens) + 1):
            if not re.search(r"[\w]", tokens[end - 1], re.UNICODE):
                break
            candidate = " ".join(tokens[start:end])
            if _norm(candidate) == wanted or (
                quantity_aware and _singularize_phrase(candidate) == wanted
            ):
                return start, end - 1
    return None


def _ordered_predicate_cues(text: str) -> tuple[str, ...] | None:
    from eru.neural.generate_cbit_training_data import (
        ACTION_FRAMES,
        EXPANDED_ACTION_FRAMES,
        INTRANSITIVE_FRAMES,
        RECIPIENT_FRAMES,
        SOURCE_FRAMES,
        _PAST_PARTICIPLES,
    )

    forms: dict[tuple[str, ...], set[str]] = {}
    frame_families = (
        (*ACTION_FRAMES, *EXPANDED_ACTION_FRAMES, *RECIPIENT_FRAMES, *SOURCE_FRAMES),
        INTRANSITIVE_FRAMES,
    )
    for family in frame_families:
        for frame in family:
            predicate, base, present, past, progressive = frame[:5]
            surfaces = (base, present, past, progressive, _PAST_PARTICIPLES.get(past, past))
            for surface in surfaces:
                tokens = tuple(token.casefold() for token in TOKEN_RE.findall(surface))
                if tokens:
                    forms.setdefault(tokens, set()).add(predicate)

    words = tuple(token.casefold() for token, _, _ in tokenize_with_spans(text))
    cues: list[str] = []
    index = 0
    while index < len(words):
        matches = [
            (surface, predicates)
            for surface, predicates in forms.items()
            if words[index:index + len(surface)] == surface
        ]
        if not matches:
            index += 1
            continue
        longest = max(len(surface) for surface, _ in matches)
        predicates = {
            predicate
            for surface, labels in matches
            if len(surface) == longest
            for predicate in labels
        }
        if len(predicates) != 1:
            return None
        cues.append(next(iter(predicates)))
        index += longest
    return tuple(cues)


@dataclass(frozen=True)
class PointerFrame:
    subject: str
    predicate: str
    object: str = NA
    fourth: str = NA
    modifier: str = NA

    @property
    def fourth_role(self) -> str:
        return self.fourth.partition(":")[0] if ":" in self.fourth else "PREDICATE_DEPENDENT"

    @property
    def fourth_value(self) -> str:
        return self.fourth.partition(":")[2] if ":" in self.fourth else self.fourth


@dataclass(frozen=True)
class PointerLink:
    source_frame: int
    role: str
    target_frame: int
    target_endpoint: str = "NONE"


@dataclass(frozen=True)
class PointerRecord:
    record_id: str
    split: str
    group_id: str
    english: str
    act: str
    frames: tuple[PointerFrame, ...]
    links: tuple[PointerLink, ...] = ()


def _quantity_normalize_record(record: PointerRecord) -> PointerRecord | None:
    tokens = tuple(token for token, _, _ in tokenize_with_spans(record.english))
    frames = list(record.frames)
    links = list(record.links)
    added: set[tuple[int, str, str]] = set()

    for frame_index, frame in enumerate(record.frames):
        if frame.predicate == "AMOUNTNUM":
            continue
        replacements: dict[str, str] = {}
        participant_fields = (
            ("subject", frame.subject, "SUBJECT"),
            ("object", frame.object, "OBJECT"),
            ("fourth", frame.fourth_value, "FOURTH"),
        )
        for field_name, value, endpoint in participant_fields:
            if value == NA:
                continue
            span = _find_span(value, tokens)
            if span is None:
                continue
            source_value = " ".join(tokens[span[0]:span[1] + 1])
            normalized = _singularize_phrase(source_value)
            if normalized == _norm(value):
                continue
            canonical = _symbol(normalized)
            if field_name == "subject":
                replacements["subject"] = canonical
            elif field_name == "object":
                replacements["object"] = canonical
            else:
                role = frame.fourth_role
                replacements["fourth"] = (
                    canonical if role == "PREDICATE_DEPENDENT" else f"{role}:{canonical}"
                )
            key = (frame_index, endpoint, canonical)
            if key not in added:
                amount_index = len(frames)
                frames.append(PointerFrame(canonical, "AMOUNTNUM", "MULTIPLE"))
                links.append(PointerLink(amount_index, "PROPERTY_OF", frame_index, endpoint))
                added.add(key)

        if replacements:
            frames[frame_index] = PointerFrame(
                replacements.get("subject", frame.subject),
                frame.predicate,
                replacements.get("object", frame.object),
                replacements.get("fourth", frame.fourth),
                frame.modifier,
            )

    if not added:
        return None
    if len(frames) > MAX_FRAMES:
        raise ValueError(
            f"{record.record_id}: quantity normalization requires {len(frames)} frames; "
            f"the pointer model supports at most {MAX_FRAMES}"
        )
    return PointerRecord(
        record.record_id,
        record.split,
        record.group_id,
        record.english,
        record.act,
        tuple(frames),
        tuple(links),
    )


def _correct_plural_subject_agreement(english: str, original_subject: str) -> str:
    if original_subject not in {"KEYS", "SHOES"}:
        return english
    pattern = re.compile(rf"(\b{re.escape(original_subject)}\s+)(is|was)\b", re.IGNORECASE)
    return pattern.sub(
        lambda match: match.group(1) + ("are" if match.group(2).casefold() == "is" else "were"),
        english,
        count=1,
    )


@dataclass(frozen=True)
class PointerDocumentPrediction:
    sentence_number: int
    english: str
    candidate: str
    review_status: str = "pending"


@dataclass(frozen=True)
class PointerSpanEvidence:
    frame_index: int
    field: str
    token_start: int
    token_end: int
    char_start: int
    char_end: int
    source_text: str
    normalized_value: str


@dataclass(frozen=True)
class PointerPrediction:
    record: PointerRecord
    span_evidence: tuple[PointerSpanEvidence, ...]


class RulebookAssembler:
    """Validate pointer evidence and assemble it into the CBIT frame format."""

    def __init__(self, schema: dict[str, tuple[str, ...]]) -> None:
        self.schema = schema

    def assemble(self, prediction: PointerPrediction) -> str:
        record = self.validate_record(prediction.record)
        self._validate_span_evidence(prediction)
        return serialize_pointer_record(record.act, record.frames, record.links)

    def validate_record(self, record: PointerRecord) -> PointerRecord:
        """Validate a frame record and return its rulebook-normalized form."""
        normalized = self._normalize_coordination(record)
        self._validate_record(normalized)
        return normalized

    def _normalize_coordination(self, record: PointerRecord) -> PointerRecord:
        if not any(link.role == "COORDINATION" for link in record.links):
            return record
        cues = _ordered_predicate_cues(record.english)
        if cues is None or len(cues) != len(record.frames):
            return record
        if not all(predicate in self.schema["predicates"] for predicate in cues):
            return record
        frames = tuple(
            PointerFrame(frame.subject, cues[index], frame.object, frame.fourth, frame.modifier)
            for index, frame in enumerate(record.frames)
        )
        return PointerRecord(
            record.record_id,
            record.split,
            record.group_id,
            record.english,
            record.act,
            frames,
            record.links,
        )

    def _validate_record(self, record: PointerRecord) -> None:
        labels = self.schema
        if not 1 <= len(record.frames) <= MAX_FRAMES:
            raise ValueError(f"{record.record_id}: frame count must be between 1 and {MAX_FRAMES}")
        if (
            record.act not in {"ASSERTION", "QUESTION", "CORRECTION", "EXPLANATION"}
            or record.act not in labels["acts"]
        ):
            raise ValueError(f"{record.record_id}: unsupported act {record.act!r}")

        for index, frame in enumerate(record.frames):
            if frame.subject == NA or not re.fullmatch(r"[A-Z][A-Z0-9_]*", frame.subject):
                raise ValueError(f"{record.record_id}: frame {index + 1} has invalid subject")
            if frame.predicate not in labels["predicates"]:
                raise ValueError(
                    f"{record.record_id}: frame {index + 1} has unsupported predicate "
                    f"{frame.predicate!r}"
                )
            if frame.object != NA and not re.fullmatch(r"[A-Z][A-Z0-9_]*", frame.object):
                raise ValueError(f"{record.record_id}: frame {index + 1} has invalid object")
            if frame.modifier != NA and frame.modifier not in labels["modifiers"]:
                raise ValueError(
                    f"{record.record_id}: frame {index + 1} has unsupported modifier "
                    f"{frame.modifier!r}"
                )
            if frame.fourth != NA:
                role, separator, value = frame.fourth.partition(":")
                if not re.fullmatch(r"[A-Z][A-Z0-9_]*", value):
                    raise ValueError(f"{record.record_id}: frame {index + 1} has invalid fourth value")
                if separator:
                    if role not in labels["fourth_roles"] or role in {
                        "NONE", "SUBJECT", "OBJECT", "MODIFIER", "PREDICATE"
                    }:
                        raise ValueError(
                            f"{record.record_id}: frame {index + 1} has unsupported fourth role "
                            f"{role!r}"
                        )
                elif "PREDICATE_DEPENDENT" not in labels["fourth_roles"]:
                    raise ValueError(
                        f"{record.record_id}: frame {index + 1} has an untyped fourth value"
                    )

        seen_links: set[tuple[int, str, int, str]] = set()
        for link in record.links:
            if link.role not in LINK_TYPES[1:] or link.role not in labels["links"]:
                raise ValueError(f"{record.record_id}: unsupported link role {link.role!r}")
            if not (0 <= link.source_frame < len(record.frames)):
                raise ValueError(f"{record.record_id}: link source frame out of range")
            if not (0 <= link.target_frame < len(record.frames)):
                raise ValueError(f"{record.record_id}: link target frame out of range")
            if link.source_frame == link.target_frame:
                raise ValueError(f"{record.record_id}: a link cannot target its own frame")
            if (
                link.target_endpoint not in ENDPOINTS
                or link.target_endpoint not in labels["endpoints"]
            ):
                raise ValueError(
                    f"{record.record_id}: unsupported link endpoint {link.target_endpoint!r}"
                )
            key = (link.source_frame, link.role, link.target_frame, link.target_endpoint)
            if key in seen_links:
                raise ValueError(f"{record.record_id}: duplicate frame connection")
            seen_links.add(key)

    def _validate_span_evidence(self, prediction: PointerPrediction) -> None:
        record = prediction.record
        tokens = tokenize_with_spans(record.english)
        expected: dict[tuple[int, str], str] = {}
        for frame_index, frame in enumerate(record.frames):
            expected[(frame_index, "subject")] = frame.subject
            if frame.object != NA:
                expected[(frame_index, "object")] = frame.object
            if frame.fourth != NA:
                expected[(frame_index, "fourth")] = frame.fourth_value

        found: dict[tuple[int, str], str] = {}
        for evidence in prediction.span_evidence:
            key = (evidence.frame_index, evidence.field)
            if key not in expected or key in found:
                raise ValueError(f"{record.record_id}: unexpected or duplicate pointer evidence {key}")
            if not (0 <= evidence.token_start <= evidence.token_end < len(tokens)):
                raise ValueError(f"{record.record_id}: pointer token span is out of range")
            char_start = tokens[evidence.token_start][1]
            char_end = tokens[evidence.token_end][2]
            if (evidence.char_start, evidence.char_end) != (char_start, char_end):
                raise ValueError(f"{record.record_id}: pointer character offsets do not match tokens")
            if record.english[char_start:char_end] != evidence.source_text:
                raise ValueError(f"{record.record_id}: pointer evidence does not match the source")
            if evidence.normalized_value != expected[key]:
                raise ValueError(f"{record.record_id}: pointer evidence does not support {key}")
            found[key] = evidence.normalized_value

        missing = expected.keys() - found.keys()
        if missing:
            raise ValueError(f"{record.record_id}: missing pointer evidence for {sorted(missing)}")


def parse_pointer_target(record_id: str, split: str, group_id: str, english: str, target: str) -> PointerRecord:
    """Read single-CBit, parenthesized-frame, and legacy named-slot targets."""
    from eru.neural.translator_contract import parse_translator_output

    if "FRAMES:" not in target:
        parsed = parse_translator_output(english, target)
        if not parsed.accepted or len(parsed.output.cbits) != 1:
            raise ValueError(f"{record_id}: expected one valid CBit or FRAMES target")
        cbit = parsed.output.cbits[0]
        fourth = NA
        if cbit.fourth_component is not None:
            role = cbit.fourth_role
            fourth = (cbit.fourth_component if role == "PREDICATE_DEPENDENT"
                      else f"{role}:{cbit.fourth_component}")
        frame = PointerFrame(cbit.subject, cbit.predicate, cbit.object, fourth, cbit.modifier or NA)
        return PointerRecord(record_id, split, group_id, english, parsed.output.act, (frame,))

    sections: dict[str, list[str]] = {}
    section = ""
    for line in target.splitlines():
        line = line.strip()
        if line in {"ACT:", "FRAMES:", "CONNECTIONS:"}:
            section = line[:-1]
            sections.setdefault(section, [])
        elif line:
            sections.setdefault(section, []).append(line)
    acts = sections.get("ACT", [])
    if len(acts) != 1:
        raise ValueError(f"{record_id}: ACT must contain one label")
    act = acts[0].upper()
    frames: list[PointerFrame] = []
    expected = ("SUBJECT", "PREDICATE", "OBJECT", "FOURTH", "MODIFIER")
    current: dict[str, str] | None = None
    frame_open = False
    for line in sections.get("FRAMES", []):
        if re.fullmatch(r"FRAME\s+\d+", line):
            if current is not None:
                frames.append(_finish_frame(record_id, current, expected))
                current = None
                frame_open = False
            if frame_open:
                raise ValueError(f"{record_id}: frame has no CBit")
            expected_number = len(frames) + 1
            if line != f"FRAME {expected_number}":
                raise ValueError(
                    f"{record_id}: frame declarations must be numbered consecutively"
                )
            current = {}
            frame_open = True
            continue
        if not frame_open:
            raise ValueError(f"{record_id}: field before FRAME declaration")
        if line.startswith("("):
            if current:
                raise ValueError(f"{record_id}: cannot mix CBit and named frame fields")
            parsed = parse_translator_output(
                english,
                f"ACT:\n{act}\n\nCBITS:\n{line}",
            )
            if not parsed.accepted or len(parsed.output.cbits) != 1:
                raise ValueError(f"{record_id}: malformed parenthesized CBit {line!r}")
            cbit = parsed.output.cbits[0]
            fourth = NA
            if cbit.fourth_component is not None:
                fourth = (
                    cbit.fourth_component
                    if cbit.fourth_role == "PREDICATE_DEPENDENT"
                    else f"{cbit.fourth_role}:{cbit.fourth_component}"
                )
            frames.append(
                PointerFrame(
                    cbit.subject,
                    cbit.predicate,
                    cbit.object,
                    fourth,
                    cbit.modifier or NA,
                )
            )
            frame_open = False
            current = None
            continue
        if current is None:
            current = {}
        key, sep, value = line.partition("=")
        if not sep or key not in expected or not value or key in current:
            raise ValueError(f"{record_id}: malformed frame field {line!r}")
        current[key] = value
    if current is not None:
        frames.append(_finish_frame(record_id, current, expected))
        frame_open = False
    if frame_open:
        raise ValueError(f"{record_id}: frame has no CBit")
    if not 1 <= len(frames) <= MAX_FRAMES:
        raise ValueError(f"{record_id}: frame count must be between 1 and {MAX_FRAMES}")

    links: list[PointerLink] = []
    pending: dict[str, str] = {}
    for line in sections.get("CONNECTIONS", []):
        key, sep, value = line.partition("=")
        if not sep or key not in {"FROM", "ROLE", "TO"} or key in pending:
            raise ValueError(f"{record_id}: malformed connection field {line!r}")
        pending[key] = value
        if len(pending) == 3:
            src = _parse_frame_ref(pending["FROM"], len(frames))
            tgt = pending["TO"]
            endpoint = "NONE"
            match = re.fullmatch(r"FRAME\s+(\d+)(?:\.(SUBJECT|OBJECT|FOURTH))?", tgt)
            if match is None:
                raise ValueError(f"{record_id}: invalid connection target {tgt!r}")
            target_frame = int(match.group(1)) - 1
            if not 0 <= target_frame < len(frames):
                raise ValueError(f"{record_id}: connection target frame out of range")
            endpoint = match.group(2) or "NONE"
            if pending["ROLE"] not in LINK_TYPES[1:]:
                raise ValueError(f"{record_id}: unsupported link role {pending['ROLE']!r}")
            links.append(PointerLink(src, pending["ROLE"], target_frame, endpoint))
            pending = {}
    if pending:
        raise ValueError(f"{record_id}: incomplete connection")
    if not sections.get("FRAMES") or "ACT" not in sections:
        raise ValueError(f"{record_id}: missing ACT or FRAMES section")
    return PointerRecord(record_id, split, group_id, english, act, tuple(frames), tuple(links))


def _finish_frame(record_id: str, values: dict[str, str], expected: Sequence[str]) -> PointerFrame:
    if tuple(values) != tuple(expected):
        raise ValueError(f"{record_id}: frame fields must appear in order {expected}")
    return PointerFrame(values["SUBJECT"], values["PREDICATE"], values["OBJECT"], values["FOURTH"], values["MODIFIER"])


def _parse_frame_ref(value: str, frame_count: int) -> int:
    match = re.fullmatch(r"FRAME\s+(\d+)", value)
    if match is None:
        raise ValueError(f"invalid connection source {value!r}")
    index = int(match.group(1)) - 1
    if not 0 <= index < frame_count:
        raise ValueError("connection source frame out of range")
    return index


def serialize_pointer_record_slots(
    act: str,
    frames: Sequence[PointerFrame],
    links: Sequence[PointerLink],
) -> str:
    """Serialize a record in the legacy named-slot frame format."""
    lines = ["ACT:", act, "", "FRAMES:"]
    for index, frame in enumerate(frames, 1):
        lines.extend((
            f"FRAME {index}", f"SUBJECT={frame.subject}", f"PREDICATE={frame.predicate}",
            f"OBJECT={frame.object}", f"FOURTH={frame.fourth}", f"MODIFIER={frame.modifier}", "",
        ))
    lines.append("CONNECTIONS:")
    for link in links:
        target = f"FRAME {link.target_frame + 1}"
        if link.target_endpoint != "NONE":
            target += f".{link.target_endpoint}"
        lines.extend((f"FROM=FRAME {link.source_frame + 1}", f"ROLE={link.role}", f"TO={target}"))
    return "\n".join(lines).rstrip()


def serialize_pointer_record(
    act: str,
    frames: Sequence[PointerFrame],
    links: Sequence[PointerLink],
) -> str:
    """Serialize each CBit in native parenthesized form with sentence metadata."""
    lines = ["ACT:", act, "", "FRAMES:"]
    for index, frame in enumerate(frames, 1):
        components = [frame.subject, frame.predicate, frame.object]
        if frame.fourth != NA:
            components.append(f"FOURTH={frame.fourth}")
        if frame.modifier != NA:
            components.append(f"MODIFIER={frame.modifier}")
        lines.extend((f"FRAME {index}", f"({' '.join(components)})", ""))
    lines.append("CONNECTIONS:")
    for link in links:
        target = f"FRAME {link.target_frame + 1}"
        if link.target_endpoint != "NONE":
            target += f".{link.target_endpoint}"
        lines.extend(
            (
                f"FROM=FRAME {link.source_frame + 1}",
                f"ROLE={link.role}",
                f"TO={target}",
            )
        )
    return "\n".join(lines).rstrip()


def generate_multiframe_data(path: str | Path = MULTIFRAME_DATA) -> int:
    """Write reproducible multi-frame examples for clauses and noun properties."""
    rows: list[tuple[str, str, str, tuple[PointerFrame, ...], tuple[PointerLink, ...]]] = []
    nouns = ("dog", "cat", "bird", "horse", "fox", "rabbit")
    # Complement/content clauses: the second proposition is what was told.
    for i, first in enumerate(PEOPLE):
        second = PEOPLE[(i + 7) % len(PEOPLE)]
        third = PEOPLE[(i + 13) % len(PEOPLE)]
        if len({first, second, third}) < 3:
            continue
        english = f"{first} told {second} that {third} slept yesterday."
        frames = (PointerFrame(first.upper(), "TELL", second.upper(), NA, "PAST"),
                  PointerFrame(third.upper(), "SLEEP", NA, NA, "PAST"))
        link = (PointerLink(0, "CONTENT", 1),)
        rows.append((f"content-{first}-{second}-{third}", english, "ASSERTION", frames, link))

    # Relative clauses attach the relative proposition to a specific argument.
    for i, person in enumerate(PEOPLE):
        first_noun = nouns[i % len(nouns)]
        second_noun = nouns[(i + 2) % len(nouns)]
        english = f"{person} saw the {first_noun} that chased the {second_noun}."
        frames = (PointerFrame(person.upper(), "SEE", first_noun.upper()),
                  PointerFrame(first_noun.upper(), "CHASE", second_noun.upper()))
        link = (PointerLink(1, "RELATIVE", 0, "OBJECT"),)
        rows.append((f"relative-{person}-{first_noun}-{second_noun}", english,
                     "ASSERTION", frames, link))

    # Coordinate clauses are represented independently and connected explicitly.
    verbs = (("reads", "READ", "book", "BOOK"), ("writes", "WRITE", "letter", "LETTER"),
             ("opens", "OPEN", "door", "DOOR"), ("carries", "CARRY", "map", "MAP"))
    for i, first in enumerate(PEOPLE):
        second = PEOPLE[(i + 11) % len(PEOPLE)]
        if first == second:
            continue
        left = verbs[i % len(verbs)]
        right = verbs[(i + 1) % len(verbs)]
        english = f"{first} {left[0]} the {left[2]}, and {second} {right[0]} the {right[2]}."
        frames = (PointerFrame(first.upper(), left[1], left[3]),
                  PointerFrame(second.upper(), right[1], right[3]))
        link = (PointerLink(0, "COORDINATION", 1),)
        rows.append((f"coord-{first}-{second}-{left[1]}-{right[1]}", english,
                     "ASSERTION", frames, link))

    sizes = ("small", "large", "tiny", "heavy", "wide", "narrow")
    materials = ("brass", "cedar", "silver", "wooden", "copper", "glass", "wool", "iron")
    objects = ("compass", "cabinet", "banner", "bowl", "telescope", "gate")
    actions = (("cleaned", "CLEAN"), ("carried", "CARRY"), ("opened", "OPEN"), ("built", "BUILD"))
    for i, person in enumerate(PEOPLE):
        size = sizes[i % len(sizes)]
        material = materials[(i * 3) % len(materials)]
        obj = objects[(i * 5) % len(objects)]
        action, predicate = actions[i % len(actions)]
        english = f"{person} {action} the {size} {material} {obj} yesterday."
        frames = (
            PointerFrame(person.upper(), predicate, obj.upper(), NA, "PAST"),
            PointerFrame(obj.upper(), "SIZE", size.upper()),
            PointerFrame(obj.upper(), "MATERIAL", material.upper()),
        )
        links = (
            PointerLink(1, "PROPERTY_OF", 0, "OBJECT"),
            PointerLink(2, "PROPERTY_OF", 0, "OBJECT"),
        )
        group = f"properties-{person}-{predicate}-{obj}-{size}-{material}"
        rows.append((group, english, "ASSERTION", frames, links))

    map_regions = ("ravine", "river", "island", "valley", "coast", "forest")
    for i, person in enumerate(PEOPLE):
        region = map_regions[i % len(map_regions)]
        english = f"{person} drew a map of the {region}."
        frames = (
            PointerFrame(person.upper(), "DRAW", "MAP"),
            PointerFrame("MAP", "DEPICTS", region.upper()),
        )
        links = (PointerLink(1, "RELATION_OF", 0, "OBJECT"),)
        group = f"map-relation-{person}-{region}"
        rows.append((group, english, "ASSERTION", frames, links))

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as stream:
        for group, english, act, frames, links in rows:
            bucket = int.from_bytes(hashlib.sha256(group.encode()).digest()[:4], "big") % 100
            split = "test" if bucket < 10 else "val" if bucket < 20 else "train"
            target = serialize_pointer_record(act, frames, links)
            record_id = "ptr-" + hashlib.sha256((group + english).encode()).hexdigest()[:20]
            stream.write(json.dumps({"id": record_id, "split": split, "group_id": group,
                                     "english": english, "target": target}, ensure_ascii=False) + "\n")
    return len(rows)


def _vocab(values: Sequence[str]) -> tuple[str, ...]:
    return tuple(sorted(set(values)))


class PointerCBitModel(nn.Module):
    """BiGRU token encoder, span pointers, frame classifiers, and link head."""

    def __init__(self, label_schema: dict[str, tuple[str, ...]], *, char_dim: int = 32,
                 hidden_dim: int = 96, dropout: float = 0.15, max_frames: int = MAX_FRAMES) -> None:
        super().__init__()
        self.label_schema = label_schema
        self.char_dim = char_dim
        self.hidden_dim = hidden_dim
        self.dropout_probability = dropout
        self.max_frames = max_frames
        self.char_embedding = nn.Embedding(259, char_dim, padding_idx=0)
        self.token_encoder = nn.GRU(char_dim, char_dim, batch_first=True, bidirectional=True)
        self.context_encoder = nn.GRU(char_dim * 2, hidden_dim, batch_first=True, bidirectional=True)
        dim = hidden_dim * 2
        self.dropout = nn.Dropout(dropout)
        self.frame_queries = nn.Parameter(torch.randn(max_frames, dim) * 0.02)
        self.frame_count_head = nn.Linear(dim, max_frames)
        self.act_head = nn.Linear(dim, len(label_schema["acts"]))
        self.key_projection = nn.Linear(dim, dim, bias=False)
        self.pointer_query = nn.ModuleDict({f"{name}_{bound}": nn.Linear(dim, dim, bias=False)
                                            for name in ("subject", "object", "fourth")
                                            for bound in ("start", "end")})
        self.pointer_score = nn.ModuleDict({f"{name}_{bound}": nn.Linear(dim, 1, bias=False)
                                            for name in ("subject", "object", "fourth")
                                            for bound in ("start", "end")})
        self.class_heads = nn.ModuleDict({
            name: nn.Linear(dim, len(label_schema[name]))
            for name in ("predicates", "fourth_roles", "modifiers")
        })
        self.object_present = nn.Linear(dim, 1)
        self.fourth_present = nn.Linear(dim, 1)
        self.link_head = nn.Sequential(nn.Linear(dim * 4, dim), nn.Tanh(), nn.Linear(dim, len(label_schema["links"])))
        self.endpoint_head = nn.Linear(dim * 4, len(label_schema["endpoints"]))

    def _encode(self, chars: torch.Tensor, token_mask: torch.Tensor):
        batch, tokens, width = chars.shape
        embedded = self.dropout(self.char_embedding(chars.reshape(batch * tokens, width)))
        lengths = chars.ne(0).sum(-1).reshape(-1).clamp_min(1).cpu()
        packed = nn.utils.rnn.pack_padded_sequence(embedded, lengths, batch_first=True, enforce_sorted=False)
        _, final = self.token_encoder(packed)
        token_features = torch.cat((final[-2], final[-1]), dim=-1).reshape(batch, tokens, -1)
        contextual, _ = self.context_encoder(self.dropout(token_features))
        contextual = self.dropout(contextual)
        summary = (contextual * token_mask.unsqueeze(-1)).sum(1) / token_mask.sum(1, keepdim=True).clamp_min(1)
        return contextual, summary

    def forward(self, chars: torch.Tensor, token_mask: torch.Tensor, pointer_mask: torch.Tensor):
        encoded, summary = self._encode(chars, token_mask)
        bsz = chars.shape[0]
        q = summary[:, None, :] + self.frame_queries[None, :, :]
        keys = self.key_projection(encoded)
        result = {
            "frame_count": self.frame_count_head(summary),
            "act": self.act_head(summary),
            "object_present": self.object_present(q).squeeze(-1),
            "fourth_present": self.fourth_present(q).squeeze(-1),
        }
        for name in ("subject", "object", "fourth"):
            for bound in ("start", "end"):
                head = f"{name}_{bound}"
                query = self.pointer_query[head](q)
                scores = self.pointer_score[head](torch.tanh(keys[:, None, :, :] + query[:, :, None, :])).squeeze(-1)
                result[head] = scores.masked_fill(~pointer_mask[:, None, :], torch.finfo(scores.dtype).min)
        for name in ("predicates", "fourth_roles", "modifiers"):
            result[name] = self.class_heads[name](q)
        left = q[:, :, None, :].expand(-1, -1, self.max_frames, -1)
        right = q[:, None, :, :].expand(-1, self.max_frames, -1, -1)
        pair = torch.cat((left, right, left * right, left - right), dim=-1)
        result["links"] = self.link_head(pair)
        result["endpoints"] = self.endpoint_head(pair)
        return result


def generate_quantity_data(
    path: str | Path = QUANTITY_DATA,
    *,
    corpus_dir: str | Path = DEFAULT_CORPUS_DIR,
) -> int:
    """Create a separate normalized corpus for plural participant frames."""
    from eru.neural.cbit_supervised_translation import load_pairs

    source_pairs = load_pairs(corpus_dir)
    existing_english = {pair.english for pair in source_pairs}
    records: list[PointerRecord] = []
    for pair in source_pairs:
        original = parse_pointer_target(
            pair.record_id, pair.split, pair.group_id or pair.record_id, pair.english, pair.target
        )
        normalized = _quantity_normalize_record(original)
        if normalized is not None:
            corrected_english = _correct_plural_subject_agreement(
                original.english, original.frames[0].subject
            )
            if corrected_english != original.english:
                normalized = PointerRecord(
                    normalized.record_id,
                    normalized.split,
                    normalized.group_id,
                    corrected_english,
                    normalized.act,
                    normalized.frames,
                    normalized.links,
                )
            records.append(normalized)

    extra: list[PointerRecord] = []

    def add(group: str, english: str, frames: tuple[PointerFrame, ...],
            links: tuple[PointerLink, ...] = ()) -> None:
        bucket = int.from_bytes(hashlib.sha256(("quantity-v1:" + group).encode()).digest()[:4], "big") % 10
        split = "train" if bucket < 8 else "val" if bucket == 8 else "test"
        record_id = "ptr-quantity-" + hashlib.sha256((group + english).encode()).hexdigest()[:20]
        extra.append(PointerRecord(record_id, split, group, english, "ASSERTION", frames, links))

    plural_subjects = (
        ("artist", "artists", "DANCE", "dancing"),
        ("child", "children", "SLEEP", "sleeping"),
        ("visitor", "visitors", "ARRIVE", "arriving"),
        ("runner", "runners", "RUN", "running"),
        ("teacher", "teachers", "LAUGH", "laughing"),
        ("seal", "seals", "SWIM", "swimming"),
        ("student", "students", "WAIT", "waiting"),
        ("bird", "birds", "FALL", "falling"),
    )
    for singular, plural, predicate, verb in plural_subjects:
        english = f"The {plural} are {verb}."
        frames = (
            PointerFrame(singular.upper(), predicate, NA, NA, "PROGRESSIVE"),
            PointerFrame(singular.upper(), "AMOUNTNUM", "MULTIPLE"),
        )
        links = (PointerLink(1, "PROPERTY_OF", 0, "SUBJECT"),)
        add(f"plural-subject-{singular}-{predicate}", english, frames, links)

    plural_objects = (
        ("Avery", "FIND", "found", "key", "keys", "PAST"),
        ("Bailey", "CARRY", "carried", "shoe", "shoes", "PAST"),
        ("Casey", "WASH", "washed", "clothing", "clothes", "PAST"),
        ("Dakota", "CLOSE", "closed", "box", "boxes", "PAST"),
        ("Emery", "READ", "read", "letter", "letters", "PAST"),
        ("Finley", "WATCH", "watched", "bird", "birds", "PAST"),
        ("Gray", "CLEAN", "cleaned", "watch", "watches", "PAST"),
    )
    for person, predicate, verb, singular, plural, modifier in plural_objects:
        english = f"{person} {verb} the {plural}."
        frames = (
            PointerFrame(person.upper(), predicate, singular.upper(), NA, modifier),
            PointerFrame(singular.upper(), "AMOUNTNUM", "MULTIPLE"),
        )
        links = (PointerLink(1, "PROPERTY_OF", 0, "OBJECT"),)
        add(f"plural-object-{predicate}-{singular}", english, frames, links)

    english = "Harper carried the red balloons."
    frames = (
        PointerFrame("HARPER", "CARRY", "BALLOON"),
        PointerFrame("BALLOON", "AMOUNTNUM", "MULTIPLE"),
        PointerFrame("BALLOON", "COLOR", "RED"),
    )
    links = (
        PointerLink(1, "PROPERTY_OF", 0, "OBJECT"),
        PointerLink(2, "PROPERTY_OF", 0, "OBJECT"),
    )
    add("plural-object-property-balloon", english, frames, links)

    english = "Quinn washed the wool clothes."
    frames = (
        PointerFrame("QUINN", "WASH", "CLOTHING"),
        PointerFrame("CLOTHING", "AMOUNTNUM", "MULTIPLE"),
        PointerFrame("CLOTHING", "MATERIAL", "WOOL"),
    )
    links = (
        PointerLink(1, "PROPERTY_OF", 0, "OBJECT"),
        PointerLink(2, "PROPERTY_OF", 0, "OBJECT"),
    )
    add("plural-object-property-clothing", english, frames, links)

    explicit_counts = (
        ("Riley planted four red roses.", "PLANT", "ROSE", "FOUR", "RED"),
        ("Sage opened two boxes.", "OPEN", "BOX", "TWO", None),
        ("Morgan carried three books.", "CARRY", "BOOK", "THREE", None),
    )
    for english, predicate, singular, amount, color in explicit_counts:
        frames = [
            PointerFrame(
                english.split()[0].upper(),
                predicate,
                singular,
            ),
            PointerFrame(singular, "AMOUNTNUM", amount),
        ]
        links = [PointerLink(1, "PROPERTY_OF", 0, "OBJECT")]
        if color is not None:
            frames.append(PointerFrame(singular, "COLOR", color))
            links.append(PointerLink(2, "PROPERTY_OF", 0, "OBJECT"))
        add(f"explicit-count-{predicate}-{singular}-{amount}", english,
            tuple(frames), tuple(links))

    extra_inputs = [record.english for record in extra]
    if len(set(extra_inputs)) != len(extra_inputs):
        raise ValueError("quantity examples contain duplicate English inputs")
    overlaps = sorted(set(extra_inputs) & existing_english)
    if overlaps:
        raise ValueError(
            "quantity examples overlap the source corpus: " + ", ".join(overlaps[:5])
        )
    records.extend(extra)

    groups: dict[str, set[str]] = {}
    seen_inputs = set(existing_english)
    for record in records:
        groups.setdefault(record.group_id, set()).add(record.split)
        if record.english in seen_inputs and record.english not in existing_english:
            raise ValueError(f"{record.record_id}: duplicate quantity English input")
        for field in record.frames:
            for name, value in (("subject", field.subject), ("object", field.object),
                                ("fourth", field.fourth_value)):
                if value != NA and _find_span(value, tuple(
                    token for token, _, _ in tokenize_with_spans(record.english)
                ), quantity_aware=True) is None:
                    if name == "object" and field.predicate == "AMOUNTNUM" and value == "MULTIPLE":
                        if _find_span(field.subject, tuple(
                            token for token, _, _ in tokenize_with_spans(record.english)
                        ), quantity_aware=True) is not None:
                            continue
                    raise ValueError(
                        f"{record.record_id}: quantity target {name}={value!r} cannot align"
                    )
        seen_inputs.add(record.english)
    if any(len(splits) > 1 for splits in groups.values()):
        raise ValueError("quantity training group crosses train/val/test splits")

    def output_labels(record: PointerRecord) -> set[str]:
        labels = {record.act}
        for frame in record.frames:
            labels.update((frame.predicate, frame.modifier))
            if frame.fourth != NA:
                labels.add(frame.fourth_role)
        labels.update(link.role for link in record.links)
        return labels

    train_labels = {
        label for record in records if record.split == "train"
        for label in output_labels(record)
    }
    grouped_records: dict[str, list[PointerRecord]] = {}
    for record in records:
        grouped_records.setdefault(record.group_id, []).append(record)
    promoted_groups = set()
    for group_id, group_records in grouped_records.items():
        if group_records[0].split == "train":
            continue
        group_labels = set().union(*(output_labels(record) for record in group_records))
        if group_labels - train_labels:
            promoted_groups.add(group_id)
            train_labels.update(group_labels)
    if promoted_groups:
        records = [
            PointerRecord(record.record_id, "train", record.group_id, record.english,
                          record.act, record.frames, record.links)
            if record.group_id in promoted_groups else record
            for record in records
        ]

    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8") as stream:
        for record in sorted(records, key=lambda item: item.record_id):
            target = serialize_pointer_record(record.act, record.frames, record.links)
            parse_pointer_target(
                record.record_id, record.split, record.group_id, record.english, target
            )
            stream.write(json.dumps({
                "id": record.record_id,
                "split": record.split,
                "group_id": record.group_id,
                "english": record.english,
                "target": target,
            }, ensure_ascii=False, sort_keys=True) + "\n")
    return len(records)


def _char_encode_records(records: Sequence[PointerRecord], indices: Sequence[int]):
    batch_words: list[list[str]] = []
    token_offsets = []
    for index in indices:
        found = tokenize_with_spans(records[index].english)
        words = [item[0] for item in found]
        batch_words.append(words)
        token_offsets.append(found)
    max_tokens = max(map(len, batch_words))
    max_chars = max(len(word.encode("utf-8")) for words in batch_words for word in words)
    chars = torch.zeros(len(indices), max_tokens, max_chars, dtype=torch.long)
    mask = torch.zeros(len(indices), max_tokens, dtype=torch.bool)
    pointer = torch.zeros_like(mask)
    for bi, words in enumerate(batch_words):
        for ti, word in enumerate(words):
            encoded = list(word.encode("utf-8"))
            chars[bi, ti, :len(encoded)] = torch.tensor([b + 3 for b in encoded])
            mask[bi, ti] = True
            pointer[bi, ti] = bool(re.search(r"[\w]", word, re.UNICODE))
    return chars, mask, pointer, batch_words, token_offsets


def _make_schema(records: Sequence[PointerRecord]) -> dict[str, tuple[str, ...]]:
    frames = [frame for record in records if record.split == "train" for frame in record.frames]
    links = [link for record in records if record.split == "train" for link in record.links]
    return {
        "acts": _vocab([record.act for record in records if record.split == "train"]),
        "predicates": _vocab([frame.predicate for frame in frames]),
        "fourth_roles": _vocab(["NONE", *(frame.fourth_role for frame in frames if frame.fourth != NA)]),
        "modifiers": _vocab([NA, *(frame.modifier for frame in frames)]),
        "links": _vocab(["NONE", *(link.role for link in links)]),
        "endpoints": _vocab(ENDPOINTS),
    }


def _index_map(schema):
    return {key: {value: i for i, value in enumerate(values)} for key, values in schema.items()}


def _make_targets(
    records, indices, words, offsets, maps, max_frames, *, quantity_aware: bool = False
):
    batch = len(indices)
    target = {"frame_count": torch.zeros(batch, dtype=torch.long),
              "act": torch.zeros(batch, dtype=torch.long)}
    for name in ("subject", "object", "fourth"):
        for bound in ("start", "end"):
            target[f"{name}_{bound}"] = torch.zeros(batch, max_frames, dtype=torch.long)
    target["object_present"] = torch.zeros(batch, max_frames)
    target["fourth_present"] = torch.zeros(batch, max_frames)
    for name, schema_key in (("predicates", "predicates"), ("fourth_roles", "fourth_roles"), ("modifiers", "modifiers")):
        target[name] = torch.zeros(batch, max_frames, dtype=torch.long)
    target["links"] = torch.full((batch, max_frames, max_frames), maps["links"]["NONE"], dtype=torch.long)
    target["endpoints"] = torch.zeros(batch, max_frames, max_frames, dtype=torch.long)
    for bi, rid in enumerate(indices):
        record = records[rid]
        target["frame_count"][bi] = len(record.frames) - 1
        target["act"][bi] = maps["acts"][record.act]
        for fi, frame in enumerate(record.frames):
            field_values = {"subject": frame.subject, "object": frame.object, "fourth": frame.fourth_value}
            for name, value in field_values.items():
                applies = value != NA
                if name == "subject" and not applies:
                    raise ValueError(f"{record.record_id}: subject cannot be absent")
                if name == "object": target["object_present"][bi, fi] = float(applies)
                if name == "fourth": target["fourth_present"][bi, fi] = float(applies)
                if applies:
                    alignment_value = value
                    if (
                        quantity_aware
                        and name == "object"
                        and frame.predicate == "AMOUNTNUM"
                        and value == "MULTIPLE"
                    ):
                        alignment_value = frame.subject
                    span = _find_span(
                        alignment_value, words[bi], quantity_aware=quantity_aware
                    )
                    if span is None:
                        raise ValueError(f"{record.record_id}: cannot align {name}={value!r} to input tokens")
                    for bound, pos in zip(("start", "end"), span):
                        target[f"{name}_{bound}"][bi, fi] = pos
            target["predicates"][bi, fi] = maps["predicates"][frame.predicate]
            role = frame.fourth_role if frame.fourth != NA else "NONE"
            target["fourth_roles"][bi, fi] = maps["fourth_roles"][role]
            target["modifiers"][bi, fi] = maps["modifiers"][frame.modifier]
        for link in record.links:
            source, dest = link.source_frame, link.target_frame
            target["links"][bi, source, dest] = maps["links"][link.role]
            target["endpoints"][bi, source, dest] = maps["endpoints"][link.target_endpoint]
    return target


def _loss(outputs, targets, batch_size, schema, *, optimizer=None):
    training = optimizer is not None
    names = ("frame_count", "act", "subject_start", "subject_end", "object_present",
             "object_start", "object_end", "fourth_present", "fourth_start", "fourth_end",
             "predicates", "fourth_roles", "modifiers", "links", "endpoints")
    total = outputs["act"].new_zeros(())
    with torch.set_grad_enabled(training):
        losses = []
        losses.append(nn.functional.cross_entropy(outputs["frame_count"], targets["frame_count"]))
        losses.append(nn.functional.cross_entropy(outputs["act"], targets["act"]))
        frame_mask = torch.arange(MAX_FRAMES)[None, :] < (targets["frame_count"][:, None] + 1)
        link_mask = frame_mask[:, :, None] & frame_mask[:, None, :]
        eye = torch.eye(MAX_FRAMES, dtype=torch.bool)[None, :, :]
        link_mask = link_mask & ~eye
        for name in ("subject", "object", "fourth"):
            if name != "subject":
                present = targets[f"{name}_present"].bool() & frame_mask
                losses.append(nn.functional.binary_cross_entropy_with_logits(
                    outputs[f"{name}_present"][frame_mask], targets[f"{name}_present"][frame_mask]))
            else:
                present = frame_mask
            for bound in ("start", "end"):
                logits = outputs[f"{name}_{bound}"][present]
                gold = targets[f"{name}_{bound}"][present]
                losses.append(nn.functional.cross_entropy(logits, gold) if gold.numel() else total)
        for name in ("predicates", "fourth_roles", "modifiers"):
            losses.append(nn.functional.cross_entropy(outputs[name][frame_mask], targets[name][frame_mask]))
        if link_mask.any():
            losses.append(nn.functional.cross_entropy(outputs["links"][link_mask], targets["links"][link_mask]))
        else:
            losses.append(total)
        positive_links = link_mask & targets["links"].ne(schema["links"].index("NONE"))
        if positive_links.any():
            losses.append(nn.functional.cross_entropy(outputs["endpoints"][positive_links], targets["endpoints"][positive_links]))
        else:
            losses.append(total)
        total = sum(losses) / len(losses)
        if training:
            optimizer.zero_grad(set_to_none=True)
            total.backward()
            nn.utils.clip_grad_norm_(optimizer.param_groups[0]["params"], 1.0)
            optimizer.step()
    return float(total.detach())


def load_pointer_records(
    corpus_dir: str | Path,
    multiframe_path: str | Path = MULTIFRAME_DATA,
    quantity_path: str | Path | None = None,
):
    from eru.neural.cbit_supervised_translation import load_pairs

    pairs = load_pairs(corpus_dir)
    quantity_records: list[PointerRecord] = []
    quantity_ids: set[str] = set()
    if quantity_path is not None:
        path = Path(quantity_path)
        if not path.is_file():
            raise FileNotFoundError(f"quantity-aware corpus does not exist: {path}")
        with path.open(encoding="utf-8") as stream:
            for line_no, line in enumerate(stream, 1):
                if not line.strip():
                    continue
                item = json.loads(line)
                record = parse_pointer_target(
                    str(item["id"]), item["split"], str(item["group_id"]),
                    item["english"], item["target"]
                )
                if record.record_id in quantity_ids:
                    raise ValueError(f"{path}:{line_no}: duplicate quantity record id")
                quantity_ids.add(record.record_id)
                quantity_records.append(record)

    records = [
        parse_pointer_target(
            row.record_id, row.split, row.group_id or row.record_id, row.english, row.target
        )
        for row in pairs
        if row.record_id not in quantity_ids
    ]
    path = Path(multiframe_path)
    if path.exists():
        with path.open(encoding="utf-8") as stream:
            for line_no, line in enumerate(stream, 1):
                if not line.strip():
                    continue
                item = json.loads(line)
                records.append(parse_pointer_target(str(item["id"]), item["split"], str(item["group_id"]),
                                                    item["english"], item["target"]))
    records.extend(quantity_records)
    groups: dict[str, set[str]] = {}
    for record in records:
        groups.setdefault(record.group_id, set()).add(record.split)
    if any(len(splits) > 1 for splits in groups.values()):
        raise ValueError("pointer training group crosses train/val/test splits")
    return tuple(records)


def _training_indices_for_epoch(
    single_train: Sequence[int],
    multi_train: Sequence[int],
    *,
    max_single_frames: int,
    multiframe_repeat: int,
    seed: int,
    epoch: int,
) -> list[int]:
    single_indices = list(single_train)
    random.Random(seed + epoch).shuffle(single_indices)
    indices = single_indices[:max_single_frames] + list(multi_train) * multiframe_repeat
    random.Random(seed + epoch + 1_000_000).shuffle(indices)
    return indices


def train_pointer(records: Sequence[PointerRecord], *, epochs: int = 1, batch_size: int = 64,
                  learning_rate: float = 0.001, dropout: float = 0.15, seed: int = 1729,
                  max_single_frames: int = 12000, multiframe_repeat: int = 100,
                  quantity_aware: bool = False,
                  initial_checkpoint: str | Path | None = None):
    all_train = [i for i, row in enumerate(records) if row.split == "train"]
    all_val = [i for i, row in enumerate(records) if row.split == "val"]
    single_train = [i for i in all_train if len(records[i].frames) == 1]
    multi_train = [i for i in all_train if len(records[i].frames) > 1]
    single_val = [i for i in all_val if len(records[i].frames) == 1]
    multi_val = [i for i in all_val if len(records[i].frames) > 1]
    random.Random(seed + 1).shuffle(single_val)
    val_ids = single_val[:1000] + multi_val
    if (not single_train and not multi_train) or not val_ids:
        raise ValueError("pointer training needs train and validation records")
    schema = _make_schema(records)
    maps = _index_map(schema)
    torch.set_num_threads(min(4, torch.get_num_threads()))
    torch.manual_seed(seed)
    random.seed(seed)
    model = PointerCBitModel(schema, dropout=dropout)
    if initial_checkpoint is not None:
        payload = torch.load(initial_checkpoint, map_location="cpu", weights_only=True)
        expected_labels = {key: list(values) for key, values in schema.items()}
        if (
            payload.get("task") != "english_to_cbit_pointer"
            or payload.get("format_version") != 1
            or payload.get("labels") != expected_labels
        ):
            raise ValueError("initial checkpoint is incompatible with the training label schema")
        model.load_state_dict(payload["state_dict"])
    optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate, weight_decay=0.01)
    best_loss = float("inf")
    best = None
    for epoch in range(1, epochs + 1):
        train_ids = _training_indices_for_epoch(
            single_train,
            multi_train,
            max_single_frames=max_single_frames,
            multiframe_repeat=multiframe_repeat,
            seed=seed,
            epoch=epoch,
        )
        model.train()
        train_losses = []
        batches_per_epoch = (len(train_ids) + batch_size - 1) // batch_size
        for batch_number, start in enumerate(range(0, len(train_ids), batch_size), 1):
            ids = train_ids[start:start + batch_size]
            chars, mask, pointer, words, offsets = _char_encode_records(records, ids)
            targets = _make_targets(
                records, ids, words, offsets, maps, MAX_FRAMES,
                quantity_aware=quantity_aware
            )
            out = model(chars, mask, pointer)
            train_losses.append(_loss(out, targets, len(ids), schema, optimizer=optimizer))
            if batch_number % 50 == 0:
                print(
                    f"Epoch {epoch}/{epochs} batch {batch_number}/{batches_per_epoch}",
                    flush=True,
                )
        model.eval()
        val_losses = []
        with torch.no_grad():
            for start in range(0, len(val_ids), batch_size):
                ids = val_ids[start:start + batch_size]
                chars, mask, pointer, words, offsets = _char_encode_records(records, ids)
                targets = _make_targets(
                    records, ids, words, offsets, maps, MAX_FRAMES,
                    quantity_aware=quantity_aware
                )
                val_losses.append(_loss(model(chars, mask, pointer), targets, len(ids), schema))
        val_loss = sum(val_losses) / max(len(val_losses), 1)
        print(f"Epoch {epoch}/{epochs} train_loss={sum(train_losses)/max(len(train_losses), 1):.4f} val_loss={val_loss:.4f} "
              f"(train rows={len(train_ids)}, multi-frame={len(multi_train)}; val rows={len(val_ids)}, multi-frame={len(multi_val)})", flush=True)
        if val_loss < best_loss:
            best_loss = val_loss
            best = {k: v.detach().clone() for k, v in model.state_dict().items()}
    if best is not None:
        model.load_state_dict(best)
    return model, schema, best_loss


def save_pointer(
    model: PointerCBitModel,
    schema,
    path: str | Path = CHECKPOINT,
    *,
    quantity_aware: bool = False,
):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"task": "english_to_cbit_pointer", "format_version": 1,
                "architecture": "token_span_pointer_multiframe_bigru",
                "config": {"char_dim": model.char_dim, "hidden_dim": model.hidden_dim,
                           "dropout": model.dropout_probability, "max_frames": model.max_frames},
                "quantity_aware": quantity_aware,
                "labels": {key: list(values) for key, values in schema.items()},
                "state_dict": model.state_dict()}, path)
    return path


class PointerTranslator:
    def __init__(self, checkpoint: str | Path = CHECKPOINT):
        payload = torch.load(checkpoint, map_location="cpu", weights_only=True)
        if payload.get("task") != "english_to_cbit_pointer" or payload.get("format_version") != 1:
            raise ValueError("unsupported pointer checkpoint")
        schema = {key: tuple(value) for key, value in payload["labels"].items()}
        self.schema = schema
        self.maps = _index_map(schema)
        self.quantity_aware = bool(payload.get("quantity_aware", False))
        self.model = PointerCBitModel(schema, **payload["config"])
        self.model.load_state_dict(payload["state_dict"])
        self.model.eval()
        self.assembler = RulebookAssembler(schema)

    @torch.no_grad()
    def predict(self, english: str) -> PointerPrediction:
        if not english.strip():
            raise ValueError("English input must not be empty")
        temp = PointerRecord("input", "test", "input", english, self.schema["acts"][0],
                             (PointerFrame("X", self.schema["predicates"][0]),))
        chars, mask, pointer, words, offsets = _char_encode_records((temp,), (0,))
        output = self.model(chars, mask, pointer)
        frames_n = int(output["frame_count"].argmax(-1)[0]) + 1
        labels = self.schema
        evidence: list[PointerSpanEvidence] = []

        def decode_span(name, fi, predicate):
            start = int(output[f"{name}_start"][0, fi].argmax())
            end = int(output[f"{name}_end"][0, fi].argmax())
            end = max(start, min(end, len(words[0]) - 1))
            selected = " ".join(words[0][start:end + 1]).strip(".,!?;:")
            if self.quantity_aware:
                normalized = _normalize_quantity_value(selected, name, predicate)
            else:
                normalized = _symbol(selected)
            evidence.append(PointerSpanEvidence(
                fi,
                name,
                start,
                end,
                offsets[0][start][1],
                offsets[0][end][2],
                english[offsets[0][start][1]:offsets[0][end][2]],
                normalized,
            ))
            return normalized

        frames = []
        for fi in range(frames_n):
            predicate = labels["predicates"][int(output["predicates"][0, fi].argmax())]
            subject = decode_span("subject", fi, predicate)
            obj = (
                NA
                if output["object_present"][0, fi].sigmoid() < .5
                else decode_span("object", fi, predicate)
            )
            role_index = int(output["fourth_roles"][0, fi].argmax())
            role = labels["fourth_roles"][role_index]
            if role == "NONE" or output["fourth_present"][0, fi].sigmoid() < .5:
                fourth = NA
            else:
                val = decode_span("fourth", fi, predicate)
                fourth = val if role == "PREDICATE_DEPENDENT" else f"{role}:{val}"
            modifier = labels["modifiers"][int(output["modifiers"][0, fi].argmax())]
            frames.append(PointerFrame(subject, predicate, obj, fourth, modifier))
        links = []
        none = labels["links"].index("NONE")
        for src in range(frames_n):
            for tgt in range(frames_n):
                if src == tgt:
                    continue
                role_idx = int(output["links"][0, src, tgt].argmax())
                if role_idx == none:
                    continue
                endpoint_idx = int(output["endpoints"][0, src, tgt].argmax())
                links.append(PointerLink(src, labels["links"][role_idx], tgt,
                                         labels["endpoints"][endpoint_idx]))
        act = labels["acts"][int(output["act"][0].argmax())]
        record = PointerRecord("input", "test", "input", english, act, tuple(frames), tuple(links))
        return PointerPrediction(record, tuple(evidence))

    def translate(self, english: str) -> str:
        return self.assembler.assemble(self.predict(english))

    def translate_document(self, english: str) -> tuple[PointerDocumentPrediction, ...]:
        """Translate a document one sentence at a time; outputs remain review candidates."""
        sentences = split_english_document(english)
        if not sentences:
            raise ValueError("English document must contain at least one sentence")
        return tuple(
            PointerDocumentPrediction(index, sentence, self.translate(sentence))
            for index, sentence in enumerate(sentences, 1)
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus-dir", type=Path, default=DEFAULT_CORPUS_DIR)
    parser.add_argument("--multiframe-data", type=Path, default=MULTIFRAME_DATA)
    parser.add_argument("--quantity-data", type=Path,
                        help="include a separate quantity-normalized corpus during training")
    parser.add_argument(
        "--checkpoint",
        type=Path,
        help="checkpoint to load for translation or write after training",
    )
    parser.add_argument(
        "--initialize-from",
        type=Path,
        help="continue training from a compatible pointer checkpoint",
    )
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=256)
    parser.add_argument("--max-single-frames", type=int, default=120000,
                        help="maximum single-frame training rows sampled per epoch")
    parser.add_argument("--multiframe-repeat", type=int, default=100,
                        help="repeat factor for multi-frame training rows")
    parser.add_argument("--generate-multiframe-data", action="store_true",
                        help="write the controlled multi-frame training pairs and exit")
    parser.add_argument("--generate-quantity-data", action="store_true",
                        help="write a separate quantity-normalized corpus and exit")
    translate_group = parser.add_mutually_exclusive_group()
    translate_group.add_argument("--translate", help="translate one sentence using a trained pointer checkpoint")
    translate_group.add_argument("--translate-file", type=Path,
                                 help="translate a UTF-8 document sentence by sentence as JSONL review candidates")
    args = parser.parse_args()
    if args.generate_multiframe_data and args.generate_quantity_data:
        parser.error("choose only one corpus-generation option")
    if args.generate_multiframe_data:
        print(f"Wrote {generate_multiframe_data(args.multiframe_data)} multi-frame rows to {args.multiframe_data}")
        return
    if args.generate_quantity_data:
        output = args.quantity_data or QUANTITY_DATA
        count = generate_quantity_data(output, corpus_dir=args.corpus_dir)
        print(f"Wrote {count} quantity-aware rows to {output}")
        return
    if args.translate is not None:
        print(PointerTranslator(args.checkpoint or CHECKPOINT).translate(args.translate))
        return
    if args.translate_file is not None:
        document = args.translate_file.read_text(encoding="utf-8")
        predictions = PointerTranslator(args.checkpoint or CHECKPOINT).translate_document(document)
        for prediction in predictions:
            print(json.dumps({
                "sentence_number": prediction.sentence_number,
                "english": prediction.english,
                "candidate": prediction.candidate,
                "review_status": prediction.review_status,
            }, ensure_ascii=False))
        return
    records = load_pointer_records(
        args.corpus_dir, args.multiframe_data, args.quantity_data
    )
    quantity_aware = args.quantity_data is not None
    model, schema, val_loss = train_pointer(
        records,
        epochs=args.epochs,
        batch_size=args.batch_size,
        max_single_frames=args.max_single_frames,
        multiframe_repeat=args.multiframe_repeat,
        quantity_aware=quantity_aware,
        initial_checkpoint=args.initialize_from,
    )
    default_checkpoint = (
        QUANTITY_CHECKPOINT if quantity_aware else STRUCTURED_CHECKPOINT
    )
    path = save_pointer(
        model, schema, args.checkpoint or default_checkpoint,
        quantity_aware=quantity_aware,
    )
    print(f"Pointer checkpoint: {path}; validation loss={val_loss:.4f}; records={len(records)}")


if __name__ == "__main__":
    main()
