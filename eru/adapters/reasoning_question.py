"""Translate a small, explicit English question subset into reasoning tasks."""

from __future__ import annotations

import re

from eru.contracts.reasoning import ReasoningInterfaceView
from eru.knowledge.core.reasoning_controller import (
    ReasoningQueryPattern,
    ReasoningTask,
)
from eru.language.concepts import normalize_phrase
from eru.runtime.query_extraction import extract_information_need
from eru.semantics.semantic import SemanticStatus, parse_semantic


def task_from_english_question(
    interface: ReasoningInterfaceView,
    question: str,
    *,
    context: str | None = None,
    max_steps: int = 8,
    max_inferences: int = 1_000,
) -> ReasoningTask:
    """Build a bounded task from a supported English question.

    This adapter only translates a question into a query structure. It does
    not attach evidence or decide whether the resulting proposition is true.
    Unsupported language is rejected before a goal proposition is created.
    """
    normalized = question.strip()
    if not normalized:
        raise ValueError("reasoning question must not be empty")
    open_query = re.fullmatch(
        r"what is (?:(?:a|an|the)\s+)?(.+?)[?]?",
        normalized,
        re.IGNORECASE,
    )
    if open_query is not None:
        subject = normalize_phrase(open_query.group(1))
        if not subject:
            raise ValueError("the question did not identify a query subject")
        return ReasoningTask(
            normalized,
            (),
            context,
            max_steps=max_steps,
            max_inferences=max_inferences,
            query_patterns=(ReasoningQueryPattern(subject=subject),),
        )
    open_relation_query = re.fullmatch(
        r"what do(?:es)? (.+?) ([a-z]+)[?]?",
        normalized,
        re.IGNORECASE,
    )
    if open_relation_query is None:
        open_relation_query = re.fullmatch(
            r"where do(?:es)? (.+?) ([a-z]+)[?]?",
            normalized,
            re.IGNORECASE,
        )
    if open_relation_query is not None:
        subject = normalize_phrase(open_relation_query.group(1))
        predicates = _predicate_candidates(open_relation_query.group(2))
        return ReasoningTask(
            normalized,
            (),
            context,
            max_steps=max_steps,
            max_inferences=max_inferences,
            query_patterns=(
                ReasoningQueryPattern(subject=subject, predicate_any=predicates),
            ),
        )
    where_is_query = re.fullmatch(
        r"where is (?:(?:a|an|the)\s+)?(.+?)[?]?",
        normalized,
        re.IGNORECASE,
    )
    if where_is_query is not None:
        subject = normalize_phrase(where_is_query.group(1))
        return ReasoningTask(
            normalized,
            (),
            context,
            max_steps=max_steps,
            max_inferences=max_inferences,
            query_patterns=(
                ReasoningQueryPattern(
                    subject=subject,
                    predicate_any=("AT_LOCATION", "LOCATED_IN", "LIVE_IN", "LIVES_IN"),
                ),
            ),
        )
    if not re.match(r"^(?:is|can)\b", normalized, re.IGNORECASE):
        raise ValueError(
            "this entry point accepts supported yes/no questions and bounded 'What/Where' lookup forms"
        )
    interpretation = parse_semantic(normalized)
    if interpretation.status is not SemanticStatus.UNDERSTOOD:
        raise ValueError(
            f"question interpretation is {interpretation.status.value}; clarify the wording"
        )
    need = extract_information_need(interpretation)
    if (
        need is None
        or not need.subject
        or not need.relation
        or not need.obj
        or need.subject.casefold() in {"what", "who", "where", "when", "why", "how"}
    ):
        raise ValueError(
            "the question did not produce a supported yes/no goal; use an explicit proposition ID"
        )
    reasoner = interface.workspace.reasoner
    goal = reasoner.create_triple(
        reasoner.entity(need.subject),
        need.relation,
        reasoner.entity(need.obj),
        context=context,
    )
    return ReasoningTask(
        normalized,
        (str(goal.id),),
        context,
        max_steps=max_steps,
        max_inferences=max_inferences,
    )


def _predicate_candidates(verb: str) -> tuple[str, ...]:
    normalized = verb.casefold()
    if normalized in {"live", "lives"}:
        return ("LIVE_IN", "LIVES_IN", "LIVES")
    if normalized in {"produce", "produces"}:
        return ("PRODUCES", "PRODUCE")
    if normalized in {"need", "needs"}:
        return ("NEEDS", "NEED")
    if normalized in {"have", "has"}:
        return ("HAS",)
    if len(normalized) > 4 and normalized.endswith("ies"):
        base = normalized[:-3] + "y"
    elif len(normalized) > 3 and normalized.endswith("s") and not normalized.endswith("ss"):
        base = normalized[:-1]
    else:
        base = normalized
    upper = base.upper()
    return tuple(dict.fromkeys((normalized.upper(), upper, f"{upper}S")))
