"""Deterministic, isolated corpus for communicative-act classification."""

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import replace
import random
import re


ACTS = ("ASSERTION", "QUESTION", "COMMAND", "OTHER")
SEED = 20260927
SPLIT_SIZES = {"train": 3600, "validation": 900, "test": 1500}
TARGET_PER_ACT = sum(SPLIT_SIZES.values())


@dataclass(frozen=True)
class ActExample:
    text: str
    communicative_act: str
    split: str
    category: str
    subcategory: str
    domain: str
    difficulty: str
    pair_id: str | None
    source: str
    punctuation_present: bool
    syntactically_complete: bool
    contains_oov: bool
    contains_invented_words: bool
    evaluation_groups: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Recipe:
    key: str
    act: str
    split: str
    category: str
    template: str
    slots: tuple[tuple[str, tuple[str, ...]], ...]
    complete: bool = True
    difficulty: str = "medium"
    tags: tuple[str, ...] = ()


_PEOPLE = (
    "Avery", "Morgan", "Priya", "Mateo", "Nadia", "Theo", "Imani", "Lucas",
    "Yuna", "Rafael", "Sofia", "Malik", "Elena", "Jun", "Amara", "Felix",
    "Leila", "Hugo", "Mina", "Oscar", "Noor", "Dante", "Iris", "Caleb",
    "Zara", "Ethan", "Freya", "Jamal", "Keiko", "Rohan", "Maya", "Silas",
    "Anika", "Diego", "Lena", "Omar", "Quinn", "Talia", "Victor", "Wren",
    "Ada", "Basil", "Cleo", "Dara", "Enzo", "Farah", "Greta", "Hari",
    "Ines", "Jules", "Kiran", "Luca", "Mira", "Niko", "Opal", "Pavel",
    "Rina", "Sasha", "Tariq", "Uma", "Vera", "Willa", "Xavier", "Yara",
    "Zane", "Arden", "Bryn", "Cass", "Dev", "Emery", "Fiona", "Galen",
    "Hana", "Idris", "Jo", "Kaya", "Lior", "Maren", "Nell", "Orin",
    "Pia", "Remy", "Suri", "Teo", "Val", "Wes", "Xena", "Yves", "Zelda",
    "Dr. Rowan", "Professor Chen", "Captain Ibarra", "Engineer Patel",
)
_THINGS = (
    "the dog", "the kestrel", "the orchid", "the redwood", "the delivery robot",
    "the lunar rover", "the school bus", "the electric train", "the weather station",
    "the observatory", "the coastal bridge", "the library computer", "the printer",
    "the solar panel", "the wind turbine", "the harbor crane", "the city council",
    "the research team", "the tiny satellite", "the greenhouse", "the bakery",
    "the music player", "the navigation system", "the river", "the glacier",
    "the mountain village", "the northern market", "the museum", "the game server",
    "the kitchen timer", "the red bicycle", "the blue truck", "the old camera",
    "the ceramic bowl", "the paper lantern", "the garden gate", "the metal cabinet",
    "the robot arm", "the weather balloon", "the chess club", "the chemistry class",
    "the moon", "the comet", "the ocean current", "the desert fox", "the field mouse",
    "the migrating geese", "the wildflowers", "the maple trees", "the cloud bank",
    "the mountain stream", "the northern lights", "the planet", "the space station",
    "the telescope", "the microscope", "the battery", "the circuit board",
    "the database", "the mobile app", "the search engine", "the classroom",
    "the science fair", "the football team", "the board game", "the violin",
    "the bread dough", "the soup", "the orange tree", "the wheat field",
    "the city garden", "the bus depot", "the airport terminal", "the cargo ship",
    "the railway station", "the mountain road", "the storm front", "the snowpack",
    "the coral reef", "the tide pool", "the beehive", "the aquarium",
    "the fictional moon", "the glass castle", "the clockwork dragon",
    "the floating island", "the underwater laboratory", "the distant colony",
    "the silver airship", "the ancient observatory", "the imaginary kingdom",
    "the clockwork owl", "the paper submarine", "the singing satellite",
    "the electric garden", "the museum of tomorrow", "the quiet planet",
    "the forgotten station", "the midnight bakery", "the robot orchestra",
)
_OBJECTS = (
    "a package", "the spare key", "a field notebook", "the sample tray",
    "the final report", "a glass bottle", "the blue folder", "the small engine",
    "a wooden crate", "the science project", "a new route", "the garden hose",
    "a ceramic tile", "the backup drive", "a paper map", "the signal",
    "the meeting agenda", "a ripe tomato", "the chessboard", "a warm blanket",
    "the launch sequence", "the north gate", "a weather sensor", "the old password",
    "a batch of cookies", "the emergency light", "the concert schedule",
    "the river crossing", "a stack of books", "the last train", "the main database",
    "the visitor center", "a packet of seeds", "the frozen sample",
    "the metal bracket", "the new battery", "a violin case", "the spare wheel",
    "the garden fence", "a bowl of noodles", "the satellite image",
)
_PLACES = (
    "near the station", "beside the river", "inside the workshop",
    "outside the library", "across the valley", "behind the greenhouse",
    "under the old bridge", "at the science center", "on the northern coast",
    "in the city park", "above the clouds", "through the mountain pass",
    "at the edge of town", "inside the observatory", "near the harbor",
)
_ADJECTIVES = (
    "reliable", "damp", "unusually quiet", "ready for launch", "slightly warmer",
    "full of useful data", "covered in frost", "easy to repair", "out of service",
    "bright red", "surprisingly sturdy", "nearly empty", "safe to use",
    "visible from the road", "important to the experiment", "ready by noon",
    "larger than expected", "connected to the network", "open to visitors",
    "rich in minerals", "active after sunset", "close to the shoreline",
    "difficult to measure", "popular with students", "visible in winter",
)
_VERBS = (
    ("inspect", "inspected", "inspects"), ("carry", "carried", "carries"),
    ("repair", "repaired", "repairs"), ("measure", "measured", "measures"),
    ("deliver", "delivered", "delivers"), ("protect", "protected", "protects"),
    ("record", "recorded", "records"), ("move", "moved", "moves"),
    ("prepare", "prepared", "prepares"), ("collect", "collected", "collects"),
    ("design", "designed", "designs"), ("connect", "connected", "connects"),
    ("monitor", "monitored", "monitors"), ("discover", "discovered", "discovers"),
    ("organize", "organized", "organizes"), ("transport", "transported", "transports"),
    ("examine", "examined", "examines"), ("store", "stored", "stores"),
    ("paint", "painted", "paints"), ("update", "updated", "updates"),
    ("follow", "followed", "follows"), ("test", "tested", "tests"),
    ("charge", "charged", "charges"), ("guide", "guided", "guides"),
    ("support", "supported", "supports"), ("clean", "cleaned", "cleans"),
    ("open", "opened", "opens"), ("close", "closed", "closes"),
    ("build", "built", "builds"), ("send", "sent", "sends"),
    ("write", "wrote", "writes"), ("choose", "chose", "chooses"),
    ("find", "found", "finds"), ("bring", "brought", "brings"),
    ("leave", "left", "leaves"),
    ("grow", "grew", "grows"), ("change", "changed", "changes"),
    ("travel", "traveled", "travels"), ("detect", "detected", "detects"),
)
_ADVERBS = (
    "carefully", "quietly", "before sunrise", "with great care",
    "without delay", "every afternoon", "during the test", "for the visitors",
    "in the usual way", "more quickly than before",
)
_OOV_NAMES = ("Zorvax", "Glorbin", "Xelq", "Varnika", "Qorveth", "Plim",
              "Nuvora", "Threx", "Orrivane", "Jex")
_OOV_THINGS = ("glorbulator", "flarn", "vexel", "plimstone", "quindle",
               "snorv", "blenko", "trazzle", "wemp", "zorbit")
_PLURAL_SUBJECTS = {"the migrating geese", "the wildflowers", "the maple trees"}
_SINGULAR_SUBJECTS = _PEOPLE + tuple(
    subject for subject in _THINGS if subject not in _PLURAL_SUBJECTS
)
_REGULAR_PAST = tuple(
    past for base, past, _ in _VERBS
    if (base, past) not in {
        ("build", "built"), ("send", "sent"), ("write", "wrote"),
        ("choose", "chose"), ("find", "found"), ("bring", "brought"),
        ("leave", "left"), ("grow", "grew"),
    }
)


def _slot_map(**slots: tuple[str, ...]) -> tuple[tuple[str, tuple[str, ...]], ...]:
    return tuple(sorted(slots.items()))


def _recipes() -> tuple[_Recipe, ...]:
    recipes: list[_Recipe] = []

    def add(
        split: str,
        act: str,
        key: str,
        category: str,
        template: str,
        slots: tuple[tuple[str, tuple[str, ...]], ...] = (),
        *,
        complete: bool = True,
        difficulty: str = "medium",
        tags: tuple[str, ...] = (),
    ) -> None:
        recipes.append(
            _Recipe(
                key, act, split, category, template, slots,
                complete, difficulty, tags,
            )
        )

    # Training structures. Each recipe has broad lexical combinations.
    for split in ("train", "validation"):
        label = "training" if split == "train" else "validation"
        add(split, "ASSERTION", f"{label}-past-event", "event",
            "{subject} {past} {object} {place}.",
            _slot_map(subject=_PEOPLE + _THINGS, past=tuple(v[1] for v in _VERBS),
                      object=_OBJECTS, place=_PLACES),
            tags=("known_vocabulary", "new_combination"))
        add(split, "ASSERTION", f"{label}-state", "property",
            "{subject} is {adjective}.",
            _slot_map(subject=_SINGULAR_SUBJECTS, adjective=_ADJECTIVES),
            tags=("known_vocabulary",))
        add(split, "ASSERTION", f"{label}-present-habit", "habitual",
            "{subject} regularly {verb} {object}.",
            _slot_map(subject=_SINGULAR_SUBJECTS, verb=tuple(v[2] for v in _VERBS),
                      object=_OBJECTS),
            tags=("known_vocabulary", "modality_tense"))
        add(split, "ASSERTION", f"{label}-modal", "modality",
            "{subject} {modal} {verb} {object}.",
            _slot_map(subject=_PEOPLE + _THINGS,
                      modal=("can", "could", "may", "might", "must", "should", "would", "will", "shall"),
                      verb=tuple(v[0] for v in _VERBS), object=_OBJECTS),
            tags=("known_vocabulary", "modality_tense"))
        add(split, "ASSERTION", f"{label}-measurement", "science",
            "{subject} contains {amount} {unit} of {object}.",
            _slot_map(subject=_SINGULAR_SUBJECTS, amount=("two", "eight", "twelve", "several", "about thirty"),
                      unit=("gigabytes", "grams", "kilometers", "liters", "megawatts"),
                      object=("memory", "water", "data", "energy", "metal")),
            tags=("known_vocabulary", "science"))
        add(split, "ASSERTION", f"{label}-subordinate", "subordination",
            "Although {subject} was {adjective}, it {past} {object}.",
            _slot_map(subject=_SINGULAR_SUBJECTS, adjective=_ADJECTIVES,
                      past=_REGULAR_PAST, object=_OBJECTS),
            difficulty="hard", tags=("known_vocabulary", "long_sentence"))
        add(split, "ASSERTION", f"{label}-meta-language", "meta_language_assertion",
            "The word '{word}' refers to {meaning}.",
            _slot_map(
                word=("bee", "calendar", "orbit", "grammar", "bicycle", "weather",
                      "maybe", "robot", "river", "tomorrow", "comma", "slang"),
                meaning=("an animal", "a way to measure time", "a path around a planet",
                         "a set of language rules", "a vehicle with two wheels",
                         "the state of the atmosphere", "a possibility",
                         "a machine that can perform tasks", "a natural waterway",
                         "the day after today", "a punctuation mark",
                         "informal vocabulary"),
            ),
            difficulty="medium", tags=("known_vocabulary", "meta_language"))
        add(split, "QUESTION", f"{label}-yesno", "yes_no",
            "{aux} {subject} {verb} {object}{mark}",
            _slot_map(aux=("Does", "Did", "Can", "Could", "Will", "Would", "Should", "Might"),
                      subject=_SINGULAR_SUBJECTS, verb=tuple(v[0] for v in _VERBS),
                      object=_OBJECTS, mark=("?", "?", "?!", "...", "")),
            tags=("known_vocabulary", "punctuation"))
        add(split, "QUESTION", f"{label}-copular-question", "yes_no",
            "{aux} {subject} {adjective}{mark}",
            _slot_map(aux=("Is", "Was"),
                      subject=_SINGULAR_SUBJECTS, adjective=_ADJECTIVES,
                      mark=("?", "?", "!", "...", "")),
            tags=("known_vocabulary", "punctuation"))
        add(split, "QUESTION", f"{label}-wh-place", "wh",
            "{wh} {aux} {subject} {verb} {place}{mark}",
            _slot_map(wh=("Where", "When", "Why", "How"), aux=("does", "did", "can", "will"),
                      subject=_SINGULAR_SUBJECTS, verb=tuple(v[0] for v in _VERBS),
                      place=_PLACES, mark=("?", "", "...")),
            difficulty="hard", tags=("known_vocabulary", "wh_question"))
        add(split, "QUESTION", f"{label}-fact-like", "fact_like",
            "{wh} {copula} {subject}{mark}",
            _slot_map(wh=("What", "Who", "Which", "What kind of thing"),
                      copula=("is", "was"), subject=_SINGULAR_SUBJECTS,
                      mark=("?", "", "!")),
            difficulty="hard", tags=("known_vocabulary", "fact_like_question"))
        add(split, "QUESTION", f"{label}-indirect", "indirect",
            "{intro} {wh} {subject} {verb} {object}{mark}",
            _slot_map(intro=("Do you know", "Can you tell me"),
                      wh=("whether", "why"),
                      subject=_SINGULAR_SUBJECTS, verb=tuple(v[2] for v in _VERBS),
                      object=_OBJECTS, mark=("?", ".", "")),
            difficulty="hard", tags=("known_vocabulary", "indirect_question"))
        add(split, "QUESTION", f"{label}-choice", "choice",
            "{aux} {subject} choose {object} or {alternative}{mark}",
            _slot_map(aux=("Did", "Will", "Should", "Can"), subject=_PEOPLE,
                      object=_OBJECTS, alternative=_OBJECTS, mark=("?", "", "...")),
            tags=("known_vocabulary", "choice_question"))
        add(split, "COMMAND", f"{label}-direct-command", "imperative",
            "{verb} {object}{mark}",
            _slot_map(verb=tuple(v[0].capitalize() for v in _VERBS if v[0] != "arrive"), object=_OBJECTS,
                      mark=(".", "!", "")),
            tags=("known_vocabulary",))
        add(split, "COMMAND", f"{label}-polite-command", "polite_request",
            "{polite} you {verb} {object} {courtesy}{mark}",
            _slot_map(polite=("Could", "Would", "Can", "Will"),
                      verb=tuple(v[0] for v in _VERBS), object=_OBJECTS,
                      courtesy=("please", "for me", "when you can", ""),
                      mark=("?", ".", "!")),
            tags=("known_vocabulary", "polite_command"))
        add(split, "COMMAND", f"{label}-negative-command", "negative_imperative",
            "{negative} {verb} {object}{mark}",
            _slot_map(negative=("Do not", "Don't", "Never"),
                      verb=tuple(v[0] for v in _VERBS), object=_OBJECTS,
                      mark=(".", "!", "")),
            tags=("known_vocabulary", "negative_command"))
        add(split, "COMMAND", f"{label}-modified-command", "modified_imperative",
            "{please}{adverb} {verb} {object}{mark}",
            _slot_map(please=("", "Please "), adverb=_ADVERBS,
                      verb=tuple(v[0] for v in _VERBS), object=_OBJECTS,
                      mark=(".", "!", "")),
            tags=("known_vocabulary",))
        add(split, "OTHER", f"{label}-greeting", "greeting",
            "{greeting}{mark}",
            _slot_map(greeting=("Hello", "Good morning", "Hey there", "Good evening",
                                "Hi, everyone", "Welcome back", "See you later"),
                      mark=(".", "!", "...")),
            difficulty="easy", tags=("social",))
        add(split, "OTHER", f"{label}-response", "social_response",
            "{response}{mark}",
            _slot_map(response=("Thanks", "You're welcome", "Yes", "No", "Maybe",
                                "Not really", "Of course", "No, thanks", "Sounds good"),
                      mark=(".", "!", "...")),
            difficulty="easy", tags=("social",))
        add(split, "OTHER", f"{label}-fragment", "fragment",
            "{fragment}{mark}",
            _slot_map(fragment=("Uh", "Probably", "Over there", "Not yet",
                                "Well", "Okay", "Hmm", "After lunch",
                                "On the upper shelf", "Maybe tomorrow"),
                      mark=("...", ".", "?!")),
            complete=False, difficulty="easy", tags=("fragment",))
        add(split, "OTHER", f"{label}-exclamation", "exclamation",
            "{exclamation}{mark}",
            _slot_map(exclamation=("Wow", "Oh no", "Amazing", "What a surprise",
                                   "Good grief", "Incredible"),
                      mark=("!", "!!", "...")),
            difficulty="easy", tags=("social",))
        add(split, "OTHER", f"{label}-meta-fragment", "meta_language",
            "{phrase}{mark}",
            _slot_map(phrase=("The word 'flarn'", "A sentence with four words",
                              "The spelling of 'calendar'", "The phrase 'over there'",
                              "A question about the weather", "The name of that object"),
                      mark=("...", ".", "!")),
            complete=False, tags=("meta_language", "fragment"))
        add(split, "OTHER", f"{label}-greeting-name", "greeting",
            "{greeting}, {name}{mark}",
            _slot_map(greeting=("Hello", "Good morning", "Good evening", "Welcome back"),
                      name=_PEOPLE, mark=("!", ".", "...")),
            difficulty="easy", tags=("social",))
        add(split, "OTHER", f"{label}-gratitude", "social_response",
            "Thanks for {object}{mark}",
            _slot_map(object=_OBJECTS, mark=("!", ".", "...")),
            difficulty="easy", tags=("social",))
        add(split, "OTHER", f"{label}-congratulations", "social_response",
            "Congratulations on {object}{mark}",
            _slot_map(object=_OBJECTS, mark=("!", ".", "...")),
            difficulty="easy", tags=("social",))
        add(split, "OTHER", f"{label}-personal-thanks", "social_response",
            "Thanks, {name}, for {object}{mark}",
            _slot_map(name=_PEOPLE, object=_OBJECTS, mark=("!", ".", "...")),
            difficulty="easy", tags=("social",))
        add(split, "OTHER", f"{label}-good-wishes", "social_response",
            "Best wishes to {name} for {object}{mark}",
            _slot_map(name=_PEOPLE, object=_OBJECTS, mark=("!", ".", "...")),
            difficulty="easy", tags=("social",))
        add(split, "OTHER", f"{label}-time-greeting", "greeting",
            "Good {time}, {name}{mark}",
            _slot_map(time=("morning", "afternoon", "evening", "night"),
                      name=_PEOPLE, mark=("!", ".", "...")),
            difficulty="easy", tags=("social",))
        add(split, "OTHER", f"{label}-filler-place", "fragment",
            "{filler} {place}{mark}",
            _slot_map(filler=("Hmm", "Well", "Maybe", "Not yet", "Probably"),
                      place=_PLACES, mark=("...", ".", "!")),
            complete=False, difficulty="easy", tags=("fragment",))
        add(split, "OTHER", f"{label}-apology", "social_response",
            "My apologies, {name}, for {object}{mark}",
            _slot_map(name=_PEOPLE, object=_OBJECTS, mark=("!", ".", "...")),
            difficulty="easy", tags=("social",))
        add(split, "OTHER", f"{label}-welcome", "greeting",
            "Welcome to {place}, {name}{mark}",
            _slot_map(place=_PLACES, name=_PEOPLE, mark=("!", ".", "...")),
            difficulty="easy", tags=("social",))
        add(split, "OTHER", f"{label}-good-luck", "social_response",
            "Good luck with {object}, {name}{mark}",
            _slot_map(object=_OBJECTS, name=_PEOPLE, mark=("!", ".", "...")),
            difficulty="easy", tags=("social",))
        add(split, "OTHER", f"{label}-apologies", "social_response",
            "Sorry about {object}, {name}{mark}",
            _slot_map(object=_OBJECTS, name=_PEOPLE, mark=("!", ".", "...")),
            difficulty="easy", tags=("social",))
        add(split, "OTHER", f"{label}-farewell", "greeting",
            "See you {time}, {name}{mark}",
            _slot_map(time=("tomorrow", "after lunch", "next week", "at sunrise"),
                      name=_PEOPLE, mark=("!", ".", "...")),
            difficulty="easy", tags=("social",))
        add(split, "OTHER", f"{label}-occasion", "social_response",
            "Happy {occasion}, {name}{mark}",
            _slot_map(occasion=("birthday", "anniversary", "graduation", "holiday",
                                "new year", "launch day"),
                      name=_PEOPLE, mark=("!", ".", "...")),
            difficulty="easy", tags=("social",))
        add(split, "OTHER", f"{label}-expressive-fragment", "exclamation",
            "Hmm, {reaction}, {name}{mark}",
            _slot_map(reaction=("how unexpected", "what a surprise", "how wonderful",
                                "what a relief", "how curious"),
                      name=_PEOPLE, mark=("!", "...", "!!")),
            difficulty="medium", tags=("social", "exclamation"))
        add(split, "OTHER", f"{label}-meta-fragment-rich", "meta_language",
            "The wording '{word}' in {object}{mark}",
            _slot_map(word=("calendar", "bicycle", "grammar", "comma", "weather",
                            "mathematics", "robot", "river", "tomorrow", "maybe"),
                      object=_OBJECTS, mark=("...", ".", "!")),
            complete=False, difficulty="medium", tags=("meta_language", "fragment"))

    # Test-only structures, not repetitions of the training templates.
    test_patterns: dict[str, tuple[tuple[str, str, str], ...]] = {
        "ASSERTION": (
            ("reported-event", "According to the report, {subject} had {object} ready by noon.", "assertion"),
            ("passive-event", "{object} was carefully {past} by {subject}.", "assertion"),
            ("quoted-fact", "Researchers confirmed that {subject} remains {adjective}.", "assertion"),
            ("comparison", "{subject} is more {adjective} than the previous model.", "assertion"),
            ("narrative", "After the storm passed, {subject} {past} {object}.", "assertion"),
            ("measurement", "The latest reading puts {subject} at {amount} {unit}.", "assertion"),
            ("modal-negative", "{subject} probably cannot {verb} {object}.", "modality"),
            ("assertion-exclamation", "{subject} can {verb} {object}!", "punctuation"),
            ("long-structure", "Although {subject} was {adjective}, the team reported that it {past} {object} {place}.", "long_sentence"),
            ("short-statement", "{subject} arrived.", "short_sentence"),
            ("meta-assertion", "The term '{word}' denotes {meaning}.", "meta_language_assertion"),
        ),
        "QUESTION": (
            ("polite-wh", "Would you mind telling me {wh} {subject} went?", "polite_question"),
            ("embedded-wh", "Could you explain {wh} {subject} works?", "indirect_question"),
            ("fact-like", "What kind of role does {subject} have?", "fact_like_question"),
            ("question-without-mark", "Could {subject} {verb} {object}", "punctuation"),
            ("question-exclamation", "Can {subject} {verb} {object}!", "punctuation"),
            ("question-ellipsis", "Why did {subject} {verb} {object}...", "punctuation"),
            ("question-double-mark", "Is {subject} {adjective}??", "punctuation"),
            ("negative-question", "Why isn't {subject} {adjective}?", "negation"),
            ("choice", "Would you rather {verb} {object} or {alternative}?", "choice_question"),
            ("short-question", "Who called?", "short_sentence"),
            ("short-name-question", "Who called {subject}?", "short_sentence"),
            ("contraction", "Can't {subject} {verb} {object}?", "contraction"),
        ),
        "COMMAND": (
            ("polite-indirect", "Would you be so kind as to {verb} {object}?", "polite_command"),
            ("negative", "Please make sure you do not {verb} {object}.", "negative_command"),
            ("passive-request", "Have {object} delivered to {place} by noon.", "imperative"),
            ("adverbial", "Without delay, kindly {verb} {object}.", "modified_imperative"),
            ("command-quoted-addressee", "{subject}, please {verb} {object}.", "imperative"),
            ("short-command", "Wait here.", "short_sentence"),
            ("short-name-command", "Wait here, {name}.", "short_sentence"),
            ("question-shaped-request", "Could you please {verb} {object} for me?", "polite_command"),
            ("negative-contraction", "Don't {verb} {object} until I return.", "negative_command"),
            ("uppercase-command", "PLEASE {verb} {object} NOW!", "punctuation"),
            ("multi-step", "First {verb} {object}, then report back to the team.", "long_sentence"),
        ),
        "OTHER": (
            ("social", "I appreciate it, thank you.", "social_response"),
            ("filler", "Well, um, {fragment}.", "fragment"),
            ("exclamation", "Oh, {exclamation}!", "exclamation"),
            ("quoted-fragment", "The phrase '{fragment}'", "meta_language"),
            ("reaction", "No way!", "social_response"),
            ("discourse-marker", "Anyway, moving on.", "fragment"),
            ("sound", "Hmm... {fragment}?", "fragment"),
            ("farewell", "Take care, everyone!", "greeting"),
            ("bare-answer", "Maybe.", "social_response"),
            ("malformed", "{subject} and because the {object}", "malformed"),
            ("greeting-name", "Good afternoon, {name}!", "greeting"),
            ("gratitude", "Many thanks for {object}.", "social_response"),
            ("fragment-location", "Perhaps {time}, near {place}.", "fragment"),
            ("quoted-response", "The reply '{response}'...", "meta_language"),
            ("apology", "Sorry about {object}, {name}.", "social_response"),
            ("farewell", "See you {time}, {name}!", "greeting"),
            ("occasion", "Happy {occasion}, {name}!", "social_response"),
            ("expressive-fragment", "Hmm, {reaction}, {name}!", "exclamation"),
            ("meta-fragment", "The wording '{word}' in {object}...", "meta_language"),
        ),
    }
    for category, rows in test_patterns.items():
        for name, template, subcategory in rows:
            if name in {"short-question", "short-command",
                        "social", "reaction", "discourse-marker",
                        "bare-answer"}:
                slots: tuple[tuple[str, tuple[str, ...]], ...] = ()
            else:
                slots = _slot_map(
                    subject=_SINGULAR_SUBJECTS,
                    object=_OBJECTS,
                    alternative=_OBJECTS,
                    past=_REGULAR_PAST,
                    verb=tuple(v[0] for v in _VERBS),
                    adjective=_ADJECTIVES,
                    amount=("four", "seventeen", "about fifty"),
                    unit=("meters", "kilograms", "degrees", "megabytes"),
                    place=_PLACES,
                    name=_PEOPLE,
                    time=("tomorrow", "after lunch", "next week", "at sunrise"),
                    response=("yes", "no", "maybe", "not yet"),
                    wh=("how", "where", "why", "whether"),
                    fragment=("possibly", "not today", "over by the entrance"),
                    exclamation=("wonderful", "unexpected", "fantastic"),
                    occasion=("birthday", "anniversary", "graduation", "holiday",
                              "new year", "launch day"),
                    reaction=("how unexpected", "what a surprise", "how wonderful",
                              "what a relief", "how curious"),
                    word=("calendar", "bicycle", "grammar", "comma", "weather",
                          "mathematics", "robot", "river", "tomorrow", "maybe"),
                    meaning=("a signal used for navigation", "a kind of plant",
                             "a unit of measurement", "a form of communication",
                             "a way to organize information", "a natural process"),
                )
            add("test", category, f"test-{name}", subcategory, template, slots,
                complete=name not in {"quoted-fragment", "discourse-marker",
                                      "bare-answer", "malformed"},
                difficulty="hard" if category != "OTHER" else "medium",
                tags=("new_structure", "known_vocabulary_new_structure", subcategory)
                + (("contraction",) if "contraction" in name else ()))

    # A fixed OOV inventory occurs only in test examples.
    for act, template, category in (
        ("ASSERTION", "{name} calibrated the {thing} near the tower.", "oov_familiar_structure"),
        ("QUESTION", "Did {name} calibrate the {thing} near the tower?", "oov_familiar_structure"),
        ("COMMAND", "Calibrate the {thing}, {name}.", "oov_familiar_structure"),
        ("OTHER", "{name}, perhaps the {thing}...", "oov_familiar_structure"),
    ):
        add("test", act, f"test-oov-{act.lower()}", "oov",
            template, _slot_map(name=_OOV_NAMES, thing=_OOV_THINGS),
            complete=act != "OTHER", difficulty="hard",
            tags=("oov", "unfamiliar_vocabulary", "familiar_structure",
                  "unfamiliar_vocabulary_familiar_structure"))
    for act, template in (
        ("ASSERTION", "The field log records {name} beside the {thing} at dawn."),
        ("QUESTION", "What evidence suggests {name} moved the {thing} at dawn?"),
        ("COMMAND", "Before leaving, place the {thing} beyond {place}, {name}."),
        ("OTHER", "{name}, perhaps the {thing} beside {place}..."),
    ):
        add("test", act, f"test-oov-new-structure-{act.lower()}", "oov",
            template, _slot_map(name=_OOV_NAMES, thing=_OOV_THINGS, place=_PLACES),
            complete=act != "OTHER", difficulty="hard",
            tags=("oov", "unfamiliar_vocabulary", "unfamiliar_structure",
                  "unfamiliar_vocabulary_unfamiliar_structure"))
    return tuple(recipes)


RECIPES = _recipes()


def _make_example(
    text: str,
    act: str,
    split: str,
    category: str,
    subcategory: str,
    source: str,
    *,
    complete: bool = True,
    difficulty: str = "medium",
    pair_id: str | None = None,
    tags: tuple[str, ...] = (),
    oov: bool = False,
) -> ActExample:
    lowered = text.casefold()
    if oov:
        domain = "invented"
    elif category in {"greeting", "social_response", "exclamation"}:
        domain = "social"
    else:
        domain_keywords = (
            ("technology", ("computer", "robot", "database", "network", "engine",
                            "printer", "satellite", "circuit", "server", "program")),
            ("science", ("experiment", "sample", "measurement", "data", "memory",
                         "kilograms", "megabytes", "degrees", "sensor")),
            ("nature", ("animal", "dog", "bird", "river", "forest", "garden",
                        "weather", "storm", "mountain", "ocean", "glacier")),
            ("transportation", ("train", "bus", "bicycle", "truck", "airport",
                                "vehicle", "harbor", "railway", "road", "ship")),
            ("education", ("school", "student", "class", "library", "teacher",
                           "book", "science fair", "classroom")),
            ("food", ("cookie", "tomato", "bread", "soup", "noodles", "bakery",
                      "wheat", "meal")),
            ("language", ("word", "phrase", "sentence", "spelling", "grammar",
                          "reply", "quotation")),
            ("space", ("moon", "planet", "lunar", "orbit", "space station",
                       "comet", "cosmic")),
        )
        domain = next(
            (
                label for label, terms in domain_keywords
                if any(term in lowered for term in terms)
            ),
            "general",
        )
    return ActExample(
        text=text,
        communicative_act=act,
        split=split,
        category=category,
        subcategory=subcategory,
        domain=domain,
        difficulty=difficulty,
        pair_id=pair_id,
        source=source,
        punctuation_present=bool(re.search(r"[.!?…]$", text)),
        syntactically_complete=complete,
        contains_oov=oov,
        contains_invented_words=oov,
        evaluation_groups=tags,
    )


def _candidate(recipe: _Recipe, rng: random.Random) -> ActExample:
    selected = {
        name: rng.choice(values)
        for name, values in recipe.slots
    }
    text = recipe.template.format(**selected)
    if text and text[0].islower():
        text = text[0].upper() + text[1:]
    return _make_example(
        text, recipe.act, recipe.split, recipe.category, recipe.key,
        f"seeded-template:{recipe.key}",
        complete=recipe.complete,
        difficulty=recipe.difficulty,
        tags=recipe.tags,
        oov=recipe.category == "oov",
    )


def _minimal_pairs(rng: random.Random) -> tuple[ActExample, ...]:
    pairs: list[ActExample] = []
    used_sentences: set[str] = set()
    attempts = 0
    while len(pairs) < 2000 and attempts < 100_000:
        pair_number = len(pairs) // 2
        attempts += 1
        subject = rng.choice(_SINGULAR_SUBJECTS)
        base, past, third = rng.choice(_VERBS)
        object_phrase = rng.choice(_OBJECTS)
        pattern = pair_number % 10
        pair_id = f"test-minimal-{pair_number:04d}"
        if pattern == 0:
            assertion = f"{subject} {past} {object_phrase}."
            question = f"Did {subject} {base} {object_phrase}?"
        elif pattern == 1:
            assertion = f"{subject} can {base} {object_phrase}."
            question = f"Can {subject} {base} {object_phrase}?"
        elif pattern == 2:
            assertion = f"{subject} {third} {object_phrase}."
            question = f"Does {subject} {base} {object_phrase}?"
        elif pattern == 3:
            assertion = f"{subject} will {base} {object_phrase}."
            question = f"Will {subject} {base} {object_phrase}?"
        elif pattern == 4:
            assertion = f"{subject} should {base} {object_phrase}."
            question = f"Should {subject} {base} {object_phrase}?"
        elif pattern == 5:
            assertion = f"{subject} might {base} {object_phrase}."
            question = f"Might {subject} {base} {object_phrase}?"
        elif pattern == 6:
            assertion = f"{subject} {third} {object_phrase}."
            question = f"{subject} {third} {object_phrase}?"
        elif pattern == 7:
            assertion = f"{subject} can {base} {object_phrase}."
            question = f"Can {subject} {base} {object_phrase}!"
        elif pattern == 8:
            assertion = f"{subject} {past} {object_phrase}."
            question = f"{subject} {past} {object_phrase}?"
        else:
            assertion = f"{subject} {past} {object_phrase}."
            question = f"Did {subject} {base} {object_phrase}..."
        if assertion.casefold() in used_sentences or question.casefold() in used_sentences:
            continue
        used_sentences.update((assertion.casefold(), question.casefold()))
        assertion = assertion[0].upper() + assertion[1:]
        question = question[0].upper() + question[1:]
        pair_tags = (
            "minimal_pair",
            "punctuation" if pattern in {6, 7, 8, 9} else "word_order",
            "new_lexical_combination",
        )
        pairs.append(_make_example(
            assertion, "ASSERTION", "test", "minimal_pair", "assertion_question",
            "paired-grammar-generator", pair_id=pair_id, tags=pair_tags,
        ))
        pairs.append(_make_example(
            question, "QUESTION", "test", "minimal_pair", "assertion_question",
            "paired-grammar-generator", pair_id=pair_id, tags=pair_tags,
        ))
    if len(pairs) != 2000:
        raise RuntimeError("could not generate 1,000 unique minimal pairs")
    return tuple(pairs)


def build_dataset(seed: int = SEED) -> tuple[ActExample, ...]:
    """Build a balanced deterministic corpus with template-separated splits."""
    rows: list[ActExample] = []
    seen: set[str] = set()
    pairs = _minimal_pairs(random.Random(seed + 10_000))
    for row in pairs:
        key = row.text.casefold()
        if key not in seen:
            rows.append(row)
            seen.add(key)

    non_pair_test = {
        "ASSERTION": SPLIT_SIZES["test"] - 1000,
        "QUESTION": SPLIT_SIZES["test"] - 1000,
        "COMMAND": SPLIT_SIZES["test"],
        "OTHER": SPLIT_SIZES["test"],
    }
    requested = {
        ("train", act): SPLIT_SIZES["train"] for act in ACTS
    } | {
        ("validation", act): SPLIT_SIZES["validation"] for act in ACTS
    } | {
        ("test", act): non_pair_test[act] for act in ACTS
    }
    recipes_by_group: dict[tuple[str, str], list[_Recipe]] = {}
    for recipe in RECIPES:
        recipes_by_group.setdefault((recipe.split, recipe.act), []).append(recipe)

    for (split, act), target in requested.items():
        pool = recipes_by_group[(split, act)]
        split_seed = {"train": 101, "validation": 202, "test": 303}[split]
        rng = random.Random(seed + split_seed + ACTS.index(act) * 10_000)
        active = list(pool)
        accepted_by_recipe = {recipe.key: 0 for recipe in pool}
        stalled_rounds = {recipe.key: 0 for recipe in pool}
        accepted = 0
        while accepted < target and active:
            quota = max(1, (target - accepted + len(active) - 1) // len(active))
            next_active: list[_Recipe] = []
            for recipe in active:
                goal = accepted_by_recipe[recipe.key] + quota
                generated_here = 0
                attempts = 0
                attempt_limit = max(300, quota * 40)
                while (
                    accepted < target
                    and accepted_by_recipe[recipe.key] < goal
                    and attempts < attempt_limit
                ):
                    attempts += 1
                    candidate = _candidate(recipe, rng)
                    key = candidate.text.casefold()
                    if key in seen:
                        continue
                    seen.add(key)
                    rows.append(candidate)
                    accepted_by_recipe[recipe.key] += 1
                    accepted += 1
                    generated_here += 1
                if generated_here:
                    stalled_rounds[recipe.key] = 0
                    next_active.append(recipe)
                else:
                    stalled_rounds[recipe.key] += 1
                    if stalled_rounds[recipe.key] < 2:
                        next_active.append(recipe)
            active = next_active
        if accepted != target:
            raise RuntimeError(
                f"could not generate {target} unique {split}/{act} rows; "
                f"generated {accepted}"
            )

    from eru.neural.vocabulary import Vocabulary

    train_vocabulary = Vocabulary.from_texts(
        tuple(row.text for row in rows if row.split == "train")
    )
    annotated_rows: list[ActExample] = []
    for row in rows:
        has_oov = bool(train_vocabulary.unknown_tokens(row.text))
        tags = list(row.evaluation_groups)
        if has_oov and "token_oov" not in tags:
            tags.append("token_oov")
        if has_oov and "known_vocabulary_new_structure" in tags:
            tags.remove("known_vocabulary_new_structure")
        if (
            not has_oov
            and "new_structure" in tags
            and "known_vocabulary_new_structure" not in tags
        ):
            tags.append("known_vocabulary_new_structure")
        annotated_rows.append(
            replace(
                row,
                contains_oov=has_oov,
                evaluation_groups=tuple(tags),
            )
        )
    return tuple(annotated_rows)


EXAMPLES = build_dataset()
SPLIT_EXAMPLES = {
    split: tuple(example for example in EXAMPLES if example.split == split)
    for split in ("train", "validation", "test")
}
ACT_INDEX = {act: index for index, act in enumerate(ACTS)}


def examples_for(split: str) -> tuple[ActExample, ...]:
    try:
        return SPLIT_EXAMPLES[split]
    except KeyError as error:
        raise ValueError(f"unknown data split: {split}") from error


def phase1_overlap() -> tuple[int, int]:
    """Return unique exact-string overlap with Phase 1 train and test examples."""
    from eru.neural.dataset import EXAMPLES as PHASE1_EXAMPLES

    phase1_texts = {example.english.casefold() for example in PHASE1_EXAMPLES}
    overlaps = {example.text.casefold() for example in EXAMPLES} & phase1_texts
    test_texts = {example.text.casefold() for example in examples_for("test")}
    test_overlap = test_texts & phase1_texts
    return len(overlaps), len(test_overlap)
