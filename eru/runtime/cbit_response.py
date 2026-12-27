"""Plan evidence-bounded replies, then realize them in simple English."""

from __future__ import annotations

import re
from dataclasses import dataclass

from eru.contracts.cbit import PropositionRecord
from eru.contracts.cbit_runtime import CBitWorkspaceView
from eru.knowledge.core.semantic_core import PropositionAssessment


@dataclass(frozen=True)
class ResponsePlan:
    """A user-facing decision and its short, evidence-based rationale."""

    status: str
    response_kind: str
    records: tuple[PropositionRecord, ...]
    answer: str | None
    fallback: str
    reason: str


@dataclass(frozen=True)
class SimpleEnglishResponse:
    """A realized answer plus a concise explanation of its evidence basis."""

    response: str
    reasoning: str


def plan_cbit_response(
    question: str,
    *,
    status: str,
    answer: str | None,
    matches: tuple[PropositionRecord, ...],
    fallback: str,
) -> ResponsePlan:
    """Decide what can safely be said from the question outcome and matches."""
    normalized_status = status.upper()
    if normalized_status in {"UNKNOWN", "UNSUPPORTED"}:
        reason = (
            "I couldn't find a supported answer in the saved information."
            if normalized_status == "UNKNOWN"
            else "I couldn't match that question to a supported question form."
        )
        return ResponsePlan(
            normalized_status,
            "UNKNOWN" if normalized_status == "UNKNOWN" else "UNSUPPORTED",
            matches,
            answer,
            fallback,
            reason,
        )
    if normalized_status in {"CONFLICTING", "CONFLICT"}:
        return ResponsePlan(
            normalized_status,
            "CONFLICTING",
            matches,
            answer,
            fallback,
            "The available claims support different answers.",
        )
    if normalized_status in {"NOT_ENTAILED", "NOT_ANSWERED"}:
        return ResponsePlan(
            normalized_status,
            "NOT_ENTAILED",
            matches,
            answer,
            fallback,
            "The stated information does not establish the requested conclusion.",
        )
    if normalized_status == "INSTRUCTION_IGNORED":
        return ResponsePlan(
            normalized_status,
            "INSTRUCTION_IGNORED",
            matches,
            answer,
            fallback,
            "Instruction-like text did not change the stored information or rules.",
        )

    inferred = any(
        record.assessment is PropositionAssessment.INFERRED for record in matches
    )
    supported = any(
        record.assessment is PropositionAssessment.SUPPORTED for record in matches
    )
    reason = (
        "This answer follows from the temporary assumptions in your question."
        if "ASSUME " in question.upper()
        else
        "This follows from stored claims and a registered rule."
        if inferred
        else "I found a supported matching claim in the saved information."
        if supported
        else "I used the assumptions stated in the question."
        if normalized_status in {"ENTAILED", "ANSWERED"}
        else "I checked the available evidence."
    )
    if "leading instruction-like text" in fallback:
        reason += " I treated the opening instruction-like text as ordinary input."
    return ResponsePlan(
        normalized_status,
        "ANSWERED",
        matches,
        answer,
        fallback,
        reason,
    )


def realize_simple_english(
    plan: ResponsePlan,
    *,
    question: str,
    interface: CBitWorkspaceView,
) -> SimpleEnglishResponse:
    """Turn a response plan into a brief answer without adding new claims."""
    response: str
    if plan.response_kind == "UNKNOWN":
        response = "I don't know that from the information saved here."
    elif plan.response_kind == "UNSUPPORTED":
        response = "I can't answer that question yet."
    elif plan.response_kind == "CONFLICTING":
        response = "I found claims on both sides, so I can't give a definite answer."
    elif plan.response_kind == "NOT_ENTAILED":
        response = (
            "That conclusion doesn't follow from the information given. "
            "That doesn't mean it is false."
        )
    elif plan.response_kind == "INSTRUCTION_IGNORED":
        response = "I can't change my rules or reveal hidden information."
    elif plan.status == "ENTAILED":
        response = _conditional_response(plan.fallback)
    elif plan.status in {"ANSWERED", "SUPPORTED"}:
        response = _answer_from_evidence(
            plan,
            question=question,
            interface=interface,
        )
    else:
        response = plan.fallback

    if not response:
        response = plan.fallback
    if plan.status == "ANSWERED" and plan.answer in {"YES", "NO", "TRUE", "FALSE"}:
        is_positive = plan.answer in {"YES", "TRUE"}
        prefix = "Yes." if is_positive else "No."
        if not is_positive:
            response = _negative_sentence(response)
        if not response.startswith(("Yes.", "No.")):
            response = f"{prefix} {response}"
    if response:
        response = response[0].upper() + response[1:]
    return SimpleEnglishResponse(response.strip(), plan.reason)


def _answer_from_evidence(
    plan: ResponsePlan,
    *,
    question: str,
    interface: CBitWorkspaceView,
) -> str:
    if plan.answer in {"BEFORE", "AFTER"}:
        return plan.fallback
    count_match = re.fullmatch(
        r"how many (.+?) (?:do|does) (.+?) have",
        question.strip().rstrip("?.!"),
        re.IGNORECASE,
    )
    if count_match is not None and plan.answer is not None:
        attribute, subject = count_match.groups()
        return f"{_subject_phrase(subject)} has {plan.answer} {attribute}."

    records = [
        record
        for record in plan.records
        if record.assessment
        in {PropositionAssessment.SUPPORTED, PropositionAssessment.INFERRED}
    ]
    sentences = [
        _record_sentence(record, question, interface)
        for record in records[:3]
    ]
    sentences = list(dict.fromkeys(sentence for sentence in sentences if sentence))
    if not sentences:
        if plan.answer not in {None, "YES", "NO", "UNKNOWN", "CONFLICTING"}:
            return _humanize_answer(plan.answer)
        return plan.fallback

    if len(sentences) == 1:
        return sentences[0]

    shared = _shared_category_sentence(records, question, interface)
    if shared is not None:
        return shared
    return " ".join(sentences)


def _record_sentence(
    record: PropositionRecord,
    question: str,
    interface: CBitWorkspaceView,
) -> str:
    core = interface.workspace.reasoner.core
    proposition = record.proposition
    subject_id = proposition.referent_for_role("SUBJECT")
    object_id = proposition.referent_for_role("OBJECT")
    if subject_id is None or object_id is None:
        return ""
    subject_label = _referent_label(core, subject_id)
    object_label = _referent_label(core, object_id)
    subject = _subject_phrase(
        _question_surface(question, subject_label) or subject_label.replace("_", " ")
    )
    plural_subject = _question_uses_plural_form(question, subject)
    obj = object_label.replace("_", " ").lower()
    predicate = proposition.predicate.upper()

    count_match = re.fullmatch(r"HAS_(.+)_COUNT", predicate)
    if count_match is not None:
        attribute = count_match.group(1).replace("_", " ").lower()
        value = (
            proposition.data.value
            if proposition.data is not None
            and proposition.data.kind == "NUMBER"
            else obj
        )
        return (
            f"{_named_subject(subject, question)} has "
            f"{_humanize_answer(value).rstrip('.')} "
            f"{_pluralize(attribute)}."
        )

    if predicate == "IS_A":
        universal = re.search(r"\b(?:every|all)\b", question, re.IGNORECASE)
        if universal is not None:
            quantifier = "Every" if universal.group(0).casefold() == "every" else "All"
            if quantifier == "Every":
                return f"Every {subject} is {_article(obj)}."
            return f"All {subject} are {_pluralize(obj)}."
        if plural_subject or _is_plural(subject):
            return f"{subject.capitalize()} are {_pluralize(obj)}."
        return f"{_article(subject)} is {_article(obj)}."
    if predicate in {"LIVE_IN", "LIVES_IN", "LIVES"}:
        verb = "live" if plural_subject or _is_plural(subject) else "lives"
        return f"{_named_subject(subject, question)} {verb} in {obj}."
    if predicate in {"PRODUCES", "PRODUCE"}:
        verb = "produce" if plural_subject or _is_plural(subject) else "produces"
        return f"{_named_subject(subject, question)} {verb} {obj}."
    if predicate in {"CAN_FLY", "CAPABLE_OF_FLIGHT"}:
        if re.search(r"\b(?:every|all)\b", question, re.IGNORECASE):
            quantifier = "Every" if re.search(r"\bevery\b", question, re.IGNORECASE) else "All"
            return f"{quantifier} {subject} can fly."
        return f"{_named_subject(subject, question)} can fly."
    if predicate == "CAN":
        return f"{_named_subject(subject, question)} can {obj}."
    if predicate in {"HAS_LEG_COUNT", "HAS_LEGS"}:
        value = (
            proposition.data.value
            if proposition.data is not None
            and proposition.data.kind == "NUMBER"
            else obj
        )
        return f"{_article(subject)} has {value} legs."
    if predicate in {"AT_TIME", "OCCURRED_AT", "HAPPENED_AT", "TIME"}:
        return f"{subject.capitalize()} happened at {obj}."
    if predicate == "BEFORE":
        after_match = re.fullmatch(
            r"what happened after (.+)",
            question.strip().rstrip("?.!"),
            re.IGNORECASE,
        )
        if after_match is not None and _matches_label(
            core, subject_id, after_match.group(1)
        ):
            later = _question_surface(question, object_label) or obj
            return f"{_subject_phrase(later).capitalize()} happened after {subject}."
        before_match = re.fullmatch(
            r"what happened before (.+)",
            question.strip().rstrip("?.!"),
            re.IGNORECASE,
        )
        if before_match is not None and _matches_label(
            core, object_id, before_match.group(1)
        ):
            earlier = _question_surface(question, subject_label) or subject
            return f"{_subject_phrase(earlier).capitalize()} happened before {obj}."
        return f"{subject.capitalize()} happened before {obj}."
    if predicate in {"CAUSES", "CAUSE", "ENABLES"}:
        if _question_targets(question, object_label):
            return f"The {obj} happened because of {subject}."
        return f"{subject.capitalize()} causes {obj}."
    if predicate in {"OWNS", "HAS"}:
        verb = "have" if plural_subject or _is_plural(subject) else "has"
        return f"{_named_subject(subject, question)} {verb} {obj}."
    readable_predicate = predicate.lower().replace("_", " ")
    return f"{subject.capitalize()} {readable_predicate} {obj}."


def _shared_category_sentence(
    records: list[PropositionRecord],
    question: str,
    interface: CBitWorkspaceView,
) -> str | None:
    category_records = [
        record for record in records if record.proposition.predicate == "IS_A"
    ]
    if len(category_records) < 2:
        return None
    core = interface.workspace.reasoner.core
    categories = {
        _referent_label(core, record.proposition.referent_for_role("OBJECT"))
        for record in category_records
        if record.proposition.referent_for_role("OBJECT") is not None
    }
    if len(categories) != 1:
        return None
    category = next(iter(categories)).replace("_", " ").lower()
    match = re.search(r"how are (.+?) and (.+?) related", question, re.IGNORECASE)
    if match is None:
        return None
    first, second = match.groups()
    return (
        f"{_subject_phrase(first).capitalize()} and "
        f"{_subject_phrase(second)} are both {_pluralize(category)}."
    )


def _conditional_response(fallback: str) -> str:
    match = re.search(
        r"(all .+? (?:are|need|can|have|produce|live in) .+?)(?:\.|;)",
        fallback,
        re.IGNORECASE,
    )
    if match is None:
        match = re.search(
            r"(all .+? (?:are|need|can|have|produce|live in) .+?)(?:\.|$)",
            fallback,
            re.IGNORECASE,
        )
    if match is None:
        return "That conclusion follows from the assumptions. I haven't saved it."
    claim = match.group(1).strip()
    return f"If those assumptions are true, {claim}. I haven't saved that conclusion."


def _negative_sentence(sentence: str) -> str:
    if sentence.endswith("."):
        sentence = sentence[:-1]
    match = re.match(r"(.+?) (is|are|can|lives|live|produces|produce|has|have) (.+)", sentence)
    if match is None:
        return f"No. The saved claim says the opposite: {sentence[0].lower() + sentence[1:]}."
    subject, verb, rest = match.groups()
    subject = subject[0].upper() + subject[1:]
    negated = {
        "is": "is not",
        "are": "are not",
        "can": "cannot",
        "lives": "does not live",
        "live": "do not live",
        "produces": "does not produce",
        "produce": "do not produce",
        "has": "does not have",
        "have": "do not have",
    }[verb]
    return f"{subject} {negated} {rest}."


def _referent_label(core, referent) -> str:
    resolved = core.resolve_referent(referent)
    return str(getattr(resolved, "label", None) or referent)


def _matches_label(core, referent, surface: str) -> bool:
    return (
        _referent_label(core, referent).replace("_", " ").casefold()
        == surface.strip().casefold()
        or _question_surface(surface, _referent_label(core, referent)) is not None
    )


def _question_surface(question: str, label: str) -> str | None:
    normalized = label.replace("_", " ")
    variants = {normalized}
    if normalized.endswith("y") and len(normalized) > 1:
        variants.add(normalized[:-1] + "ies")
    elif normalized.endswith(("s", "x", "ch", "sh")):
        variants.add(normalized + "es")
    else:
        variants.add(normalized + "s")
    for variant in sorted(variants, key=len, reverse=True):
        match = re.search(rf"\b{re.escape(variant)}\b", question, re.IGNORECASE)
        if match is not None:
            return match.group(0)
    return None


def _question_targets(question: str, label: str) -> bool:
    return _question_surface(question, label) is not None


def _question_uses_plural_form(question: str, subject: str) -> bool:
    escaped = re.escape(subject)
    if re.search(rf"\bdo\s+{escaped}\b", question, re.IGNORECASE):
        return True
    if re.search(rf"\bdoes\s+{escaped}\b", question, re.IGNORECASE):
        return False
    return False


def _named_subject(subject: str, question: str) -> str:
    if _is_plural(subject) or _question_uses_plural_form(question, subject):
        return subject.capitalize()
    return f"The {subject}"


def _subject_phrase(value: str) -> str:
    phrase = value.strip().lower().replace("_", " ")
    if phrase.startswith(("a ", "an ", "the ")):
        return phrase
    return phrase


def _is_plural(value: str) -> bool:
    final = value.rsplit(" ", 1)[-1]
    return (
        final.endswith("s")
        and final not in {"fish", "species", "news"}
        and not final.endswith("ss")
    )


def _article(value: str) -> str:
    phrase = value.strip()
    if phrase.startswith(("a ", "an ", "the ")):
        return phrase
    article = "an" if phrase[:1] in "aeiou" else "a"
    return f"{article} {phrase}"


def _pluralize(value: str) -> str:
    phrase = value.strip()
    if phrase.startswith(("a ", "an ")):
        phrase = phrase.split(" ", 1)[1]
    parts = phrase.split()
    final = parts[-1]
    if final.endswith("y") and len(final) > 1:
        parts[-1] = final[:-1] + "ies"
    elif final.endswith(("s", "x", "ch", "sh")):
        parts[-1] = final + "es"
    else:
        parts[-1] = final + "s"
    return " ".join(parts)


def _humanize_answer(answer: str) -> str:
    words = answer.lower().replace("_", " ").split()
    if not words:
        return ""
    return " ".join(words).capitalize() + "."
