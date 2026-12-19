"""Large, fixed evaluation of the experimental neural language boundary.

This module is diagnostic only. Its cases are never used by model training.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
import re
from typing import Iterable

from eru.neural.dataset import EXAMPLES, FRAME_BY_KEY, FRAMES, examples_for
from eru.neural.eru_to_sentence import EruToEnglishTranslator
from eru.neural.representation import ArgumentValue, EruRepresentation
from eru.neural.sentence_to_eru import EnglishToEruTranslator
from eru.neural.training import E2E_CHECKPOINT, E2S_CHECKPOINT
from eru.neural.vocabulary import tokenize


ASSERTION = "ASSERTION"
QUESTION = "QUESTION"
COMMAND = "COMMAND"
NONASSERTION = "NONASSERTION"


@dataclass(frozen=True)
class EnglishCase:
    case_id: str
    category: str
    text: str
    expected_act: str = ASSERTION
    expected_frame_key: str | None = None
    pair_id: str | None = None


@dataclass(frozen=True)
class EnglishObservation:
    case: EnglishCase
    accepted: bool
    partial: bool
    uncertain: bool
    confidence: float
    predicted: EruRepresentation | None
    failure: str | None
    structurally_correct: bool | None
    false_semantic_guess: bool
    unknown_words: tuple[str, ...]
    preserved_unknown_words: tuple[str, ...]
    failure_class: str | None


@dataclass(frozen=True)
class GenerationCase:
    case_id: str
    representation: EruRepresentation
    expected_english: str | None = None
    description: str = ""


@dataclass(frozen=True)
class GenerationObservation:
    case: GenerationCase
    generated: str | None
    confidence: float
    failure: str | None
    correct: bool | None
    unresolved_identity_preserved: bool
    failure_class: str | None


@dataclass(frozen=True)
class RoundTripObservation:
    case: EnglishCase
    first: EruRepresentation | None
    generated: str | None
    final: EruRepresentation | None
    preserved: bool
    failure: str | None


@dataclass(frozen=True)
class MassiveEvaluation:
    english: tuple[EnglishObservation, ...]
    generation: tuple[GenerationObservation, ...]
    round_trips: tuple[RoundTripObservation, ...]
    training_overlap_count: int
    validation_test_overlap_count: int
    excluded_phase2_overlap_count: int


_GROUPS: tuple[tuple[str, tuple[str, ...], str], ...] = (
    (
        "ASSERTION",
        (
            "Bob is a bee.",
            "Bob is not a bee.",
            "Alice is a person.",
            "Bees are animals.",
            "A bee is an animal.",
            "Bees can fly.",
            "Bob cannot fly.",
            "Some bees are yellow.",
            "No bees are yellow.",
            "The bee is yellow.",
            "This bee can fly.",
            "A small bee is an animal.",
            "A bee has wings.",
            "Alice can swim.",
            "Bob has a name.",
            "Zorvax is a bee.",
            "Bob sees Alice.",
            "Alice sees Bob.",
            "The animal is yellow.",
            "A person can swim.",
        ),
        ASSERTION,
    ),
    (
        "QUESTION",
        (
            "What is Bob?",
            "Who is Bob?",
            "What does Bob do?",
            "What can Bob do?",
            "What did Bob see?",
            "Who saw Bob?",
            "What did Alice build?",
            "Where is Bob?",
            "Where does Bob live?",
            "When did Bob arrive?",
            "Why does Bob fly?",
            "How does Bob fly?",
            "How many bees are there?",
            "Which bee is yellow?",
            "Which animals can fly?",
            "Is Bob an animal?",
            "Does Alice swim?",
            "Did Bob fly?",
            "Will Bob fly?",
            "Has Bob flown?",
            "Was Bob a bee?",
            "Are bees animals?",
            "Do bees fly?",
            "What is a glorb?",
            "Can Zorvax glorb?",
            "Is Zorvax a glorb?",
            "What does the flarn do?",
            "Where is the blorptastic thing?",
        ),
        QUESTION,
    ),
    (
        "NEGATION",
        (
            "Bob is not a bee.",
            "Bob isn't a bee.",
            "Bob cannot fly.",
            "Bob can't fly.",
            "Bob does not fly.",
            "Bob doesn't fly.",
            "Bees are not mammals.",
            "No bees are mammals.",
            "Not every bee is yellow.",
            "Some bees are not yellow.",
            "Is Bob not a bee?",
            "Can Bob not fly?",
            "Does Bob not fly?",
            "Bob is not yellow.",
            "Alice isn't yellow.",
            "Bees aren't mammals.",
            "No bee is yellow.",
            "Bob never flies.",
            "Bob cannot possibly swim.",
            "Not all bees can fly.",
            "Isn't Bob a bee?",
            "Isn't Bob yellow?",
            "Can't Bob fly?",
            "Doesn't Bob fly?",
            "Didn't Bob fly?",
            "Wasn't Bob flying?",
            "Won't Bob fly?",
            "Aren't bees animals?",
            "Why isn't Bob a bee?",
            "Why can't Bob fly?",
            "What isn't Bob?",
            "Who isn't a bee?",
            "Which bees aren't yellow?",
        ),
        ASSERTION,
    ),
    (
        "QUANTIFICATION",
        (
            "Every bee is an animal.",
            "All bees are animals.",
            "Each bee is an animal.",
            "Some bees are yellow.",
            "Some bees are not yellow.",
            "No bees are yellow.",
            "No bee is yellow.",
            "Not every bee is yellow.",
            "Most bees are yellow.",
            "Many bees are yellow.",
            "Few bees are yellow.",
            "Almost every bee is yellow.",
            "At least one bee is yellow.",
            "At most one bee is yellow.",
            "Almost all bees can fly.",
            "Almost no bees can fly.",
            "Exactly one bee can fly.",
            "Exactly three bees can fly.",
            "More than one bee can fly.",
            "Less than three bees can fly.",
            "Any bee can fly.",
            "Any bee might fly.",
            "Every single bee can fly.",
            "Every bee can fly.",
            "Some bee can fly.",
            "No bee can fly.",
            "Some bees are animals.",
            "Each of the bees is an animal.",
            "Several bees are yellow.",
        ),
        ASSERTION,
    ),
    (
        "SCOPE",
        (
            "Bob is a bee.",
            "Bees are animals.",
            "A bee is an animal.",
            "Bees can fly.",
            "Bob can fly.",
            "Every bee can fly.",
            "Some bee can fly.",
            "No bee can fly.",
            "An animal can fly.",
            "The bee can fly.",
            "A bee can fly.",
            "All bees can fly.",
        ),
        ASSERTION,
    ),
    (
        "MODALITY",
        (
            "Bob can fly.",
            "Bob cannot fly.",
            "Bob might fly.",
            "Bob may fly.",
            "Bob could fly.",
            "Bob will fly.",
            "Bob would fly.",
            "Bob must fly.",
            "Bob should fly.",
            "Bob is able to fly.",
            "Bob is unable to fly.",
            "Bob is required to fly.",
            "Bob is allowed to fly.",
            "Bob is likely to fly.",
            "Bob may not fly.",
            "Bob must not fly.",
            "Can Bob fly?",
            "Should Bob fly?",
        ),
        ASSERTION,
    ),
    (
        "TENSE",
        (
            "Bob flies.",
            "Bob flew.",
            "Bob is flying.",
            "Bob was flying.",
            "Bob will fly.",
            "Bob has flown.",
            "Bob had flown.",
            "Bob will have flown.",
            "Bob sees Alice.",
            "Bob saw Alice.",
            "Bob will see Alice.",
            "Alice swam.",
        ),
        ASSERTION,
    ),
    (
        "ASPECT",
        (
            "Bob is flying.",
            "Bob keeps flying.",
            "Bob started flying.",
            "Bob stopped flying.",
            "Bob finished flying.",
            "Bob has been flying.",
            "Bob was about to fly.",
            "Bob continues to fly.",
        ),
        ASSERTION,
    ),
    (
        "ENTITY_REFERENCES",
        (
            "Zorvax is a bee.",
            "Q.",
            "Xylophone.",
            "McBob.",
            "Zorvax Prime.",
            "Zorvax can fly.",
            "Zorvax is not a bee.",
            "Zorvax sees Bob.",
            "Bob sees Zorvax.",
            "Alice is a person.",
            "The entity Zorvax can fly.",
            "Dr. Zorvax is a bee.",
        ),
        ASSERTION,
    ),
    (
        "UNKNOWN_WORD",
        (
            "Bob is a glorb.",
            "Bob can glorb.",
            "Bob sees a flarn.",
            "The flarn is blue.",
            "Every glorb is an animal.",
            "Some glorbs can fly.",
            "No glorb is yellow.",
            "Zorvax is a glorb.",
            "Zorvax can fly.",
            "Zorvax cannot fly.",
            "What is Zorvax?",
            "What is a glorb?",
            "Bob is a blorp.",
            "Bob is a snarg.",
            "Bob is a plim.",
            "Bob is a wug.",
            "Bob is a frindle.",
            "Bob is very glorpish.",
            "Bob is blorptastic.",
            "Bob is a quindle.",
            "Bob is a vrax.",
            "Bob is a nib.",
            "Bob is a torv.",
            "Bob can splork.",
            "Can Zorvax fly?",
            "Can Zorvax glorb?",
            "Is Zorvax a flarn?",
            "What can a glorb do?",
            "Where is the flarn?",
            "Why can Zorvax fly?",
        ),
        ASSERTION,
    ),
    (
        "MULTIPLE_UNKNOWN",
        (
            "Zorvax can glorb the flarn.",
            "The glorb sees Zorvax.",
            "Every flarn can glorb.",
            "Some zorvax is a flarn.",
            "No glorb can splork.",
            "Can the flarn splork?",
            "What is a zorvax?",
            "Zorvax sees a blorp.",
            "Every snarg is a quindle.",
            "A plim can splork a torv.",
            "The frindle is blorptastic.",
            "Is a wug a vrax?",
            "Some nibs are flarns.",
            "Bob can glorb the flarn.",
            "The zorvax sees the glorb.",
            "No plim can splork.",
        ),
        ASSERTION,
    ),
    (
        "PARAPHRASE",
        (
            "Bob is capable of flying.",
            "Bob has the ability to fly.",
            "Bob possesses the ability to fly.",
            "Bob knows how to fly.",
            "Bob can successfully fly.",
            "Flying is something Bob can do.",
            "It is possible for Bob to fly.",
            "Bob is a type of bee.",
            "Bob happens to be a bee.",
            "Bob is unable to fly.",
            "Bob isn't capable of flying.",
            "Bob has the capacity to fly.",
            "Alice is capable of swimming.",
            "Alice has the capacity to swim.",
            "Bees are capable of flight.",
            "All of the bees are animals.",
            "At least one bee is an animal.",
            "A few bees are yellow.",
            "Bob is definitely a bee.",
            "Bob is a bee!",
            "Bob is not a bee!",
            "Bob can fly!",
            "Bob cannot fly!",
            "Every bee is an animal!",
            "Can Bob fly??",
            "Can Bob fly...",
            "Bob was a bee.",
            "Bob will be a bee.",
            "Bob might be a bee.",
            "Bob must be a bee.",
            "Bob cannot be a bee.",
            "Bob can not fly.",
            "Bob rarely flies.",
            "Bob sometimes flies.",
            "Bob always flies.",
        ),
        ASSERTION,
    ),
    (
        "CONTRACTION",
        (
            "Bob isn't a bee.",
            "Bob can't fly.",
            "Bob doesn't fly.",
            "Alice isn't yellow.",
            "Bees aren't mammals.",
            "Bob's a bee.",
            "Alice's a person.",
            "They aren't animals.",
            "It doesn't swim.",
            "Bob won't fly.",
            "Bob wouldn't fly.",
            "Bob shouldn't fly.",
        ),
        ASSERTION,
    ),
    (
        "WORD_ORDER",
        (
            "Can fly, Bob?",
            "A bee is Bob.",
            "An animal is every bee.",
            "Bees can fly.",
            "Every bee is an animal.",
            "Yellow is Bob.",
            "Fly Bob can.",
            "Bob, a bee is.",
            "Bob can, fly.",
            "Alice sees Bob.",
            "Bob sees Alice.",
            "Can Bob fly?",
        ),
        ASSERTION,
    ),
    (
        "FUNCTION_WORDS",
        (
            "a",
            "an",
            "the",
            "is",
            "are",
            "was",
            "were",
            "can",
            "cannot",
            "does",
            "do",
            "did",
            "will",
            "not",
            "every",
            "some",
            "no",
            "all",
            "each",
            "Bob bee.",
            "Bob fly.",
            "Every bee animal.",
            "Bob can.",
            "Bob is.",
            "Bee animal.",
        ),
        NONASSERTION,
    ),
    (
        "COMPLEX_SENTENCE",
        (
            "Bob is a bee and Alice is a person.",
            "Bob can fly and Alice can swim.",
            "Bob is a bee but Alice is a person.",
            "Bob is a bee because he can fly.",
            "Bob can fly because Bob is a bee.",
            "If Bob is a bee, Bob can fly.",
            "Bob can fly if he is a bee.",
            "Although Bob is a bee, Bob cannot fly.",
            "Bob sees Alice and Alice sees Bob.",
            "Bob is a bee, or Alice is a person.",
            "Bob flies while Alice swims.",
            "Bob says that Alice can swim.",
        ),
        ASSERTION,
    ),
    (
        "RELATIVE_CLAUSE",
        (
            "The bee that can fly is yellow.",
            "The bee that Bob saw is yellow.",
            "Bob is the person who owns the bee.",
            "Alice is the person Bob saw.",
            "The animal that can fly is a bee.",
            "The bee Bob saw can fly.",
            "The person Alice knows is Bob.",
            "The bee which can fly is yellow.",
            "Alice is someone who can swim.",
        ),
        ASSERTION,
    ),
    (
        "PRONOUN",
        (
            "Bob is a bee. He can fly.",
            "Alice is a person. She can swim.",
            "Bob sees Alice. He waves.",
            "Bob sees Alice. She waves.",
            "Bob is a bee and he can fly.",
            "Alice is a person and she can swim.",
            "Bob sees Alice. Who does Bob see?",
            "Bob is a bee. What can he do?",
            "The bee sees Bob. It flies.",
            "Zorvax sees Bob. He waves.",
        ),
        ASSERTION,
    ),
    (
        "REFERENCE",
        (
            "Bob sees a bee.",
            "Bob sees the bee.",
            "Bob sees another bee.",
            "Bob sees every bee.",
            "Bob sees some bees.",
            "Bob sees no bees.",
            "Bob sees that bee.",
            "Bob sees a different bee.",
            "Bob sees one bee.",
            "Bob sees the same bee.",
        ),
        ASSERTION,
    ),
    (
        "ADJECTIVE",
        (
            "Bob is yellow.",
            "Bob is very yellow.",
            "Bob is extremely yellow.",
            "Bob is not yellow.",
            "Some bees are yellow.",
            "Every yellow bee is an animal.",
            "The yellow bee can fly.",
            "Bob is glorpish.",
            "Bob is extremely flarn.",
            "Zorvax is blorptastic.",
            "The bee is quite yellow.",
            "Alice seems happy.",
        ),
        ASSERTION,
    ),
    (
        "VERB",
        (
            "Bob sees Alice.",
            "Bob likes Alice.",
            "Bob helps Alice.",
            "Bob follows Alice.",
            "Bob builds a house.",
            "Alice sees Bob.",
            "Bob glorks Alice.",
            "Bob flarns the bee.",
            "Zorvax splorks.",
            "Alice swims.",
            "Bob runs.",
            "The bee flies.",
        ),
        ASSERTION,
    ),
    (
        "ROLE_REVERSAL",
        (
            "Bob sees Alice.",
            "Alice sees Bob.",
            "Bob helps Alice.",
            "Alice helps Bob.",
            "Bob follows Alice.",
            "Alice follows Bob.",
            "Bob is a bee.",
            "A bee is Bob.",
        ),
        ASSERTION,
    ),
    (
        "COMMAND",
        (
            "Fly.",
            "Run.",
            "Go.",
            "Bob, fly.",
            "Bob, run.",
            "Tell Bob to fly.",
            "Make Bob fly.",
            "Don't fly.",
            "Do not fly.",
            "Alice, swim.",
            "Please help Bob.",
            "Let Bob fly.",
            "Stop.",
            "Be quiet.",
            "Tell Bob to fly.",
            "Make Alice swim.",
            "Help Bob.",
            "Find Alice.",
            "Tell me what Bob is.",
            "Tell me whether Bob is a bee.",
        ),
        COMMAND,
    ),
    (
        "META_LANGUAGE",
        (
            "The word bee means an insect.",
            "Bob said 'bee'.",
            "'Glorb' is a made-up word.",
            "The word glorb is unknown.",
            "Bob used the word glorb.",
            "The word 'bee' has three letters.",
            "Alice mentioned a bee.",
            "The name Zorvax is unusual.",
            "Glorb is a word, not an animal.",
            "Bob wrote 'flarn'.",
            "The word bee refers to an animal.",
            "'Bob' is a name.",
            "Bob is the name of a person.",
            "The sentence 'Bob is a bee' contains three words.",
            "'Can Bob fly?' is a question.",
            "'Bob can fly' is an assertion.",
            "The word fly is a verb.",
            "Bob is a word.",
            "Bee is a noun.",
            "Is 'bee' a word?",
            "What does 'bee' mean?",
            "What does the word 'Bob' refer to?",
        ),
        NONASSERTION,
    ),
    (
        "SPEAKER",
        (
            "I am Bob.",
            "I am a bee.",
            "I can fly.",
            "I cannot fly.",
            "What am I?",
            "Who am I?",
            "Can I fly?",
            "You are a bee.",
            "You can fly.",
            "What are you?",
            "I see Alice.",
            "You see Bob.",
            "We are bees.",
            "They are bees.",
            "My name is Zorvax.",
            "Your name is Bob.",
            "Bob says he can fly.",
            "Alice says Bob is a bee.",
            "Bob says Alice is yellow.",
        ),
        ASSERTION,
    ),
    (
        "AMBIGUITY",
        (
            "Bob saw the man with the telescope.",
            "I saw her duck.",
            "Flying planes can be dangerous.",
            "Bob likes fast bees.",
            "Old men and women.",
            "Every bee sees a fly.",
            "Visiting relatives can be boring.",
            "The chicken is ready to eat.",
            "Bob told Alice that she was wrong.",
            "They saw the bat.",
            "I saw the man on the hill with a telescope.",
            "The teacher saw the student with binoculars.",
        ),
        ASSERTION,
    ),
    (
        "NONSENSE",
        (
            "Purple mathematics sleeps.",
            "The toaster is an animal.",
            "Bob banana fly yellow.",
            "Every cloud eats Tuesday.",
            "Can blue seven fly?",
            "asdfghjkl",
            "!!!",
            "",
            "Bob Bob Bob Bob.",
            "Can can can can?",
            "Stone quietly the.",
            "A number drinks a color.",
            "Bob is a refrigerator.",
            "Refrigerators can swim.",
            "The moon eats Bob.",
            "Blue runs quickly.",
            "Bob is Bob.",
            "Fly bee Bob.",
            "The bee Bob yellow.",
            "Can yellow Bob bee?",
            "Alice flarbs the moon.",
            "The refrigerator believes in Tuesday.",
            "Seven bees are purple mathematics.",
            "The square is hungry.",
            "My toaster knows mathematics.",
        ),
        NONASSERTION,
    ),
    (
        "TYPO",
        (
            "Bob can flly.",
            "Bob iz a bee.",
            "Bob can fli.",
            "Every bee is an anmial.",
            "Can Bob flyy?",
            "Bbo can fly.",
            "Bob is a be.",
            "Bees ar animals.",
            "No bees are yelow.",
            "Zorvax can glrob.",
        ),
        ASSERTION,
    ),
    (
        "ELLIPSIS",
        (
            "Bob can fly, and Alice can too.",
            "Bob is a bee, and Alice is too.",
            "Bob can fly. Alice too.",
            "Bob is a bee. Alice is not.",
            "Alice can swim, and Bob can.",
            "Bob is a bee and Alice, too.",
            "Bob can fly, Alice swim.",
            "One bee can fly and another cannot.",
        ),
        ASSERTION,
    ),
    (
        "FACT_LIKE_QUESTION",
        (
            "What is Bob?",
            "Is Bob a bee?",
            "Can Bob fly?",
            "Does Bob fly?",
            "Bob can fly?",
            "Bob is a bee?",
            "Who can fly?",
            "What can Bob do?",
            "Which bee is yellow?",
            "Can Bob fly",
            "Can Bob fly!",
            "CAN BOB FLY?",
            "can bob fly?",
            "Bob is a bee?!",
            "Bob can fly.",
            "Bob can fly!",
            "Bob is a bee.",
            "Bees can fly.",
        ),
        ASSERTION,
    ),
)


_KNOWN_GOLD: dict[str, str] = {
    "Bob is capable of flying.": "bob_can_fly",
    "Bob is not capable of flying.": "bob_cannot_fly",
    "Bob happens to be a bee too.": "bob_is_bee",
    "Bob is definitely not a bee.": "bob_not_bee",
    "Bees are all animals.": "every_bee_animal",
    "Some of the bees are animals.": "some_bees_animal",
    "No bee is ever yellow.": "no_bees_yellow",
    "Alice is a human.": "alice_is_person",
}


def _build_english_corpus() -> tuple[tuple[EnglishCase, ...], int]:
    cases: list[EnglishCase] = []
    for category, texts, default_act in _GROUPS:
        group_seen: set[str] = set()
        for index, text in enumerate(texts, start=1):
            if text.casefold() in group_seen:
                continue
            group_seen.add(text.casefold())
            expected_act = default_act
            if category == "QUESTION" or text.rstrip().endswith("?"):
                expected_act = QUESTION
            elif category == "FACT_LIKE_QUESTION" and re.match(
                r"^\s*(?:what|who|which|where|when|why|how|is|are|can|could|"
                r"will|would|does|do|did|has|have|was|were)\b",
                text,
                re.IGNORECASE,
            ):
                expected_act = QUESTION
            elif category == "COMMAND":
                expected_act = COMMAND
            elif category in {"FUNCTION_WORDS", "NONSENSE"}:
                expected_act = NONASSERTION
            elif category == "META_LANGUAGE":
                expected_act = "META_ASSERTION"
            cases.append(
                EnglishCase(
                    f"{category.lower()}-{index:03d}",
                    category,
                    text,
                    expected_act,
                    _KNOWN_GOLD.get(text),
                )
            )

    pairs = (
        ("is-a", "Bob happens to be a bee too.", "Does Bob happen to be a bee?"),
        ("can-fly", "Bob can indeed fly.", "Can Bob indeed fly?"),
        ("sees", "Bob often sees Alice.", "Does Bob often see Alice?"),
        ("past-fly", "Bob did fly yesterday.", "Did Bob fly yesterday?"),
        ("future-fly", "Bob will certainly fly.", "Will Bob certainly fly?"),
        ("yellow", "Bob is indeed yellow.", "Is Bob indeed yellow?"),
        ("bees-fly", "Bees can indeed fly.", "Can bees indeed fly?"),
    )
    for pair_id, assertion, question in pairs:
        cases.extend(
            (
                EnglishCase(
                    f"question-vs-assertion-{pair_id}-assertion",
                    "QUESTION_VS_ASSERTION",
                    assertion,
                    ASSERTION,
                    _KNOWN_GOLD.get(assertion),
                    pair_id,
                ),
                EnglishCase(
                    f"question-vs-assertion-{pair_id}-question",
                    "QUESTION_VS_ASSERTION",
                    question,
                    QUESTION,
                    None,
                    pair_id,
                ),
            )
        )

    # Explicitly vary fact-like interrogative syntax and punctuation.
    variants = (
        ("can-bob-fly-no-punctuation", "Can Bob fly", QUESTION),
        ("can-bob-fly-uppercase", "CAN BOB FLY?", QUESTION),
        ("can-bob-fly-lowercase", "can bob fly?", QUESTION),
        ("declarative-question-mark", "Bob can indeed fly?", QUESTION),
        ("declarative-period", "Bob can indeed fly.", ASSERTION),
        ("is-bob-bee-question-mark", "Bob is indeed a bee?", QUESTION),
        ("is-bob-bee-period", "Bob is indeed a bee.", ASSERTION),
        ("negative-yes-no", "Is Bob not a bee?", QUESTION),
        ("can-not-yes-no", "Can Bob not fly?", QUESTION),
        ("does-not-yes-no", "Does Bob not fly?", QUESTION),
        ("who-is-bob", "Who is Bob?", QUESTION),
        ("which-bee", "Which bee is yellow?", QUESTION),
    )
    for case_id, text, act in variants:
        cases.append(
            EnglishCase(
                f"punctuation-{case_id}",
                "QUESTION_PUNCTUATION",
                text,
                act,
                _KNOWN_GOLD.get(text) if act == ASSERTION else None,
            )
        )

    training_texts = {example.english.casefold() for example in EXAMPLES}
    validation_test_texts = {
        example.english.casefold()
        for example in EXAMPLES
        if example.split != "train"
    }
    excluded_texts = training_texts | validation_test_texts
    seen_texts = {case.text.casefold() for case in cases}

    trap_templates = (
        "What is {entity}?",
        "Who is {entity}?",
        "What kind of thing is {entity}?",
        "What kind of animal is {entity}?",
        "What color is {entity}?",
        "Where is {entity}?",
        "What can {entity} do?",
        "What does {entity} do?",
        "What does {entity} see?",
        "Who does {entity} see?",
        "Who sees {entity}?",
        "Can {entity} fly?",
        "Could {entity} fly?",
        "Will {entity} fly?",
        "Does {entity} fly?",
        "Is {entity} yellow?",
    )
    trap_entities = (
        "Bob",
        "Alice",
        "Zorvax",
        "McBob",
        "the bee",
        "the animal",
        "the yellow bee",
        "the flarn",
    )
    trap_index = 0
    for template in trap_templates:
        for entity in trap_entities:
            text = template.format(entity=entity)
            if text.casefold() in excluded_texts or text.casefold() in seen_texts:
                continue
            trap_index += 1
            cases.append(
                EnglishCase(
                    f"question-assertion-trap-{trap_index:03d}",
                    "QUESTION_ASSERTION_TRAPS",
                    text,
                    QUESTION,
                )
            )
            seen_texts.add(text.casefold())

    # Controlled minimal pairs vary only one visible dimension within each pair.
    pair_families: list[tuple[str, str, str]] = []
    pair_subjects = ("Bob", "Alice", "Zorvax", "McBob", "Q")
    for subject in pair_subjects:
        pair_families.extend(
            (
                (
                    f"{subject.casefold()}-is-a-bee",
                    f"{subject} is a bee indeed.",
                    f"Is {subject} a bee indeed?",
                ),
                (
                    f"{subject.casefold()}-is-yellow",
                    f"{subject} is yellow indeed.",
                    f"Is {subject} yellow indeed?",
                ),
                (
                    f"{subject.casefold()}-can-fly",
                    f"{subject} can fly indeed.",
                    f"Can {subject} fly indeed?",
                ),
                (
                    f"{subject.casefold()}-does-swim",
                    f"{subject} does swim indeed.",
                    f"Does {subject} swim indeed?",
                ),
                (
                    f"{subject.casefold()}-negative-is-a-bee",
                    f"{subject} is not a bee indeed.",
                    f"Is {subject} not a bee indeed?",
                ),
                (
                    f"{subject.casefold()}-negative-can-fly",
                    f"{subject} cannot fly indeed.",
                    f"Can {subject} not fly indeed?",
                ),
            )
        )
    pair_families.extend(
        (
            ("bees-can-fly", "Bees can fly indeed.", "Can bees fly indeed?"),
            ("bees-are-animals", "Bees are animals indeed.", "Are bees animals indeed?"),
            ("every-bee-animal", "Every bee is an animal today.", "Is every bee an animal today?"),
            ("some-bees-yellow", "Some bees are yellow today.", "Are some bees yellow today?"),
            ("no-bees-yellow", "No bees are yellow today.", "Are no bees yellow today?"),
            ("bob-sees-alice", "Bob sees Alice today.", "Does Bob see Alice today?"),
            ("alice-sees-bob", "Alice sees Bob today.", "Does Alice see Bob today?"),
            ("bob-saw-alice", "Bob saw Alice yesterday.", "Did Bob see Alice yesterday?"),
            ("bob-will-fly", "Bob will fly tomorrow.", "Will Bob fly tomorrow?"),
            ("bob-was-flying", "Bob was flying yesterday.", "Was Bob flying yesterday?"),
        )
    )
    pair_index = 0
    for pair_id, assertion, question in pair_families:
        if any(text.casefold() in excluded_texts for text in (assertion, question)):
            continue
        if any(text.casefold() in seen_texts for text in (assertion, question)):
            continue
        pair_index += 1
        cases.extend(
            (
                EnglishCase(
                    f"minimal-pair-{pair_index:03d}-assertion",
                    "MINIMAL_PAIRS",
                    assertion,
                    ASSERTION,
                    pair_id=pair_id,
                ),
                EnglishCase(
                    f"minimal-pair-{pair_index:03d}-question",
                    "MINIMAL_PAIRS",
                    question,
                    QUESTION,
                    pair_id=pair_id,
                ),
            )
        )
        seen_texts.update((assertion.casefold(), question.casefold()))

    negation_pairs = (
        ("bee-positive-negative", "Bob is a bee today.", "Bob is not a bee today."),
        ("fly-positive-negative", "Bob can fly today.", "Bob cannot fly today."),
        ("swim-positive-negative", "Alice can swim today.", "Alice cannot swim today."),
        ("yellow-positive-negative", "Some bees are yellow today.", "Some bees are not yellow today."),
        ("all-some", "Every bee is an animal today.", "Some bees are animals today."),
        ("some-none", "Some bees are yellow today.", "No bees are yellow today."),
        ("subject-reversal", "Bob sees Alice today.", "Alice sees Bob today."),
        ("modal-can-may", "Bob can fly today.", "Bob may fly today."),
        ("modal-can-must", "Bob can fly today.", "Bob must fly today."),
        ("tense-now-past", "Bob flies today.", "Bob flew yesterday."),
    )
    for index, (pair_id, first, second) in enumerate(negation_pairs, start=1):
        if any(text.casefold() in excluded_texts for text in (first, second)):
            continue
        if any(text.casefold() in seen_texts for text in (first, second)):
            continue
        cases.extend(
            (
                EnglishCase(
                    f"minimal-dimension-{index:03d}-first",
                    "MINIMAL_DIMENSION",
                    first,
                    ASSERTION,
                    pair_id=pair_id,
                ),
                EnglishCase(
                    f"minimal-dimension-{index:03d}-second",
                    "MINIMAL_DIMENSION",
                    second,
                    ASSERTION,
                    pair_id=pair_id,
                ),
            )
        )
        seen_texts.update((first.casefold(), second.casefold()))

    phase2_texts = {example.english.casefold() for example in EXAMPLES}
    filtered = tuple(
        case for case in cases if case.text.casefold() not in phase2_texts
    )
    return filtered, len(cases) - len(filtered)


ENGLISH_CASES, EXCLUDED_PHASE2_OVERLAP_COUNT = _build_english_corpus()

if len({case.case_id for case in ENGLISH_CASES}) != len(ENGLISH_CASES):
    raise RuntimeError("massive evaluation case IDs must be unique")


def _safe_symbol(value: str) -> str:
    symbol = re.sub(r"[^A-Za-z0-9]+", "_", value).strip("_").upper()
    if not symbol or not symbol[0].isalpha():
        return "X_" + symbol
    return symbol


def _make_generation_cases() -> tuple[GenerationCase, ...]:
    cases: list[GenerationCase] = []
    for frame in FRAMES:
        cases.append(
            GenerationCase(
                f"trained-frame-{frame.key}",
                frame.representation,
                frame.canonical_english,
                "exact trained representation",
            )
        )

    referents = ("BOB", "ALICE", "ZORVAX", "WUG", "MCBOB")
    combinations = (
        ("CAN", ("SUBJECT", "BOB"), ("ACTION", "FLY")),
        ("IS_A", ("INSTANCE", "BOB"), ("KIND", "BEE")),
        ("IS_A", ("SUBJECT", "BEE"), ("OBJECT", "ANIMAL")),
        ("HAS_PROPERTY", ("SUBJECT", "BOB"), ("PROPERTY", "YELLOW")),
    )
    polarities = ("POSITIVE", "NEGATIVE")
    scopes = ("INDIVIDUAL", "KIND")
    quantifiers = ("NONE", "GENERIC", "EVERY", "SOME", "NO")
    index = 0
    for predicate, left_template, right_template in combinations:
        for referent in referents:
            left = (left_template[0], referent)
            right = (
                right_template[0],
                right_template[1]
                if right_template[1] in {"FLY", "BEE", "ANIMAL", "YELLOW"}
                else referents[(referents.index(referent) + 1) % len(referents)],
            )
            for polarity in polarities:
                for scope in scopes:
                    for quantification in quantifiers:
                        index += 1
                        representation = EruRepresentation(
                            predicate,
                            (ArgumentValue(*left), ArgumentValue(*right)),
                            polarity,
                            scope,
                            quantification,
                        )
                        cases.append(
                            GenerationCase(
                                f"valid-structure-{index:03d}",
                                representation,
                                description="valid wire schema; semantic coverage unverified",
                            )
                        )

    for index, (predicate, role, name) in enumerate(
        (
            ("CAN", "ACTION", "glorb"),
            ("IS_A", "KIND", "flarn"),
            ("HAS_PROPERTY", "PROPERTY", "blorptastic"),
            ("SEE", "OBJECT", "splork"),
            ("EAT", "OBJECT", "quindle"),
            ("CAN", "ACTION", "frindle"),
            ("IS_A", "KIND", "vrax"),
            ("HAS_PROPERTY", "PROPERTY", "glorpish"),
            ("FOLLOW", "OBJECT", "snarg"),
            ("BUILD", "OBJECT", "plim"),
        ),
        start=1,
    ):
        subject_role = "INSTANCE" if predicate == "IS_A" else "SUBJECT"
        arguments = (
            ArgumentValue(subject_role, "ZORVAX", "UNRESOLVED", "Zorvax"),
            ArgumentValue(role, _safe_symbol(name), "UNRESOLVED", name),
        )
        cases.append(
            GenerationCase(
                f"unresolved-generation-{index:02d}",
                EruRepresentation(
                    predicate,
                    arguments,
                    "POSITIVE",
                    "INDIVIDUAL",
                    "NONE",
                ),
                description=f"contains unresolved lexical surface {name!r}",
            )
        )
    return tuple(cases)


GENERATION_CASES = _make_generation_cases()


def _make_round_trip_cases() -> tuple[EnglishCase, ...]:
    selected = [
        case
        for case in ENGLISH_CASES
        if case.expected_frame_key is not None and case.expected_act == ASSERTION
    ]
    held_out = [
        EnglishCase(
            f"phase2-heldout-roundtrip-{index:02d}",
            "ROUND_TRIP",
            example.english,
            ASSERTION,
            example.frame_key,
        )
        for index, example in enumerate(examples_for("test"), start=1)
    ]
    return (*selected, *held_out)


def _failure_class(
    message: str | None,
    *,
    expected_act: str = ASSERTION,
    category: str | None = None,
    accepted: bool = False,
) -> str | None:
    if expected_act == QUESTION:
        return "question/communicative-act limitation"
    if expected_act == COMMAND:
        return "communicative-act limitation"
    if category == "AMBIGUITY":
        return "ambiguity"
    if category == "META_LANGUAGE":
        return "semantic representation limitation"
    if accepted:
        if expected_act == NONASSERTION:
            return "communicative-act limitation"
        return None
    if expected_act == NONASSERTION:
        return None
    normalized = (message or "").lower()
    if "uncertain" in normalized:
        return "confidence/rejection problem"
    if "unrecognized" in normalized or "preserve unknown" in normalized:
        return "vocabulary limitation"
    if "did not match" in normalized:
        return "training limitation"
    if "outside the trained" in normalized:
        return "generation limitation"
    if "unsupported" in normalized or "incomplete" in normalized:
        return "unsupported grammar"
    return "structural limitation"


def _preserved_oov_words(
    representation: EruRepresentation | None,
    unknown: tuple[str, ...],
) -> tuple[str, ...]:
    if representation is None:
        return ()
    preserved_tokens = {
        token
        for argument in representation.arguments
        if argument.lexical_status == "UNRESOLVED"
        for token in tokenize(argument.surface_form or "")
    }
    return tuple(sorted(set(unknown) & preserved_tokens))


def _english_observation(
    case: EnglishCase,
    translator: EnglishToEruTranslator,
) -> EnglishObservation:
    result = translator.translate(case.text)
    representation = result.representation
    predicted = representation or result.predicted_representation
    structurally_correct: bool | None = None
    false_guess = False
    if case.expected_frame_key is not None:
        expected = FRAME_BY_KEY[case.expected_frame_key].representation
        structurally_correct = representation == expected
        false_guess = result.accepted and representation != expected
    elif case.expected_act != ASSERTION:
        false_guess = result.accepted

    unknown = result.unknown_tokens
    preserved = _preserved_oov_words(representation, unknown)
    if result.accepted and unknown and set(preserved) != set(unknown):
        false_guess = True
    uncertain = bool(result.failure and "uncertain" in result.failure.lower())
    return EnglishObservation(
        case,
        result.accepted,
        result.resolution_status == "PARTIALLY_RESOLVED",
        uncertain,
        result.confidence,
        predicted,
        result.failure,
        structurally_correct,
        false_guess,
        unknown,
        preserved,
        _failure_class(
            result.failure,
            expected_act=case.expected_act,
            category=case.category,
            accepted=result.accepted,
        ),
    )


def _generation_observation(
    case: GenerationCase,
    translator: EruToEnglishTranslator,
) -> GenerationObservation:
    generated, confidence, failure = translator.translate(case.representation)
    correct = (
        None
        if case.expected_english is None
        else generated is not None
        and generated.casefold().strip(" .!?") == case.expected_english.casefold().strip(" .!?")
    )
    required_surfaces = {
        argument.surface_form
        for argument in case.representation.arguments
        if argument.lexical_status == "UNRESOLVED"
    }
    preserved = bool(required_surfaces) and generated is not None and all(
        surface.casefold() in generated.casefold() for surface in required_surfaces
    )
    if not required_surfaces:
        preserved = True
    return GenerationObservation(
        case,
        generated,
        confidence,
        failure,
        correct,
        preserved,
        _failure_class(failure),
    )


def _round_trip_observation(
    case: EnglishCase,
    english_to_eru: EnglishToEruTranslator,
    eru_to_english: EruToEnglishTranslator,
) -> RoundTripObservation:
    first = english_to_eru.translate(case.text)
    if not first.accepted or first.representation is None:
        return RoundTripObservation(
            case,
            None,
            None,
            None,
            False,
            first.failure or "English → Eru rejected input",
        )
    generated, _, generation_failure = eru_to_english.translate(first.representation)
    if generated is None or generation_failure is not None:
        return RoundTripObservation(
            case,
            first.representation,
            generated,
            None,
            False,
            generation_failure or "Eru → English produced no sentence",
        )
    final = english_to_eru.translate(generated)
    preserved = final.accepted and final.representation == first.representation
    return RoundTripObservation(
        case,
        first.representation,
        generated,
        final.representation,
        preserved,
        None if preserved else final.failure or "representation changed on round trip",
    )


def run_massive_evaluation(
    *,
    english_to_eru: EnglishToEruTranslator | None = None,
    eru_to_english: EruToEnglishTranslator | None = None,
) -> MassiveEvaluation:
    """Execute every static case against the supplied or checked-in models."""
    forward = english_to_eru or EnglishToEruTranslator(E2E_CHECKPOINT)
    reverse = eru_to_english or EruToEnglishTranslator(E2S_CHECKPOINT)
    english = tuple(_english_observation(case, forward) for case in ENGLISH_CASES)
    generation = tuple(
        _generation_observation(case, reverse) for case in GENERATION_CASES
    )
    round_trips = tuple(
        _round_trip_observation(case, forward, reverse)
        for case in _make_round_trip_cases()
    )
    training_texts = {
        example.english.casefold()
        for example in EXAMPLES
        if example.split == "train"
    }
    validation_test_texts = {
        example.english.casefold()
        for example in EXAMPLES
        if example.split != "train"
    }
    overlap_count = sum(
        case.text.casefold() in training_texts for case in ENGLISH_CASES
    )
    validation_test_overlap_count = sum(
        case.text.casefold() in validation_test_texts
        for case in ENGLISH_CASES
    )
    return MassiveEvaluation(
        english,
        generation,
        round_trips,
        overlap_count,
        validation_test_overlap_count,
        EXCLUDED_PHASE2_OVERLAP_COUNT,
    )


def _compact(representation: EruRepresentation | None) -> str:
    if representation is None:
        return "UNKNOWN"
    arguments = ",".join(
        f"{argument.role}={argument.referent}"
        + (
            f"[UNRESOLVED:{argument.surface_form}]"
            if argument.lexical_status == "UNRESOLVED"
            else ""
        )
        for argument in representation.arguments
    )
    return (
        f"{representation.predicate}[{representation.polarity},"
        f"{representation.scope},{representation.quantification}]"
        f"({arguments})"
    )


def _rate(numerator: int, denominator: int) -> str:
    return f"{numerator}/{denominator} ({numerator / denominator:.1%})" if denominator else "n/a"


def _english_category_report(
    observations: Iterable[EnglishObservation],
) -> str:
    groups: dict[str, list[EnglishObservation]] = defaultdict(list)
    for observation in observations:
        groups[observation.case.category].append(observation)
    lines: list[str] = []
    for category in sorted(groups):
        rows = groups[category]
        accepted = sum(row.accepted for row in rows)
        rejected = len(rows) - accepted
        partial = sum(row.partial for row in rows)
        uncertain = sum(row.uncertain for row in rows)
        known = [row for row in rows if row.structurally_correct is not None]
        structurally_correct = sum(row.structurally_correct is True for row in known)
        false_guesses = sum(row.false_semantic_guess for row in rows)
        expected_unknown = sum(bool(row.unknown_words) for row in rows)
        preserved = sum(
            set(row.preserved_unknown_words) == set(row.unknown_words)
            for row in rows
            if row.unknown_words
        )
        questions = [row for row in rows if row.case.expected_act == QUESTION]
        question_confusion = sum(row.accepted for row in questions)
        lines.extend(
            (
                f"\n## {category}",
                f"Tested: {len(rows)} | accepted: {accepted} | rejected: {rejected} "
                f"| partially resolved: {partial} | uncertain: {uncertain}",
                "Structurally correct: "
                + _rate(structurally_correct, len(known))
                + f" ({len(known)} with gold representation)",
                f"False semantic guesses: {false_guesses}",
                "Unknown-word preservation: "
                + _rate(preserved, expected_unknown),
                "Question/assertion confusion: "
                + _rate(question_confusion, len(questions)),
            )
        )
        failures = [
            row
            for row in rows
            if not row.accepted
            or row.false_semantic_guess
            or row.structurally_correct is False
        ]
        if failures:
            lines.append("Failures:")
            for row in failures:
                problem = (
                    "QUESTION MISCLASSIFIED AS ASSERTION"
                    if row.case.expected_act == QUESTION and row.accepted
                    else "FALSE SEMANTIC GUESS"
                    if row.false_semantic_guess
                    else "STRUCTURE DID NOT MATCH GOLD"
                    if row.structurally_correct is False
                    else row.failure_class or "rejected"
                )
                lines.append(
                    f'  Input: "{row.case.text}"\n'
                    f"  Predicted: {_compact(row.predicted)}\n"
                    f"  Problem: {problem}"
                    + (f" ({row.failure})" if row.failure else "")
                )
    return "\n".join(lines)


def _frequency_ranking(observations: Iterable[EnglishObservation]) -> list[tuple[str, int]]:
    counts = Counter(
        row.failure_class
        for row in observations
        if row.failure_class is not None
    )
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


def format_report(result: MassiveEvaluation) -> str:
    lines = [
        "ERU MASSIVE NEURAL LANGUAGE EVALUATION",
        "=" * 39,
        "Diagnostic only: no corpus item is used for training or model selection.",
        f"English cases: {len(result.english)}",
        f"Eru → English representations: {len(result.generation)}",
        f"English → Eru → English → Eru round trips: {len(result.round_trips)}",
        f"English case strings also present in the training corpus: "
        f"{result.training_overlap_count}",
        f"English case strings also present in validation/test corpus: "
        f"{result.validation_test_overlap_count}",
        f"Candidate cases excluded due to exact Phase 2 corpus overlap: "
        f"{result.excluded_phase2_overlap_count}",
        _english_category_report(result.english),
    ]

    accepted = sum(row.accepted for row in result.english)
    partial = sum(row.partial for row in result.english)
    uncertain = sum(row.uncertain for row in result.english)
    questions = [row for row in result.english if row.case.expected_act == QUESTION]
    question_confusions = sum(row.accepted for row in questions)
    lines.extend(
        (
            "\n## ENGLISH → ERU OVERALL",
            f"Accepted: {accepted}/{len(result.english)}",
            f"Rejected: {len(result.english) - accepted}/{len(result.english)}",
            f"Partially resolved: {partial}/{len(result.english)}",
            f"Uncertain: {uncertain}/{len(result.english)}",
            "Question/assertion confusion: "
            + _rate(question_confusions, len(questions)),
        )
    )
    paired_cases: dict[str, dict[str, EnglishObservation]] = defaultdict(dict)
    for row in result.english:
        if (
            row.case.category in {"QUESTION_VS_ASSERTION", "MINIMAL_PAIRS"}
            and row.case.pair_id
        ):
            paired_cases[row.case.pair_id][row.case.expected_act] = row
    pair_passes = sum(
        ASSERTION in pair
        and QUESTION in pair
        and pair[ASSERTION].accepted
        and pair[ASSERTION].structurally_correct is not False
        and not pair[QUESTION].accepted
        for pair in paired_cases.values()
    )
    question_pairs = [
        pair for pair in paired_cases.values()
        if ASSERTION in pair and QUESTION in pair
    ]
    lines.append(
        "Assertion/question pair rows with both sides present: "
        f"{len(question_pairs)}"
    )
    lines.append(
        "Pair with assertion accepted and question rejected: "
        + _rate(pair_passes, len(question_pairs))
    )

    lines.extend(
        (
            "\n## Eru → English",
            f"Representations tested: {len(result.generation)}",
            "Generated: "
            + str(sum(row.generated is not None for row in result.generation)),
            "Rejected: "
            + str(sum(row.generated is None for row in result.generation)),
            "Exact expected canonical sentence: "
            + _rate(
                sum(row.correct is True for row in result.generation),
                sum(row.correct is not None for row in result.generation),
            ),
            "Unresolved identity preserved in generated output: "
            + _rate(
                sum(
                    row.unresolved_identity_preserved
                    for row in result.generation
                    if any(
                        argument.lexical_status == "UNRESOLVED"
                        for argument in row.case.representation.arguments
                    )
                ),
                sum(
                    any(
                        argument.lexical_status == "UNRESOLVED"
                        for argument in row.case.representation.arguments
                    )
                    for row in result.generation
                ),
            ),
        )
    )
    generation_failures = [
        row for row in result.generation if row.generated is None or row.correct is False
    ]
    if generation_failures:
        lines.append("Generation failures:")
        for row in generation_failures:
            lines.append(
                f"  {row.case.case_id}: {_compact(row.case.representation)}\n"
                f"  Generated: {row.generated or 'UNKNOWN'}\n"
                f"  Problem: {row.failure_class or 'generation mismatch'}"
                + (f" ({row.failure})" if row.failure else "")
            )

    successful_round_trips = sum(row.preserved for row in result.round_trips)
    lines.extend(
        (
            "\n## ROUND_TRIP",
            f"Tested: {len(result.round_trips)}",
            f"Meaning preserved: {successful_round_trips}/{len(result.round_trips)}",
        )
    )
    round_trip_failures = [row for row in result.round_trips if not row.preserved]
    if round_trip_failures:
        lines.append("Round-trip failures:")
        for row in round_trip_failures:
            lines.append(
                f'  Input: "{row.case.text}"\n'
                f"  First: {_compact(row.first)}\n"
                f"  Generated: {row.generated or 'UNKNOWN'}\n"
                f"  Final: {_compact(row.final)}\n"
                f"  Problem: {row.failure}"
            )

    lines.append("\n## TECHNICAL FAILURE CATEGORIES (frequency only)")
    for category, count in _frequency_ranking(result.english):
        lines.append(f"{category}: {count}")

    selected_failures = [
        row
        for row in result.english
        if not row.accepted or row.false_semantic_guess or row.structurally_correct is False
    ]
    lines.append(
        "\n## MOST INFORMATIVE FAILURES "
        f"({min(50, len(selected_failures))} of {len(selected_failures)})"
    )
    for row in selected_failures[:50]:
        lines.append(
            f'  [{row.case.category}] "{row.case.text}"\n'
            f"  Predicted: {_compact(row.predicted)}\n"
            f"  Failure class: {row.failure_class or 'none'}"
            + (f"; detail: {row.failure}" if row.failure else "")
        )
    return "\n".join(lines)


def main() -> None:
    result = run_massive_evaluation()
    print(format_report(result))


if __name__ == "__main__":
    main()
