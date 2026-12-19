"""Generate a separate rulebook-focused curriculum and unseen diagnostic set."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Iterable

from eru.neural.cbit_pointer import (
    DEFAULT_CORPUS_DIR,
    MULTIFRAME_DATA,
    NA,
    PROJECT_DATA,
    PointerFrame,
    PointerLink,
    _find_span,
    parse_pointer_target,
    serialize_pointer_record,
    tokenize_with_spans,
)


ROOT = Path(__file__).resolve().parents[2]
CURRICULUM_PATH = PROJECT_DATA / "english_to_cbit_pointer" / "pairs_curriculum_v1.jsonl"
UNKNOWN_SET_PATH = ROOT / "data" / "english_to_cbit_benchmark" / "unknown_set_v1.jsonl"
UNKNOWN_SET_V2_PATH = ROOT / "data" / "english_to_cbit_benchmark" / "unknown_set_v2.jsonl"

_TRAINING_NAMES = (
    "Avery", "Bailey", "Casey", "Dakota", "Emery", "Finley", "Gray", "Harper",
    "Indigo", "Jordan", "Kai", "Logan", "Morgan", "Nico", "Oakley", "Parker",
    "Quinn", "Riley", "Sage", "Taylor", "Uma", "Val", "Wren", "Zion",
)


def _record(
    record_id: str,
    split: str,
    group_id: str,
    english: str,
    act: str,
    frames: tuple[PointerFrame, ...],
    links: tuple[PointerLink, ...] = (),
) -> dict[str, str]:
    target = serialize_pointer_record(act, frames, links)
    parse_pointer_target(record_id, split, group_id, english, target)
    return {
        "id": record_id,
        "split": split,
        "group_id": group_id,
        "english": english,
        "target": target,
    }


def _training_record(
    group_id: str,
    english: str,
    frames: tuple[PointerFrame, ...],
    links: tuple[PointerLink, ...] = (),
    *,
    act: str = "ASSERTION",
) -> dict[str, str]:
    digest = hashlib.sha256((group_id + english).encode()).hexdigest()[:20]
    split_bucket = int.from_bytes(
        hashlib.sha256(("curriculum-validation:" + group_id).encode()).digest()[:4],
        "big",
    ) % 10
    split = "val" if split_bucket == 0 else "train"
    return _record(
        f"curriculum-{digest}", split, group_id, english, act, frames, links
    )


def build_training_examples() -> tuple[dict[str, str], ...]:
    """Create diverse, pointer-alignable examples for reviewed frame conventions."""
    examples: list[dict[str, str]] = []

    properties = (
        ("SIZE", "SMALL", "TELESCOPE", "small telescope", "INSPECT", "inspected"),
        ("MATERIAL", "CEDAR", "FOOTBRIDGE", "cedar footbridge", "BUILD", "built"),
        ("COLOR", "BLUE", "BANNER", "blue banner", "CARRY", "carried"),
        ("AGE", "OLD", "BICYCLE", "old bicycle", "REPAIR", "repaired"),
        ("TYPE", "FIELD", "RECORDING", "field recording", "PLAY", "played"),
        ("STATE", "FOLDED", "MAP", "folded map", "CARRY", "carried"),
        ("CONSTRUCTION", "WOVEN", "BASKET", "woven basket", "MOVE", "moved"),
    )
    for property_index, (property_name, value, head, phrase, predicate, verb) in enumerate(properties):
        for offset in range(8):
            name = _TRAINING_NAMES[(property_index * 3 + offset) % len(_TRAINING_NAMES)]
            article = "an" if phrase.startswith(("old", "iron")) else "a"
            english = f"{name} {verb} {article} {phrase}."
            frames = (
                PointerFrame(name.upper(), predicate, head, NA, "PAST"),
                PointerFrame(head, property_name, value),
            )
            links = (PointerLink(1, "PROPERTY_OF", 0, "OBJECT"),)
            examples.append(
                _training_record(
                    f"property-{property_name.lower()}-{offset}",
                    english,
                    frames,
                    links,
                )
            )

    temporal_templates = (
        ("arrived before noon", "ARRIVE", "PAST", "BEFORE_NOON"),
        ("will arrive tomorrow", "ARRIVE", "FUTURE", "TOMORROW"),
        ("is waiting now", "WAIT", "PROGRESSIVE", "NOW"),
        ("slept yesterday", "SLEEP", "PAST", "YESTERDAY"),
    )
    for template_index, (surface, predicate, modifier, time_value) in enumerate(temporal_templates):
        for offset in range(6):
            name = _TRAINING_NAMES[(template_index * 5 + offset) % len(_TRAINING_NAMES)]
            english = f"{name} {surface}."
            frames = (
                PointerFrame(name.upper(), predicate, NA, NA, modifier),
                PointerFrame(name.upper(), "TIME", time_value),
            )
            examples.append(
                _training_record(
                    f"time-{template_index}-{offset}",
                    english,
                    frames,
                    (PointerLink(1, "TIME", 0),),
                )
            )

    for offset in range(16):
        name = _TRAINING_NAMES[offset % len(_TRAINING_NAMES)]
        english = f"{name} does not carry the wool blanket."
        frames = (
            PointerFrame(name.upper(), "CARRY", "BLANKET", NA, "NEGATED"),
            PointerFrame("BLANKET", "MATERIAL", "WOOL"),
        )
        examples.append(
            _training_record(
                f"negated-material-{offset}",
                english,
                frames,
                (PointerLink(1, "PROPERTY_OF", 0, "OBJECT"),),
            )
        )

    passive_examples = (
        ("letter", "written", "WRITE"),
        ("map", "drawn", "DRAW"),
        ("horse", "fed", "FEED"),
        ("bread", "eaten", "EAT"),
        ("window", "closed", "CLOSE"),
        ("gate", "opened", "OPEN"),
        ("parcel", "carried", "CARRY"),
        ("table", "built", "BUILD"),
        ("seed", "planted", "PLANT"),
        ("bird", "watched", "WATCH"),
        ("blanket", "washed", "WASH"),
        ("song", "sung", "SING"),
        ("ball", "thrown", "THROW"),
        ("child", "taught", "TEACH"),
        ("coin", "found", "FIND"),
        ("camera", "used", "USE"),
    )
    for offset in range(32):
        noun, participle, predicate = passive_examples[offset % len(passive_examples)]
        name = _TRAINING_NAMES[(offset * 5 + 2) % len(_TRAINING_NAMES)]
        english = f"The {noun} was {participle} by {name}."
        frames = (PointerFrame(name.upper(), predicate, noun.upper(), NA, "PAST"),)
        examples.append(
            _training_record(f"passive-{offset}", english, frames)
        )

    for offset in range(16):
        name = _TRAINING_NAMES[offset % len(_TRAINING_NAMES)]
        noun, entity, property_name, property_value = (
            ("coin", "COIN", "MATERIAL", "SILVER")
            if offset % 2 == 0
            else ("glove", "GLOVE", "MATERIAL", "WOOL")
        )
        english = f"Did {name} find the {property_value.lower()} {noun}?"
        frames = (
            PointerFrame(name.upper(), "FIND", entity, NA, "PAST"),
            PointerFrame(entity, property_name, property_value),
        )
        examples.append(
            _training_record(
                f"question-past-property-{offset}",
                english,
                frames,
                (PointerLink(1, "PROPERTY_OF", 0, "OBJECT"),),
                act="QUESTION",
            )
        )

    for offset in range(16):
        name = _TRAINING_NAMES[(offset + 4) % len(_TRAINING_NAMES)]
        english = f"Will {name} carry the map tomorrow?"
        frames = (
            PointerFrame(name.upper(), "CARRY", "MAP", NA, "FUTURE"),
            PointerFrame(name.upper(), "TIME", "TOMORROW"),
        )
        examples.append(
            _training_record(
                f"question-future-time-{offset}",
                english,
                frames,
                (PointerLink(1, "TIME", 0),),
                act="QUESTION",
            )
        )

    for offset in range(16):
        name = _TRAINING_NAMES[(offset + 8) % len(_TRAINING_NAMES)]
        english = f"Is {name} carrying the banner now?"
        frames = (
            PointerFrame(name.upper(), "CARRY", "BANNER", NA, "PROGRESSIVE"),
            PointerFrame(name.upper(), "TIME", "NOW"),
        )
        examples.append(
            _training_record(
                f"question-progressive-time-{offset}",
                english,
                frames,
                (PointerLink(1, "TIME", 0),),
                act="QUESTION",
            )
        )

    fronted_times = (
        ("Yesterday", "repaired the bicycle", "REPAIR", "BICYCLE", "PAST", "YESTERDAY"),
        ("Tomorrow", "will carry the map", "CARRY", "MAP", "FUTURE", "TOMORROW"),
        ("Now", "is reading the book", "READ", "BOOK", "PROGRESSIVE", "NOW"),
        ("Before noon", "will arrive", "ARRIVE", NA, "FUTURE", "BEFORE_NOON"),
    )
    for template_index, (adverb, clause, predicate, obj, modifier, time_value) in enumerate(fronted_times):
        for offset in range(8):
            name = _TRAINING_NAMES[(offset + template_index * 4) % len(_TRAINING_NAMES)]
            english = f"{adverb}, {name} {clause}."
            frames = (
                PointerFrame(name.upper(), predicate, obj, NA, modifier),
                PointerFrame(name.upper(), "TIME", time_value),
            )
            examples.append(
                _training_record(
                    f"time-fronted-{template_index}-{offset}",
                    english,
                    frames,
                    (PointerLink(1, "TIME", 0),),
                )
            )

    intransitives = (
        ("danced", "DANCE"),
        ("ran", "RUN"),
        ("laughed", "LAUGH"),
        ("slept", "SLEEP"),
        ("sang", "SING"),
        ("smiled", "SMILE"),
    )
    for offset in range(24):
        name = _TRAINING_NAMES[offset % len(_TRAINING_NAMES)]
        surface, predicate = intransitives[offset % len(intransitives)]
        english = f"{name} {surface}."
        examples.append(
            _training_record(
                f"intransitive-past-{offset}",
                english,
                (PointerFrame(name.upper(), predicate, NA, NA, "PAST"),),
            )
        )

    for offset in range(24):
        name = _TRAINING_NAMES[offset % len(_TRAINING_NAMES)]
        english = f"If the ferry arrives, {name} will open the gate."
        frames = (
            PointerFrame("FERRY", "ARRIVE"),
            PointerFrame(name.upper(), "OPEN", "GATE", NA, "FUTURE"),
            PointerFrame("IF", "CONDITIONAL"),
        )
        links = (
            PointerLink(2, "CONDITION", 0),
            PointerLink(2, "RESULT", 1),
        )
        examples.append(
            _training_record(f"conditional-{offset}", english, frames, links)
        )

    for offset in range(24):
        first = _TRAINING_NAMES[offset % len(_TRAINING_NAMES)]
        second = _TRAINING_NAMES[(offset + 5) % len(_TRAINING_NAMES)]
        third = _TRAINING_NAMES[(offset + 11) % len(_TRAINING_NAMES)]
        english = f"{first} told {second} that {third} slept yesterday."
        frames = (
            PointerFrame(first.upper(), "TELL", second.upper(), NA, "PAST"),
            PointerFrame(third.upper(), "SLEEP", NA, NA, "PAST"),
        )
        examples.append(
            _training_record(
                f"content-{offset}",
                english,
                frames,
                (PointerLink(0, "CONTENT", 1),),
            )
        )

    relative_pairs = (
        ("fox", "chased", "CHASE", "rabbit"),
        ("crane", "lifted", "LIFT", "stone"),
        ("horse", "fed", "FEED", "foal"),
        ("bird", "caught", "CATCH", "fish"),
    )
    for offset in range(24):
        name = _TRAINING_NAMES[offset % len(_TRAINING_NAMES)]
        head, verb, predicate, object_value = relative_pairs[offset % len(relative_pairs)]
        english = f"{name} saw the {head} that {verb} the {object_value}."
        frames = (
            PointerFrame(name.upper(), "SEE", head.upper(), NA, "PAST"),
            PointerFrame(head.upper(), predicate, object_value.upper(), NA, "PAST"),
        )
        examples.append(
            _training_record(
                f"relative-{offset}",
                english,
                frames,
                (PointerLink(1, "RELATIVE", 0, "OBJECT"),),
            )
        )

    coordinated_events = (
        ("opened", "OPEN", "chest", "CARRY", "carried", "basket"),
        ("read", "READ", "journal", "WRITE", "wrote", "letter"),
        ("built", "BUILD", "shelter", "CLEAN", "cleaned", "cabin"),
        ("planted", "PLANT", "seed", "WASH", "washed", "clothing"),
    )
    for offset in range(24):
        first = _TRAINING_NAMES[offset % len(_TRAINING_NAMES)]
        second = _TRAINING_NAMES[(offset + 9) % len(_TRAINING_NAMES)]
        left_verb, left_predicate, left_object, right_predicate, right_verb, right_object = (
            coordinated_events[offset % len(coordinated_events)]
        )
        left_object_phrase = "clothes" if left_object == "clothing" else f"the {left_object}"
        right_object_phrase = "clothes" if right_object == "clothing" else f"the {right_object}"
        english = (
            f"{first} {left_verb} {left_object_phrase}, and "
            f"{second} {right_verb} {right_object_phrase}."
        )
        left_object_value = "CLOTHING" if left_object == "clothing" else left_object.upper()
        right_object_value = "CLOTHING" if right_object == "clothing" else right_object.upper()
        frames = (
            PointerFrame(first.upper(), left_predicate, left_object_value, NA, "PAST"),
            PointerFrame(second.upper(), right_predicate, right_object_value, NA, "PAST"),
        )
        examples.append(
            _training_record(
                f"coordination-{offset}",
                english,
                frames,
                (PointerLink(0, "COORDINATION", 1),),
            )
        )

    plural_examples = (
        ("keys", "KEY", "found", "FIND"),
        ("lanterns", "LANTERN", "carried", "CARRY"),
        ("shoes", "SHOE", "washed", "WASH"),
        ("children", "CHILD", "watched", "WATCH"),
        ("mice", "MOUSE", "chased", "CHASE"),
        ("letters", "LETTER", "read", "READ"),
        ("balloons", "BALLOON", "moved", "MOVE"),
        ("clothes", "CLOTHING", "washed", "WASH"),
    )
    for offset, (plural, singular, verb, predicate) in enumerate(plural_examples):
        name = _TRAINING_NAMES[offset % len(_TRAINING_NAMES)]
        article = "the"
        english = f"{name} {verb} {article} {plural}."
        frames = (
            PointerFrame(name.upper(), predicate, singular, NA, "PAST"),
            PointerFrame(singular, "AMOUNTNUM", "MULTIPLE"),
        )
        examples.append(
            _training_record(
                f"quantity-object-{offset}",
                english,
                frames,
                (PointerLink(1, "PROPERTY_OF", 0, "OBJECT"),),
            )
        )

    counted = (
        ("three red tulips", "TULIP", "THREE", "RED", "carried", "CARRY"),
        ("four brass keys", "KEY", "FOUR", "BRASS", "found", "FIND"),
        ("two blue banners", "BANNER", "TWO", "BLUE", "moved", "MOVE"),
        ("five folded maps", "MAP", "FIVE", "FOLDED", "carried", "CARRY"),
        ("three wool blankets", "BLANKET", "THREE", "WOOL", "washed", "WASH"),
        ("two old bicycles", "BICYCLE", "TWO", "OLD", "repaired", "REPAIR"),
        ("four small bowls", "BOWL", "FOUR", "SMALL", "cleaned", "CLEAN"),
        ("three woven baskets", "BASKET", "THREE", "WOVEN", "moved", "MOVE"),
    )
    for offset, (phrase, head, amount, attribute, verb, predicate) in enumerate(counted):
        name = _TRAINING_NAMES[(offset + 8) % len(_TRAINING_NAMES)]
        english = f"{name} {verb} {phrase} yesterday."
        property_predicate = {
            "RED": "COLOR",
            "BRASS": "MATERIAL",
            "BLUE": "COLOR",
            "FOLDED": "STATE",
            "WOOL": "MATERIAL",
            "OLD": "AGE",
            "SMALL": "SIZE",
            "WOVEN": "CONSTRUCTION",
        }[attribute]
        frames = (
            PointerFrame(name.upper(), predicate, head, NA, "PAST"),
            PointerFrame(head, "AMOUNTNUM", amount),
            PointerFrame(head, property_predicate, attribute),
            PointerFrame(name.upper(), "TIME", "YESTERDAY"),
        )
        links = (
            PointerLink(1, "PROPERTY_OF", 0, "OBJECT"),
            PointerLink(2, "PROPERTY_OF", 0, "OBJECT"),
            PointerLink(3, "TIME", 0),
        )
        examples.append(
            _training_record(f"count-property-time-{offset}", english, frames, links)
        )

    english_inputs = [row["english"] for row in examples]
    if len(set(english_inputs)) != len(english_inputs):
        counts = {text: english_inputs.count(text) for text in set(english_inputs)}
        duplicates = sorted(text for text, count in counts.items() if count > 1)
        raise ValueError(
            "supplemental training examples contain duplicate English inputs: "
            + ", ".join(duplicates[:5])
        )
    return tuple(examples)


def _benchmark_row(
    row_id: str,
    category: str,
    english: str,
    act: str,
    frames: tuple[PointerFrame, ...],
    links: tuple[PointerLink, ...] = (),
) -> dict[str, str]:
    target = serialize_pointer_record(act, frames, links)
    parse_pointer_target(row_id, "test", row_id, english, target)
    return {
        "id": row_id,
        "category": category,
        "review_status": "draft_pending_review",
        "expected_status": "TRANSLATE",
        "english": english,
        "target": target,
        "author": "assistant-generated",
    }


def build_unknown_examples() -> tuple[dict[str, str], ...]:
    """Create held-out diagnostic sentences, including names absent from training."""
    rows = (
        _benchmark_row(
            "unknown-v1-basic-001", "active", "Rhea closed the vault.", "ASSERTION",
            (PointerFrame("RHEA", "CLOSE", "VAULT", NA, "PAST"),),
        ),
        _benchmark_row(
            "unknown-v1-basic-002", "future", "Vesper will carry a parcel.", "ASSERTION",
            (PointerFrame("VESPER", "CARRY", "PARCEL", NA, "FUTURE"),),
        ),
        _benchmark_row(
            "unknown-v1-basic-003", "passive", "The sculpture was repaired by Odelia.", "ASSERTION",
            (PointerFrame("ODELIA", "REPAIR", "SCULPTURE", NA, "PAST"),),
        ),
        _benchmark_row(
            "unknown-v1-basic-004", "progressive", "Mirelle is reading a journal.", "ASSERTION",
            (PointerFrame("MIRELLE", "READ", "JOURNAL", NA, "PROGRESSIVE"),),
        ),
        _benchmark_row(
            "unknown-v1-question-001", "question", "Did Calyx find the silver coin?", "QUESTION",
            (
                PointerFrame("CALYX", "FIND", "COIN", NA, "PAST"),
                PointerFrame("COIN", "MATERIAL", "SILVER"),
            ),
            (PointerLink(1, "PROPERTY_OF", 0, "OBJECT"),),
        ),
        _benchmark_row(
            "unknown-v1-negation-001", "negation", "Rhea does not open the iron chest.", "ASSERTION",
            (
                PointerFrame("RHEA", "OPEN", "CHEST", NA, "NEGATED"),
                PointerFrame("CHEST", "MATERIAL", "IRON"),
            ),
            (PointerLink(1, "PROPERTY_OF", 0, "OBJECT"),),
        ),
        _benchmark_row(
            "unknown-v1-intransitive-001", "intransitive", "Tavi laughed.", "ASSERTION",
            (PointerFrame("TAVI", "LAUGH", NA, NA, "PAST"),),
        ),
        _benchmark_row(
            "unknown-v1-quantity-001", "quantity", "The flutes were beside the window.", "ASSERTION",
            (
                PointerFrame("FLUTE", "BESIDE", "WINDOW", NA, "PAST"),
                PointerFrame("FLUTE", "AMOUNTNUM", "MULTIPLE"),
            ),
            (PointerLink(1, "PROPERTY_OF", 0, "SUBJECT"),),
        ),
        _benchmark_row(
            "unknown-v1-time-001", "time", "Belen will arrive before noon.", "ASSERTION",
            (
                PointerFrame("BELEN", "ARRIVE", NA, NA, "FUTURE"),
                PointerFrame("BELEN", "TIME", "BEFORE_NOON"),
            ),
            (PointerLink(1, "TIME", 0),),
        ),
        _benchmark_row(
            "unknown-v1-time-002", "time", "Calyx studied the map yesterday.", "ASSERTION",
            (
                PointerFrame("CALYX", "STUDY", "MAP", NA, "PAST"),
                PointerFrame("CALYX", "TIME", "YESTERDAY"),
            ),
            (PointerLink(1, "TIME", 0),),
        ),
        _benchmark_row(
            "unknown-v1-property-time-001", "property_time",
            "Mirelle is carrying a folded banner now.", "ASSERTION",
            (
                PointerFrame("MIRELLE", "CARRY", "BANNER", NA, "PROGRESSIVE"),
                PointerFrame("BANNER", "STATE", "FOLDED"),
                PointerFrame("MIRELLE", "TIME", "NOW"),
            ),
            (PointerLink(1, "PROPERTY_OF", 0, "OBJECT"), PointerLink(2, "TIME", 0)),
        ),
        _benchmark_row(
            "unknown-v1-property-time-002", "property_time",
            "Odelia will build a cedar footbridge tomorrow.", "ASSERTION",
            (
                PointerFrame("ODELIA", "BUILD", "FOOTBRIDGE", NA, "FUTURE"),
                PointerFrame("FOOTBRIDGE", "MATERIAL", "CEDAR"),
                PointerFrame("ODELIA", "TIME", "TOMORROW"),
            ),
            (PointerLink(1, "PROPERTY_OF", 0, "OBJECT"), PointerLink(2, "TIME", 0)),
        ),
        _benchmark_row(
            "unknown-v1-condition-001", "conditional",
            "If the courier arrives, Rhea will close the vault.", "ASSERTION",
            (
                PointerFrame("COURIER", "ARRIVE"),
                PointerFrame("RHEA", "CLOSE", "VAULT", NA, "FUTURE"),
                PointerFrame("IF", "CONDITIONAL"),
            ),
            (PointerLink(2, "CONDITION", 0), PointerLink(2, "RESULT", 1)),
        ),
        _benchmark_row(
            "unknown-v1-content-001", "content",
            "Calyx told Tavi that the train arrived.", "ASSERTION",
            (
                PointerFrame("CALYX", "TELL", "TAVI", NA, "PAST"),
                PointerFrame("TRAIN", "ARRIVE", NA, NA, "PAST"),
            ),
            (PointerLink(0, "CONTENT", 1),),
        ),
        _benchmark_row(
            "unknown-v1-relative-001", "relative",
            "Vesper saw the otter that chased the rabbit.", "ASSERTION",
            (
                PointerFrame("VESPER", "SEE", "OTTER", NA, "PAST"),
                PointerFrame("OTTER", "CHASE", "RABBIT", NA, "PAST"),
            ),
            (PointerLink(1, "RELATIVE", 0, "OBJECT"),),
        ),
        _benchmark_row(
            "unknown-v1-coordination-001", "coordination",
            "Rhea opened the chest, and Calyx wrote a note.", "ASSERTION",
            (
                PointerFrame("RHEA", "OPEN", "CHEST", NA, "PAST"),
                PointerFrame("CALYX", "WRITE", "NOTE", NA, "PAST"),
            ),
            (PointerLink(0, "COORDINATION", 1),),
        ),
        _benchmark_row(
            "unknown-v1-fourth-001", "result_role",
            "Mirelle painted the panel emerald.", "ASSERTION",
            (PointerFrame("MIRELLE", "PAINT", "PANEL", "RESULT_COLOR:EMERALD", "PAST"),),
        ),
        _benchmark_row(
            "unknown-v1-fourth-002", "recipient",
            "Calyx sent the parcel to Rhea.", "ASSERTION",
            (PointerFrame("CALYX", "SEND", "PARCEL", "RECIPIENT:RHEA", "PAST"),),
        ),
        _benchmark_row(
            "unknown-v1-fourth-003", "source",
            "Odelia borrowed a brass compass from Vesper.", "ASSERTION",
            (
                PointerFrame("ODELIA", "BORROW", "COMPASS", "SOURCE:VESPER", "PAST"),
                PointerFrame("COMPASS", "MATERIAL", "BRASS"),
            ),
            (PointerLink(1, "PROPERTY_OF", 0, "OBJECT"),),
        ),
        _benchmark_row(
            "unknown-v1-quantity-002", "quantity",
            "The children are running.", "ASSERTION",
            (
                PointerFrame("CHILD", "RUN", NA, NA, "PROGRESSIVE"),
                PointerFrame("CHILD", "AMOUNTNUM", "MULTIPLE"),
            ),
            (PointerLink(1, "PROPERTY_OF", 0, "SUBJECT"),),
        ),
        _benchmark_row(
            "unknown-v1-quantity-003", "quantity",
            "Rhea carried three blue baskets yesterday.", "ASSERTION",
            (
                PointerFrame("RHEA", "CARRY", "BASKET", NA, "PAST"),
                PointerFrame("BASKET", "AMOUNTNUM", "THREE"),
                PointerFrame("BASKET", "COLOR", "BLUE"),
                PointerFrame("RHEA", "TIME", "YESTERDAY"),
            ),
            (
                PointerLink(1, "PROPERTY_OF", 0, "OBJECT"),
                PointerLink(2, "PROPERTY_OF", 0, "OBJECT"),
                PointerLink(3, "TIME", 0),
            ),
        ),
        _benchmark_row(
            "unknown-v1-quantity-004", "quantity",
            "The mice found the cheese.", "ASSERTION",
            (
                PointerFrame("MOUSE", "FIND", "CHEESE", NA, "PAST"),
                PointerFrame("MOUSE", "AMOUNTNUM", "MULTIPLE"),
            ),
            (PointerLink(1, "PROPERTY_OF", 0, "SUBJECT"),),
        ),
        _benchmark_row(
            "unknown-v1-quantity-005", "quantity",
            "Vesper washed the clothes.", "ASSERTION",
            (
                PointerFrame("VESPER", "WASH", "CLOTHING", NA, "PAST"),
                PointerFrame("CLOTHING", "AMOUNTNUM", "MULTIPLE"),
            ),
            (PointerLink(1, "PROPERTY_OF", 0, "OBJECT"),),
        ),
        _benchmark_row(
            "unknown-v1-property-001", "property",
            "Mirelle inspected a large vase.", "ASSERTION",
            (
                PointerFrame("MIRELLE", "INSPECT", "VASE", NA, "PAST"),
                PointerFrame("VASE", "SIZE", "LARGE"),
            ),
            (PointerLink(1, "PROPERTY_OF", 0, "OBJECT"),),
        ),
        _benchmark_row(
            "unknown-v1-property-002", "property",
            "Odelia moved the woven basket.", "ASSERTION",
            (
                PointerFrame("ODELIA", "MOVE", "BASKET", NA, "PAST"),
                PointerFrame("BASKET", "CONSTRUCTION", "WOVEN"),
            ),
            (PointerLink(1, "PROPERTY_OF", 0, "OBJECT"),),
        ),
        _benchmark_row(
            "unknown-v1-property-003", "property",
            "Rhea repaired the old bicycle.", "ASSERTION",
            (
                PointerFrame("RHEA", "REPAIR", "BICYCLE", NA, "PAST"),
                PointerFrame("BICYCLE", "AGE", "OLD"),
            ),
            (PointerLink(1, "PROPERTY_OF", 0, "OBJECT"),),
        ),
        _benchmark_row(
            "unknown-v1-property-004", "property",
            "Vesper played the field recording.", "ASSERTION",
            (
                PointerFrame("VESPER", "PLAY", "RECORDING", NA, "PAST"),
                PointerFrame("RECORDING", "TYPE", "FIELD"),
            ),
            (PointerLink(1, "PROPERTY_OF", 0, "OBJECT"),),
        ),
        _benchmark_row(
            "unknown-v1-property-005", "property",
            "Calyx carried the red umbrella.", "ASSERTION",
            (
                PointerFrame("CALYX", "CARRY", "UMBRELLA", NA, "PAST"),
                PointerFrame("UMBRELLA", "COLOR", "RED"),
            ),
            (PointerLink(1, "PROPERTY_OF", 0, "OBJECT"),),
        ),
        _benchmark_row(
            "unknown-v1-time-003", "time",
            "The visitor will arrive tomorrow.", "ASSERTION",
            (
                PointerFrame("VISITOR", "ARRIVE", NA, NA, "FUTURE"),
                PointerFrame("VISITOR", "TIME", "TOMORROW"),
            ),
            (PointerLink(1, "TIME", 0),),
        ),
        _benchmark_row(
            "unknown-v1-time-004", "time",
            "Rhea is listening to the recording now.", "ASSERTION",
            (
                PointerFrame("RHEA", "LISTEN", "RECORDING", NA, "PROGRESSIVE"),
                PointerFrame("RHEA", "TIME", "NOW"),
            ),
            (PointerLink(1, "TIME", 0),),
        ),
        _benchmark_row(
            "unknown-v1-time-005", "time",
            "Calyx will wait before noon.", "ASSERTION",
            (
                PointerFrame("CALYX", "WAIT", NA, NA, "FUTURE"),
                PointerFrame("CALYX", "TIME", "BEFORE_NOON"),
            ),
            (PointerLink(1, "TIME", 0),),
        ),
        _benchmark_row(
            "unknown-v1-question-002", "question",
            "Will Rhea send the map to Tavi?", "QUESTION",
            (PointerFrame("RHEA", "SEND", "MAP", "RECIPIENT:TAVI", "FUTURE"),),
        ),
        _benchmark_row(
            "unknown-v1-question-003", "question",
            "Was the banner carried by Rhea?", "QUESTION",
            (PointerFrame("RHEA", "CARRY", "BANNER", NA, "PAST"),),
        ),
        _benchmark_row(
            "unknown-v1-passive-002", "passive",
            "The parcel was carried by Vesper.", "ASSERTION",
            (PointerFrame("VESPER", "CARRY", "PARCEL", NA, "PAST"),),
        ),
    )
    if len({row["english"] for row in rows}) != len(rows):
        raise ValueError("unknown benchmark contains duplicate English inputs")
    return rows


def build_unknown_examples_v2() -> tuple[dict[str, str], ...]:
    """Create a fresh diagnostic set not used to tune the curriculum."""
    rows = (
        _benchmark_row(
            "unknown-v2-past-property-001", "property",
            "Ivo repaired the bronze cup.", "ASSERTION",
            (
                PointerFrame("IVO", "REPAIR", "CUP", NA, "PAST"),
                PointerFrame("CUP", "MATERIAL", "BRONZE"),
            ),
            (PointerLink(1, "PROPERTY_OF", 0, "OBJECT"),),
        ),
        _benchmark_row(
            "unknown-v2-future-001", "future",
            "Aurelia will carry the folded map tomorrow.", "ASSERTION",
            (
                PointerFrame("AURELIA", "CARRY", "MAP", NA, "FUTURE"),
                PointerFrame("MAP", "STATE", "FOLDED"),
                PointerFrame("AURELIA", "TIME", "TOMORROW"),
            ),
            (PointerLink(1, "PROPERTY_OF", 0, "OBJECT"), PointerLink(2, "TIME", 0)),
        ),
        _benchmark_row(
            "unknown-v2-intransitive-001", "intransitive",
            "Niamh sang.", "ASSERTION",
            (PointerFrame("NIAMH", "SING", NA, NA, "PAST"),),
        ),
        _benchmark_row(
            "unknown-v2-progressive-time-001", "time",
            "Otho is moving the cart now.", "ASSERTION",
            (
                PointerFrame("OTHO", "MOVE", "CART", NA, "PROGRESSIVE"),
                PointerFrame("OTHO", "TIME", "NOW"),
            ),
            (PointerLink(1, "TIME", 0),),
        ),
        _benchmark_row(
            "unknown-v2-question-past-001", "question",
            "Did Zuleika catch the trout?", "QUESTION",
            (PointerFrame("ZULEIKA", "CATCH", "TROUT", NA, "PAST"),),
        ),
        _benchmark_row(
            "unknown-v2-passive-001", "passive",
            "The sculpture was lifted by Otho.", "ASSERTION",
            (PointerFrame("OTHO", "LIFT", "SCULPTURE", NA, "PAST"),),
        ),
        _benchmark_row(
            "unknown-v2-negation-001", "negation",
            "Zuleika does not grow the ivy.", "ASSERTION",
            (PointerFrame("ZULEIKA", "GROW", "IVY", NA, "NEGATED"),),
        ),
        _benchmark_row(
            "unknown-v2-count-property-time-001", "quantity",
            "Ivo found four brass keys yesterday.", "ASSERTION",
            (
                PointerFrame("IVO", "FIND", "KEY", NA, "PAST"),
                PointerFrame("KEY", "AMOUNTNUM", "FOUR"),
                PointerFrame("KEY", "MATERIAL", "BRASS"),
                PointerFrame("IVO", "TIME", "YESTERDAY"),
            ),
            (
                PointerLink(1, "PROPERTY_OF", 0, "OBJECT"),
                PointerLink(2, "PROPERTY_OF", 0, "OBJECT"),
                PointerLink(3, "TIME", 0),
            ),
        ),
        _benchmark_row(
            "unknown-v2-plural-subject-001", "quantity",
            "Several children slept.", "ASSERTION",
            (
                PointerFrame("CHILD", "SLEEP", NA, NA, "PAST"),
                PointerFrame("CHILD", "AMOUNTNUM", "MULTIPLE"),
            ),
            (PointerLink(1, "PROPERTY_OF", 0, "SUBJECT"),),
        ),
        _benchmark_row(
            "unknown-v2-condition-001", "conditional",
            "If the train arrives, Otho will move the cart.", "ASSERTION",
            (
                PointerFrame("TRAIN", "ARRIVE"),
                PointerFrame("OTHO", "MOVE", "CART", NA, "FUTURE"),
                PointerFrame("IF", "CONDITIONAL"),
            ),
            (PointerLink(2, "CONDITION", 0), PointerLink(2, "RESULT", 1)),
        ),
        _benchmark_row(
            "unknown-v2-relative-001", "relative",
            "Aurelia saw the crane that lifted a stone.", "ASSERTION",
            (
                PointerFrame("AURELIA", "SEE", "CRANE", NA, "PAST"),
                PointerFrame("CRANE", "LIFT", "STONE", NA, "PAST"),
            ),
            (PointerLink(1, "RELATIVE", 0, "OBJECT"),),
        ),
        _benchmark_row(
            "unknown-v2-coordination-001", "coordination",
            "Zuleika opened the case, and Ivo wrote a note.", "ASSERTION",
            (
                PointerFrame("ZULEIKA", "OPEN", "CASE", NA, "PAST"),
                PointerFrame("IVO", "WRITE", "NOTE", NA, "PAST"),
            ),
            (PointerLink(0, "COORDINATION", 1),),
        ),
        _benchmark_row(
            "unknown-v2-content-001", "content",
            "Niamh told Otho that the courier slept.", "ASSERTION",
            (
                PointerFrame("NIAMH", "TELL", "OTHO", NA, "PAST"),
                PointerFrame("COURIER", "SLEEP", NA, NA, "PAST"),
            ),
            (PointerLink(0, "CONTENT", 1),),
        ),
        _benchmark_row(
            "unknown-v2-time-fronted-001", "time",
            "Before noon, Aurelia will arrive.", "ASSERTION",
            (
                PointerFrame("AURELIA", "ARRIVE", NA, NA, "FUTURE"),
                PointerFrame("AURELIA", "TIME", "BEFORE_NOON"),
            ),
            (PointerLink(1, "TIME", 0),),
        ),
        _benchmark_row(
            "unknown-v2-map-relation-001", "relation",
            "Ivo drew a map of the island.", "ASSERTION",
            (
                PointerFrame("IVO", "DRAW", "MAP", NA, "PAST"),
                PointerFrame("MAP", "DEPICTS", "ISLAND"),
            ),
            (PointerLink(1, "RELATION_OF", 0, "OBJECT"),),
        ),
        _benchmark_row(
            "unknown-v2-source-001", "source",
            "Otho borrowed the copper compass from Zuleika.", "ASSERTION",
            (
                PointerFrame("OTHO", "BORROW", "COMPASS", "SOURCE:ZULEIKA", "PAST"),
                PointerFrame("COMPASS", "MATERIAL", "COPPER"),
            ),
            (PointerLink(1, "PROPERTY_OF", 0, "OBJECT"),),
        ),
        _benchmark_row(
            "unknown-v2-recipient-001", "recipient",
            "Niamh gave the map to Ivo.", "ASSERTION",
            (
                PointerFrame("NIAMH", "GIVE", "MAP", "RECIPIENT:IVO", "PAST"),
            ),
        ),
        _benchmark_row(
            "unknown-v2-negation-progressive-001", "negation",
            "Niamh does not sing.", "ASSERTION",
            (PointerFrame("NIAMH", "SING", NA, NA, "NEGATED"),),
        ),
        _benchmark_row(
            "unknown-v2-question-count-001", "question",
            "Is Zuleika closing the shutters now?", "QUESTION",
            (
                PointerFrame("ZULEIKA", "CLOSE", "SHUTTER", NA, "PROGRESSIVE"),
                PointerFrame("SHUTTER", "AMOUNTNUM", "MULTIPLE"),
                PointerFrame("ZULEIKA", "TIME", "NOW"),
            ),
            (
                PointerLink(1, "PROPERTY_OF", 0, "OBJECT"),
                PointerLink(2, "TIME", 0),
            ),
        ),
        _benchmark_row(
            "unknown-v2-result-color-001", "result_role",
            "Aurelia painted the sign amber.", "ASSERTION",
            (PointerFrame("AURELIA", "PAINT", "SIGN", "RESULT_COLOR:AMBER", "PAST"),),
        ),
    )
    if len({row["english"] for row in rows}) != len(rows):
        raise ValueError("v2 unknown benchmark contains duplicate English inputs")
    return rows


def _read_existing_english(paths: Iterable[Path]) -> set[str]:
    english: set[str] = set()
    for path in paths:
        if not path.exists():
            continue
        with path.open(encoding="utf-8") as stream:
            for line_number, line in enumerate(stream, 1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError as error:
                    raise ValueError(f"{path}:{line_number}: invalid JSON") from error
                if isinstance(row.get("english"), str):
                    english.add(row["english"])
    return english


def _correct_base_temporal_labels(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    corrected = []
    for row in rows:
        group_id = row["group_id"]
        if not group_id.startswith(("relative-", "map-relation-")):
            corrected.append(row)
            continue
        record = parse_pointer_target(
            row["id"], row["split"], group_id, row["english"], row["target"]
        )
        if group_id.startswith("relative-"):
            frames = tuple(
                PointerFrame(frame.subject, frame.predicate, frame.object, frame.fourth, "PAST")
                for frame in record.frames
            )
        else:
            first, *rest = record.frames
            frames = (
                PointerFrame(first.subject, first.predicate, first.object, first.fourth, "PAST"),
                *rest,
            )
        corrected.append({
            **row,
            "target": serialize_pointer_record(record.act, frames, record.links),
        })
    return corrected


def _validate_pointer_alignment(row: dict[str, str], *, quantity_aware: bool) -> None:
    record = parse_pointer_target(
        row["id"],
        row.get("split", "test"),
        row.get("group_id", row["id"]),
        row["english"],
        row["target"],
    )
    tokens = tuple(token for token, _, _ in tokenize_with_spans(record.english))
    for frame in record.frames:
        for field, value in (
            ("subject", frame.subject),
            ("object", frame.object),
            ("fourth", frame.fourth_value),
        ):
            if value == NA:
                continue
            if _find_span(value, tokens, quantity_aware=quantity_aware) is None:
                if (
                    quantity_aware
                    and field == "object"
                    and frame.predicate == "AMOUNTNUM"
                    and value == "MULTIPLE"
                    and _find_span(frame.subject, tokens, quantity_aware=True) is not None
                ):
                    continue
                raise ValueError(
                    f"{row['id']}: {field}={value!r} does not align to its English input"
                )


def write_datasets(
    curriculum_path: str | Path = CURRICULUM_PATH,
    unknown_path: str | Path = UNKNOWN_SET_PATH,
    base_multiframe_path: str | Path = MULTIFRAME_DATA,
    unknown_v2_path: str | Path = UNKNOWN_SET_V2_PATH,
) -> tuple[int, int, int]:
    """Write separate training and unseen sets without replacing source corpora."""
    curriculum_file = Path(curriculum_path)
    unknown_file = Path(unknown_path)
    unknown_v2_file = Path(unknown_v2_path)
    base_file = Path(base_multiframe_path)
    if not base_file.is_file():
        raise FileNotFoundError(f"base multi-frame corpus does not exist: {base_file}")
    base_rows = [
        json.loads(line)
        for line in base_file.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    base_rows = _correct_base_temporal_labels(base_rows)
    supplemental = list(build_training_examples())
    unknown = list(build_unknown_examples())
    unknown_v2 = list(build_unknown_examples_v2())
    base_english = {row["english"] for row in base_rows}
    if len(base_english) != len(base_rows):
        raise ValueError("base multi-frame corpus contains duplicate English inputs")

    training_sources = (
        DEFAULT_CORPUS_DIR / "pairs.jsonl",
        base_file,
        PROJECT_DATA / "english_to_cbit_pointer" / "pairs_quantity_v1.jsonl",
    )
    previously_seen = _read_existing_english(training_sources)
    supplemental = [
        row for row in supplemental
        if row["english"] not in previously_seen
    ]
    supplemental_english = {row["english"] for row in supplemental}
    if base_english & supplemental_english:
        raise ValueError("supplemental examples overlap the base multi-frame corpus")
    all_training_english = base_english | supplemental_english
    unknown_inputs = {row["english"] for row in unknown}
    if all_training_english & unknown_inputs:
        raise ValueError("unknown benchmark overlaps the curriculum training set")
    existing_training_english = _read_existing_english(training_sources)
    if existing_training_english & unknown_inputs:
        raise ValueError("unknown benchmark overlaps existing training data")
    unknown_v2_inputs = {row["english"] for row in unknown_v2}
    v2_overlaps = unknown_v2_inputs & (
        existing_training_english | all_training_english | unknown_inputs
    )
    if v2_overlaps:
        raise ValueError(
            "v2 unknown benchmark overlaps training data or the development set: "
            + ", ".join(sorted(v2_overlaps)[:5])
        )

    for row in supplemental:
        _validate_pointer_alignment(row, quantity_aware=True)
    for row in unknown:
        _validate_pointer_alignment(row, quantity_aware=True)
    for row in unknown_v2:
        _validate_pointer_alignment(row, quantity_aware=True)

    curriculum_file.parent.mkdir(parents=True, exist_ok=True)
    unknown_file.parent.mkdir(parents=True, exist_ok=True)
    unknown_v2_file.parent.mkdir(parents=True, exist_ok=True)
    curriculum_rows = sorted((*base_rows, *supplemental), key=lambda row: row["id"])
    with curriculum_file.open("w", encoding="utf-8") as stream:
        for row in curriculum_rows:
            stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    with unknown_file.open("w", encoding="utf-8") as stream:
        for row in unknown:
            stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    with unknown_v2_file.open("w", encoding="utf-8") as stream:
        for row in unknown_v2:
            stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    return len(curriculum_rows), len(unknown), len(unknown_v2)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--curriculum", type=Path, default=CURRICULUM_PATH)
    parser.add_argument("--unknown-set", type=Path, default=UNKNOWN_SET_PATH)
    parser.add_argument("--unknown-set-v2", type=Path, default=UNKNOWN_SET_V2_PATH)
    parser.add_argument("--base-multiframe", type=Path, default=MULTIFRAME_DATA)
    args = parser.parse_args()
    curriculum_count, unknown_count, unknown_v2_count = write_datasets(
        args.curriculum, args.unknown_set, args.base_multiframe, args.unknown_set_v2
    )
    print(
        f"Wrote {curriculum_count} training/validation rows to {args.curriculum}; "
        f"wrote {unknown_count} development rows to {args.unknown_set}; "
        f"wrote {unknown_v2_count} fresh diagnostic rows to {args.unknown_set_v2}"
    )


if __name__ == "__main__":
    main()
