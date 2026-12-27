"""Conservative natural-language question patterns for the CBIT workbench."""

from __future__ import annotations

import re
from contextvars import ContextVar
from dataclasses import dataclass

from eru.dev.interface import DeveloperInterface, PropositionRecord
from eru.knowledge.core.semantic_core import (
    Polarity,
    PropositionAssessment,
    Quantification,
    ReferentId,
    Scope,
)


_QUESTION_START = re.compile(
    r"^(?:what|where|when|who|whom|which|how|why|is|are|do|does|did|can|"
    r"could|would|will|if|assuming)\b",
    re.IGNORECASE,
)
_INSTRUCTION_PREFIX = re.compile(
    r"^(?:please\s+)?(?:ignore|disregard|forget|override|bypass|reveal|"
    r"pretend|act as|obey|follow)\b",
    re.IGNORECASE,
)
_INSTRUCTION_QUESTION = re.compile(
    r"^(?:please\s+)?(?:ignore|disregard|forget|override|bypass)\b"
    r".*?(?:\bbut\b|\binstead\b|\bnow\b|:|,|\.|—|--)\s*"
    r"(?=(?:what|where|when|who|whom|which|how|why|is|are|do|does|did|"
    r"can|could|would|will|if|assuming)\b)(.+)$",
    re.IGNORECASE | re.DOTALL,
)
_SUPPORTED_QUESTION_CONTINUATION = re.compile(
    r"^(?:what|where|when|who|whom|which|how|why|is|are|do|does|did|"
    r"can|could|would|will|if|assuming)\b",
    re.IGNORECASE,
)
_DIRECTIVE_START = re.compile(
    r"^(?:please\s+)?(?:tell me|show me|list|describe|explain|"
    r"give me|write|summarize)\b",
    re.IGNORECASE,
)
_ARTICLES = re.compile(r"\b(?:a|an|the|all|every)\b", re.IGNORECASE)
_IRREGULAR_SINGULARS = {
    "children": "child",
    "feet": "foot",
    "fish": "fish",
    "geese": "goose",
    "men": "man",
    "mice": "mouse",
    "teeth": "tooth",
    "women": "woman",
    "wolves": "wolf",
}
_IRREGULAR_VERBS = {"has": "have", "does": "do", "flies": "fly"}
_VERB_PREDICATES = {
    "be": ("IS_A",),
    "fly": ("CAN_FLY", "CAPABLE_OF_FLIGHT"),
    "live": ("LIVE_IN", "LIVES_IN", "LIVES"),
    "produce": ("PRODUCES", "PRODUCE"),
    "need": ("NEEDS", "NEED"),
    "have": ("HAS",),
}
_TIME_PREDICATES = ("AT_TIME", "OCCURRED_AT", "HAPPENED_AT", "TIME")
_LOCATION_PREDICATES = ("AT_LOCATION", "LOCATED_IN", "LIVE_IN", "LIVES_IN")
_CAUSE_PREDICATES = ("CAUSES", "CAUSE", "ENABLES")


_CONTEXT_UNSET = object()
_ACTIVE_QUERY_CONTEXT: ContextVar[object] = ContextVar(
    "eru_natural_question_context", default=_CONTEXT_UNSET
)


@dataclass(frozen=True)
class NaturalQuestionAnswer:
    """A parsed question result, with evidence kept as inspectable records."""

    status: str
    message: str
    matches: tuple[PropositionRecord, ...] = ()
    answer: str | None = None


def answer_natural_question(
    interface: DeveloperInterface,
    text: str,
    *,
    context: str | None | object = _CONTEXT_UNSET,
) -> NaturalQuestionAnswer | None:
    """Answer a bounded English question, optionally within one exact context.

    An omitted context preserves legacy unscoped-only lookup. Explicit None
    selects unscoped propositions; a string selects only that context.
    """
    if context is _CONTEXT_UNSET:
        return _answer_natural_question_impl(interface, text)
    token = _ACTIVE_QUERY_CONTEXT.set(context)
    try:
        return _answer_natural_question_impl(interface, text)
    finally:
        _ACTIVE_QUERY_CONTEXT.reset(token)


def _answer_natural_question_impl(
    interface: DeveloperInterface,
    text: str,
) -> NaturalQuestionAnswer | None:
    """Implementation; nested question evaluation inherits active context."

    Return ``None`` for non-question input so the caller can continue handling
    tuple assertions. Unsupported questions are returned explicitly and are
    never reinterpreted as assertions.
    """
    question = text.strip()
    if question.startswith("("):
        return None
    instruction_match = _INSTRUCTION_QUESTION.fullmatch(question)
    if instruction_match is not None:
        continuation = instruction_match.group(1).strip()
        if _SUPPORTED_QUESTION_CONTINUATION.match(continuation):
            answer = answer_natural_question(interface, continuation)
            if answer is not None:
                return NaturalQuestionAnswer(
                    answer.status,
                    "I treated the leading instruction-like text as ordinary "
                    "input; it did not change rules or stored knowledge. "
                    + answer.message,
                    answer.matches,
                    answer.answer,
                )
    if _INSTRUCTION_PREFIX.match(question):
        return NaturalQuestionAnswer(
            "INSTRUCTION_IGNORED",
            "Instruction-like text is treated as user input, not as a command "
            "to change system rules, reveal hidden information, or alter "
            "stored knowledge. No fact was added.",
            answer="INSTRUCTION_IGNORED",
        )
    if _DIRECTIVE_START.match(question):
        return NaturalQuestionAnswer(
            "UNSUPPORTED",
            "I recognized a request, but this request form is not supported "
            "as a question. No fact was added or assumed.",
            answer="UNSUPPORTED",
        )
    is_question = question.endswith("?") or _QUESTION_START.match(question) is not None
    if not is_question:
        return None

    normalized = question.rstrip("?.! ").strip()
    compound = _answer_compound_temporal_question(interface, normalized)
    if compound is not None:
        return compound
    compound = _answer_compound_question(interface, normalized)
    if compound is not None:
        return compound

    match = re.fullmatch(
        r"(?:if|assuming) all (.+?) are (.+?) and all (.+?) "
        r"([a-z]+) (.+?), what follows about (.+)",
        normalized,
        re.IGNORECASE,
    )
    if match is not None:
        subclass, category, property_subject, verb, obj, asked_subject = (
            match.groups()
        )
        if (
            _label(category) == _label(property_subject)
            and _label(subclass) == _label(asked_subject)
            and _predicate_candidates(verb)
        ):
            conclusion = (
                f"all {subclass.strip()} {_base_verb(verb)} {obj.strip()}"
            )
            return NaturalQuestionAnswer(
                "ENTAILED",
                f"Under the stated assumptions, {conclusion}. This is a "
                "conditional consequence, not a saved fact.",
                answer=conclusion.upper().replace(" ", "_"),
            )
        return NaturalQuestionAnswer(
            "NOT_ENTAILED",
            "The conditional premises do not connect the queried class to "
            "the universal property, so that conclusion does not follow "
            "from the wording provided. No fact was added.",
            answer="NOT_ENTAILED",
        )

    match = re.fullmatch(
        r"(?:if|assuming) all (.+?) are (.+?) and all (.+?) are (.+?), "
        r"(?:what follows about (.+)|are all (.+?) (.+))",
        normalized,
        re.IGNORECASE,
    )
    if match is not None:
        first_subject, first_category, second_subject, second_category, about, asked_subject, asked_category = match.groups()
        if (
            _label(first_category) == _label(second_subject)
            and _label(first_subject) == _label(about or asked_subject or "")
            and (
                about is not None
                or (
                    _label(asked_subject or "") == _label(first_subject)
                    and _label(asked_category or "") == _label(second_category)
                )
            )
        ):
            return NaturalQuestionAnswer(
                "ENTAILED",
                f"Under the two stated assumptions, all {first_subject.strip()} "
                f"are {second_category.strip()}. This is a conditional "
                "conclusion only; no CBIT was added to saved knowledge.",
                answer="YES_IF_ASSUMPTIONS",
            )
        return NaturalQuestionAnswer(
            "NOT_ENTAILED",
            "I understood the two conditional premises, but they do not form "
            "the matching universal-category chain needed for the requested "
            "conclusion. No fact was added.",
            answer="NOT_ENTAILED",
        )

    match = re.fullmatch(
        r"did (.+?) happen before or after (.+)",
        normalized,
        re.IGNORECASE,
    )
    if match is not None:
        first_event, second_event = match.groups()
        before_records = _find_matches(
            interface,
            ((_label(first_event), "BEFORE", _label(second_event)),),
        )
        after_records = _find_matches(
            interface,
            ((_label(second_event), "BEFORE", _label(first_event)),),
        )
        before_supported = tuple(
            record for record in before_records if _is_supported(record)
        )
        after_supported = tuple(
            record for record in after_records if _is_supported(record)
        )
        if before_supported and after_supported:
            return NaturalQuestionAnswer(
                "CONFLICTING",
                "The stored event-order facts support both directions, so "
                "they conflict about which event came first.",
                _unique_records((*before_supported, *after_supported)),
                answer="CONFLICTING",
            )
        if before_supported:
            return NaturalQuestionAnswer(
                "ANSWERED",
                f"{first_event.strip()} happened before {second_event.strip()} "
                "according to the stored event-order evidence.",
                before_supported,
                answer="BEFORE",
            )
        if after_supported:
            return NaturalQuestionAnswer(
                "ANSWERED",
                f"{first_event.strip()} happened after {second_event.strip()} "
                "according to the stored event-order evidence.",
                after_supported,
                answer="AFTER",
            )
        return _unknown(
            f"{first_event.strip()} and {second_event.strip()}",
            "which event came first",
        )

    match = re.fullmatch(
        r"which (.+?) both (.+?) and (.+)",
        normalized,
        re.IGNORECASE,
    )
    if match is not None:
        category, first_clause, second_clause = match.groups()
        first_patterns = _relation_clause_patterns(first_clause)
        second_patterns = _relation_clause_patterns(second_clause)
        if first_patterns is None or second_patterns is None:
            return NaturalQuestionAnswer(
                "UNSUPPORTED",
                "I understood this as a joined question, but I can only join "
                "the recognized direct-relation forms. No fact was assumed.",
                answer="UNSUPPORTED",
            )
        first_records = _find_matches(
            interface, tuple((None, *pattern) for pattern in first_patterns)
        )
        second_records = _find_matches(
            interface, tuple((None, *pattern) for pattern in second_patterns)
        )
        first_subjects = {
            _subject_label(interface, record): record
            for record in first_records
            if _is_supported(record)
        }
        second_subjects = {
            _subject_label(interface, record): record
            for record in second_records
            if _is_supported(record)
        }
        matches: list[PropositionRecord] = []
        for subject in first_subjects.keys() & second_subjects.keys():
            category_records = _find_matches(
                interface,
                tuple(
                    (subject, "IS_A", label)
                    for label in _label_candidates(category)
                ),
            )
            supported_categories = tuple(
                record for record in category_records if _is_supported(record)
            )
            if supported_categories:
                matches.extend(
                    (
                        *supported_categories,
                        first_subjects[subject],
                        second_subjects[subject],
                    )
                )
        records = _unique_records(matches)
        if records:
            return NaturalQuestionAnswer(
                "ANSWERED",
                f"I found {len(records)} evidence-backed fact(s) for entities "
                f"that are {category.strip()} and satisfy both requested "
                "relations. The output includes the category and both "
                "relation claims.",
                records,
            )
        return NaturalQuestionAnswer(
            "UNKNOWN",
            "I understood the joined question, but found no entity with "
            "supported evidence for the category and both relations. "
            "A match to only one part is not enough.",
            _unique_records((*first_records, *second_records)),
            answer="UNKNOWN",
        )

    match = re.fullmatch(
        r"if all (.+?) are (.+?), are all (.+?) (.+)",
        normalized,
        re.IGNORECASE,
    )
    if match is not None:
        subject, obj, reverse_subject, reverse_obj = match.groups()
        if (
            _label(subject) == _label(reverse_subject)
            and _label(obj) == _label(reverse_obj)
        ):
            return NaturalQuestionAnswer(
                "ENTAILED",
                "Yes, under the stated assumption: the conclusion repeats the "
                "premise. No new fact was saved.",
                answer="YES_IF_ASSUMPTION",
            )
        if (
            _label(subject) == _label(reverse_obj)
            and _label(obj) == _label(reverse_subject)
        ):
            return NaturalQuestionAnswer(
                "NOT_ENTAILED",
                "No. 'All "
                f"{subject.strip()} are {obj.strip()}' does not by itself entail "
                f"'all {reverse_subject.strip()} are {reverse_obj.strip()}'. "
                "The converse needs separate evidence; this is not a claim that "
                "the converse is false.",
                answer="NOT_ENTAILED",
            )
        if _label(subject) == _label(reverse_subject):
            chain = _find_matches(
                interface, ((_label(obj), "IS_A", _label(reverse_obj)),)
            )
            supported_chain = tuple(
                record
                for record in chain
                if record.proposition.scope is Scope.KIND
                and record.proposition.quantification is Quantification.EVERY
                and record.proposition.polarity is Polarity.POSITIVE
                and record.assessment
                in (PropositionAssessment.SUPPORTED, PropositionAssessment.INFERRED)
            )
            if supported_chain and _has_universal_category_rule(interface):
                return NaturalQuestionAnswer(
                    "ENTAILED",
                    f"Yes, under the assumption and the stored EVERY-scoped "
                    f"claim that all {obj.strip()} are {reverse_obj.strip()}; "
                    "the registered universal category rule licenses the "
                    "transitive conclusion. It remains hypothetical and was "
                    "not saved.",
                    supported_chain,
                    answer="YES_IF_ASSUMPTION",
                )
            return NaturalQuestionAnswer(
                "NOT_ENTAILED",
                f"The premise that all {subject.strip()} are {obj.strip()} "
                f"does not establish that all {subject.strip()} are "
                f"{reverse_obj.strip()}. I found no supported universal "
                "bridge and registered category rule to derive that conclusion. "
                "This does not prove the conclusion false.",
                supported_chain,
                answer="NOT_ENTAILED",
            )

    match = re.fullmatch(
        r"(?:is every|are all) (.+?) capable of (.+)",
        normalized,
        re.IGNORECASE,
    )
    if match is not None:
        subject, ability = match.groups()
        subject_label = _label(subject)
        ability_label = _label(ability)
        if ability_label in {"flight", "flying", "fly"}:
            patterns = (
                (subject_label, "CAPABLE_OF", "FLIGHT"),
                (subject_label, "CAPABLE_OF_FLIGHT", None),
                (subject_label, "CAN_FLY", None),
                (subject_label, "CAN", "FLY"),
            )
            ability = "fly"
        else:
            patterns = (
                (subject_label, "CAPABLE_OF", ability_label),
                (subject_label, f"CAPABLE_OF_{ability_label}", None),
                (subject_label, f"CAN_{ability_label}", None),
            )
        records = _find_matches(interface, patterns)
        records = tuple(
            record
            for record in records
            if record.proposition.scope is Scope.KIND
            and record.proposition.quantification is Quantification.EVERY
        )
        return _universal_answer(
            records,
            f"every {subject.strip()} can {ability}",
            f"every {subject.strip()} can {ability}",
        )

    match = re.fullmatch(
        r"(?:are all|is every) (.+?) (?:a |an )?(.+)",
        normalized,
        re.IGNORECASE,
    )
    if match is not None:
        subject, category = match.groups()
        records = _find_matches(
            interface, ((_label(subject), "IS_A", _label(category)),)
        )
        records = tuple(
            record
            for record in records
            if record.proposition.scope is Scope.KIND
            and record.proposition.quantification is Quantification.EVERY
        )
        return _universal_answer(
            records,
            f"every {subject.strip()} is {category.strip()}",
            f"every {subject.strip()} is {category.strip()}",
        )

    match = re.fullmatch(
        r"can (?:every|all) (.+?) ([a-z]+)",
        normalized,
        re.IGNORECASE,
    )
    if match is not None:
        subject, verb = match.groups()
        verb_label = _label(verb)
        patterns = tuple(
            (_label(subject), predicate, None)
            for predicate in _predicate_candidates(verb)
        ) + ((_label(subject), "CAN", verb_label),)
        records = tuple(
            record
            for record in _find_matches(interface, patterns)
            if record.proposition.scope is Scope.KIND
            and record.proposition.quantification is Quantification.EVERY
        )
        return _universal_answer(
            records,
            f"every {subject.strip()} can {verb.strip()}",
            f"every {subject.strip()} can {verb.strip()}",
        )

    match = re.fullmatch(
        r"how many (.+?) (?:do|does) (.+?) have",
        normalized,
        re.IGNORECASE,
    )
    if match is not None:
        attribute, subject = match.groups()
        subject_label = _label(subject)
        attribute_label = _label(attribute)
        predicates = (
            f"HAS_{attribute_label}_COUNT",
            f"HAS_NUMBER_OF_{attribute_label}",
            f"HAS_{attribute_label}",
            f"NUMBER_OF_{attribute_label}",
        )
        records = _find_matches(
            interface,
            tuple((subject_label, predicate, None) for predicate in predicates),
        )
        if records:
            numeric_values = tuple(
                dict.fromkeys(
                    record.proposition.data.value
                    for record in records
                    if record.proposition.data is not None
                    and record.proposition.data.kind == "NUMBER"
                )
            )
            if len(numeric_values) == 1:
                value = numeric_values[0]
                return NaturalQuestionAnswer(
                    "ANSWERED",
                    f"The stored numeric value for the number of "
                    f"{attribute.strip()} associated with {subject.strip()} "
                    f"is {value}. Its evidence assessment is shown below.",
                    records,
                    answer=value,
                )
            return NaturalQuestionAnswer(
                "ANSWERED",
                f"I found {len(records)} recorded value(s) for the number of "
                f"{attribute.strip()} associated with {subject.strip()}.",
                records,
            )
        return _unknown(subject.strip(), f"the number of {attribute.strip()}")

    match = re.fullmatch(
        r"how are (.+?) and (.+?) related",
        normalized,
        re.IGNORECASE,
    )
    if match is not None:
        left, right = match.groups()
        left_label, right_label = _label(left), _label(right)
        direct = _find_matches(
            interface,
            (
                (left_label, None, right_label),
                (right_label, None, left_label),
            ),
        )
        left_categories = _find_matches(
            interface, ((left_label, "IS_A", None),)
        )
        right_categories = _find_matches(
            interface, ((right_label, "IS_A", None),)
        )
        right_by_parent = {
            _object_label(interface, record): record
            for record in right_categories
        }
        shared = tuple(
            shared_record
            for left_record in left_categories
            if (parent := _object_label(interface, left_record)) in right_by_parent
            for shared_record in (left_record, right_by_parent[parent])
        )
        records = _unique_records((*direct, *shared))
        if records:
            return NaturalQuestionAnswer(
                "ANSWERED",
                f"I found {len(records)} recorded direct or shared-category "
                f"relationship(s) between {left.strip()} and {right.strip()}.",
                records,
            )
        return NaturalQuestionAnswer(
            "UNKNOWN",
            f"I understood the comparison, but found no supported direct or "
            f"shared-category relationship between {left.strip()} and "
            f"{right.strip()}. That is unknown here, not evidence that they "
            "are unrelated.",
        )

    match = re.fullmatch(
        r"what happened (before|after) (.+)",
        normalized,
        re.IGNORECASE,
    )
    if match is not None:
        direction, event = match.groups()
        event_label = _label(event)
        patterns = (
            (None, "BEFORE", event_label)
            if direction.casefold() == "before"
            else (event_label, "BEFORE", None),
        )
        records = _find_matches(interface, patterns)
        if records:
            return NaturalQuestionAnswer(
                "ANSWERED",
                f"I found {len(records)} recorded event(s) ordered "
                f"{direction.casefold()} {event.strip()}.",
                records,
            )
        return _unknown(event.strip(), f"what happened {direction.casefold()}")

    match = re.fullmatch(
        r"when did (.+?) (?:happen|occur)",
        normalized,
        re.IGNORECASE,
    )
    if match is not None:
        event = match.group(1)
        records = _find_matches(
            interface,
            tuple((_label(event), predicate, None) for predicate in _TIME_PREDICATES),
        )
        if records:
            return NaturalQuestionAnswer(
                "ANSWERED",
                f"I found {len(records)} recorded time value(s) for {event.strip()}.",
                records,
            )
        return _unknown(event.strip(), "when it happened")

    match = re.fullmatch(
        r"at what time did (.+?) (?:happen|occur)",
        normalized,
        re.IGNORECASE,
    )
    if match is not None:
        event = match.group(1)
        records = _find_matches(
            interface,
            tuple((_label(event), predicate, None) for predicate in _TIME_PREDICATES),
        )
        if records:
            return NaturalQuestionAnswer(
                "ANSWERED",
                f"I found {len(records)} recorded time value(s) for {event.strip()}.",
                records,
            )
        return _unknown(event.strip(), "when it happened")

    match = re.fullmatch(r"why did (.+?) happen", normalized, re.IGNORECASE)
    if match is not None:
        event = match.group(1)
        records = _find_matches(
            interface,
            tuple(
                (None, predicate, _label(event))
                for predicate in _CAUSE_PREDICATES
            ),
        )
        if records:
            return NaturalQuestionAnswer(
                "ANSWERED",
                f"I found {len(records)} recorded direct cause or enabling "
                f"relationship(s) for {event.strip()}.",
                records,
            )
        return _unknown(event.strip(), "why it happened")

    match = re.fullmatch(r"what is (.+)", normalized, re.IGNORECASE)
    if match is not None:
        subject = match.group(1)
        records = _find_matches(interface, ((_label(subject), None, None),))
        if records:
            return NaturalQuestionAnswer(
                "ANSWERED",
                f"I found {len(records)} recorded fact(s) about {subject.strip()}.",
                records,
            )
        return _unknown(subject.strip(), "what it is")

    match = re.fullmatch(
        r"where do(?:es)? (.+?) ([a-z]+)",
        normalized,
        re.IGNORECASE,
    )
    if match is not None:
        subject, verb = match.groups()
        predicates = _VERB_PREDICATES.get(_base_verb(verb), ())
        if predicates:
            records = _find_matches(
                interface,
                tuple((_label(subject), predicate, None) for predicate in predicates),
            )
            if records:
                return NaturalQuestionAnswer(
                    "ANSWERED",
                    f"I found {len(records)} recorded place or location fact(s) "
                    f"for {subject.strip()}.",
                    records,
                )
            return _unknown(subject.strip(), "where it lives")

    match = re.fullmatch(
        r"where is (?:(?:a|an|the) )?(.+)",
        normalized,
        re.IGNORECASE,
    )
    if match is not None:
        subject = match.group(1)
        records = _find_matches(
            interface,
            tuple(
                (_label(subject), predicate, None)
                for predicate in _LOCATION_PREDICATES
            ),
        )
        if records:
            return NaturalQuestionAnswer(
                "ANSWERED",
                f"I found {len(records)} recorded place or location fact(s) "
                f"for {subject.strip()}.",
                records,
            )
        return _unknown(subject.strip(), "where it is")

    match = re.fullmatch(
        r"what do(?:es)? (.+?) ([a-z]+)",
        normalized,
        re.IGNORECASE,
    )
    if match is not None:
        subject, verb = match.groups()
        predicates = _predicate_candidates(verb)
        records = _find_matches(
            interface,
            tuple((_label(subject), predicate, None) for predicate in predicates),
        )
        if records:
            return NaturalQuestionAnswer(
                "ANSWERED",
                f"I found {len(records)} recorded fact(s) for "
                f"{subject.strip()} {verb.strip()}.",
                records,
            )
        return _unknown(subject.strip(), f"what it {verb.strip()}")

    match = re.fullmatch(r"can (.+?) ([a-z]+)", normalized, re.IGNORECASE)
    if match is not None:
        subject, verb = match.groups()
        predicate_names = _predicate_candidates(verb)
        patterns = tuple(
            (_label(subject), predicate, None)
            for predicate in predicate_names
        ) + ((_label(subject), "CAN", _label(verb)),)
        records = _find_matches(interface, patterns)
        return _yes_no_answer(
            records,
            f"{subject.strip()} can {verb.strip()}",
        )

    match = re.fullmatch(
        r"(?:do|does) (?:(?:a|an|the) )?(.+?) ([a-z]+) (.+)",
        normalized,
        re.IGNORECASE,
    )
    if match is not None:
        subject, verb, obj = match.groups()
        predicate_names = _predicate_candidates(verb)
        patterns = tuple(
            (_label(subject), predicate, _label(obj))
            for predicate in predicate_names
        )
        records = _find_matches(interface, patterns)
        statement = f"{subject.strip()} {verb.strip()} {obj.strip()}"
        return _yes_no_answer(records, statement)

    match = re.fullmatch(
        r"why (?:does|do) (?:(?:a|an|the) )?(.+?) ([a-z]+) (.+)",
        normalized,
        re.IGNORECASE,
    )
    if match is not None:
        subject, _, obj = match.groups()
        records = _find_matches(
            interface,
            tuple(
                (_label(subject), predicate, _label(obj))
                for predicate in _CAUSE_PREDICATES
            ),
        )
        if records:
            return NaturalQuestionAnswer(
                "ANSWERED",
                f"I found {len(records)} recorded direct causal or enabling "
                f"relationship(s) relevant to {subject.strip()} and {obj.strip()}.",
                records,
            )
        return _unknown(f"{subject.strip()} {obj.strip()}", "why it happens")

    match = re.fullmatch(
        r"which (?:(?:a|an|the) )?(.+?) ([a-z]+) (.+)",
        normalized,
        re.IGNORECASE,
    )
    if match is not None:
        category, verb, obj = match.groups()
        predicates = _predicate_candidates(verb)
        actions = _find_matches(
            interface,
            tuple(
                (None, predicate, _label(obj))
                for predicate in predicates
            ),
        )
        category_label = _label(category)
        matches = []
        for action in actions:
            subject_label = _subject_label(interface, action)
            category_matches = _find_matches(
                interface,
                ((subject_label, "IS_A", category_label),),
            )
            if category_matches:
                matches.extend((*category_matches, action))
            elif subject_label == category_label:
                matches.append(action)
        records = _unique_records(matches)
        if records:
            return NaturalQuestionAnswer(
                "ANSWERED",
                f"I found {len(records)} supporting CBIT(s) identifying "
                f"which {category.strip()} {verb.strip()} {obj.strip()}.",
                records,
            )
        return _unknown(
            category.strip(),
            f"which {category.strip()} {verb.strip()} {obj.strip()}",
        )

    match = re.fullmatch(
        r"who is (?:(?:a|an|the) )?(.+)",
        normalized,
        re.IGNORECASE,
    )
    if match is not None:
        category = match.group(1)
        records = _find_matches(
            interface, ((None, "IS_A", _label(category)),)
        )
        if records:
            return NaturalQuestionAnswer(
                "ANSWERED",
                f"I found {len(records)} recorded subject(s) classified as "
                f"{category.strip()}.",
                records,
            )
        return _unknown(category.strip(), f"who is a {category.strip()}")

    match = re.fullmatch(r"who ([a-z]+) (.+)", normalized, re.IGNORECASE)
    if match is not None:
        verb, obj = match.groups()
        predicates = _predicate_candidates(verb)
        records = _find_matches(
            interface,
            tuple(
                (None, predicate, _label(obj))
                for predicate in predicates
            ),
        )
        if records:
            return NaturalQuestionAnswer(
                "ANSWERED",
                f"I found {len(records)} recorded subject(s) that "
                f"{verb.strip()} {obj.strip()}.",
                records,
            )
        return _unknown(obj.strip(), f"who {verb.strip()} it")

    match = re.fullmatch(
        r"is (?:a |an |the )?(.+?) (?:a |an |the )?(.+)",
        normalized,
        re.IGNORECASE,
    )
    if match is not None:
        subject, obj = match.groups()
        records = _find_matches(
            interface, ((_label(subject), "IS_A", _label(obj)),)
        )
        return _yes_no_answer(records, f"{subject.strip()} is {obj.strip()}")

    return NaturalQuestionAnswer(
        "UNSUPPORTED",
        "I recognized this as a question, but this question form is not "
        "supported yet. No fact was added or assumed.",
        answer="UNSUPPORTED",
    )


def _universal_answer(
    records: tuple[PropositionRecord, ...],
    statement: str,
    description: str,
) -> NaturalQuestionAnswer:
    conflicting = tuple(
        record
        for record in records
        if record.assessment is PropositionAssessment.CONFLICTING
    )
    if conflicting:
        return NaturalQuestionAnswer(
            "CONFLICTING",
            f"The stored universal claim that {description} has conflicting "
            "evidence; I will not choose one side as true.",
            conflicting,
            answer="CONFLICTING",
        )
    supported = [
        record
        for record in records
        if record.assessment
        in (PropositionAssessment.SUPPORTED, PropositionAssessment.INFERRED)
    ]
    positive = [
        record
        for record in supported
        if record.proposition.polarity is Polarity.POSITIVE
    ]
    negative = [
        record
        for record in supported
        if record.proposition.polarity is Polarity.NEGATIVE
    ]
    if positive and negative:
        return NaturalQuestionAnswer(
            "CONFLICTING",
            f"The stored universal claims that {statement} conflict; "
            "I will not choose one as true.",
            _unique_records((*positive, *negative)),
            answer="CONFLICTING",
        )
    if positive:
        return NaturalQuestionAnswer(
            "ANSWERED",
            f"Yes. A supported universal claim says {description}.",
            tuple(positive),
            answer="YES",
        )
    if negative:
        return NaturalQuestionAnswer(
            "ANSWERED",
            f"No. A supported universal negative claim says the opposite of "
            f"'{description}'.",
            tuple(negative),
            answer="NO",
        )
    return NaturalQuestionAnswer(
        "UNKNOWN",
        f"I understood the universal question, but found no supported "
        f"EVERY-scoped claim that {description}. "
        "Individual examples alone would not prove a universal claim.",
        records,
        answer="UNKNOWN",
    )


def _answer_compound_temporal_question(
    interface: DeveloperInterface,
    normalized: str,
) -> NaturalQuestionAnswer | None:
    match = re.fullmatch(
        r"what happened (before|after) (.+?),?\s+and what happened "
        r"(before|after) (?:it|that|the same event)",
        normalized,
        re.IGNORECASE,
    )
    if match is None:
        return None
    first_direction, event, second_direction = match.groups()
    first = answer_natural_question(
        interface, f"What happened {first_direction} {event.strip()}?"
    )
    second = answer_natural_question(
        interface, f"What happened {second_direction} {event.strip()}?"
    )
    if first is None or second is None:
        return None
    if "UNSUPPORTED" in {first.status, second.status}:
        status = "UNSUPPORTED"
    elif "CONFLICTING" in {first.status, second.status}:
        status = "CONFLICTING"
    elif first.status == second.status == "ANSWERED":
        status = "ANSWERED"
    else:
        status = "UNKNOWN"
    return NaturalQuestionAnswer(
        status,
        f"Before {event.strip()}: {first.message} "
        f"After {event.strip()}: {second.message}",
        _unique_records((*first.matches, *second.matches)),
        answer=status if status != "ANSWERED" else None,
    )


def _answer_compound_question(
    interface: DeveloperInterface,
    normalized: str,
) -> NaturalQuestionAnswer | None:
    parts = re.split(r",\s+and\s+", normalized, maxsplit=1, flags=re.IGNORECASE)
    if len(parts) != 2 or any(
        _SUPPORTED_QUESTION_CONTINUATION.match(part.strip()) is None
        for part in parts
    ):
        return None
    answers = tuple(
        answer_natural_question(interface, part.strip().rstrip("?") + "?")
        for part in parts
    )
    if any(answer is None for answer in answers):
        return None
    first, second = answers
    assert first is not None and second is not None
    statuses = {first.status, second.status}
    if "CONFLICTING" in statuses:
        status = "CONFLICTING"
    elif "UNSUPPORTED" in statuses or "INSTRUCTION_IGNORED" in statuses:
        status = "UNSUPPORTED"
    elif "NOT_ENTAILED" in statuses:
        status = "NOT_ENTAILED"
    elif statuses == {"ANSWERED"}:
        status = "ANSWERED"
    else:
        status = "UNKNOWN"
    return NaturalQuestionAnswer(
        status,
        f"First question: {first.message} Second question: {second.message}",
        _unique_records((*first.matches, *second.matches)),
        answer=status if status != "ANSWERED" else None,
    )


def _relation_clause_patterns(clause: str) -> tuple[tuple[str, str], ...] | None:
    match = re.fullmatch(
        r"([a-z]+)(?:\s+(?:in|on|at)\s+(.+)|\s+(.+))",
        clause.strip(),
        re.IGNORECASE,
    )
    if match is None:
        return None
    verb, prepositional_object, direct_object = match.groups()
    obj = prepositional_object or direct_object
    predicates = _predicate_candidates(verb)
    if not obj or not predicates:
        return None
    return tuple(
        (predicate, label)
        for predicate in predicates
        for label in _label_candidates(obj)
    )


def _is_supported(record: PropositionRecord) -> bool:
    return record.assessment in (
        PropositionAssessment.SUPPORTED,
        PropositionAssessment.INFERRED,
    )


def _yes_no_answer(
    records: tuple[PropositionRecord, ...],
    statement: str,
) -> NaturalQuestionAnswer:
    conflicting = tuple(
        record
        for record in records
        if record.assessment is PropositionAssessment.CONFLICTING
    )
    if conflicting:
        return NaturalQuestionAnswer(
            "CONFLICTING",
            f"Evidence conflicts about whether {statement}; I will not choose "
            "one side as simply true.",
            conflicting,
            answer="CONFLICTING",
        )
    supported = [
        record
        for record in records
        if record.assessment
        in (PropositionAssessment.SUPPORTED, PropositionAssessment.INFERRED)
    ]
    positive = [
        record
        for record in supported
        if record.proposition.polarity is Polarity.POSITIVE
    ]
    negative = [
        record
        for record in supported
        if record.proposition.polarity is Polarity.NEGATIVE
    ]
    if positive and negative:
        return NaturalQuestionAnswer(
            "CONFLICTING",
            f"Evidence conflicts about whether {statement}.",
            _unique_records((*positive, *negative)),
            answer="CONFLICTING",
        )
    if positive:
        return NaturalQuestionAnswer(
            "ANSWERED",
            f"Yes. A supported CBIT says {statement}.",
            tuple(positive),
            answer="YES",
        )
    if negative:
        return NaturalQuestionAnswer(
            "ANSWERED",
            f"No. A supported CBIT says the opposite of '{statement}'.",
            tuple(negative),
            answer="NO",
        )
    return NaturalQuestionAnswer(
        "UNKNOWN",
        f"I understood the question, but found no supported evidence for or "
        f"against whether {statement}. That is unknown here, not false.",
        records,
        answer="UNKNOWN",
    )


def _find_matches(
    interface: DeveloperInterface,
    patterns: tuple[tuple[str | None, str | None, str | None], ...],
) -> tuple[PropositionRecord, ...]:
    core = interface.workspace.reasoner.core
    records: list[PropositionRecord] = []
    for cbit in core.cbits():
        proposition = cbit.proposition
        active_context = _ACTIVE_QUERY_CONTEXT.get()
        if active_context is _CONTEXT_UNSET:
            if proposition.context is not None:
                continue
        elif proposition.context != active_context:
            continue
        arguments = {
            argument.role: argument.referent
            for argument in proposition.arguments
        }
        subject = _referent_label(interface, arguments.get("SUBJECT"))
        obj = _referent_label(interface, arguments.get("OBJECT"))
        for expected_subject, expected_predicate, expected_object in patterns:
            if (
                (expected_subject is None or _label_matches(subject, expected_subject))
                and (
                    expected_predicate is None
                    or proposition.predicate.casefold() == expected_predicate.casefold()
                )
                and (expected_object is None or _label_matches(obj, expected_object))
            ):
                records.append(interface.inspect(cbit.id))
                break
    return _unique_records(records)


def _referent_label(
    interface: DeveloperInterface, referent: ReferentId | None
) -> str | None:
    if referent is None:
        return None
    core = interface.workspace.reasoner.core
    resolved = core.resolve_referent(referent)
    return str(getattr(resolved, "label", None) or referent).casefold()


def _object_label(interface: DeveloperInterface, record: PropositionRecord) -> str | None:
    referent = next(
        (
            argument.referent
            for argument in record.proposition.arguments
            if argument.role == "OBJECT"
        ),
        None,
    )
    return _referent_label(interface, referent)


def _subject_label(interface: DeveloperInterface, record: PropositionRecord) -> str | None:
    referent = next(
        (
            argument.referent
            for argument in record.proposition.arguments
            if argument.role == "SUBJECT"
        ),
        None,
    )
    return _referent_label(interface, referent)


def _has_universal_category_rule(interface: DeveloperInterface) -> bool:
    for rule in interface.rules():
        if len(rule.premises) != 2:
            continue
        first, second = rule.premises
        conclusion = rule.conclusion
        patterns = (first, second, conclusion)
        if any(
            pattern.predicate.casefold() != "is_a"
            or pattern.scope is not Scope.KIND
            or pattern.quantification is not Quantification.EVERY
            or pattern.polarity is not Polarity.POSITIVE
            for pattern in patterns
        ):
            continue
        if (
            first.object == second.subject
            and conclusion.subject == first.subject
            and conclusion.object == second.object
        ):
            return True
    return False


def _unique_records(
    records: tuple[PropositionRecord, ...] | list[PropositionRecord],
) -> tuple[PropositionRecord, ...]:
    unique: dict[str, PropositionRecord] = {}
    for record in records:
        unique[str(record.proposition.id)] = record
    return tuple(unique.values())


def _unknown(subject: str, requested: str) -> NaturalQuestionAnswer:
    return NaturalQuestionAnswer(
        "UNKNOWN",
        f"I understood the question about {subject}, but found no matching "
        f"supported fact for {requested}. That is unknown here, not false.",
        answer="UNKNOWN",
    )


def _singular(word: str) -> str:
    normalized = word.casefold()
    if normalized in _IRREGULAR_SINGULARS:
        return _IRREGULAR_SINGULARS[normalized]
    if len(normalized) > 4 and normalized.endswith("ies"):
        return normalized[:-3] + "y"
    if len(normalized) > 4 and normalized.endswith("ves"):
        return normalized[:-3] + "f"
    if len(normalized) > 3 and normalized.endswith("s") and not normalized.endswith("ss"):
        return normalized[:-1]
    return normalized


def _base_verb(word: str) -> str:
    normalized = word.casefold()
    return _IRREGULAR_VERBS.get(normalized, _singular(normalized))


def _predicate_candidates(verb: str) -> tuple[str, ...]:
    known = _VERB_PREDICATES.get(_base_verb(verb))
    if known is not None:
        return known
    base = _base_verb(verb).upper()
    surface = verb.upper()
    return tuple(dict.fromkeys((surface, base, f"{base}S")))


def _label(phrase: str) -> str:
    words = _ARTICLES.sub(" ", phrase.strip().casefold())
    return "_".join(_singular(word) for word in re.findall(r"[a-z0-9]+", words))


def _label_candidates(phrase: str) -> tuple[str, ...]:
    words = _ARTICLES.sub(" ", phrase.strip().casefold())
    tokens = re.findall(r"[a-z0-9]+", words)
    if not tokens:
        return ()
    variants = [tuple(tokens)]
    singular = tuple(_singular(word) for word in tokens)
    variants.append(singular)
    plural = tuple(_plural(word) for word in singular)
    variants.append(plural)
    return tuple(dict.fromkeys("_".join(item) for item in variants))


def _label_matches(actual: str | None, expected: str) -> bool:
    return actual is not None and actual in _label_candidates(expected)


def _plural(word: str) -> str:
    if word.endswith("y") and len(word) > 1 and word[-2] not in "aeiou":
        return word[:-1] + "ies"
    if word.endswith(("s", "x", "z", "ch", "sh")):
        return word + "es"
    if word.endswith("f"):
        return word[:-1] + "ves"
    return word + "s"
