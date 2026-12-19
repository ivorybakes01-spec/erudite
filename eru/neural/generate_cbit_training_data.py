"""Generate a reproducible, template-based English-to-CBit training corpus.

The corpus is a controlled supervision resource, not a claim that these
sentences came from human dialogue. Review and extend its lexical mappings
before treating it as broad language coverage.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Iterable

from eru.neural.translator_contract import parse_translator_output, serialize_five_slot_cbit
from eru.neural.corpus_seq2seq import tokenize


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = ROOT / "data" / "english_to_cbit_corpus" / "pairs.jsonl"

PEOPLE = (
    "Avery", "Bailey", "Casey", "Dakota", "Emery", "Finley", "Gray",
    "Harper", "Indigo", "Jordan", "Kai", "Logan", "Morgan", "Nico",
    "Oakley", "Parker", "Quinn", "Riley", "Sage", "Taylor", "Uma",
    "Val", "Wren", "Zion", "Amari", "Briar", "Cameron", "Drew",
    "Ellis", "Frankie", "Hayden", "Jules", "Kendall", "Lane", "Micah",
    "Noel", "Reese", "Shiloh", "Toby", "Winter",
)

# predicate, base, present, past, progressive, objects
ACTION_FRAMES: tuple[tuple[str, str, str, str, tuple[str, ...]], ...] = (
    ("READ", "read", "reads", "read", "reading", ("book", "letter", "map", "report", "story", "manual")),
    ("WRITE", "write", "writes", "wrote", "writing", ("letter", "report", "song", "story", "note", "poem")),
    ("CARRY", "carry", "carries", "carried", "carrying", ("bag", "book", "cup", "map", "package", "umbrella")),
    ("OPEN", "open", "opens", "opened", "opening", ("box", "door", "gate", "jar", "window")),
    ("CLOSE", "close", "closes", "closed", "closing", ("box", "door", "gate", "jar", "window")),
    ("BUILD", "build", "builds", "built", "building", ("bridge", "house", "model", "robot", "shelf", "table")),
    ("COOK", "cook", "cooks", "cooked", "cooking", ("bread", "dinner", "meal", "pasta", "rice", "soup")),
    ("PAINT", "paint", "paints", "painted", "painting", ("canvas", "door", "fence", "portrait", "wall")),
    ("INSPECT", "inspect", "inspects", "inspected", "inspecting", ("engine", "machine", "plant", "report", "roof", "tool")),
    ("REPAIR", "repair", "repairs", "repaired", "repairing", ("bicycle", "door", "engine", "machine", "roof", "window")),
    ("STUDY", "study", "studies", "studied", "studying", ("art", "history", "language", "mathematics", "music", "science")),
    ("TOUCH", "touch", "touches", "touched", "touching", ("bell", "button", "door", "glass", "leaf", "wall")),
    ("VISIT", "visit", "visits", "visited", "visiting", ("city", "friend", "library", "museum", "park", "school")),
    ("WATCH", "watch", "watches", "watched", "watching", ("bird", "game", "movie", "play", "sky", "train")),
    ("EAT", "eat", "eats", "ate", "eating", ("apple", "bread", "meal", "pasta", "rice", "soup")),
    ("DRINK", "drink", "drinks", "drank", "drinking", ("coffee", "juice", "milk", "tea", "water")),
    ("FIND", "find", "finds", "found", "finding", ("book", "key", "map", "package", "phone", "tool")),
    ("LIFT", "lift", "lifts", "lifted", "lifting", ("bag", "box", "chair", "table", "child", "stone")),
    ("LISTEN", "listen to", "listens to", "listened to", "listening to", ("music", "radio", "song", "speech", "teacher", "recording")),
    ("SING", "sing", "sings", "sang", "singing", ("anthem", "melody", "song")),
    ("DANCE", "dance", "dances", "danced", "dancing", ("dance", "waltz", "routine")),
    ("TEACH", "teach", "teaches", "taught", "teaching", ("art", "coding", "language", "mathematics", "music", "science")),
)

# Added verb-object families live in Data 2 so the trainer can rehearse the
# original Data 1 patterns after learning the broader vocabulary.
EXPANDED_ACTION_FRAMES: tuple[tuple[str, str, str, str, tuple[str, ...]], ...] = (
    ("PLAY", "play", "plays", "played", "playing", ("game", "guitar", "piano", "soccer", "song", "violin")),
    ("DRAW", "draw", "draws", "drew", "drawing", ("circle", "map", "picture", "portrait", "square")),
    ("THROW", "throw", "throws", "threw", "throwing", ("ball", "frisbee", "rock", "rope")),
    ("CATCH", "catch", "catches", "caught", "catching", ("ball", "butterfly", "frisbee", "key")),
    ("WASH", "wash", "washes", "washed", "washing", ("car", "clothes", "cup", "dish", "window")),
    ("CLEAN", "clean", "cleans", "cleaned", "cleaning", ("bathroom", "desk", "floor", "room", "table")),
    ("USE", "use", "uses", "used", "using", ("computer", "key", "phone", "tool", "umbrella")),
    ("MOVE", "move", "moves", "moved", "moving", ("box", "chair", "table", "tool")),
    ("CALL", "call", "calls", "called", "calling", ("doctor", "friend", "parent", "teacher")),
    ("PLANT", "plant", "plants", "planted", "planting", ("flower", "garden", "seed", "tree")),
    ("FEED", "feed", "feeds", "fed", "feeding", ("bird", "cat", "child", "dog", "horse")),
)

# predicate, base, present, past, progressive
INTRANSITIVE_FRAMES = (
    ("SLEEP", "sleep", "sleeps", "slept", "sleeping"),
    ("LAUGH", "laugh", "laughs", "laughed", "laughing"),
    ("ARRIVE", "arrive", "arrives", "arrived", "arriving"),
    ("FALL", "fall", "falls", "fell", "falling"),
    ("SWIM", "swim", "swims", "swam", "swimming"),
    ("RUN", "run", "runs", "ran", "running"),
    ("GROW", "grow", "grows", "grew", "growing"),
    ("WAIT", "wait", "waits", "waited", "waiting"),
    ("TRAVEL", "travel", "travels", "traveled", "traveling"),
    ("SMILE", "smile", "smiles", "smiled", "smiling"),
)

_PAST_PARTICIPLES = {
    "read": "read", "write": "written", "carry": "carried", "build": "built",
    "eat": "eaten", "drink": "drunk", "find": "found", "teach": "taught",
    "draw": "drawn", "throw": "thrown", "catch": "caught", "feed": "fed",
    "sing": "sung",
}

RECIPIENT_FRAMES = (
    ("GIVE", "give", "gives", "gave", "giving", ("book", "cup", "key", "letter", "map", "package")),
    ("SEND", "send", "sends", "sent", "sending", ("book", "letter", "map", "message", "package", "report")),
    ("SHOW", "show", "shows", "showed", "showing", ("book", "map", "photo", "picture", "report", "tool")),
    ("OFFER", "offer", "offers", "offered", "offering", ("book", "cup", "help", "meal", "seat", "tool")),
)

SOURCE_FRAMES = (
    ("BORROW", "borrow", "borrows", "borrowed", "borrowing", ("book", "bicycle", "camera", "car", "tool", "umbrella")),
    ("RECEIVE", "receive", "receives", "received", "receiving", ("book", "letter", "map", "message", "package", "report")),
    ("TAKE", "take", "takes", "took", "taking", ("bag", "book", "cup", "key", "map", "tool")),
)

_PREDICATE_CONTRAST_FAMILIES = {
    "GIVE": "RECIPIENT_TRANSFER",
    "SEND": "RECIPIENT_TRANSFER",
    "SHOW": "RECIPIENT_TRANSFER",
    "OFFER": "RECIPIENT_TRANSFER",
    "BORROW": "SOURCE_TRANSFER",
    "RECEIVE": "SOURCE_TRANSFER",
    "TAKE": "SOURCE_TRANSFER",
    "OPEN": "OPEN_CLOSE",
    "CLOSE": "OPEN_CLOSE",
}

PROPERTY_PAIRS = (
    ("sky", "blue"), ("grass", "green"), ("snow", "white"),
    ("coal", "black"), ("lemon", "yellow"), ("soup", "hot"),
    ("ice", "cold"), ("stone", "heavy"), ("feather", "light"),
    ("door", "open"), ("window", "closed"), ("room", "quiet"),
    ("music", "loud"), ("road", "wide"), ("path", "narrow"),
    ("water", "clear"), ("coffee", "bitter"), ("sugar", "sweet"),
    ("box", "empty"), ("basket", "full"),
)

LOCATION_PAIRS = (
    ("book", "shelf", "on"), ("cup", "table", "on"),
    ("keys", "drawer", "inside"), ("shoes", "door", "beside"),
    ("painting", "wall", "on"), ("car", "garage", "inside"),
    ("bird", "tree", "in"), ("boat", "lake", "on"),
    ("letter", "box", "inside"), ("chair", "desk", "beside"),
    ("plant", "window", "beside"), ("bag", "floor", "on"),
)

COLORS = ("blue", "green", "orange", "purple", "red", "white", "yellow")
LOCATIONS = ("drawer", "floor", "room", "shelf", "table", "workshop")

# Synthetic participant strings teach literal copying without adding claims
# about what those strings mean. These names are held out for OOV evaluation.
_COPY_NAME_PREFIXES = (
    "Bri", "Dra", "Fae", "Glo", "Kae", "Mav", "Nim", "Quin",
    "Rov", "Tav", "Zin", "Vex", "Yor", "Pru", "Sae", "Jex",
)
_COPY_NAME_SUFFIXES = (
    "bel", "dle", "fen", "gorn", "lix", "mera", "neth", "quin",
    "ro", "selle", "vor", "wen", "dara", "vex", "lin", "mon",
    "phex", "tari", "sith", "nora", "zun", "keth", "mira", "dax",
)
COPY_NAME_HOLDOUT = {"Zindle", "Nimora", "Quenlo", "Jexen"}


def _copy_names() -> tuple[str, ...]:
    held_out = {name.casefold() for name in COPY_NAME_HOLDOUT}
    people = {name.casefold() for name in PEOPLE}
    names = {
        prefix + suffix
        for prefix in _COPY_NAME_PREFIXES
        for suffix in _COPY_NAME_SUFFIXES
    }
    return tuple(sorted(
        (name for name in names if name.casefold() not in held_out | people),
        key=str.casefold,
    ))


def _stable_split(group_id: str) -> str:
    bucket = int.from_bytes(hashlib.sha256(group_id.encode()).digest()[:4], "big") % 100
    return "test" if bucket < 10 else "val" if bucket < 20 else "train"


def _targets(subject: str, predicate: str, obj: str, extra: str | None = None,
             extra_role: str | None = None):
    phrase = f"({subject.upper()} {predicate} {obj.upper()}"
    if extra is not None:
        phrase += f" FOURTH={extra_role}:{extra.upper()}"
    predicate_group = _PREDICATE_CONTRAST_FAMILIES.get(
        predicate, f"PREDICATE:{predicate}"
    )
    group = "|".join(
        (subject.upper(), predicate_group, obj.upper(), extra_role or "", (extra or "").upper())
    )
    return phrase, group


def _utterances(subject: str, base: str, present: str, past: str, progressive: str, obj: str):
    return (
        (f"{subject} {present} the {obj}.", None),
        (f"{subject} {past} the {obj} yesterday.", "PAST"),
        (f"Earlier, {subject} {past} the {obj}.", "PAST"),
        (f"{subject} is {progressive} the {obj} now.", "PROGRESSIVE"),
        (f"Right now, {subject} is {progressive} the {obj}.", "PROGRESSIVE"),
        (f"{subject} will {base} the {obj} tomorrow.", "FUTURE"),
    )


def _record_rows() -> Iterable[tuple[str, str, str, str, str]]:
    for frames, dataset in ((ACTION_FRAMES, "data1"), (EXPANDED_ACTION_FRAMES, "data2")):
        for predicate, base_verb, present, past, progressive, objects in frames:
            for subject in PEOPLE:
                for obj in objects:
                    base, group = _targets(subject, predicate, obj)
                    split = _stable_split(group)
                    for english, modifier in _utterances(subject, base_verb, present, past, progressive, obj):
                        target = base + (f" MODIFIER={modifier}" if modifier else "") + ")"
                        yield english, target, group, "ASSERTION", dataset

                # Passive voice keeps the semantic roles explicit while changing
                # the English word order. These are alternate phrasings of the
                # same frame and therefore share its split group.
                participle = _PAST_PARTICIPLES.get(past, past)
                if " " not in base_verb and predicate not in {"DANCE"}:
                    passive_forms = (
                        (f"The {obj} is {participle} by {subject}.", None),
                        (f"The {obj} was {participle} by {subject} yesterday.", "PAST"),
                        (f"The {obj} is being {participle} by {subject} now.", "PROGRESSIVE"),
                        (f"The {obj} will be {participle} by {subject} tomorrow.", "FUTURE"),
                    )
                    for english, modifier in passive_forms:
                        target = base + (f" MODIFIER={modifier}" if modifier else "") + ")"
                        yield english, target, group, "ASSERTION", "data2"

                # Questions retain the proposition roles but mark the speech
                # act explicitly. These examples share the semantic frame's
                # group and therefore cannot leak across dataset splits.
                question_forms = (
                    (f"Does {subject} {base_verb} the {obj}?", None),
                    (f"Did {subject} {base_verb} the {obj} yesterday?", "PAST"),
                    (f"Is {subject} {progressive} the {obj} now?", "PROGRESSIVE"),
                    (f"Will {subject} {base_verb} the {obj} tomorrow?", "FUTURE"),
                )
                for english, modifier in question_forms:
                    question_target = base + (f" MODIFIER={modifier}" if modifier else "") + ")"
                    yield english, question_target, group, "QUESTION", dataset

    # Intransitive events have no object. The sentinel occupies the required
    # object slot; no participant or cause is invented by the target.
    for predicate, base_verb, present, past, progressive in INTRANSITIVE_FRAMES:
        for subject in PEOPLE:
            base, group = _targets(subject, predicate, "NOTAPPLICABLEPARTCBIT")
            forms = (
                (f"{subject} {present}.", None),
                (f"{subject} {past} yesterday.", "PAST"),
                (f"Earlier, {subject} {past}.", "PAST"),
                (f"{subject} is {progressive} now.", "PROGRESSIVE"),
                (f"{subject} will {base_verb} tomorrow.", "FUTURE"),
            )
            for english, modifier in forms:
                target = base + (f" MODIFIER={modifier}" if modifier else "") + ")"
                yield english, target, group, "ASSERTION", "data2"

    # Simple explicit property statements use IS plus the stated property.
    for subject, adjective in PROPERTY_PAIRS:
        base, group = _targets(subject, "IS", adjective)
        forms = (
            (f"The {subject} is {adjective}.", None),
            (f"The {subject} was {adjective} yesterday.", "PAST"),
            (f"Right now, the {subject} is {adjective}.", None),
        )
        for english, modifier in forms:
            target = base + (f" MODIFIER={modifier}" if modifier else "") + ")"
            yield english, target, group, "ASSERTION", "data2"

    # Locative statements encode only the relation and participants stated.
    for subject, place, preposition in LOCATION_PAIRS:
        predicate = "AT" if preposition in {"inside", "in"} else preposition.upper()
        base, group = _targets(subject, predicate, place)
        forms = (
            (f"The {subject} is {preposition} the {place}.", None),
            (f"The {subject} was {preposition} the {place} yesterday.", "PAST"),
            (f"The {subject} will be {preposition} the {place} tomorrow.", "FUTURE"),
        )
        for english, modifier in forms:
            target = base + (f" MODIFIER={modifier}" if modifier else "") + ")"
            yield english, target, group, "ASSERTION", "data2"

    # Predicate-specific fourth-component roles. The target always keeps the
    # same participant roles even when the English word order changes.
    for predicate, base_verb, present, past, progressive, objects in RECIPIENT_FRAMES:
        for subject in PEOPLE:
            for obj in objects:
                for recipient in PEOPLE:
                    if recipient == subject:
                        continue
                    base, group = _targets(subject, predicate, obj, recipient, "RECIPIENT")
                    for english, modifier in _utterances(subject, base_verb, present, past, progressive, obj):
                        # Insert the recipient phrase before the temporal tail.
                        if " yesterday." in english:
                            english = english.replace(" yesterday.", f" to {recipient} yesterday.")
                        elif " tomorrow." in english:
                            english = english.replace(" tomorrow.", f" to {recipient} tomorrow.")
                        elif " now." in english:
                            english = english.replace(" now.", f" to {recipient} now.")
                        elif english.startswith("Right now, "):
                            english = english.replace(f" the {obj}.", f" the {obj} to {recipient}.")
                        else:
                            english = english.replace(f" the {obj}.", f" the {obj} to {recipient}.")
                        target = base + (f" MODIFIER={modifier}" if modifier else "") + ")"
                        yield english, target, group, "ASSERTION", "data1"

    for predicate, base_verb, present, past, progressive, objects in SOURCE_FRAMES:
        for subject in PEOPLE:
            for obj in objects:
                for source in PEOPLE:
                    if source == subject:
                        continue
                    base, group = _targets(subject, predicate, obj, source, "SOURCE")
                    for english, modifier in _utterances(subject, base_verb, present, past, progressive, obj):
                        if " yesterday." in english:
                            english = english.replace(" yesterday.", f" from {source} yesterday.")
                        elif " tomorrow." in english:
                            english = english.replace(" tomorrow.", f" from {source} tomorrow.")
                        elif " now." in english:
                            english = english.replace(" now.", f" from {source} now.")
                        elif english.startswith("Right now, "):
                            english = english.replace(f" the {obj}.", f" the {obj} from {source}.")
                        else:
                            english = english.replace(f" the {obj}.", f" the {obj} from {source}.")
                        target = base + (f" MODIFIER={modifier}" if modifier else "") + ")"
                        yield english, target, group, "ASSERTION", "data1"

    for subject in PEOPLE:
        for obj in ("bag", "book", "box", "cup", "key", "tool"):
            for location in LOCATIONS:
                base, group = _targets(subject, "PLACE", obj, location, "LOCATION")
                for english, modifier in _utterances(subject, "place", "places", "placed", "placing", obj):
                    if " yesterday." in english:
                        english = english.replace(" yesterday.", f" on the {location} yesterday.")
                    elif " tomorrow." in english:
                        english = english.replace(" tomorrow.", f" on the {location} tomorrow.")
                    elif " now." in english:
                        english = english.replace(" now.", f" on the {location} now.")
                    elif english.startswith("Right now, "):
                        english = english.replace(f" the {obj}.", f" the {obj} on the {location}.")
                    else:
                        english = english.replace(f" the {obj}.", f" the {obj} on the {location}.")
                    target = base + (f" MODIFIER={modifier}" if modifier else "") + ")"
                    yield english, target, group, "ASSERTION", "data1"

    for subject in PEOPLE:
        for obj in ("canvas", "door", "fence", "portrait", "wall"):
            for color in COLORS:
                base, group = _targets(subject, "PAINT", obj, color, "RESULT_COLOR")
                # Color is the fourth CBit component; temporal marking fits in
                # the fifth component and is preserved in the same event.
                yield f"{subject} paints the {obj} {color}.", base + ")", group, "ASSERTION", "data1"
                yield f"{subject} painted the {obj} {color} yesterday.", base + " MODIFIER=PAST)", group, "ASSERTION", "data1"
                yield f"{subject} is painting the {obj} {color} now.", base + " MODIFIER=PROGRESSIVE)", group, "ASSERTION", "data1"


def _copy_training_rows() -> Iterable[tuple[str, str, str, str, str]]:
    """Return role-copy pairs grouped by synthetic name for leakage-safe splits."""
    for name in _copy_names():
        group = f"COPYNAME|{name.upper()}"
        examples = (
            (f"{name} sleeps.", _targets(name, "SLEEP", "NOTAPPLICABLEPARTCBIT")[0]),
            (f"{name} drinks the water.", _targets(name, "DRINK", "WATER")[0]),
            (f"Avery sends the map to {name}.",
             _targets("Avery", "SEND", "MAP", name, "RECIPIENT")[0]),
            (f"Taylor borrowed the camera from {name}.",
             _targets("Taylor", "BORROW", "CAMERA", name, "SOURCE")[0]),
        )
        for english, target in examples:
            yield english, target + ")", group, "ASSERTION", "data2"


def generate(output: Path = DEFAULT_OUTPUT, *, max_groups: int = 30000) -> dict[str, int]:
    if max_groups <= 0:
        raise ValueError("max_groups must be positive")
    rows = [*_record_rows(), *_copy_training_rows()]
    # Keep complete paraphrase/tense groups together. A stable digest gives a
    # reproducible size bound without making the split depend on row order.
    by_group: dict[str, list[tuple[str, str, str, str, str]]] = {}
    for row in rows:
        by_group.setdefault(row[2], []).append(row)
    selected = sorted(
        by_group,
        key=lambda group: hashlib.sha256(("corpus-v1:" + group).encode()).digest(),
    )[:max_groups]
    split_by_group = {group: _stable_split(group) for group in selected}

    # Keep every output symbol in the training vocabulary. Without this, the
    # sequence model cannot emit a symbol that appears only in held-out rows.
    train_output_tokens = {
        token
        for group in selected
        if split_by_group[group] == "train"
        for _, target, _, act, _dataset in by_group[group]
        for token in tokenize(f"ACT:\n{act}\n\nCBITS:\n{target}")
    }
    for group in selected:
        if split_by_group[group] == "train" or group.startswith("COPYNAME|"):
            # Novel participant strings are intentionally allowed in held-out
            # targets: the byte model must learn to copy them compositionally.
            continue
        group_tokens = {
            token for _, target, _, act, _dataset in by_group[group]
            for token in tokenize(f"ACT:\n{act}\n\nCBITS:\n{target}")
        }
        if group_tokens - train_output_tokens:
            # Promoting the whole semantic group preserves split isolation
            # between its paraphrases and temporal variants.
            split_by_group[group] = "train"
            train_output_tokens.update(group_tokens)

    records: list[dict[str, str]] = []
    seen_english: set[str] = set()
    for group in selected:
        split = split_by_group[group]
        for english, cbit, group_id, act, dataset in by_group[group]:
            if english in seen_english:
                continue
            seen_english.add(english)
            compact_target = f"ACT:\n{act}\n\nCBITS:\n{cbit}"
            validation = parse_translator_output(english, compact_target)
            if not validation.accepted:
                raise ValueError(f"generated invalid target for {english!r}: {validation.issues}")
            slots = serialize_five_slot_cbit(validation.output.cbits[0])
            target = f"ACT:\n{act}\n\nCBITS:\n{slots}"
            record_id = "cbit-" + hashlib.sha256(english.encode()).hexdigest()[:20]
            records.append({
                "id": record_id,
                "split": split,
                "group_id": group_id,
                "dataset": dataset,
                "english": english,
                "target": target,
            })

    records.sort(key=lambda row: row["id"])
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8") as sink:
        for record in records:
            sink.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")

    # Keep the combined corpus for inspection and compatibility, and also
    # materialize the two sequential training datasets under separate dirs.
    dataset_counts = {}
    for dataset in ("data1", "data2"):
        dataset_records = [row for row in records if row["dataset"] == dataset]
        dataset_root = output.parent / dataset
        dataset_root.mkdir(parents=True, exist_ok=True)
        with (dataset_root / "pairs.jsonl").open("w", encoding="utf-8") as sink:
            for record in dataset_records:
                sink.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
        dataset_counts[dataset] = len(dataset_records)

    counts = {split: sum(row["split"] == split for row in records) for split in ("train", "val", "test")}
    counts["total"] = len(records)
    counts.update(dataset_counts)
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--max-groups", type=int, default=30000)
    args = parser.parse_args()
    counts = generate(args.output, max_groups=args.max_groups)
    print(f"Wrote {counts['total']:,} rows to {args.output}")
    print("Splits: " + ", ".join(f"{split}={counts[split]:,}" for split in ("train", "val", "test")))
    print(f"Curriculum datasets: data1={counts['data1']:,}, data2={counts['data2']:,}")


if __name__ == "__main__":
    main()
