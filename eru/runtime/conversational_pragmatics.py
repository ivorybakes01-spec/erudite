"""Curated conversational-expression inventory and conservative pragmatics lookup.

This module recognizes reviewed surface expressions and returns candidate
communicative meanings. It does not infer speaker emotion, truth, or facts.
CBit strings are proposed communicative propositions, not automatically
asserted world knowledge.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import re
from typing import Iterable


class Resolution(str, Enum):
    RESOLVED = "RESOLVED"
    AMBIGUOUS = "AMBIGUOUS"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class Meaning:
    function: str
    cbit: str
    required_context: frozenset[str] = frozenset()
    tone: str = "UNSPECIFIED"
    note: str = ""


@dataclass(frozen=True)
class Expression:
    expression_id: str
    category: str
    variants: tuple[str, ...]
    meanings: tuple[Meaning, ...]
    note: str = ""

    def __post_init__(self) -> None:
        if not self.expression_id or not self.variants or not self.meanings:
            raise ValueError("expression requires an ID, variants, and meanings")
        for meaning in self.meanings:
            if not _looks_like_cbit(meaning.cbit):
                raise ValueError(f"invalid proposed CBit shape: {meaning.cbit}")


@dataclass(frozen=True)
class UtteranceSegment:
    text: str
    start_token: int
    end_token: int
    interpretation: Interpretation


@dataclass(frozen=True)
class UtteranceInterpretation:
    source_text: str
    segments: tuple[UtteranceSegment, ...]

    @property
    def fully_resolved(self) -> bool:
        return bool(self.segments) and all(
            segment.interpretation.resolution is Resolution.RESOLVED
            for segment in self.segments
        )


@dataclass(frozen=True)
class Interpretation:
    source_text: str
    normalized_text: str
    resolution: Resolution
    candidates: tuple[Meaning, ...]
    expression_ids: tuple[str, ...]
    reason: str


def _normalize(text: str) -> str:
    text = text.casefold().strip()
    text = re.sub(r"[^\w']+", " ", text)
    return " ".join(text.split())


def _looks_like_cbit(value: str) -> bool:
    if not (value.startswith("(") and value.endswith(")")):
        return False
    parts = value[1:-1].split()
    return len(parts) >= 3 and all(part.strip() for part in parts)


def _m(function: str, cbit: str, *context: str, tone: str = "UNSPECIFIED", note: str = "") -> Meaning:
    return Meaning(function, cbit, frozenset(context), tone, note)


# The inventory is intentionally hand-authored. Variants are surface forms;
# meanings are communicative functions. No entry claims universal usage.
EXPRESSIONS: tuple[Expression, ...] = (
    Expression("G001", "greeting", ("hello", "hi", "hey", "hiya", "heya", "yo", "sup", "s'up", "good morning", "morning", "good afternoon", "good evening", "howdy"), (_m("GREETING", "(SPEAKER GREET ADDRESSEE)", tone="FRIENDLY"),)),
    Expression("G002", "greeting", ("how are you", "how are you doing", "how you doing", "how're you doing", "how's it going", "hows it going", "how's things", "how are things", "you good", "u good"), (
        _m("SOCIAL_GREETING", "(SPEAKER GREET ADDRESSEE)", "conversation_opening", tone="FRIENDLY"),
        _m("WELLBEING_QUESTION", "(SPEAKER ASK_WELLBEING ADDRESSEE)", "wellbeing_check", tone="NEUTRAL"),
    )),
    Expression("G003", "greeting", ("long time no see", "been a while", "it's been a minute", "its been a minute"), (_m("ACKNOWLEDGE_ABSENCE", "(SPEAKER ACKNOWLEDGE_PRIOR_ABSENCE ADDRESSEE)", tone="FRIENDLY"),)),
    Expression("G004", "greeting", ("look who it is", "well well well", "well well well look who we have here", "look what the cat dragged in", "look what the cat dragged in!"), (_m("PLAYFUL_RECOGNITION", "(SPEAKER PLAYFULLY_ACKNOWLEDGE_ARRIVAL ADDRESSEE)", tone="PLAYFUL"),)),
    Expression("G005", "greeting", ("welcome back", "there you are", "good to see you", "nice to see you"), (_m("WELCOME_OR_RECOGNITION", "(SPEAKER WELCOME ADDRESSEE)", tone="FRIENDLY"),)),
    Expression("G006", "greeting", ("what's up", "whats up", "what's good", "whats good", "wsg"), (
        _m("INFORMAL_GREETING", "(SPEAKER GREET ADDRESSEE)", "conversation_opening", tone="FRIENDLY"),
        _m("ASK_CURRENT_STATUS", "(SPEAKER ASK_CURRENT_STATUS ADDRESSEE)", "status_question"),
    )),
    Expression("S001", "slang", ("nah", "na", "nope", "naw"), (
        _m("NEGATIVE_ANSWER", "(SPEAKER ANSWER_NO CURRENT_QUESTION)", "yes_no_question"),
        _m("REJECT_SUGGESTION", "(SPEAKER REJECT CURRENT_SUGGESTION)", "suggestion_context"),
        _m("PLAYFUL_DISAGREEMENT", "(SPEAKER DISAGREE ADDRESSEE)", "banter_context", tone="PLAYFUL"),
    )),
    Expression("S002", "slang", ("yeah", "yea", "yep", "yup", "ye", "yeh"), (
        _m("AFFIRMATIVE_ANSWER", "(SPEAKER ANSWER_YES CURRENT_QUESTION)", "yes_no_question"),
        _m("AGREEMENT", "(SPEAKER AGREE ADDRESSEE)", "proposal_or_claim"),
        _m("ACKNOWLEDGMENT", "(SPEAKER ACKNOWLEDGE CURRENT_UTTERANCE)", "conversation_context"),
    )),
    Expression("S003", "slang", ("fr", "for real", "deadass", "ong"), (_m("EMPHATIC_SINCERITY", "(SPEAKER EMPHASIZE_SINCERITY CURRENT_UTTERANCE)", tone="EMPHATIC", note="Slang usage varies by community and context."),)),
    Expression("S004", "slang", ("ngl", "not gonna lie", "to be honest", "tbh"), (_m("SINCERITY_MARKER", "(SPEAKER MARK_SINCERITY CURRENT_UTTERANCE)"),)),
    Expression("S005", "slang", ("idk", "i dunno", "dunno", "don't know", "dont know"), (_m("EXPRESS_UNCERTAINTY", "(SPEAKER STATE_NOT_KNOWING CURRENT_TOPIC)"),)),
    Expression("S006", "slang", ("wdym", "what do you mean", "what d you mean", "what'd you mean"), (_m("REQUEST_CLARIFICATION", "(SPEAKER REQUEST_CLARIFICATION CURRENT_UTTERANCE)"),)),
    Expression("S007", "slang", ("bet", "aight bet", "say less"), (
        _m("AGREEMENT", "(SPEAKER AGREE ADDRESSEE)", "proposal_or_plan"),
        _m("ACKNOWLEDGMENT", "(SPEAKER ACKNOWLEDGE CURRENT_UTTERANCE)", "instruction_or_information"),
    )),
    Expression("S008", "slang", ("aight", "ight", "alright", "all right", "k", "kk"), (
        _m("ACKNOWLEDGMENT", "(SPEAKER ACKNOWLEDGE CURRENT_UTTERANCE)", "information_context"),
        _m("AGREEMENT", "(SPEAKER AGREE ADDRESSEE)", "proposal_context"),
    )),
    Expression("S009", "slang", ("bro", "bruh", "dude", "man"), (
        _m("INFORMAL_ADDRESS", "(SPEAKER ADDRESS ADDRESSEE FOURTH=STYLE:INFORMAL)", "direct_address"),
        _m("REACTION_OF_DISBELIEF", "(SPEAKER EXPRESS_DISBELIEF CURRENT_SITUATION)", "surprising_event", tone="EMPHATIC"),
        _m("FRUSTRATION_REACTION", "(SPEAKER EXPRESS_FRUSTRATION CURRENT_SITUATION)", "frustrating_event", tone="FRUSTRATED"),
    )),
    Expression("S010", "slang", ("lmao", "lol", "lmfao", "rofl"), (
        _m("AMUSEMENT_MARKER", "(SPEAKER SIGNAL_AMUSEMENT CURRENT_UTTERANCE)", "humorous_context", tone="PLAYFUL"),
        _m("SOFTENER", "(SPEAKER SOFTEN_UTTERANCE CURRENT_UTTERANCE)", "face_sensitive_context", note="Can be a pragmatic softener rather than literal laughter."),
    )),
    Expression("S011", "slang", ("rn", "right now", "atm", "at the moment"), (_m("TIME_REFERENCE_NOW", "(SPEAKER REFER_TO_TIME NOW)"),)),
    Expression("S012", "slang", ("bc", "cuz", "cause", "cos", "because"), (_m("CAUSE_CONNECTIVE", "(FOLLOWING_CLAUSE CAUSES CURRENT_CLAUSE)", note="In a construction such as main clause + because + cause clause."),)),
    Expression("S013", "slang", ("imo", "imho", "in my opinion"), (_m("MARK_OPINION", "(SPEAKER PRESENT_OPINION CURRENT_PROPOSITION)"),)),
    Expression("S014", "slang", ("lowkey", "kinda", "sorta", "kind of", "sort of"), (_m("HEDGE_OR_DOWNTONER", "(SPEAKER QUALIFY_UTTERANCE CURRENT_UTTERANCE)", note="Strength and function depend on scope and context."),)),
    Expression("S015", "slang", ("highkey", "literally", "actually"), (_m("EMPHASIS_OR_CORRECTION", "(SPEAKER EMPHASIZE_UTTERANCE CURRENT_UTTERANCE)", note="These forms are polysemous; literal interpretation is not assumed."),)),
    Expression("S016", "slang", ("goated", "the goat", "that's fire", "thats fire", "fire", "peak"), (_m("POSITIVE_EVALUATION", "(SPEAKER EVALUATE_POSITIVELY CURRENT_TOPIC)", tone="APPRECIATIVE", note="Evaluative target must be recovered from context."),)),
    Expression("S017", "slang", ("mid", "cringe", "sus", "sketchy"), (_m("NEGATIVE_OR_SUSPICIOUS_EVALUATION", "(SPEAKER EVALUATE_NEGATIVELY CURRENT_TOPIC)", note="Specific evaluation must be resolved from context."),)),
    Expression("S018", "slang", ("my bad", "mb", "that's on me", "thats on me"), (_m("ADMIT_FAULT", "(SPEAKER ACKNOWLEDGE_RESPONSIBILITY CURRENT_MISTAKE)"),)),
    Expression("S019", "slang", ("gg", "good game", "wp", "well played"), (_m("SPORTSMANLIKE_ACKNOWLEDGMENT", "(SPEAKER ACKNOWLEDGE_PERFORMANCE ADDRESSEE)", tone="FRIENDLY"),)),
    Expression("S020", "slang", ("gl", "good luck", "glhf", "good luck have fun"), (_m("WISH_GOOD_FORTUNE", "(SPEAKER WISH_GOOD_FORTUNE ADDRESSEE)", tone="SUPPORTIVE"),)),
    Expression("R001", "reaction", ("huh", "huh?", "eh"), (
        _m("REQUEST_CLARIFICATION", "(SPEAKER REQUEST_CLARIFICATION CURRENT_UTTERANCE)", "unclear_information"),
        _m("EXPRESS_SURPRISE", "(SPEAKER EXPRESS_SURPRISE CURRENT_SITUATION)", "unexpected_information"),
    )),
    Expression("R002", "reaction", ("what", "what?", "what the", "what the heck", "what on earth"), (
        _m("REQUEST_CLARIFICATION", "(SPEAKER REQUEST_CLARIFICATION CURRENT_UTTERANCE)", "unclear_information"),
        _m("EXPRESS_SURPRISE", "(SPEAKER EXPRESS_SURPRISE CURRENT_SITUATION)", "unexpected_information"),
        _m("CHALLENGE_CLAIM", "(SPEAKER CHALLENGE CURRENT_CLAIM)", "implausible_claim"),
    )),
    Expression("R003", "reaction", ("how", "how?", "how though"), (
        _m("REQUEST_METHOD", "(SPEAKER REQUEST_METHOD CURRENT_ACTION)", "method_question"),
        _m("REQUEST_EXPLANATION", "(SPEAKER REQUEST_EXPLANATION CURRENT_CLAIM)", "explanation_question"),
        _m("EXPRESS_DISBELIEF", "(SPEAKER EXPRESS_DISBELIEF CURRENT_CLAIM)", "surprising_claim", tone="EMPHATIC"),
    )),
    Expression("R004", "reaction", ("oh", "oh.", "ohh", "ohhh", "ooh"), (
        _m("ACKNOWLEDGMENT", "(SPEAKER ACKNOWLEDGE CURRENT_UTTERANCE)", "ordinary_acknowledgment"),
        _m("REALIZATION", "(SPEAKER INDICATE_REALIZATION CURRENT_TOPIC)", "new_understanding"),
        _m("DISAPPOINTMENT", "(SPEAKER EXPRESS_DISAPPOINTMENT CURRENT_SITUATION)", "disappointing_news"),
    )),
    Expression("R005", "reaction", ("no way", "no way!", "you're kidding", "youre kidding", "seriously", "seriously?"), (
        _m("EXPRESS_DISBELIEF", "(SPEAKER EXPRESS_DISBELIEF CURRENT_CLAIM)", "surprising_claim"),
        _m("REQUEST_CONFIRMATION", "(SPEAKER REQUEST_CONFIRMATION CURRENT_CLAIM)", "uncertain_claim"),
        _m("EXCITEMENT", "(SPEAKER EXPRESS_EXCITEMENT CURRENT_NEWS)", "positive_surprise", tone="EXCITED"),
    )),
    Expression("R006", "reaction", ("yikes", "oof", "ouch"), (_m("NEGATIVE_REACTION", "(SPEAKER REACT_NEGATIVELY CURRENT_SITUATION)"),)),
    Expression("R007", "reaction", ("damn", "dang", "sheesh", "jeez"), (_m("EMPHATIC_REACTION", "(SPEAKER EXPRESS_SURPRISE CURRENT_SITUATION)", note="May express several attitudes; do not infer a precise emotion without context."),)),
    Expression("R008", "reaction", ("interesting", "hmm", "hmmm", "hmmmm"), (
        _m("SIGNAL_CONSIDERATION", "(SPEAKER INDICATE_CONSIDERATION CURRENT_TOPIC)", "thinking_context"),
        _m("EXPRESS_SKEPTICISM", "(SPEAKER EXPRESS_SKEPTICISM CURRENT_CLAIM)", "doubt_context"),
        _m("POLITE_ACKNOWLEDGMENT", "(SPEAKER ACKNOWLEDGE CURRENT_UTTERANCE)", "polite_context"),
    )),
    Expression("R009", "reaction", ("fair enough", "fair", "that's fair", "thats fair"), (_m("ACKNOWLEDGE_VALID_POINT", "(SPEAKER ACKNOWLEDGE_VALIDITY CURRENT_CLAIM)"),)),
    Expression("R010", "reaction", ("for real?", "fr?", "is that so", "really?"), (_m("REQUEST_CONFIRMATION", "(SPEAKER REQUEST_CONFIRMATION CURRENT_CLAIM)"),)),
    Expression("I001", "idiom", ("spill the beans", "let the cat out of the bag"), (_m("REQUEST_DISCLOSURE", "(SPEAKER REQUEST_DISCLOSURE INFORMATION)", note="The idiom requests revealing previously withheld information."),)),
    Expression("I002", "idiom", ("piece of cake", "easy as pie", "a walk in the park"), (_m("EVALUATE_EASE", "(SPEAKER EVALUATE_EASE CURRENT_TASK)"),)),
    Expression("I003", "idiom", ("break a leg", "knock em dead", "knock 'em dead"), (_m("WISH_SUCCESS", "(SPEAKER WISH_SUCCESS ADDRESSEE)", tone="SUPPORTIVE"),)),
    Expression("I004", "idiom", ("under the weather", "feeling blue"), (_m("REPORT_STATE", "(SPEAKER REPORT_PERSONAL_STATE CURRENT_STATE)", note="The exact state requires context; phrase-level mapping does not diagnose."),)),
    Expression("I005", "idiom", ("hit the books", "crack open a book"), (_m("STUDY", "(SPEAKER STUDY CURRENT_SUBJECT)", note="The subject of study must be resolved from context."),)),
    Expression("I006", "idiom", ("pulling my leg", "you're pulling my leg", "youre pulling my leg"), (_m("ACCUSE_JOKING", "(SPEAKER ACCUSE_JOKING ADDRESSEE)", tone="PLAYFUL"),)),
    Expression("I007", "idiom", ("on the same page", "same page"), (_m("CLAIM_SHARED_UNDERSTANDING", "(SPEAKER CLAIM_SHARED_UNDERSTANDING ADDRESSEE)"),)),
    Expression("I008", "idiom", ("call it a day", "wrap it up"), (_m("SUGGEST_STOPPING", "(SPEAKER SUGGEST_ENDING CURRENT_ACTIVITY)"),)),
    Expression("I009", "idiom", ("cut to the chase", "get to the point"), (_m("REQUEST_CONCISION", "(SPEAKER REQUEST_CONCISION ADDRESSEE)"),)),
    Expression("I010", "idiom", ("back to square one", "back at square one"), (_m("REPORT_RESET", "(SPEAKER REPORT_RETURN_TO_INITIAL_STATE CURRENT_TASK)"),)),
    Expression("C001", "conversation_control", ("go on", "continue", "keep going", "carry on"), (_m("REQUEST_CONTINUATION", "(SPEAKER REQUEST_CONTINUATION ADDRESSEE)"),)),
    Expression("C002", "conversation_control", ("hold on", "hang on", "wait a sec", "wait a second", "one sec", "one second", "gimme a sec", "give me a second"), (_m("REQUEST_WAIT", "(SPEAKER REQUEST_WAIT ADDRESSEE)"),)),
    Expression("C003", "conversation_control", ("hear me out", "listen", "listen to this"), (_m("REQUEST_ATTENTION", "(SPEAKER REQUEST_ATTENTION ADDRESSEE)"),)),
    Expression("C004", "conversation_control", ("never mind", "nevermind", "nvm", "forget it"), (_m("WITHDRAW_OR_CANCEL", "(SPEAKER WITHDRAW_CURRENT_REQUEST CURRENT_TOPIC)", note="May cancel a request or dismiss a topic; scope needs context."),)),
    Expression("C005", "conversation_control", ("anyway", "anyways", "moving on"), (_m("SHIFT_TOPIC", "(SPEAKER SHIFT_CONVERSATION_TOPIC CURRENT_TOPIC)"),)),
    Expression("C006", "conversation_control", ("what i mean is", "i mean", "to clarify", "in other words"), (_m("CLARIFY_PRIOR_UTTERANCE", "(SPEAKER CLARIFY CURRENT_UTTERANCE)"),)),
    Expression("C007", "conversation_control", ("you know what i mean", "know what i mean", "make sense", "does that make sense"), (_m("REQUEST_UNDERSTANDING_CHECK", "(SPEAKER REQUEST_UNDERSTANDING_CHECK ADDRESSEE)"),)),
    Expression("C008", "conversation_control", ("my point is", "the point is", "bottom line"), (_m("EMPHASIZE_MAIN_POINT", "(SPEAKER EMPHASIZE_MAIN_POINT CURRENT_TOPIC)"),)),
    Expression("C009", "conversation_control", ("so yeah", "and yeah", "that's it", "thats it"), (_m("SIGNAL_COMPLETION", "(SPEAKER SIGNAL_UTTERANCE_COMPLETION CURRENT_UTTERANCE)"),)),
    Expression("C010", "conversation_control", ("to be fair", "fair to say", "granted"), (_m("QUALIFY_ARGUMENT", "(SPEAKER QUALIFY CURRENT_CLAIM)"),)),
    Expression("P001", "politeness", ("please", "if you don't mind", "if you dont mind", "could you", "would you"), (_m("POLITE_REQUEST_MARKER", "(SPEAKER MAKE_POLITE_REQUEST ADDRESSEE)", note="Full request content comes from the surrounding clause."),)),
    Expression("P002", "politeness", ("thanks", "thank you", "ty", "thx", "cheers"), (_m("EXPRESS_GRATITUDE", "(SPEAKER THANK ADDRESSEE)", tone="APPRECIATIVE"),)),
    Expression("P003", "politeness", ("no worries", "you're good", "youre good", "all good", "it's okay", "its okay"), (_m("REASSURE_OR_ACCEPT", "(SPEAKER REASSURE ADDRESSEE)", note="May reassure, accept an apology, or indicate no problem."),)),
    Expression("P004", "politeness", ("sorry", "my apologies", "i apologize", "apologies"), (_m("APOLOGIZE", "(SPEAKER APOLOGIZE ADDRESSEE)"),)),
    Expression("P005", "politeness", ("excuse me", "pardon me", "sorry?"), (_m("REQUEST_ATTENTION_OR_REPEAT", "(SPEAKER REQUEST_ATTENTION ADDRESSEE)", note="Can also request repetition or mark an interruption."),)),
    Expression("P006", "politeness", ("you're welcome", "youre welcome", "no problem", "anytime"), (_m("RESPOND_TO_GRATITUDE", "(SPEAKER RESPOND_TO_THANKS ADDRESSEE)"),)),
    Expression("P007", "politeness", ("good point", "well said", "exactly", "true that"), (_m("AGREE_OR_VALIDATE", "(SPEAKER VALIDATE CURRENT_CLAIM)"),)),
    Expression("P008", "politeness", ("congrats", "congratulations", "nice one", "well done"), (_m("CONGRATULATE", "(SPEAKER CONGRATULATE ADDRESSEE)", tone="SUPPORTIVE"),)),
    Expression("P009", "politeness", ("take care", "see ya", "see you", "later", "peace out", "bye", "goodbye"), (_m("FAREWELL", "(SPEAKER SAY_FAREWELL ADDRESSEE)"),)),
    Expression("P010", "politeness", ("you got this", "rooting for you"), (_m("ENCOURAGE", "(SPEAKER ENCOURAGE ADDRESSEE)", tone="SUPPORTIVE"),)),
)


class ConversationalPragmatics:
    """Exact reviewed-expression lookup with explicit context-gated ambiguity."""

    def __init__(self, expressions: Iterable[Expression] = EXPRESSIONS):
        self.expressions = tuple(expressions)
        index: dict[str, list[Expression]] = {}
        for expression in self.expressions:
            for variant in expression.variants:
                key = _normalize(variant)
                bucket = index.setdefault(key, [])
                # Different surface spellings can normalize to the same key
                # (for example "how" and "how?"). Index each catalogue
                # record once per normalized key so its readings are not
                # duplicated and falsely treated as ambiguity.
                if not any(
                    existing.expression_id == expression.expression_id
                    for existing in bucket
                ):
                    bucket.append(expression)
        self._index = {key: tuple(value) for key, value in index.items()}

    def interpret(self, text: str, *, context_tags: Iterable[str] = ()) -> Interpretation:
        if not isinstance(text, str) or not text.strip():
            raise ValueError("text must be a non-empty string")
        normalized = _normalize(text)
        entries = self._index.get(normalized, ())
        if not entries:
            return Interpretation(text, normalized, Resolution.UNKNOWN, (), (), "No reviewed exact expression match.")
        tags = frozenset(tag.strip().casefold() for tag in context_tags if tag.strip())
        candidates: list[Meaning] = []
        for entry in entries:
            for meaning in entry.meanings:
                if not meaning.required_context or meaning.required_context.issubset(tags):
                    candidates.append(meaning)
        # If context was supplied but matched no gated reading, retain all
        # alternatives rather than selecting the most convenient one.
        if not candidates:
            candidates = [meaning for entry in entries for meaning in entry.meanings]
            return Interpretation(text, normalized, Resolution.AMBIGUOUS, tuple(candidates),
                                  tuple(entry.expression_id for entry in entries),
                                  "Supplied context did not distinguish the reviewed readings.")
        resolution = Resolution.RESOLVED if len(candidates) == 1 else Resolution.AMBIGUOUS
        reason = ("One reviewed reading is available." if resolution is Resolution.RESOLVED
                  else "Multiple readings remain; context does not justify choosing one.")
        return Interpretation(text, normalized, resolution, tuple(candidates),
                              tuple(entry.expression_id for entry in entries), reason)

    def interpret_utterance(
        self,
        text: str,
        *,
        context_tags: Iterable[str] = (),
        known_vocatives: Iterable[str] = (),
    ) -> UtteranceInterpretation:
        """Segment a short utterance using longest reviewed phrase matches.

        Unmatched words are retained as UNKNOWN spans. This is a conservative
        phrase segmenter, not a general tokenizer or syntactic parser.
        """
        if not isinstance(text, str) or not text.strip():
            raise ValueError("text must be a non-empty string")
        raw_tokens = text.split()
        normalized_tokens = [_normalize(token) for token in raw_tokens]
        vocative_keys = {_normalize(name) for name in known_vocatives if _normalize(name)}
        max_phrase = max(
            (len(key.split()) for key in self._index),
            default=1,
        )
        segments: list[UtteranceSegment] = []
        index = 0
        while index < len(raw_tokens):
            if not normalized_tokens[index]:
                raw = raw_tokens[index]
                interpretation = Interpretation(
                    raw, "", Resolution.UNKNOWN, (), (),
                    "Token contains no recognized lexical content.",
                )
                segments.append(UtteranceSegment(raw, index, index + 1, interpretation))
                index += 1
                continue

            match_length = 0
            limit = min(max_phrase, len(raw_tokens) - index)
            for length in range(limit, 0, -1):
                candidate_tokens = normalized_tokens[index:index + length]
                if any(not token for token in candidate_tokens):
                    continue
                candidate = " ".join(candidate_tokens)
                if candidate in self._index:
                    match_length = length
                    break

            if match_length:
                raw = " ".join(raw_tokens[index:index + match_length])
                interpretation = self.interpret(raw, context_tags=context_tags)
                segments.append(
                    UtteranceSegment(raw, index, index + match_length, interpretation)
                )
                index += match_length
                continue

            if normalized_tokens[index] in vocative_keys:
                raw = raw_tokens[index]
                meaning = Meaning(
                    "VOCATIVE_ADDRESS",
                    "(SPEAKER ADDRESS ADDRESSEE)",
                    note="The addressee identity was supplied by conversation context.",
                )
                interpretation = Interpretation(
                    raw, normalized_tokens[index], Resolution.RESOLVED,
                    (meaning,), (), "Matched a caller-supplied known vocative.",
                )
                segments.append(UtteranceSegment(raw, index, index + 1, interpretation))
                index += 1
                continue

            end = index + 1
            while end < len(raw_tokens):
                if not normalized_tokens[end]:
                    end += 1
                    continue
                if normalized_tokens[end] in vocative_keys:
                    break
                found = False
                upper = min(max_phrase, len(raw_tokens) - end)
                for length in range(1, upper + 1):
                    candidate_tokens = normalized_tokens[end:end + length]
                    if all(candidate_tokens) and " ".join(candidate_tokens) in self._index:
                        found = True
                        break
                if found:
                    break
                end += 1
            raw = " ".join(raw_tokens[index:end])
            normalized = " ".join(token for token in normalized_tokens[index:end] if token)
            interpretation = Interpretation(
                raw, normalized, Resolution.UNKNOWN, (), (),
                "No reviewed phrase match; source span preserved for later interpretation.",
            )
            segments.append(UtteranceSegment(raw, index, end, interpretation))
            index = end

        return UtteranceInterpretation(text, tuple(segments))

    def categories(self) -> tuple[str, ...]:
        return tuple(sorted({entry.category for entry in self.expressions}))


def inventory_summary() -> dict[str, int]:
    counts: dict[str, int] = {}
    for entry in EXPRESSIONS:
        counts[entry.category] = counts.get(entry.category, 0) + len(entry.variants)
    return counts
