"""Guided, human-confirmed CBit candidate builder.

This tool never parses the source sentence. It records the sentence as context,
then asks the user to construct each CBit from a reviewed predicate catalogue.
The saved JSONL record is an application-level candidate envelope, not evidence.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable

from eru.runtime.cbit_conversation import parse_cbit_tuple

_LABEL = re.compile(r"^[A-Z][A-Z0-9_]*$")
FREQUENCIES = ("SOMETIMES", "OCCASIONALLY", "RARELY", "OFTEN", "FREQUENTLY", "USUALLY", "ALWAYS", "NEVER")
PREVALENCES = ("MOSTLY", "MAINLY", "PREDOMINANTLY")
MODIFIERS = ("PAST", "FUTURE", "PROGRESSIVE", "NEGATED")
LINK_ROLES = ("CONTENT", "RELATIVE", "COORDINATION", "CAUSE", "BEFORE", "CONDITION", "RESULT", "TIME", "PROPERTY_OF", "RELATION_OF")
LINK_DESCRIPTIONS = {
    "CONTENT": "TELL frame -> the proposition it reports or embeds (often introduced by 'that').",
    "RELATIVE": "Relative-clause frame ('who', 'which', or 'that') -> the exact participant it describes.",
    "COORDINATION": "First clause -> second clause in source order for an explicit 'and'; not causation.",
    "CAUSE": "Cause event -> effect event; only with explicit 'because' or equivalent causal wording.",
    "BEFORE": "Earlier event -> later event; only with explicit 'before' or equivalent temporal wording.",
    "CONDITION": "'If' operator -> antecedent clause.",
    "RESULT": "IF/CONDITIONAL operator -> consequence clause introduced by 'then' or its equivalent.",
    "TIME": "TIME frame ('yesterday', 'at noon') -> the event or proposition it locates.",
    "PROPERTY_OF": "Property frame -> the exact participant that has the property.",
    "RELATION_OF": "Relation frame -> the exact participant it elaborates.",
}
MODIFIER_DESCRIPTIONS = {
    "PAST": "The event is explicitly in the past.",
    "FUTURE": "The event has a supported future reading, such as 'will'.",
    "PROGRESSIVE": "The event is described as ongoing.",
    "NEGATED": "Simple explicit event negation only; not quantifier or scope interactions.",
}
FREQUENCY_DESCRIPTIONS = {
    "SOMETIMES": "Occurs on some occasions.",
    "OCCASIONALLY": "Occurs occasionally.",
    "RARELY": "Occurs rarely.",
    "OFTEN": "Occurs often.",
    "FREQUENTLY": "Occurs frequently.",
    "USUALLY": "Usually occurs.",
    "ALWAYS": "Always occurs in the stated reference.",
    "NEVER": "No occurrences; a frequency label, not general sentence negation.",
}
PREVALENCE_DESCRIPTIONS = {
    "MOSTLY": "Applies to most relevant instances; qualitative, not a percentage.",
    "MAINLY": "Applies mainly to relevant instances; qualitative, not a percentage.",
    "PREDOMINANTLY": "Applies predominantly to relevant instances; qualitative, not a percentage.",
}
ROLE_DESCRIPTIONS = {
    "RECIPIENT": "Participant receiving the transferred item.",
    "SOURCE": "Participant or place from which the item or transfer originates.",
    "RESULT_COLOR": "Colour produced by the painting event, not a separate object property.",
    "SEASON": "Season associated with the flying event.",
}
EVENT_PREDICATES = frozenset({"READ", "DRINK", "FEED", "PAINT", "BORROW", "GIVE", "ARRIVE", "OPEN", "BARK", "CARRY", "RUN", "FLY", "TELL", "LEAVE", "WASH", "CLEAN", "FIND", "DRAW", "SLEEP", "SEE", "CHASE", "SEND"})
PROPERTY_PREDICATES = frozenset({"SIZE", "MATERIAL", "COLOR", "STATE", "AMOUNTNUM"})
RELATION_PREDICATES = frozenset({"AT", "DEPICTS"})
CONTENT_PREDICATES = frozenset({"TELL"})
PAD = "NOTAPPLICABLEPARTCBIT"
INTRANSITIVE_PREDICATES = frozenset({"ARRIVE", "CONDITIONAL", "BARK", "RUN", "LEAVE", "SLEEP"})
MODIFIER_PREDICATES = EVENT_PREDICATES
FREQUENCY_PREDICATES = frozenset({"BARK", "FLY"})
PREVALENCE_PREDICATES = frozenset({"CAN_FLY", "FLY"})

# Only mappings explicitly documented in the current CBIT rulebook are offered.
# This is deliberately a small reviewed seed, not an open-ended vocabulary.
PREDICATES = (
    {"name": "READ", "description": "A person reads a text or other readable item.", "example": "(AVERY READ BOOK)", "roles": ()},
    {"name": "DRINK", "description": "A participant drinks a substance.", "example": "(SANS DRINK KETCHUP)", "roles": ()},
    {"name": "FEED", "description": "A participant feeds another participant.", "example": "(FRANKIE FEED HORSE MODIFIER=PAST)", "roles": ()},
    {"name": "AT", "description": "A participant is located at a place.", "example": "(MARA AT SCHOOL)", "roles": ()},
    {"name": "PAINT", "description": "A participant paints an object; a reviewed result-colour role may be added.", "example": "(SANA PAINT MURAL FOURTH=RESULT_COLOR:EMERALD MODIFIER=PAST)", "roles": ("RESULT_COLOR",)},
    {"name": "BORROW", "description": "A participant borrows an item; a reviewed source role may be added.", "example": "(TARIN BORROW KEY FOURTH=SOURCE:IVO)", "roles": ("SOURCE",)},
    {"name": "GIVE", "description": "A participant gives an item; a reviewed recipient role may be added.", "example": "(IMANI GIVE SCARF FOURTH=RECIPIENT:OREN MODIFIER=PAST)", "roles": ("RECIPIENT",)},
    {"name": "ARRIVE", "description": "A participant or conveyance arrives.", "example": "(FERRY ARRIVE NOTAPPLICABLEPARTCBIT)", "roles": ()},
    {"name": "OPEN", "description": "A participant opens an object.", "example": "(NIKO OPEN GATE MODIFIER=FUTURE)", "roles": ()},
    {"name": "CONDITIONAL", "description": "The operator frame for a conditional idea; link it to both condition and result frames.", "example": "(IF CONDITIONAL NOTAPPLICABLEPARTCBIT)", "roles": ()},
    {"name": "BARK", "description": "An animal produces a bark sound.", "example": "(DOG BARK NOTAPPLICABLEPARTCBIT MODIFIER=PAST FREQUENCY=SOMETIMES)", "roles": ()},
    {"name": "CAN_FLY", "description": "A participant has the ability to fly.", "example": "(BIRD CAN_FLY FLY PREVALENCE=MOSTLY)", "roles": ()},
    {"name": "CARRY", "description": "A participant carries an object.", "example": "(OMAR CARRY BOWL MODIFIER=PROGRESSIVE)", "roles": ()},
    {"name": "SIZE", "description": "A size property is attributed to an entity.", "example": "(COMPASS SIZE SMALL)", "roles": ()},
    {"name": "MATERIAL", "description": "A material property is attributed to an entity.", "example": "(COMPASS MATERIAL BRASS)", "roles": ()},
    {"name": "TIME", "description": "A time expression locates an event or proposition.", "example": "(IMANI TIME YESTERDAY)", "roles": ()},
    {"name": "RUN", "description": "A participant runs.", "example": "(FOX RUN NOTAPPLICABLEPARTCBIT MODIFIER=PAST)", "roles": ()},
    {"name": "FLY", "description": "A participant flies toward a destination; a reviewed season role may be added.", "example": "(BIRD FLY SOUTH FOURTH=SEASON:WINTER MODIFIER=PAST FREQUENCY=SOMETIMES PREVALENCE=MOSTLY)", "roles": ("SEASON",)},
    {"name": "TELL", "description": "A participant tells another participant something; a CONTENT link can attach the reported proposition.", "example": "(JOHN TELL MARY MODIFIER=PAST)", "roles": ()},
    {"name": "LEAVE", "description": "A participant leaves.", "example": "(MARY LEAVE NOTAPPLICABLEPARTCBIT MODIFIER=PAST)", "roles": ()},
    {"name": "WASH", "description": "A participant washes an object.", "example": "(AMIRA WASH CUP MODIFIER=PAST)", "roles": ()},
    {"name": "CLEAN", "description": "A participant cleans an object.", "example": "(MARA CLEAN COMPASS MODIFIER=PAST)", "roles": ()},
    {"name": "FIND", "description": "A participant finds an object.", "example": "(NIA FIND SHELL MODIFIER=PAST)", "roles": ()},
    {"name": "AMOUNTNUM", "description": "A numeric amount is attributed to an entity.", "example": "(SHELL AMOUNTNUM TWO)", "roles": ()},
    {"name": "COLOR", "description": "A colour property is attributed to an entity.", "example": "(SHELL COLOR RED)", "roles": ()},
    {"name": "DRAW", "description": "A participant draws an object.", "example": "(OREN DRAW MAP MODIFIER=PAST)", "roles": ()},
    {"name": "DEPICTS", "description": "An image or representation depicts a subject.", "example": "(MAP DEPICTS RAVINE)", "roles": ()},
    {"name": "STATE", "description": "A state property is attributed to an entity.", "example": "(MAP STATE FOLDED)", "roles": ()},
    {"name": "SLEEP", "description": "A participant sleeps.", "example": "(REN SLEEP NOTAPPLICABLEPARTCBIT MODIFIER=PAST)", "roles": ()},
    {"name": "SEE", "description": "A participant sees another participant or object.", "example": "(MARA SEE BIRD MODIFIER=PAST)", "roles": ()},
    {"name": "CHASE", "description": "A participant chases another participant or object.", "example": "(BIRD CHASE FISH MODIFIER=PAST)", "roles": ()},
    {"name": "SEND", "description": "A participant sends an item to a recipient.", "example": "(KIAN SEND FLAG FOURTH=RECIPIENT:ELIA MODIFIER=PAST)", "roles": ("RECIPIENT",)},
    {"name": "CAUSES", "description": "A direct CBit causal relation; distinct from the sentence-level CAUSE frame connection.", "example": "(RAIN CAUSES FLOOD)", "roles": ()},
    {"name": "BEFORE", "description": "A direct CBit event-order relation; distinct from the sentence-level BEFORE frame connection.", "example": "(EVENT_A BEFORE EVENT_B)", "roles": ()},
)

@dataclass(frozen=True)
class PredicateSpec:
    name: str
    description: str
    example: str
    roles: tuple[str, ...] = ()

@dataclass(frozen=True)
class CandidateFrame:
    frame_id: str
    cbit: str
    readback: str

@dataclass(frozen=True)
class FrameConnection:
    source_frame: str
    role: str
    target_frame: str
    status: str = "CANDIDATE"
    target_argument: str | None = None

@dataclass(frozen=True)
class CandidateEnvelope:
    """Application-level candidate group; not a SemanticCore assertion."""
    candidate_id: str
    original_sentence: str
    frames: tuple[CandidateFrame, ...]
    connections: tuple[FrameConnection, ...]
    unresolved: tuple[str, ...]
    status: str = "CANDIDATE"
    created_at: str = ""
    act: str = "UNRESOLVED"
    schema_version: int = 1

    def __post_init__(self) -> None:
        if self.schema_version != 1:
            raise ValueError("unsupported candidate envelope schema version")
        if not isinstance(self.candidate_id, str) or not isinstance(self.original_sentence, str):
            raise ValueError("candidate ID and original sentence must be text")
        if not isinstance(self.frames, tuple) or not isinstance(self.connections, tuple) or not isinstance(self.unresolved, tuple):
            raise ValueError("frames, connections, and unresolved notes must be tuples")
        if not isinstance(self.created_at, str):
            raise ValueError("created_at must be text")
        if not self.candidate_id.strip():
            raise ValueError("candidate ID must not be empty")
        if not self.original_sentence.strip():
            raise ValueError("original sentence must not be empty")
        if any(not isinstance(note, str) or not note.strip() for note in self.unresolved):
            raise ValueError("unresolved notes must be non-empty text")
        if not self.frames and not self.unresolved:
            raise ValueError("an empty candidate needs an unresolved note")
        if self.status != "CANDIDATE":
            raise ValueError("builder output must remain CANDIDATE")
        if self.act not in {"ASSERTION", "QUESTION", "CORRECTION", "EXPLANATION", "UNRESOLVED"}:
            raise ValueError("unsupported utterance act")
        ids = [frame.frame_id for frame in self.frames]
        if len(ids) != len(set(ids)):
            raise ValueError("frame IDs must be unique")
        expected_ids = [f"FRAME {index}" for index in range(1, len(ids) + 1)]
        if ids != expected_ids:
            raise ValueError("frame IDs must be consecutive and in frame order")
        known = set(ids)
        specs = {item.name: item for item in _predicate_specs()}
        for frame in self.frames:
            if not all(isinstance(value, str) for value in (frame.frame_id, frame.cbit, frame.readback)):
                raise ValueError("frame ID, CBit, and read-back must be text")
            if not frame.frame_id.strip() or not frame.readback.strip():
                raise ValueError("each frame needs an ID and a human-readable read-back")
            parsed = parse_cbit_tuple(frame.cbit)
            if parsed.context is not None or parsed.data is not None or parsed.extra_proposition is not None:
                raise ValueError("context, DATA, and nested proposition components are not supported by this builder")
            spec = specs.get(parsed.predicate)
            if spec is None:
                raise ValueError(f"unreviewed predicate: {parsed.predicate}")
            if parsed.subject == PAD:
                raise ValueError("NOTAPPLICABLEPARTCBIT cannot be a subject")
            if parsed.predicate == "CONDITIONAL" and (parsed.subject != "IF" or parsed.object != PAD):
                raise ValueError("CONDITIONAL must use the reviewed IF operator frame form")
            if parsed.extra_value == PAD:
                raise ValueError("NOTAPPLICABLEPARTCBIT cannot be a fourth-component value")
            if parsed.object == PAD and parsed.predicate not in INTRANSITIVE_PREDICATES:
                raise ValueError(f"{parsed.predicate} has no reviewed intransitive/no-object form")
            if parsed.extra_role is not None and parsed.extra_role not in spec.roles:
                raise ValueError(f"unreviewed role {parsed.extra_role} for {parsed.predicate}")
            if parsed.modifier is not None and (parsed.modifier not in MODIFIERS or parsed.predicate not in MODIFIER_PREDICATES):
                raise ValueError(f"unreviewed modifier for {parsed.predicate}: {parsed.modifier}")
            if parsed.frequency is not None and parsed.predicate not in FREQUENCY_PREDICATES:
                raise ValueError(f"frequency is not reviewed for {parsed.predicate}")
            if parsed.prevalence is not None and parsed.predicate not in PREVALENCE_PREDICATES:
                raise ValueError(f"prevalence is not reviewed for {parsed.predicate}")
            if parsed.modifier == "NEGATED" and (parsed.frequency is not None or parsed.prevalence is not None):
                raise ValueError("NEGATED cannot be combined with frequency or prevalence without explicit scope support")
            if parsed.frequency is not None and getattr(parsed.frequency, "value", None) == "NEVER" and parsed.prevalence is not None:
                raise ValueError("FREQUENCY=NEVER conflicts with a positive prevalence qualifier")
        seen_links = set()
        for frame in self.frames:
            if parse_cbit_tuple(frame.cbit).predicate == "CONDITIONAL":
                roles = [link.role for link in self.connections if link.source_frame == frame.frame_id]
                if roles.count("CONDITION") != 1 or roles.count("RESULT") != 1 or len(roles) != 2:
                    raise ValueError("a CONDITIONAL frame requires exactly one CONDITION and one RESULT link")
        for link in self.connections:
            if not all(isinstance(value, str) for value in (link.source_frame, link.role, link.target_frame, link.status)):
                raise ValueError("connection endpoints, role, and status must be text")
            if link.target_argument is not None and not isinstance(link.target_argument, str):
                raise ValueError("connection target argument must be text")
            if link.status != "CANDIDATE":
                raise ValueError("frame connections must remain CANDIDATE")
            identity = (link.source_frame, link.role, link.target_frame, link.target_argument)
            if identity in seen_links:
                raise ValueError("duplicate frame connection")
            seen_links.add(identity)
            if link.role not in LINK_ROLES:
                raise ValueError(f"unsupported connection role: {link.role}")
            if link.source_frame not in known or link.target_frame not in known:
                raise ValueError("connection endpoints must reference frames in this idea")
            if link.source_frame == link.target_frame:
                raise ValueError("a frame cannot connect to itself")
            if link.role in {"RELATIVE", "PROPERTY_OF", "RELATION_OF"} and link.target_argument is None:
                raise ValueError(f"{link.role} connections must identify a participant endpoint")
            if link.target_argument is not None:
                if link.role not in {"RELATIVE", "PROPERTY_OF", "RELATION_OF"}:
                    raise ValueError("participant endpoints are only valid for RELATIVE, PROPERTY_OF, or RELATION_OF")
                target = next(frame for frame in self.frames if frame.frame_id == link.target_frame)
                parsed_target = parse_cbit_tuple(target.cbit)
                endpoint_values = {"SUBJECT": parsed_target.subject}
                if parsed_target.object != PAD:
                    endpoint_values["OBJECT"] = parsed_target.object
                if parsed_target.extra_value is not None:
                    endpoint_values["FOURTH"] = parsed_target.extra_value
                if link.target_argument not in endpoint_values:
                    raise ValueError("connection target argument is not present in the target CBit")
                source = next(frame for frame in self.frames if frame.frame_id == link.source_frame)
                parsed_source = parse_cbit_tuple(source.cbit)
                if parsed_source.subject != endpoint_values[link.target_argument]:
                    raise ValueError("connection source subject must match the selected target participant")
            source_frame = next(frame for frame in self.frames if frame.frame_id == link.source_frame)
            target_frame = next(frame for frame in self.frames if frame.frame_id == link.target_frame)
            source_predicate = parse_cbit_tuple(source_frame.cbit).predicate
            target_predicate = parse_cbit_tuple(target_frame.cbit).predicate
            if link.role == "CONTENT" and source_predicate not in CONTENT_PREDICATES:
                raise ValueError("CONTENT must originate from a reviewed speech or thought predicate")
            if link.role in {"CAUSE", "BEFORE"} and (
                source_predicate not in EVENT_PREDICATES or target_predicate not in EVENT_PREDICATES
            ):
                raise ValueError(f"{link.role} connections must join two reviewed event predicates")
            if link.role == "PROPERTY_OF" and source_predicate not in PROPERTY_PREDICATES:
                raise ValueError("PROPERTY_OF must originate from a reviewed property predicate")
            if link.role == "RELATION_OF" and source_predicate not in RELATION_PREDICATES:
                raise ValueError("RELATION_OF must originate from a reviewed relation predicate")
            if link.role == "TIME":
                source = next(frame for frame in self.frames if frame.frame_id == link.source_frame)
                if parse_cbit_tuple(source.cbit).predicate != "TIME":
                    raise ValueError("TIME connections must originate from a TIME frame")
            if link.role in {"CONDITION", "RESULT"}:
                operator = next(frame for frame in self.frames if frame.frame_id == link.source_frame)
                if parse_cbit_tuple(operator.cbit).predicate != "CONDITIONAL":
                    raise ValueError("CONDITION and RESULT must originate from a CONDITIONAL operator frame")
                if not any(
                    other.source_frame == link.source_frame
                    and other.target_frame != link.target_frame
                    and other.role in ({"RESULT"} if link.role == "CONDITION" else {"CONDITION"})
                    for other in self.connections
                ):
                    raise ValueError("conditional links require paired CONDITION and RESULT records from the same operator frame")

def _label(value: str, field_name: str) -> str:
    normalized = re.sub(r"[^A-Za-z0-9]+", "_", value.strip()).strip("_").upper()
    if not normalized or not _LABEL.fullmatch(normalized):
        raise ValueError(f"{field_name} must normalize to an uppercase CBit label")
    return normalized

def _predicate_specs() -> tuple[PredicateSpec, ...]:
    return tuple(PredicateSpec(x["name"], x["description"], x["example"], tuple(x["roles"])) for x in PREDICATES)

def build_cbit(subject: str, predicate: PredicateSpec, obj: str, *, fourth_role: str | None = None, fourth_value: str | None = None, modifier: str | None = None, frequency: str | None = None, prevalence: str | None = None) -> tuple[str, str]:
    if predicate not in _predicate_specs():
        raise ValueError("predicate must come from the reviewed catalogue")
    subject_label = _label(subject, "subject")
    if subject_label == PAD:
        raise ValueError("NOTAPPLICABLEPARTCBIT cannot be a subject")
    object_label = PAD if obj.strip().upper() in {PAD, "NONE"} else _label(obj, "object")
    if object_label == PAD and predicate.name not in INTRANSITIVE_PREDICATES:
        raise ValueError(f"{predicate.name} has no reviewed intransitive/no-object form")
    if predicate.name == "CONDITIONAL" and (subject_label != "IF" or object_label != PAD):
        raise ValueError("CONDITIONAL must use the reviewed IF operator frame form")
    if (fourth_role is None) != (fourth_value is None):
        raise ValueError("fourth role and value must be supplied together")
    if fourth_role is not None and fourth_role not in predicate.roles:
        raise ValueError(f"{fourth_role} is not an allowed role for {predicate.name}")
    if fourth_value is not None and _label(fourth_value, "fourth value") == PAD:
        raise ValueError("NOTAPPLICABLEPARTCBIT cannot be a fourth-component value")
    fields = [subject_label, predicate.name, object_label]
    if fourth_role is not None:
        fields.append(f"FOURTH={fourth_role}:{_label(fourth_value, 'fourth value')}")
    if modifier is not None:
        if modifier not in MODIFIERS or predicate.name not in MODIFIER_PREDICATES:
            raise ValueError(f"modifier is not reviewed for {predicate.name}")
        fields.append(f"MODIFIER={modifier}")
    if frequency is not None:
        if frequency not in FREQUENCIES or predicate.name not in FREQUENCY_PREDICATES:
            raise ValueError(f"frequency is not reviewed for {predicate.name}")
        fields.append(f"FREQUENCY={frequency}")
    if prevalence is not None:
        if prevalence not in PREVALENCES or predicate.name not in PREVALENCE_PREDICATES:
            raise ValueError(f"prevalence is not reviewed for {predicate.name}")
        fields.append(f"PREVALENCE={prevalence}")
    if modifier == "NEGATED" and (frequency is not None or prevalence is not None):
        raise ValueError("NEGATED cannot be combined with frequency or prevalence without explicit scope support")
    if frequency == "NEVER" and prevalence is not None:
        raise ValueError("FREQUENCY=NEVER conflicts with a positive prevalence qualifier")
    text = "(" + " ".join(fields) + ")"
    parse_cbit_tuple(text)  # existing parser is the final syntactic authority
    return text, _cbit_readback(parse_cbit_tuple(text))

READBACK_VERBS = {
    "READ": "reads", "DRINK": "drinks", "FEED": "feeds", "AT": "is at",
    "PAINT": "paints", "BORROW": "borrows", "GIVE": "gives", "ARRIVE": "arrives",
    "OPEN": "opens", "BARK": "barks", "CAN_FLY": "can fly", "CARRY": "carries",
    "SIZE": "has size", "MATERIAL": "is made of", "TIME": "has time",
    "RUN": "runs", "FLY": "flies toward", "TELL": "tells", "LEAVE": "leaves",
    "WASH": "washes", "CLEAN": "cleans", "FIND": "finds", "AMOUNTNUM": "has amount",
    "COLOR": "has color", "DRAW": "draws", "DEPICTS": "depicts", "STATE": "is in state",
    "SLEEP": "sleeps", "SEE": "sees", "CHASE": "chases", "SEND": "sends",
    "CAUSES": "causes", "BEFORE": "occurs before",
}


def _cbit_readback(parsed) -> str:
    subject = parsed.subject.replace("_", " ")
    obj = parsed.object.replace("_", " ")
    if parsed.predicate == "CONDITIONAL":
        readback = "IF introduces a conditional operator; its CONDITION and RESULT links form one conditional idea."
    elif parsed.modifier == "NEGATED":
        proposition = (
            f"{subject} {READBACK_VERBS[parsed.predicate]}."
            if parsed.object == PAD
            else f"{subject} {READBACK_VERBS[parsed.predicate]} {obj}."
        )
        readback = f"The proposition that {proposition[:-1]} is explicitly NEGATED."
    elif parsed.object == PAD:
        readback = f"{subject} {READBACK_VERBS[parsed.predicate]}."
    elif parsed.predicate == "CAN_FLY":
        readback = f"{subject} can fly (ability label: {obj})."
    elif parsed.predicate == "TIME":
        readback = f"{subject}'s time is {obj}."
    else:
        readback = f"{subject} {READBACK_VERBS[parsed.predicate]} {obj}."
    if parsed.extra_role and parsed.extra_value:
        readback += f" ({parsed.extra_role.replace('_', ' ').lower()}: {parsed.extra_value.replace('_', ' ')})."
    qualifiers = [
        value for value in (
            parsed.modifier if parsed.modifier != "NEGATED" else None,
            getattr(parsed.frequency, "value", None),
            getattr(parsed.prevalence, "value", None),
        ) if value
    ]
    if qualifiers:
        readback += " Qualifiers: " + ", ".join(qualifiers) + "."
    return readback


def save_jsonl(path: str | Path, envelope: CandidateEnvelope) -> None:
    """Validate existing records, then append one complete idea under an exclusive file lock."""
    target = Path(path).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(asdict(envelope), ensure_ascii=False, sort_keys=True) + "\n"
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        existing = _read_jsonl_unlocked(target)  # refuse malformed records and duplicate candidate IDs
        if any(item["candidate_id"] == envelope.candidate_id for item in existing):
            raise ValueError(f"candidate ID already exists: {envelope.candidate_id}")
        data = memoryview(payload.encode("utf-8"))
        while data:
            written = os.write(fd, data)
            if written <= 0:
                raise OSError("JSONL append stopped before the record was complete")
            data = data[written:]
        os.fsync(fd)
    finally:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

def _read_jsonl_unlocked(target: Path) -> tuple[dict, ...]:
    if not target.exists():
        return ()
    records = []
    seen_candidate_ids: set[str] = set()
    with target.open("r", encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(f"malformed JSONL at line {number}: {error}") from error
            if not isinstance(item, dict) or item.get("status") != "CANDIDATE":
                raise ValueError(f"invalid candidate record at line {number}")
            try:
                if not all(isinstance(item.get(key), list) for key in ("frames", "connections", "unresolved")):
                    raise ValueError("frames, connections, and unresolved must be JSON arrays")
                frames = tuple(CandidateFrame(**frame) for frame in item["frames"])
                connections = tuple(FrameConnection(**link) for link in item["connections"])
                envelope = CandidateEnvelope(
                    candidate_id=item["candidate_id"],
                    original_sentence=item["original_sentence"],
                    frames=frames,
                    connections=connections,
                    unresolved=tuple(item["unresolved"]),
                    status=item["status"],
                    created_at=item.get("created_at", ""),
                    act=item.get("act", "UNRESOLVED"),
                    schema_version=item.get("schema_version", 1),
                    source_kind=item.get("source_kind", "USER_SUPPLIED"),
                    source_sha256=item.get("source_sha256", ""),
                )
            except (KeyError, TypeError, ValueError) as error:
                raise ValueError(f"invalid candidate structure at line {number}: {error}") from error
            if envelope.candidate_id in seen_candidate_ids:
                raise ValueError(f"duplicate candidate ID at line {number}: {envelope.candidate_id}")
            seen_candidate_ids.add(envelope.candidate_id)
            records.append(asdict(envelope))
    return tuple(records)


def load_jsonl(path: str | Path) -> tuple[dict, ...]:
    target = Path(path).expanduser()
    if not target.exists():
        return ()
    fd = os.open(target, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_SH)
        return _read_jsonl_unlocked(target)
    finally:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


class GuidedCBitBuilder:
    def __init__(self, *, input_fn: Callable[[str], str] = input, output_fn: Callable[[str], None] = print):
        self.input = input_fn
        self.output = output_fn
        self.entities: dict[str, str] = {}

    def _ask(self, prompt: str) -> str:
        return self.input(prompt).strip()

    def _entity(self, prompt: str, *, allow_no_object: bool = False) -> str | None:
        while True:
            if self.entities:
                self.output("Existing labels in this idea: " + ", ".join(sorted(self.entities)))
            raw = self._ask(prompt)
            if raw.lower() in {"cancel", "q"}:
                return None
            if raw.lower() == "b":
                raise Back()
            if allow_no_object and raw.upper() in {"NONE", PAD}:
                return PAD
            try:
                label = _label(raw, "entity")
            except ValueError as error:
                self.output(f"Invalid entity label: {error}")
                continue
            if label == PAD:
                self.output("NOTAPPLICABLEPARTCBIT is not an entity label.")
                continue
            if label in self.entities:
                return self.entities[label]
            confirmation = self._ask(f"New label '{label}' — confirm? [y/N] ")
            if confirmation.lower() in {"y", "yes"}:
                self.entities[label] = label
                return label
            if confirmation.lower() in {"q", "cancel"}:
                return None
            self.output("Entity not added; enter another label or q to cancel.")

    def _yes_no(self, prompt: str) -> bool | None:
        while True:
            answer = self._ask(prompt).lower()
            if answer in {"y", "yes"}:
                return True
            if answer in {"n", "no", ""}:
                return False
            if answer in {"q", "cancel"}:
                return None
            self.output("Please answer y or n; q cancels the idea.")

    def _choose(self, title: str, values: Iterable[str]) -> str | None:
        choices = tuple(values)
        if not choices:
            raise ValueError("no reviewed choices are available")
        while True:
            self.output(title)
            for index, value in enumerate(choices, 1):
                self.output(f"  {index}. {value}")
            raw = self._ask("Choice (b=back, q=cancel): ").lower()
            if raw == "q":
                return None
            if raw == "b":
                raise Back()
            try:
                index = int(raw)
                if 1 <= index <= len(choices):
                    return choices[index - 1]
            except ValueError:
                pass
            self.output("Invalid menu choice; choose one of the listed numbers.")

    def _add_cbit(self) -> tuple[str, str] | bool:
        """Run a reversible field-by-field wizard.

        False means back or cancel this CBit and return to the idea menu.
        """
        values: dict[str, object] = {}
        stage = 0
        while True:
            spec = values.get("predicate")
            stages = ["subject", "predicate", "object"]
            if isinstance(spec, PredicateSpec) and spec.roles:
                stages.append("role")
                if values.get("role") is not None:
                    stages.append("role_value")
            stages.extend(("modifier", "frequency", "prevalence"))
            if stage >= len(stages):
                return build_cbit(
                    str(values["subject"]), spec, str(values["object"]),
                    fourth_role=values.get("role"), fourth_value=values.get("role_value"),
                    modifier=values.get("modifier"), frequency=values.get("frequency"),
                    prevalence=values.get("prevalence"),
                )
            current = stages[stage]
            try:
                if current == "subject":
                    result = self._entity("Subject entity label (b=back, q=cancel): ")
                    if result is None:
                        return False
                    values["subject"] = result
                elif current == "predicate":
                    selected = self._choose(
                        "Reviewed predicates:",
                        (f"{item.name}: {item.description} | e.g. {item.example}" for item in _predicate_specs()),
                    )
                    if selected is None:
                        return False
                    selected_spec = next(item for item in _predicate_specs() if selected.startswith(item.name + ":"))
                    if selected_spec != spec:
                        values.pop("object", None)
                        values.pop("role", None)
                        values.pop("role_value", None)
                        values.pop("modifier", None)
                        values.pop("frequency", None)
                        values.pop("prevalence", None)
                    values["predicate"] = selected_spec
                elif current == "object":
                    result = self._entity(
                        "Object or value label (NONE only for documented intransitive predicates): ",
                        allow_no_object=spec.name in INTRANSITIVE_PREDICATES,
                    )
                    if result is None:
                        return False
                    values["object"] = result
                elif current == "role":
                    answer = self._yes_no(f"Add predicate-specific role {spec.roles}? [y/N] ")
                    if answer is None:
                        return False
                    if answer:
                        selected = self._choose(
                            "Allowed roles:",
                            (f"{role}: {ROLE_DESCRIPTIONS[role]}" for role in spec.roles),
                        )
                        if selected is None:
                            return False
                        values["role"] = selected.split(":", 1)[0]
                    else:
                        values.pop("role", None)
                        values.pop("role_value", None)
                elif current == "role_value":
                    result = self._entity("Role value label: ")
                    if result is None:
                        return False
                    values["role_value"] = result
                elif current == "modifier":
                    options = ("NONE",) + (MODIFIERS if spec.name in MODIFIER_PREDICATES else ())
                    selected = self._choose(
                        "Modifier (optional):",
                        ("NONE",) + tuple(f"{value}: {MODIFIER_DESCRIPTIONS[value]}" for value in MODIFIERS)
                        if spec.name in MODIFIER_PREDICATES else ("NONE",),
                    )
                    if selected is None:
                        return False
                    value = selected.split(":", 1)[0]
                    values["modifier"] = None if value == "NONE" else value
                elif current == "frequency":
                    options = ("NONE",) + tuple(
                        f"{value}: {FREQUENCY_DESCRIPTIONS[value]}" for value in FREQUENCIES
                    ) if spec.name in FREQUENCY_PREDICATES else ("NONE",)
                    selected = self._choose("Frequency (optional):", options)
                    if selected is None:
                        return False
                    value = selected.split(":", 1)[0]
                    values["frequency"] = None if value == "NONE" else value
                elif current == "prevalence":
                    options = ("NONE",) + tuple(
                        f"{value}: {PREVALENCE_DESCRIPTIONS[value]}" for value in PREVALENCES
                    ) if spec.name in PREVALENCE_PREDICATES else ("NONE",)
                    selected = self._choose("Prevalence (optional):", options)
                    if selected is None:
                        return False
                    value = selected.split(":", 1)[0]
                    values["prevalence"] = None if value == "NONE" else value
                stage += 1
            except Back:
                if stage == 0:
                    return False
                stage -= 1

    def _add_link(self, frames: list[CandidateFrame]) -> FrameConnection | bool:
        """Run a reversible directed-link wizard; False means back to the idea menu."""
        if len(frames) < 2:
            self.output("Add at least two CBits before linking them.")
            return False
        values: dict[str, str] = {}
        stage = 0
        ids = tuple(frame.frame_id for frame in frames)
        while True:
            stages = ["source", "role", "target"]
            if values.get("role") in {"RELATIVE", "PROPERTY_OF", "RELATION_OF"}:
                stages.append("target_argument")
            if stage >= len(stages):
                return FrameConnection(
                    values["source"], values["role"], values["target"],
                    target_argument=values.get("target_argument"),
                )
            current = stages[stage]
            try:
                if current == "source":
                    selected = self._choose("FROM frame:", ids)
                    if selected is None:
                        return False
                    values["source"] = selected
                elif current == "role":
                    self.output("Choose only a relation explicitly expressed by the source. 'But' has no reviewed contrast link; preserve it as unresolved.")
                    selected = self._choose(
                        "Connection meaning:",
                        (f"{role}: {LINK_DESCRIPTIONS[role]}" for role in LINK_ROLES),
                    )
                    if selected is None:
                        return False
                    values["role"] = selected.split(":", 1)[0]
                    values.pop("target_argument", None)
                elif current == "target":
                    selected = self._choose("TO frame:", ids)
                    if selected is None:
                        return False
                    if selected == values["source"]:
                        self.output("A frame cannot connect to itself; choose a different target.")
                        continue
                    values["target"] = selected
                elif current == "target_argument":
                    target_frame = next(frame for frame in frames if frame.frame_id == values["target"])
                    parsed_target = parse_cbit_tuple(target_frame.cbit)
                    arguments = ["SUBJECT"]
                    if parsed_target.object != PAD:
                        arguments.append("OBJECT")
                    if parsed_target.extra_value is not None:
                        arguments.append("FOURTH")
                    selected = self._choose("TO participant:", arguments)
                    if selected is None:
                        return False
                    values["target_argument"] = selected
                stage += 1
            except Back:
                if stage == 0:
                    return False
                stage -= 1

    @staticmethod
    def _connection_readback(link: FrameConnection, frames: Iterable[CandidateFrame]) -> str:
        frame_text = {frame.frame_id: frame.readback for frame in frames}
        source = f"{link.source_frame} ({frame_text[link.source_frame]})"
        target = f"{link.target_frame} ({frame_text[link.target_frame]})"
        endpoint = f".{link.target_argument}" if link.target_argument else ""
        descriptions = {
            "CONTENT": f"{source} reports or embeds the proposition {target}",
            "RELATIVE": f"{source} is a relative-clause description of {target}{endpoint}",
            "COORDINATION": f"{source} is coordinated with {target} (clause order: {source}, then {target}; not a causal claim)",
            "CAUSE": f"{source} is the cause and {target} is the effect",
            "BEFORE": f"{source} occurs before {target}",
            "CONDITION": f"{source} operator's condition is {target}",
            "RESULT": f"{source} operator's result is {target}",
            "TIME": f"{source} supplies the time for {target}",
            "PROPERTY_OF": f"{source} is a property of {target}{endpoint}",
            "RELATION_OF": f"{source} elaborates the participant {target}{endpoint}",
        }
        return descriptions[link.role]

    def run(self, output_path: str | Path) -> CandidateEnvelope | None:
        sentence = self.input("Original sentence (stored verbatim; never parsed): ")
        if not sentence.strip():
            return None
        act = self._ask("Utterance act [ASSERTION/QUESTION/CORRECTION/EXPLANATION/UNRESOLVED]: ").upper() or "UNRESOLVED"
        while act not in {"ASSERTION", "QUESTION", "CORRECTION", "EXPLANATION", "UNRESOLVED"}:
            self.output("Choose one of the listed act labels.")
            act = self._ask("Utterance act: ").upper() or "UNRESOLVED"
        frames: list[CandidateFrame] = []
        connections: list[FrameConnection] = []
        unresolved: list[str] = []
        while True:
            action = self._ask("[a]dd CBit, [e]dit CBit, [d]elete CBit, [l]ink, [x]unlink, [u]nresolved note, [r]eview, [q]uit: ").lower()
            if action in {"q", "cancel"}:
                return None
            if action == "u":
                note = self._ask("What cannot be represented? ")
                if note.lower() in {"q", "cancel"}:
                    continue
                if not note:
                    self.output("An unresolved note cannot be blank.")
                    continue
                unresolved.append(note)
                continue
            if action == "a":
                try:
                    result = self._add_cbit()
                    if result is False:
                        continue
                    cbit, readback = result
                    next_number = max((int(frame.frame_id.removeprefix("FRAME ")) for frame in frames), default=0) + 1
                    frames.append(CandidateFrame(f"FRAME {next_number}", cbit, readback))
                except (ValueError, TypeError) as error:
                    self.output(f"Not saved: {error}")
                    continue
            elif action in {"e", "d"}:
                if not frames:
                    self.output("There are no CBits to edit or delete.")
                    continue
                try:
                    frame_id = self._choose("Select a frame:", (frame.frame_id for frame in frames))
                    if frame_id is None:
                        continue
                    index = next(i for i, frame in enumerate(frames) if frame.frame_id == frame_id)
                    if action == "d":
                        if any(link.source_frame == frame_id or link.target_frame == frame_id for link in connections):
                            self.output("Remove links to this frame first; no linked information was discarded.")
                            continue
                        del frames[index]
                        remap = {old.frame_id: f"FRAME {position}" for position, old in enumerate(frames, 1)}
                        frames[:] = [
                            CandidateFrame(remap[old.frame_id], old.cbit, old.readback)
                            for old in frames
                        ]
                        connections[:] = [
                            FrameConnection(
                                remap[link.source_frame], link.role, remap[link.target_frame],
                                link.status, link.target_argument
                            )
                            for link in connections
                        ]
                    else:
                        replacement = self._add_cbit()
                        if replacement is False:
                            continue
                        cbit, readback = replacement
                        frames[index] = CandidateFrame(frame_id, cbit, readback)
                except Back:
                    continue
                except (ValueError, TypeError, StopIteration) as error:
                    self.output(f"Edit rejected: {error}")
            elif action == "x":
                if not connections:
                    self.output("There are no links to remove.")
                    continue
                try:
                    labels = tuple(f"{i + 1}. {link.source_frame} --{link.role}--> {link.target_frame}{'.' + link.target_argument if link.target_argument else ''}" for i, link in enumerate(connections))
                    selected = self._choose("Select a link:", labels)
                    if selected is None:
                        continue
                    connections.pop(labels.index(selected))
                except Back:
                    continue
                except (ValueError, IndexError):
                    self.output("Invalid link selection.")
            elif action == "l":
                result = self._add_link(frames)
                if result is False:
                    continue
                connections.append(result)
            elif action == "r":
                self.output("Before confirming, compare the original sentence against every CBit and link. No meaning may be silently omitted.")
                missing_meaning = self._yes_no("Is any part of the sentence not represented by the CBits and links? [y/N] ")
                if missing_meaning is None:
                    continue
                if missing_meaning:
                    note = self._ask("Describe the unrepresented meaning, including scope, quantification, negation, modality, or omitted relations (required): ")
                    if note:
                        unresolved.append(note)
                    else:
                        self.output("Review cancelled: the missing meaning needs an unresolved note.")
                        continue
                self.output("ACT: " + act)
                self.output("SOURCE: " + sentence)
                for frame in frames:
                    self.output(f"{frame.frame_id}: {frame.cbit}\n  READ-BACK: {frame.readback}")
                for link in connections:
                    endpoint = f".{link.target_argument}" if link.target_argument else ""
                    self.output(f"LINK: {link.source_frame} --{link.role}--> {link.target_frame}{endpoint}")
                    self.output("  READ-BACK: " + self._connection_readback(link, frames))
                for note in unresolved:
                    self.output("UNRESOLVED: " + note)
                confirmed = self._yes_no("Confirm this complete idea as a CANDIDATE? [y/N] ")
                if confirmed is None:
                    continue
                if confirmed:
                    try:
                        envelope = CandidateEnvelope(str(uuid.uuid4()), sentence, tuple(frames), tuple(connections),
                            tuple(unresolved), created_at=datetime.now(timezone.utc).isoformat(), act=act)
                    except (ValueError, TypeError) as error:
                        self.output(f"Candidate not saved: {error}")
                        continue
                    save_jsonl(output_path, envelope)
                    return envelope
            else:
                self.output("Choose a, e, d, l, x, u, r, or q.")

class Back(Exception):
    """Return to the preceding guided step."""

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Guided, human-confirmed CBit candidate builder")
    parser.add_argument("--output", default="data/cbit_candidates.jsonl")
    parser.add_argument("--check", action="store_true", help="validate an existing candidate JSONL file without entering the builder")
    args = parser.parse_args(argv)
    try:
        if args.check:
            records = load_jsonl(args.output)
            print(f"Validated {len(records)} candidate idea(s) in {args.output}.")
            return 0
        result = GuidedCBitBuilder().run(args.output)
    except (EOFError, KeyboardInterrupt):
        print("\nCancelled; nothing was saved.")
        return 130
    except (OSError, ValueError) as error:
        print(f"Not saved: {error}")
        return 1
    if result is None:
        print("Cancelled; nothing was saved.")
        return 0
    print(f"Saved candidate {result.candidate_id} to {args.output}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
