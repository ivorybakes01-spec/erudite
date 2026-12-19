"""Reproducible, inspectable Phase 2 semantic dataset generation."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import tempfile
from typing import Any, Iterable, Iterator, Mapping

from eru.knowledge.core.semantic_dataset import (
    CommunicativeAct,
    DatasetRecord,
    ReifiedStatement,
    SemanticCanonicalizer,
    SemanticExpression,
    SemanticGrader,
    expression_reified_fields,
    graph_from_expression,
    split_dataset,
    validate_dataset_record,
)


GENERATOR_VERSION = "2.0.0"
SCHEMA_VERSION = "1.0"
DEFAULT_TARGET = 20_000
ACT_WEIGHTS = {
    CommunicativeAct.ASSERTION: 10_000,
    CommunicativeAct.QUESTION: 6_000,
    CommunicativeAct.COMMAND: 3_000,
    CommunicativeAct.OTHER: 1_000,
}
ASSERTION_WEIGHTS = {
    "simple": 2_000,
    "negation": 1_200,
    "modality_scope": 1_000,
    "nary": 1_000,
    "logical": 1_800,
    "attitude": 1_600,
    "temporal": 900,
    "ambiguity": 500,
}
QUESTION_WEIGHTS = {
    "yes_no": 3_000,
    "who": 1_000,
    "what": 1_000,
    "where": 1_000,
}

PEOPLE = (
    "Alice", "Bob", "Carol", "David", "Eve", "Frank", "Grace", "Henry",
    "Iris", "Jack", "Kate", "Liam", "Mia", "Noah", "Olivia", "Paul",
    "Quinn", "Rosa", "Sam", "Tara", "Uma", "Victor", "Wendy", "Xavier",
    "Yara", "Zane", "Aaron", "Bella", "Caleb", "Diana", "Ethan", "Fiona",
    "Gavin", "Hazel", "Ian", "Julia", "Kevin", "Laura", "Mason", "Nina",
    "Owen", "Paige", "Reed", "Sofia", "Theo", "Vera", "Wyatt", "Zoe",
    "Aiden", "Brooke", "Carter", "Delia", "Emil", "Farah", "Grant", "Holly",
    "Ivan", "Jade", "Kieran", "Leah", "Micah", "Nora", "Oscar", "Penny",
    "Riley", "Sasha", "Trent", "Vivian", "Willow", "Yusuf", "Amara", "Bennett",
    "Clara", "Derek", "Elena", "Felix", "Georgia", "Hugo", "Isla", "Jonah",
    "Kiara", "Logan", "Maeve", "Nolan", "Opal", "Peter", "Rhea", "Simon",
    "Talia", "Uri", "Violet", "Wes", "Yvonne", "Zelda", "Anya", "Bruno",
    "Celine", "Damon", "Esther", "Floyd",
)
OBJECTS = (
    "book", "bicycle", "camera", "chair", "cup", "desk", "door", "drum",
    "guitar", "key", "lamp", "laptop", "map", "phone", "piano", "plant",
    "radio", "tablet", "tool", "window", "apple", "basket", "blanket",
    "bottle", "box", "cake", "coat", "doll", "envelope", "flower", "glove",
    "hammer", "jacket", "kite", "ladder", "letter", "mirror", "notebook",
    "orange", "painting", "pencil", "quilt", "rope", "suitcase", "ticket",
    "umbrella", "vase", "wallet", "watch", "yarn", "zither",
)
PLACES = (
    "garden", "library", "kitchen", "school", "studio", "office", "garage",
    "market", "park", "theater", "museum", "station", "forest", "village",
    "classroom", "workshop", "farm", "harbor", "hotel", "hospital",
)
ANIMALS = ("dog", "cat", "bird", "bee", "horse", "rabbit", "fox", "turtle")
KINDS = ("animal", "mammal", "bird", "pet", "creature", "organism")
PROPERTIES = (
    "curious", "quiet", "helpful", "gentle", "clever", "calm", "reliable",
    "patient", "careful", "bright", "kind", "brave",
)
ABILITIES = ("fly", "swim", "run", "dance", "sing", "read", "write", "cook")
TRANSITIVE_VERBS: dict[str, tuple[str, str, str]] = {
    "LIKES": ("like", "likes", "liked"),
    "LOVES": ("love", "loves", "loved"),
    "HATES": ("hate", "hates", "hated"),
    "OWNS": ("own", "owns", "owned"),
    "HAS": ("have", "has", "had"),
    "KNOWS": ("know", "knows", "knew"),
    "VISITS": ("visit", "visits", "visited"),
    "NEEDS": ("need", "needs", "needed"),
    "TRUSTS": ("trust", "trusts", "trusted"),
    "PREFERS": ("prefer", "prefers", "preferred"),
    "BORROWS": ("borrow", "borrows", "borrowed"),
    "SEES": ("see", "sees", "saw"),
    "OPENS": ("open", "opens", "opened"),
    "CLOSES": ("close", "closes", "closed"),
    "READS": ("read", "reads", "read"),
    "WRITE": ("write", "writes", "wrote"),
    "MOVES": ("move", "moves", "moved"),
    "REPAIR": ("repair", "repairs", "repaired"),
    "TEACHES": ("teach", "teaches", "taught"),
}
COMMAND_VERBS = (
    ("OPEN", "open", "opened"),
    ("CLOSE", "close", "closed"),
    ("MOVE", "move", "moved"),
    ("CARRY", "carry", "carried"),
    ("REPAIR", "repair", "repaired"),
    ("TOUCH", "touch", "touched"),
    ("LIFT", "lift", "lifted"),
    ("PAINT", "paint", "painted"),
    ("READ", "read", "read"),
    ("WRITE", "write", "wrote"),
)
COMMAND_OBJECTS: dict[str, tuple[str, ...]] = {
    "OPEN": ("door", "window", "box", "book", "letter", "envelope", "laptop", "suitcase"),
    "CLOSE": ("door", "window", "box", "book", "laptop", "envelope", "suitcase"),
    "MOVE": ("chair", "desk", "box", "plant", "basket", "lamp", "table", "suitcase"),
    "CARRY": ("book", "box", "basket", "chair", "guitar", "lamp", "plant", "suitcase"),
    "REPAIR": ("bicycle", "camera", "chair", "desk", "guitar", "lamp", "laptop", "radio"),
    "TOUCH": ("door", "window", "box", "book", "camera", "flower", "lamp", "plant"),
    "LIFT": ("box", "basket", "chair", "desk", "lamp", "plant", "suitcase", "table"),
    "PAINT": ("door", "window", "box", "chair", "desk", "bicycle", "table", "vase"),
    "READ": ("book", "letter", "map", "notebook", "ticket"),
    "WRITE": ("book", "letter", "notebook"),
}
QUESTION_TARGETS: dict[str, tuple[str, ...]] = {
    **{
        operator: PEOPLE
        for operator in ("KNOWS", "TRUSTS", "TEACHES")
    },
    "VISITS": PLACES,
    **{
        operator: tuple(OBJECTS)
        for operator in (
            "OWNS", "HAS", "NEEDS", "BORROWS", "OPENS", "CLOSES",
            "READS", "WRITE", "MOVES", "REPAIR", "TOUCH",
        )
    },
    **{
        operator: tuple(PEOPLE) + tuple(OBJECTS)
        for operator in ("LIKES", "LOVES", "HATES", "PREFERS", "SEES")
    },
}
QUESTION_TARGETS.update({
    "OPENS": COMMAND_OBJECTS["OPEN"],
    "CLOSES": COMMAND_OBJECTS["CLOSE"],
    "READS": COMMAND_OBJECTS["READ"],
    "WRITE": COMMAND_OBJECTS["WRITE"],
    "MOVES": COMMAND_OBJECTS["MOVE"],
    "REPAIR": COMMAND_OBJECTS["REPAIR"],
})
ARTICLE_TARGETS = ("book", "apple", "bicycle", "camera", "letter", "umbrella")
GREETINGS = (
    ("Hello", "greeting_hello"),
    ("Hi", "greeting_hi"),
    ("Good morning", "greeting_morning"),
    ("Good afternoon", "greeting_afternoon"),
    ("Good evening", "greeting_evening"),
    ("Welcome", "greeting_welcome"),
    ("Greetings", "greeting_greetings"),
    ("Hello there", "greeting_hello_there"),
    ("Hi there", "greeting_hi_there"),
    ("Good day", "greeting_good_day"),
)


@dataclass(frozen=True)
class GenerationConfig:
    """Reproducible generation parameters; default act mix preserves prior intent."""

    target_examples: int = DEFAULT_TARGET
    seed: int = 0
    validation_ratio: float = 0.2
    test_ratio: float = 0.2

    def __post_init__(self) -> None:
        if self.target_examples <= 0:
            raise ValueError("target_examples must be positive")
        if not isinstance(self.seed, int):
            raise TypeError("seed must be an integer")
        if not 0.0 < self.validation_ratio < 1.0:
            raise ValueError("validation_ratio must be strictly between 0 and 1")
        if not 0.0 < self.test_ratio < 1.0:
            raise ValueError("test_ratio must be strictly between 0 and 1")
        if self.validation_ratio + self.test_ratio >= 1.0:
            raise ValueError("validation_ratio + test_ratio must be below 1.0")


@dataclass(frozen=True)
class GenerationResult:
    records: tuple[DatasetRecord, ...]
    splits: Mapping[str, tuple[DatasetRecord, ...]]
    manifest: Mapping[str, Any]


def _allocate(total: int, weights: Mapping[str, int]) -> dict[str, int]:
    weight_total = sum(weights.values())
    exact = {key: total * value / weight_total for key, value in weights.items()}
    result = {key: int(count) for key, count in exact.items()}
    remainder = total - sum(result.values())
    order = sorted(
        weights,
        key=lambda key: (-(exact[key] - result[key]), key),
    )
    for key in order[:remainder]:
        result[key] += 1
    return result


def _stable_order(values: Iterable[Any], seed: int, label: str) -> list[Any]:
    return sorted(
        values,
        key=lambda value: hashlib.sha256(
            f"{seed}:{label}:{value}".encode("utf-8")
        ).hexdigest(),
    )


def _entity_phrase(value: str, *, definite: bool = False) -> str:
    if value.startswith("?"):
        return value
    if value in PEOPLE:
        return value
    if value.startswith("the_"):
        return "the " + value[4:].replace("_", " ")
    if definite:
        return "the " + value.replace("_", " ")
    article = "an" if value[0].casefold() in "aeiou" else "a"
    return f"{article} {value.replace('_', ' ')}"


def _clause(expression: SemanticExpression, *, tense: str = "present") -> str:
    if len(expression.arguments) == 1 and isinstance(
        expression.arguments[0], SemanticExpression
    ):
        inner = expression.arguments[0]
        if expression.operator in {"PAST", "PRESENT", "FUTURE"}:
            return _clause(
                inner,
                tense={
                    "PAST": "past",
                    "PRESENT": "present",
                    "FUTURE": "future",
                }[expression.operator],
            )
        if expression.operator in {"MAY", "MIGHT", "MUST", "SHOULD", "WILL"}:
            if inner.operator in TRANSITIVE_VERBS and len(inner.arguments) == 2:
                base, _, _ = TRANSITIVE_VERBS[inner.operator]
                subject, obj = (str(item) for item in inner.arguments)
                return (
                    f"{_entity_phrase(subject)} {expression.operator.casefold()} "
                    f"{base} {_entity_phrase(obj, definite=obj in OBJECTS)}"
                )
            return f"{expression.operator.casefold()} {_clause(inner, tense='base')}"
        if expression.operator == "NOT":
            return _negated_clause(inner)
    if expression.operator == "NOT" and len(expression.arguments) == 1:
        nested = expression.arguments[0]
        if isinstance(nested, SemanticExpression):
            return _negated_clause(nested)
    if expression.operator in {"AND", "OR"}:
        joiner = " and " if expression.operator == "AND" else " or "
        return joiner.join(
            _clause(item, tense=tense)
            for item in expression.arguments
            if isinstance(item, SemanticExpression)
        )
    if expression.operator == "IS_A":
        return (
            f"{_entity_phrase(str(expression.arguments[0]))} is "
            f"{_entity_phrase(str(expression.arguments[1]))}"
        )
    if expression.operator == "HAS_PROPERTY":
        return (
            f"{_entity_phrase(str(expression.arguments[0]))} is "
            f"{str(expression.arguments[1]).replace('_', ' ')}"
        )
    if expression.operator == "LOCATED_IN":
        return (
            f"{_entity_phrase(str(expression.arguments[0]))} is located in "
            f"{_entity_phrase(str(expression.arguments[1]), definite=True)}"
        )
    if expression.operator == "CAN" and len(expression.arguments) == 2:
        return (
            f"{_entity_phrase(str(expression.arguments[0]))} can "
            f"{str(expression.arguments[1])}"
        )
    if expression.operator in {"GIVES"} and len(expression.arguments) == 3:
        subject, recipient, obj = (str(item) for item in expression.arguments)
        verb = "gave" if tense == "past" else "gives"
        return (
            f"{_entity_phrase(subject)} {verb} {_entity_phrase(recipient)} "
            f"{_entity_phrase(obj)}"
        )
    if expression.operator not in TRANSITIVE_VERBS or len(expression.arguments) != 2:
        raise ValueError(f"no English template for {expression.operator}")
    base, present, past = TRANSITIVE_VERBS[expression.operator]
    subject, obj = (str(item) for item in expression.arguments)
    if tense == "past":
        verb = past
    elif tense == "base":
        verb = base
    elif tense == "future":
        verb = f"will {base}"
    elif tense == "modal":
        verb = base
    else:
        verb = present
    return (
        f"{_entity_phrase(subject)} {verb} "
        f"{_entity_phrase(obj, definite=obj in OBJECTS)}"
    )


def _negated_clause(expression: SemanticExpression) -> str:
    if expression.operator in TRANSITIVE_VERBS and len(expression.arguments) == 2:
        base, _, _ = TRANSITIVE_VERBS[expression.operator]
        subject, obj = (str(item) for item in expression.arguments)
        return (
            f"{_entity_phrase(subject)} does not {base} "
            f"{_entity_phrase(obj, definite=obj in OBJECTS)}"
        )
    return f"not {_clause(expression, tense='base')}"


def _note(
    *,
    category: str,
    template_id: str,
    rule_id: str,
    seed: int,
) -> str:
    return json.dumps(
        {
            "category": category,
            "generation_rule": rule_id,
            "generator_version": GENERATOR_VERSION,
            "schema_version": SCHEMA_VERSION,
            "seed": seed,
            "template_id": template_id,
        },
        sort_keys=True,
        separators=(",", ":"),
    )


def _record(
    expression: SemanticExpression,
    *,
    category: str,
    template_id: str,
    rule_id: str,
    seed: int,
    english: str,
    act: CommunicativeAct = CommunicativeAct.ASSERTION,
    context: str | None = None,
    ambiguity: str | None = None,
    alternatives: tuple[SemanticExpression, ...] = (),
    paraphrase_group: str | None = None,
) -> DatasetRecord:
    subject, predicate, obj = expression_reified_fields(expression)
    statement = ReifiedStatement(
        subject,
        predicate,
        obj,
        context=context,
    )
    record_id = hashlib.sha256(
        (
            f"{act.value}:{category}:{expression.canonical_key()!r}:"
            f"{english.casefold()}"
        ).encode("utf-8")
    ).hexdigest()[:20]
    result = DatasetRecord(
        id=f"p2-{act.value.casefold()}-{record_id}",
        english=english,
        communicative_act=act,
        graph=graph_from_expression(expression),
        reified=statement,
        context=context,
        ambiguity=ambiguity,
        expression=expression,
        alternatives=alternatives,
        paraphrase_group=paraphrase_group,
        notes=_note(
            category=category,
            template_id=template_id,
            rule_id=rule_id,
            seed=seed,
        ),
    )
    if result.paraphrase_group is None:
        group_key = repr(SemanticCanonicalizer.content_key(result))
        group_hash = hashlib.sha256(group_key.encode("utf-8")).hexdigest()[:16]
        object.__setattr__(result, "paraphrase_group", f"meaning-{group_hash}")
    return result


def _person_pairs(seed: int, label: str) -> Iterator[tuple[str, str]]:
    people = _stable_order(PEOPLE, seed, label)
    for subject in people:
        for obj in people:
            if subject != obj:
                yield subject, obj


def _simple_records(target: int, seed: int) -> list[DatasetRecord]:
    per_template = max(1, (target + 5) // 6)
    records: list[DatasetRecord] = []
    people = _stable_order(PEOPLE, seed, "simple-people")
    objects = _stable_order(OBJECTS, seed, "simple-objects")
    places = _stable_order(PLACES, seed, "simple-places")
    templates: tuple[tuple[str, Iterable[tuple[str, str]], Any], ...] = (
        (
            "likes",
            _person_pairs(seed, "simple-likes"),
            lambda left, right: (
                SemanticExpression("LIKES", (left, right)),
                f"{left} likes {right}.",
            ),
        ),
        (
            "owns",
            ((p, o) for p in people for o in objects),
            lambda left, right: (
                SemanticExpression("OWNS", (left, right)),
                f"{left} owns {_entity_phrase(right)}.",
            ),
        ),
        (
            "has",
            ((p, o) for p in people for o in objects),
            lambda left, right: (
                SemanticExpression("HAS", (left, right)),
                f"{left} has {_entity_phrase(right)}.",
            ),
        ),
        (
            "located_in",
            ((p, place) for p in people for place in places),
            lambda left, right: (
                SemanticExpression("LOCATED_IN", (left, right)),
                f"{left} is in the {right}.",
            ),
        ),
        (
            "property",
            ((p, prop) for p in people for prop in _stable_order(PROPERTIES, seed, "simple-properties")),
            lambda left, right: (
                SemanticExpression("HAS_PROPERTY", (left, right)),
                f"{left} is {right}.",
            ),
        ),
        (
            "can",
            ((p, action) for p in people for action in ABILITIES),
            lambda left, right: (
                SemanticExpression("CAN", (left, right)),
                f"{left} can {right}.",
            ),
        ),
    )
    for template_id, pairs, builder in templates:
        template_records = []
        seen: set[tuple[Any, ...]] = set()
        for left, right in pairs:
            expression, english = builder(left, right)
            key = expression.canonical_key()
            if key in seen:
                continue
            seen.add(key)
            template_records.append(_record(
                expression,
                category="assertion.simple",
                template_id=f"assertion_{template_id}",
                rule_id=f"simple_{template_id}_present",
                seed=seed,
                english=english,
            ))
            if len(template_records) >= per_template:
                break
        records.extend(template_records)
    return records


def _negative_records(target: int, seed: int) -> list[DatasetRecord]:
    records: list[DatasetRecord] = []
    operators = _stable_order(
        ("LIKES", "OWNS", "KNOWS", "VISITS", "NEEDS", "TRUSTS", "PREFERS", "LOVES"),
        seed,
        "negative-relations",
    )
    for operator in operators:
        base, _, _ = TRANSITIVE_VERBS[operator]
        objects = QUESTION_TARGETS.get(operator, OBJECTS)
        subjects = _stable_order(PEOPLE, seed, f"negative-subjects-{operator}")
        targets = _stable_order(objects, seed, f"negative-objects-{operator}")
        for subject in subjects:
            for obj in targets:
                proposition = SemanticExpression(operator, (subject, obj))
                expression = SemanticExpression("NOT", (proposition,))
                object_phrase = _entity_phrase(obj, definite=obj in OBJECTS or obj in PLACES)
                clause = f"{subject} does not {base} {object_phrase}"
                records.append(_record(
                    expression,
                    category="assertion.negation",
                    template_id="assertion_negative_do_support",
                    rule_id="negation_not_relation",
                    seed=seed,
                    english=f"{clause[0].upper() + clause[1:]}.",
                ))
                if len(records) >= target:
                    return records
    return records


def _modal_records(target: int, seed: int) -> list[DatasetRecord]:
    records: list[DatasetRecord] = []
    people = _stable_order(PEOPLE, seed, "modal-people")
    verbs = _stable_order(COMMAND_VERBS, seed, "modal-verbs")
    modals = _stable_order(("MAY", "MUST", "MIGHT", "SHOULD", "WILL"), seed, "modal-operators")
    for modal in modals:
        modal_word = modal.casefold()
        for operator, base, _ in verbs:
            for subject in people:
                for obj in _stable_order(
                    COMMAND_OBJECTS[operator],
                    seed,
                    f"modal-targets-{operator}",
                ):
                    proposition = SemanticExpression(operator, (subject, obj))
                    expression = SemanticExpression(modal, (proposition,))
                    records.append(_record(
                        expression,
                        category="assertion.modality_scope",
                        template_id=f"assertion_{modal_word}_transitive",
                        rule_id="proposition_modal_scope",
                        seed=seed,
                        english=f"{subject} {modal_word} {base} {_entity_phrase(obj, definite=True)}.",
                    ))
                    if len(records) >= target:
                        return records
    return records


def _nary_records(target: int, seed: int) -> list[DatasetRecord]:
    records: list[DatasetRecord] = []
    people = _stable_order(PEOPLE, seed, "nary-people")
    objects = _stable_order(OBJECTS, seed, "nary-objects")
    for subject in people:
        for recipient in people:
            if recipient == subject:
                continue
            for obj in objects:
                expression = SemanticExpression("GIVES", (subject, recipient, obj))
                records.append(_record(
                    expression,
                    category="assertion.nary",
                    template_id="assertion_gives_agent_recipient_theme",
                    rule_id="give_three_ordered_arguments",
                    seed=seed,
                    english=f"{subject} gives {recipient} {_entity_phrase(obj)}.",
                ))
                if len(records) >= target:
                    return records
    return records


def _atomic_claims(target: int, seed: int) -> list[tuple[SemanticExpression, str]]:
    records = _simple_records(target, seed)
    claims: list[tuple[SemanticExpression, str]] = []
    for record in records:
        if record.expression is None:
            continue
        claims.append((record.expression, record.english.rstrip(".")))
    if len(claims) < target:
        people = _stable_order(PEOPLE, seed, "atomic-people")
        objects = _stable_order(OBJECTS, seed, "atomic-objects")
        for operator in ("LIKES", "OWNS", "HAS", "KNOWS", "VISITS"):
            _, present, _ = TRANSITIVE_VERBS[operator]
            for subject in people:
                for obj in objects:
                    expression = SemanticExpression(operator, (subject, obj))
                    text = f"{subject} {present} {_entity_phrase(obj, definite=obj in OBJECTS)}"
                    if all(existing[0].canonical_key() != expression.canonical_key() for existing in claims):
                        claims.append((expression, text))
                    if len(claims) >= target:
                        return claims
    return claims


def _logical_records(target: int, seed: int) -> list[DatasetRecord]:
    half = target // 2
    claims = _atomic_claims(target * 3, seed + 17)
    records: list[DatasetRecord] = []
    for op, count in (("AND", half), ("OR", target - half)):
        if count == 0:
            continue
        index = 0
        accepted = 0
        while accepted < count:
            left_index = (2 * index) % len(claims)
            right_index = (2 * index + 1) % len(claims)
            if left_index == right_index:
                index += 1
                continue
            left, left_text = claims[left_index]
            right, right_text = claims[right_index]
            expression = SemanticExpression(op, (left, right))
            joiner = "and" if op == "AND" else "or"
            sentence = f"{left_text}, {joiner} {right_text}."
            records.append(_record(
                expression,
                category="assertion.logical",
                template_id=f"assertion_compound_{op.casefold()}",
                rule_id=f"coordinate_two_propositions_{op.casefold()}",
                seed=seed,
                english=sentence,
            ))
            accepted += 1
            index += 1
            if index > count * 5 + len(claims):
                raise RuntimeError(f"could not generate requested {op} examples")
    return records


def _attitude_records(target: int, seed: int) -> list[DatasetRecord]:
    records: list[DatasetRecord] = []
    claim_target = target * 4
    claims = _atomic_claims(claim_target, seed + 31)
    people = _stable_order(PEOPLE, seed, "attitude-people")
    operators = _stable_order(("BELIEVES", "CLAIMS", "KNOWS", "SAYS", "WANTS"), seed, "attitude-operators")
    counts = _allocate(target, {operator: 1 for operator in operators})
    for operator in operators:
        if counts[operator] == 0:
            continue
        accepted = 0
        for speaker in people:
            for embedded, clause in claims:
                if operator == "WANTS" and len(embedded.arguments) == 2:
                    subject = str(embedded.arguments[0])
                    base = TRANSITIVE_VERBS.get(embedded.operator, ("", "", ""))[0]
                    if not base:
                        continue
                    phrase = f"{speaker} wants {subject} to {base} {_entity_phrase(str(embedded.arguments[1]), definite=str(embedded.arguments[1]) in OBJECTS)}."
                else:
                    phrase = f"{speaker} {operator.casefold()} that {clause}."
                records.append(_record(
                    SemanticExpression(operator, (speaker, embedded)),
                    category="assertion.attitude",
                    template_id=f"assertion_attitude_{operator.casefold()}",
                    rule_id="attitude_takes_proposition_argument",
                    seed=seed,
                    english=phrase,
                ))
                accepted += 1
                if accepted >= counts[operator]:
                    break
            if accepted >= counts[operator]:
                break
    return records


def _temporal_records(target: int, seed: int) -> list[DatasetRecord]:
    records: list[DatasetRecord] = []
    people = _stable_order(PEOPLE, seed, "temporal-people")
    event_verbs = _stable_order(
        (
            ("OPEN", "opened"),
            ("CLOSE", "closed"),
            ("READ", "read"),
            ("WRITE", "wrote"),
            ("MOVE", "moved"),
        ),
        seed,
        "temporal-verbs",
    )
    events: list[tuple[SemanticExpression, str]] = []
    for command_operator, past in event_verbs:
        for subject in people:
            for obj in _stable_order(
                COMMAND_OBJECTS[command_operator],
                seed,
                f"temporal-targets-{command_operator}",
            ):
                event = SemanticExpression(
                    "PAST",
                    (SemanticExpression(command_operator, (subject, obj)),),
                )
                events.append((event, f"{subject} {past} {_entity_phrase(obj, definite=True)}"))
                if len(events) >= target * 3:
                    break
            if len(events) >= target * 3:
                break
        if len(events) >= target * 3:
            break
    ordered_events = _stable_order(events, seed, "temporal-events")
    for index in range(target):
        left, left_text = ordered_events[2 * index]
        right, right_text = ordered_events[2 * index + 1]
        if index % 2:
            expression = SemanticExpression("AFTER", (right, left))
            english = f"{right_text} after {left_text}."
            template = "assertion_temporal_after"
        else:
            expression = SemanticExpression("BEFORE", (left, right))
            english = f"{left_text} before {right_text}."
            template = "assertion_temporal_before"
        records.append(_record(
            expression,
            category="assertion.temporal",
            template_id=template,
            rule_id="ordered_past_events",
            seed=seed,
            english=english,
        ))
    return records


def _ambiguity_records(target: int, seed: int) -> list[DatasetRecord]:
    records: list[DatasetRecord] = []
    people = _stable_order(PEOPLE, seed, "ambiguity-people")
    instruments = _stable_order(("telescope", "camera", "binoculars", "microscope", "opera_glasses", "spyglass"), seed, "ambiguity-instruments")
    count = 0
    for observer in people:
        for observed in people:
            if observer == observed:
                continue
            for instrument in instruments:
                with_instrument = SemanticExpression(
                    "SEES",
                    (observer, observed, instrument),
                )
                with_observed = SemanticExpression(
                    "AND",
                    (
                        SemanticExpression("SEES", (observer, observed)),
                        SemanticExpression("HAS", (observed, instrument)),
                    ),
                )
                expression = SemanticExpression(
                    "AMBIGUOUS",
                    (with_instrument, with_observed),
                )
                records.append(_record(
                    expression,
                    category="assertion.ambiguity",
                    template_id="assertion_ambiguous_with_attachment",
                    rule_id="ambiguous_instrument_or_object_attachment",
                    seed=seed,
                    english=f"{observer} saw {observed} with the {instrument.replace('_', ' ')}.",
                    ambiguity="PROVISIONAL",
                    alternatives=(with_instrument, with_observed),
                ))
                count += 1
                if count >= target:
                    return records
    return records


def _question_records(
    counts: Mapping[str, int],
    seed: int,
) -> list[DatasetRecord]:
    records: list[DatasetRecord] = []
    generated_counts: Counter[str] = Counter()
    people = _stable_order(PEOPLE, seed, "question-people")

    def add(
        expression: SemanticExpression,
        english: str,
        template_id: str,
        rule_id: str,
    ) -> None:
        records.append(_record(
            expression,
            category=f"question.{template_id}",
            template_id=template_id,
            rule_id=rule_id,
            seed=seed,
            english=english,
            act=CommunicativeAct.QUESTION,
        ))
        generated_counts[template_id] += 1

    target = counts["yes_no"]
    verbs = _stable_order(tuple(TRANSITIVE_VERBS.items()), seed, "question-verbs")
    if target:
        ability_count = target // 5
        ability_candidates = (
            (subject, ability)
            for subject in people
            for ability in _stable_order(ABILITIES, seed, "question-abilities")
        )
        if ability_count:
            for subject, ability in ability_candidates:
                expression = SemanticExpression("CAN", (subject, ability))
                add(
                    expression,
                    f"Can {subject} {ability}?",
                    "question_can_ability",
                    "yes_no_can_preserves_ability_relation",
                )
                if generated_counts["question_can_ability"] >= ability_count:
                    break
        ordinary_yes_no_count = target - ability_count
        if ordinary_yes_no_count:
            for operator, (base, _, _) in verbs:
                targets = _stable_order(
                    QUESTION_TARGETS.get(operator, OBJECTS),
                    seed,
                    f"question-yesno-targets-{operator}",
                )
                for subject in people:
                    for obj in targets:
                        expression = SemanticExpression(operator, (subject, obj))
                        add(
                            expression,
                            f"Does {subject} {base} {_entity_phrase(obj, definite=obj in OBJECTS or obj in PLACES)}?",
                            "question_yes_no_do",
                            "yes_no_preserves_positive_proposition",
                        )
                        if generated_counts["question_yes_no_do"] >= ordinary_yes_no_count:
                            break
                    if generated_counts["question_yes_no_do"] >= ordinary_yes_no_count:
                        break
                if generated_counts["question_yes_no_do"] >= ordinary_yes_no_count:
                    break

    for category, count in (("who", counts["who"]), ("what", counts["what"])):
        if count == 0:
            continue
        operators = _stable_order(tuple(TRANSITIVE_VERBS.items()), seed, f"question-{category}-verbs")
        if category == "who":
            for operator, (_, present, _) in operators:
                targets = _stable_order(
                    QUESTION_TARGETS.get(operator, OBJECTS),
                    seed,
                    f"question-who-targets-{operator}",
                )
                for obj in targets:
                    expression = SemanticExpression(operator, ("?person", obj))
                    english = f"Who {present} {_entity_phrase(obj, definite=obj in OBJECTS or obj in PLACES)}?"
                    add(expression, english, "question_who_subject", "wh_variable_in_subject_role")
                    if generated_counts["question_who_subject"] >= count:
                        break
                if generated_counts["question_who_subject"] >= count:
                    break
        else:
            for subject in people:
                for operator, (base, _, _) in operators:
                    expression = SemanticExpression(operator, (subject, "?object"))
                    english = f"What does {subject} {base}?"
                    add(expression, english, "question_what_object", "wh_variable_in_object_role")
                    if generated_counts["question_what_object"] >= count:
                        break
                if generated_counts["question_what_object"] >= count:
                    break

    if counts["where"]:
        where_templates = (
            ("question_where_be", lambda subject: f"Where is {subject}?"),
            ("question_where_located", lambda subject: f"Where is {subject} located?"),
            ("question_where_situated", lambda subject: f"Where is {subject} situated?"),
            ("question_which_place_in", lambda subject: f"Which place is {subject} in?"),
            ("question_what_place_in", lambda subject: f"What place is {subject} in?"),
            ("question_which_location_in", lambda subject: f"Which location is {subject} in?"),
            ("question_what_location_of", lambda subject: f"What is the location of {subject}?"),
            ("question_location_possessive", lambda subject: f"What is {subject}'s location?"),
            ("question_location_at", lambda subject: f"At which location is {subject}?"),
            ("question_location_found", lambda subject: f"Where can {subject} be found?"),
        )
        for template_id, render in where_templates:
            for subject in people:
                expression = SemanticExpression("LOCATED_IN", (subject, "?location"))
                add(
                    expression,
                    render(subject),
                    template_id,
                    "wh_variable_in_location_object_role",
                )
                if generated_counts[template_id] >= counts["where"]:
                    break
                generated_counts["question_where_location"] += 1
            if generated_counts["question_where_location"] >= counts["where"]:
                break
    return records


def _command_records(target: int, seed: int) -> list[DatasetRecord]:
    records: list[DatasetRecord] = []
    people = _stable_order(PEOPLE, seed, "command-people")
    verbs = _stable_order(COMMAND_VERBS, seed, "command-verbs")
    variants = ("direct", "polite")
    per_variant = _allocate(target, {"direct": 1, "polite": 1})
    for variant in variants:
        if per_variant[variant] == 0:
            continue
        accepted = 0
        for subject in people:
            for operator, base, _ in verbs:
                for obj in _stable_order(
                    COMMAND_OBJECTS[operator],
                    seed,
                    f"command-targets-{operator}",
                ):
                    expression = SemanticExpression(operator, (subject, obj))
                    prefix = f"{subject}, " if variant == "direct" else f"{subject}, please "
                    phrase = f"{prefix}{base} {_entity_phrase(obj, definite=True)}."
                    records.append(_record(
                        expression,
                        category="command.action",
                        template_id=f"command_addressed_{variant}",
                        rule_id="imperative_with_explicit_addressee",
                        seed=seed,
                        english=phrase,
                        act=CommunicativeAct.COMMAND,
                    ))
                    accepted += 1
                    if accepted >= per_variant[variant]:
                        break
                if accepted >= per_variant[variant]:
                    break
            if accepted >= per_variant[variant]:
                break
    return records


def _other_records(target: int, seed: int) -> list[DatasetRecord]:
    records: list[DatasetRecord] = []
    people = _stable_order(PEOPLE, seed, "greeting-people")
    per_greeting = max(1, (target + len(GREETINGS) - 1) // len(GREETINGS))
    for greeting, template_id in GREETINGS:
        for listener in people[:per_greeting]:
            expression = SemanticExpression("GREET", ("speaker", listener))
            records.append(_record(
                expression,
                category="other.greeting",
                template_id=template_id,
                rule_id="formulaic_greeting",
                seed=seed,
                english=f"{greeting}, {listener}!",
                act=CommunicativeAct.OTHER,
                context="social_greeting",
            ))
            if len(records) >= target:
                return records
    return records


def _candidate_records(
    act: CommunicativeAct,
    category: str,
    target: int,
    seed: int,
) -> list[DatasetRecord]:
    if target == 0:
        return []
    if act is CommunicativeAct.ASSERTION:
        builders = {
            "simple": _simple_records,
            "negation": _negative_records,
            "modality_scope": _modal_records,
            "nary": _nary_records,
            "logical": _logical_records,
            "attitude": _attitude_records,
            "temporal": _temporal_records,
            "ambiguity": _ambiguity_records,
        }
        return builders[category](target, seed)
    if act is CommunicativeAct.QUESTION:
        question_counts = {
            key: target if key == category else 0
            for key in QUESTION_WEIGHTS
        }
        return _question_records(question_counts, seed)
    if act is CommunicativeAct.COMMAND:
        return _command_records(target, seed)
    if act is CommunicativeAct.OTHER:
        return _other_records(target, seed)
    raise ValueError(f"unsupported communicative act: {act}")


def _split_family_count(records: Iterable[DatasetRecord]) -> int:
    records = tuple(records)
    parents = list(range(len(records)))

    def find(index: int) -> int:
        if parents[index] != index:
            parents[index] = find(parents[index])
        return parents[index]

    def union(first: int, second: int) -> None:
        first_root, second_root = find(first), find(second)
        if first_root != second_root:
            parents[max(first_root, second_root)] = min(first_root, second_root)

    semantic_owner: dict[tuple[Any, ...], int] = {}
    group_owner: dict[str, int] = {}
    for index, record in enumerate(records):
        semantic_key = SemanticCanonicalizer.content_key(record)
        if semantic_key in semantic_owner:
            union(index, semantic_owner[semantic_key])
        else:
            semantic_owner[semantic_key] = index
        if record.paraphrase_group is not None:
            if record.paraphrase_group in group_owner:
                union(index, group_owner[record.paraphrase_group])
            else:
                group_owner[record.paraphrase_group] = index
    return len({find(index) for index in range(len(records))})


def _audit_records(
    records: tuple[DatasetRecord, ...],
    splits: Mapping[str, tuple[DatasetRecord, ...]],
    category_counts: Mapping[str, int],
    rejected: Counter[str],
) -> dict[str, Any]:
    split_for_id = {
        record.id: split_name
        for split_name, split_records in splits.items()
        for record in split_records
    }
    ids = [record.id for record in records]
    surfaces = [record.english.casefold() for record in records]
    content_owners: dict[tuple[Any, ...], set[str]] = {}
    paraphrase_owners: dict[str, set[str]] = {}
    invalid_by_reason: Counter[str] = Counter()
    self_grade_failures = 0
    missing_generation_metadata = 0
    grader = SemanticGrader()
    for record in records:
        try:
            validate_dataset_record(record)
        except (TypeError, ValueError, KeyError) as exc:
            invalid_by_reason[str(exc)] += 1
            continue
        if not record.notes:
            missing_generation_metadata += 1
        else:
            try:
                note = json.loads(record.notes)
                required = {
                    "category", "generation_rule", "generator_version",
                    "schema_version", "seed", "template_id",
                }
                if not required <= note.keys():
                    missing_generation_metadata += 1
            except json.JSONDecodeError:
                missing_generation_metadata += 1
        if not grader.grade(record, record).overall:
            self_grade_failures += 1
        content_owners.setdefault(
            SemanticCanonicalizer.content_key(record),
            set(),
        ).add(split_for_id[record.id])
        if record.paraphrase_group is not None:
            paraphrase_owners.setdefault(record.paraphrase_group, set()).add(
                split_for_id[record.id]
            )
    cross_split_content = sum(
        len(owners) > 1 for owners in content_owners.values()
    )
    cross_split_families = sum(
        len(owners) > 1 for owners in paraphrase_owners.values()
    )
    return {
        "total_examples": len(records),
        "valid_examples": len(records) - sum(invalid_by_reason.values()),
        "invalid_examples": sum(invalid_by_reason.values()),
        "rejected_examples": sum(rejected.values()) + sum(invalid_by_reason.values()),
        "rejection_reasons": dict(sorted((rejected + invalid_by_reason).items())),
        "duplicate_ids": len(ids) - len(set(ids)),
        "duplicate_surface_examples": len(surfaces) - len(set(surfaces)),
        "unique_surface_strings": len(set(surfaces)),
        "unique_semantic_content_groups": len(content_owners),
        "semantic_duplicate_examples": len(records) - len(content_owners),
        "semantic_groups": _split_family_count(records),
        "examples_by_category": dict(sorted(category_counts.items())),
        "examples_by_communicative_act": dict(sorted(Counter(
            record.communicative_act.value for record in records
        ).items())),
        "split_sizes": {
            split_name: len(split_records)
            for split_name, split_records in splits.items()
        },
        "cross_split_equivalence_violations": cross_split_content,
        "cross_split_paraphrase_family_violations": cross_split_families,
        "self_grade_failures": self_grade_failures,
        "records_missing_generation_metadata": missing_generation_metadata,
        "grouping_limitations": [
            "Only canonical semantic content and explicit paraphrase_group IDs are grouped.",
            "Lexical/template families with different meanings are not automatically grouped.",
            "Held-out lexical and template generalization is not guaranteed.",
        ],
    }


def generate_phase2_result(config: GenerationConfig | None = None) -> GenerationResult:
    """Build and audit the Phase 2 corpus in memory; this is explicit work."""
    config = config or GenerationConfig()
    act_counts = _allocate(config.target_examples, ACT_WEIGHTS)
    category_counts: Counter[str] = Counter()
    rejected: Counter[str] = Counter()
    records: list[DatasetRecord] = []
    global_surfaces: set[str] = set()
    global_ids: set[str] = set()

    for act in CommunicativeAct:
        count = act_counts[act]
        if act is CommunicativeAct.ASSERTION:
            allocation = _allocate(count, ASSERTION_WEIGHTS)
            categories = tuple(ASSERTION_WEIGHTS)
        elif act is CommunicativeAct.QUESTION:
            allocation = _allocate(count, QUESTION_WEIGHTS)
            categories = tuple(QUESTION_WEIGHTS)
        else:
            allocation = {"action" if act is CommunicativeAct.COMMAND else "greeting": count}
            categories = tuple(allocation)
        for category in categories:
            required = allocation[category]
            candidates = _candidate_records(
                act,
                category,
                required,
                config.seed,
            )
            candidates = _stable_order(
                candidates,
                config.seed,
                f"{act.value}:{category}",
            )
            accepted = 0
            for candidate in candidates:
                if candidate.id in global_ids:
                    rejected["duplicate_id"] += 1
                    continue
                surface = candidate.english.casefold()
                if surface in global_surfaces:
                    rejected["duplicate_surface"] += 1
                    continue
                try:
                    validate_dataset_record(candidate)
                except (TypeError, ValueError, KeyError) as exc:
                    rejected[str(exc)] += 1
                    continue
                global_ids.add(candidate.id)
                global_surfaces.add(surface)
                records.append(candidate)
                category_counts[json.loads(candidate.notes or "{}")["category"]] += 1
                accepted += 1
                if accepted == required:
                    break
            if accepted < required:
                raise RuntimeError(
                    f"generation underflow for {act.value}.{category}: "
                    f"needed {required}, accepted {accepted}; rejections={dict(rejected)}"
                )

    if len(records) != config.target_examples:
        raise RuntimeError(
            f"generated {len(records)} examples; expected {config.target_examples}"
        )
    record_tuple = tuple(records)
    split_lists = split_dataset(
        record_tuple,
        validation_ratio=config.validation_ratio,
        test_ratio=config.test_ratio,
        seed=config.seed,
    )
    splits = {
        name: tuple(group)
        for name, group in split_lists.items()
    }
    audit = _audit_records(record_tuple, splits, category_counts, rejected)
    if audit["valid_examples"] != config.target_examples:
        raise RuntimeError(f"validation failed: {audit}")
    if audit["duplicate_ids"] or audit["duplicate_surface_examples"]:
        raise RuntimeError(f"duplicate check failed: {audit}")
    if audit["cross_split_equivalence_violations"] or audit["cross_split_paraphrase_family_violations"]:
        raise RuntimeError(f"split leakage check failed: {audit}")
    if audit["self_grade_failures"] or audit["records_missing_generation_metadata"]:
        raise RuntimeError(f"record audit failed: {audit}")

    manifest = {
        "dataset_name": "eru_semantic_dataset_phase2",
        "generator_version": GENERATOR_VERSION,
        "schema_version": SCHEMA_VERSION,
        "configuration": {
            "target_examples": config.target_examples,
            "seed": config.seed,
            "validation_ratio": config.validation_ratio,
            "test_ratio": config.test_ratio,
        },
        "counts_by_act": {
            act.value: act_counts[act]
            for act in CommunicativeAct
        },
        "audit": audit,
        "verification": {
            "structural_schema": "all accepted records validated",
            "semantic_grader": "self-match required for each record",
            "english_semantics": (
                "controlled generation templates inspected; no independent "
                "English parser or human review of all generated records"
            ),
            "specification_distribution": (
                "preserves the prior implementation's 50/30/15/5 act mix; "
                "a separate authoritative generation-spec file was not found"
            ),
        },
    }
    return GenerationResult(record_tuple, splits, manifest)


def write_phase2_dataset(
    output_directory: str | Path,
    config: GenerationConfig | None = None,
) -> GenerationResult:
    """Generate to a new directory; refuse to overwrite existing output."""
    output = Path(output_directory).expanduser().resolve()
    if output.exists():
        raise FileExistsError(f"refusing to overwrite existing dataset directory: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    result = generate_phase2_result(config)

    with tempfile.TemporaryDirectory(
        prefix=f".{output.name}.staging-",
        dir=output.parent,
    ) as temporary_directory:
        staging = Path(temporary_directory)
        assignments = {
            record.id: split_name
            for split_name, split_records in result.splits.items()
            for record in split_records
        }
        dataset_path = staging / "dataset.jsonl"
        with dataset_path.open("x", encoding="utf-8", newline="\n") as stream:
            for record in result.records:
                payload = record.as_dict()
                payload["SPLIT"] = assignments[record.id]
                stream.write(json.dumps(payload, sort_keys=True, ensure_ascii=False))
                stream.write("\n")

        split_directory = staging / "splits"
        split_directory.mkdir()
        for split_name, split_records in result.splits.items():
            path = split_directory / f"{split_name}.jsonl"
            with path.open("x", encoding="utf-8", newline="\n") as stream:
                for record in split_records:
                    stream.write(json.dumps(record.as_dict(), sort_keys=True, ensure_ascii=False))
                    stream.write("\n")

        manifest = dict(result.manifest)
        manifest["files"] = {
            "dataset": "dataset.jsonl",
            "splits": {
                name: f"splits/{name}.jsonl"
                for name in result.splits
            },
        }
        manifest["sha256"] = {
            "dataset.jsonl": _sha256_file(dataset_path),
            **{
                f"splits/{name}.jsonl": _sha256_file(
                    split_directory / f"{name}.jsonl"
                )
                for name in result.splits
            },
        }
        with (staging / "manifest.json").open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(manifest, stream, sort_keys=True, ensure_ascii=False, indent=2)
            stream.write("\n")
        os.rename(staging, output)
    return GenerationResult(result.records, result.splits, manifest)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, help="new output directory (must not exist)")
    parser.add_argument("--count", type=int, default=DEFAULT_TARGET)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--validation-ratio", type=float, default=0.2)
    parser.add_argument("--test-ratio", type=float, default=0.2)
    args = parser.parse_args()
    result = write_phase2_dataset(
        args.output,
        GenerationConfig(
            target_examples=args.count,
            seed=args.seed,
            validation_ratio=args.validation_ratio,
            test_ratio=args.test_ratio,
        ),
    )
    print(json.dumps(result.manifest["audit"], sort_keys=True, indent=2))
    print(f"Output: {Path(args.output).expanduser().resolve()}")


if __name__ == "__main__":
    _main()


__all__ = [
    "GenerationConfig",
    "GenerationResult",
    "generate_phase2_result",
    "write_phase2_dataset",
]
