"""Small hand-written translation corpus with fixed, disjoint data splits."""

from __future__ import annotations

from dataclasses import dataclass

from eru.neural.representation import ArgumentValue, EruRepresentation


@dataclass(frozen=True)
class Frame:
    key: str
    representation: EruRepresentation
    canonical_english: str


@dataclass(frozen=True)
class Example:
    english: str
    frame_key: str
    split: str


def _frame(
    key: str,
    predicate: str,
    arguments: tuple[tuple[str, str], ...],
    polarity: str,
    scope: str,
    quantification: str,
    canonical_english: str,
) -> Frame:
    return Frame(
        key,
        EruRepresentation(
            predicate,
            tuple(ArgumentValue(role, referent) for role, referent in arguments),
            polarity,
            scope,
            quantification,
        ),
        canonical_english,
    )


FRAMES: tuple[Frame, ...] = (
    _frame(
        "speaker_named_bob",
        "NAMED",
        (("SUBJECT", "SPEAKER"), ("NAME", "BOB")),
        "POSITIVE",
        "INDIVIDUAL",
        "NONE",
        "I am Bob.",
    ),
    _frame(
        "bob_is_bee",
        "IS_A",
        (("INSTANCE", "BOB"), ("KIND", "BEE")),
        "POSITIVE",
        "INDIVIDUAL",
        "NONE",
        "Bob is a bee.",
    ),
    _frame(
        "bob_not_bee",
        "IS_A",
        (("INSTANCE", "BOB"), ("KIND", "BEE")),
        "NEGATIVE",
        "INDIVIDUAL",
        "NONE",
        "Bob is not a bee.",
    ),
    _frame(
        "bob_can_fly",
        "CAN",
        (("SUBJECT", "BOB"), ("ACTION", "FLY")),
        "POSITIVE",
        "INDIVIDUAL",
        "NONE",
        "Bob can fly.",
    ),
    _frame(
        "bob_cannot_fly",
        "CAN",
        (("SUBJECT", "BOB"), ("ACTION", "FLY")),
        "NEGATIVE",
        "INDIVIDUAL",
        "NONE",
        "Bob cannot fly.",
    ),
    _frame(
        "bee_can_fly",
        "CAN",
        (("SUBJECT", "BEE"), ("ACTION", "FLY")),
        "POSITIVE",
        "KIND",
        "GENERIC",
        "Bees can fly.",
    ),
    _frame(
        "every_bee_animal",
        "IS_A",
        (("SUBJECT", "BEE"), ("OBJECT", "ANIMAL")),
        "POSITIVE",
        "KIND",
        "EVERY",
        "Every bee is an animal.",
    ),
    _frame(
        "some_bees_animal",
        "IS_A",
        (("SUBJECT", "BEE"), ("OBJECT", "ANIMAL")),
        "POSITIVE",
        "KIND",
        "SOME",
        "Some bees are animals.",
    ),
    _frame(
        "some_bees_yellow",
        "HAS_PROPERTY",
        (("SUBJECT", "BEE"), ("PROPERTY", "YELLOW")),
        "POSITIVE",
        "KIND",
        "SOME",
        "Some bees are yellow.",
    ),
    _frame(
        "no_bees_yellow",
        "HAS_PROPERTY",
        (("SUBJECT", "BEE"), ("PROPERTY", "YELLOW")),
        "POSITIVE",
        "KIND",
        "NO",
        "No bees are yellow.",
    ),
    _frame(
        "alice_can_swim",
        "CAN",
        (("SUBJECT", "ALICE"), ("ACTION", "SWIM")),
        "POSITIVE",
        "INDIVIDUAL",
        "NONE",
        "Alice can swim.",
    ),
    _frame(
        "alice_is_person",
        "IS_A",
        (("INSTANCE", "ALICE"), ("KIND", "PERSON")),
        "POSITIVE",
        "INDIVIDUAL",
        "NONE",
        "Alice is a person.",
    ),
)

_FRAME_EXAMPLES: dict[str, dict[str, tuple[str, ...]]] = {
    "speaker_named_bob": {
        "train": ("I am Bob.", "My name is Bob.", "Call me Bob.", "I go by Bob too."),
        "validation": ("Call me Bob too.",),
        "test": ("I am Bob too.", "Bob is my name too."),
    },
    "bob_is_bee": {
        "train": ("Bob is a bee.", "Bob happens to be a bee.", "Bob is one bee.", "Bob is the bee."),
        "validation": ("Bob is a bee too.",),
        "test": ("Bob happens to be one bee.", "Bob happens to be the bee."),
    },
    "bob_not_bee": {
        "train": ("Bob is not a bee.", "Bob isn't a bee.", "Bob is no bee.", "Bob is not one bee."),
        "validation": ("Bob isn't one bee.",),
        "test": ("Bob is not a single bee.", "Bob is no single bee."),
    },
    "bob_can_fly": {
        "train": ("Bob can fly.", "Bob is able to fly.", "Bob is capable of flight.", "Bob can fly well."),
        "validation": ("Bob has the capacity to fly.",),
        "test": ("Bob is capable of flying.", "Bob can fly too."),
    },
    "bob_cannot_fly": {
        "train": ("Bob cannot fly.", "Bob can't fly.", "Bob is unable to fly.", "Bob is not able to fly."),
        "validation": ("Bob is unable to fly well.",),
        "test": ("Bob is not capable of flying.", "Bob can't fly well."),
    },
    "bee_can_fly": {
        "train": ("Bees can fly.", "A bee can fly.", "Bees are able to fly.", "Bees have the ability to fly."),
        "validation": ("Bees are capable of flight.",),
        "test": ("A bee is capable of flying.", "Bees can fly too."),
    },
    "every_bee_animal": {
        "train": ("Every bee is an animal.", "All bees are animals.", "Each bee is an animal.", "Every single bee is an animal."),
        "validation": ("All bees are animals too.",),
        "test": ("Every bee is an animal too.", "Bees are all animals."),
    },
    "some_bees_animal": {
        "train": ("Some bees are animals.", "Some bee is an animal.", "A few bees are animals.", "At least one bee is an animal."),
        "validation": ("Some bees are animals too.",),
        "test": ("Some of the bees are animals.", "At least one bee is an animal too."),
    },
    "some_bees_yellow": {
        "train": ("Some bees are yellow.", "A few bees are yellow.", "At least one bee is yellow.", "Some bee is yellow."),
        "validation": ("Some bees are yellow too.",),
        "test": ("Some of the bees are yellow.", "At least one bee is yellow too."),
    },
    "no_bees_yellow": {
        "train": ("No bees are yellow.", "No bee is yellow.", "Not any bees are yellow.", "None of the bees are ever yellow."),
        "validation": ("Not a single bee is yellow.",),
        "test": ("No bee is ever yellow.", "Not one bee is ever yellow."),
    },
    "alice_can_swim": {
        "train": ("Alice can swim.", "Alice is able to swim.", "Alice is capable of swimming.", "Alice has the capacity to swim."),
        "validation": ("Alice has capacity to swim.",),
        "test": ("Alice can swim too.", "Alice is able to go swimming."),
    },
    "alice_is_person": {
        "train": ("Alice is a person.", "Alice is human.", "Alice is one person.", "Alice is a human being."),
        "validation": ("Alice is a person too.",),
        "test": ("Alice is a human.", "Alice is one human being."),
    },
}

EXAMPLES: tuple[Example, ...] = tuple(
    Example(english, frame_key, split)
    for frame_key, splits in _FRAME_EXAMPLES.items()
    for split, examples in splits.items()
    for english in examples
)
FRAME_BY_KEY = {frame.key: frame for frame in FRAMES}
FRAME_INDEX = {frame.key: index for index, frame in enumerate(FRAMES)}

if any(example.frame_key not in FRAME_BY_KEY for example in EXAMPLES):
    raise RuntimeError("dataset references an unknown frame")
if set(_FRAME_EXAMPLES) != set(FRAME_BY_KEY):
    raise RuntimeError("every semantic frame must define each dataset split")
if any(set(splits) != {"train", "validation", "test"} for splits in _FRAME_EXAMPLES.values()):
    raise RuntimeError("every semantic frame must define train, validation, and test")
if len({example.english.lower() for example in EXAMPLES}) != len(EXAMPLES):
    raise RuntimeError("dataset sentences must be unique across all splits")


def examples_for(split: str) -> tuple[Example, ...]:
    if split not in {"train", "validation", "test"}:
        raise ValueError(f"unknown dataset split: {split}")
    return tuple(example for example in EXAMPLES if example.split == split)
