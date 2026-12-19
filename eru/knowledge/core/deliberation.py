"""Bounded candidate-rule discovery and evidence-based counterexample checks."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from itertools import combinations, islice
from typing import TYPE_CHECKING, Protocol

from eru.knowledge.core.semantic_core import (
    EvidenceStance,
    Polarity,
    PropositionAssessment,
    PropositionId,
    Quantification,
    Scope,
)
from eru.knowledge.core.triple_rules import (
    RuleSafety,
    TriplePattern,
    TripleRule,
    Variable,
)
if TYPE_CHECKING:
    from eru.dev.interface import DeveloperInterface


class QueryPattern(Protocol):
    subject: str | None
    predicate: str | None
    object: str | None
    context: str | None


@dataclass(frozen=True)
class DeliberatedRule:
    hypothesis_id: str
    status: str
    rule_name: str
    rule_text: str
    example_count: int
    examples: tuple[str, ...]
    tested_subject_count: int
    confirmed_case_count: int
    counterexamples: tuple[str, ...]
    open_cases: tuple[str, ...]
    already_inferred_cases: tuple[str, ...]
    predictions: tuple[str, ...]
    strategy: str
    feedback_count: int
    feedback_score: float
    feedback_scope: str


@dataclass(frozen=True)
class DeliberationReport:
    candidates: tuple[DeliberatedRule, ...]
    scanned_claim_count: int
    truncated: bool


@dataclass(frozen=True)
class _Fact:
    proposition_id: str
    subject_id: str
    predicate: str
    object_id: str
    polarity: Polarity
    context: str | None
    evidence_ids: tuple[str, ...]
    evidence_stances: frozenset[EvidenceStance]
    has_derivation: bool


def deliberate_on_query(
    interface: DeveloperInterface,
    query: QueryPattern,
    *,
    min_examples: int = 2,
    max_facts: int = 5_000,
    max_candidates: int = 40,
    max_results: int = 10,
    max_premise_pairs_per_conclusion: int = 128,
    max_generated_candidates: int = 2_000,
) -> DeliberationReport:
    """Propose and evaluate bounded one- and two-premise rules from examples.

    Candidate rules are stored as hypotheses only. They are never applied until
    the user explicitly approves them. Discovery is limited to direct,
    positive, individual triple evidence in the query's exact context.
    """
    if min_examples < 2:
        raise ValueError("min_examples must be at least two")
    if (
        max_facts < 1
        or max_candidates < 1
        or max_results < 1
        or max_premise_pairs_per_conclusion < 1
        or max_generated_candidates < 1
    ):
        raise ValueError("deliberation limits must be positive")

    reasoner = interface.workspace.reasoner
    core = reasoner.core
    facts: list[_Fact] = []
    truncated = False
    scanned_count = 0

    for cbit in core.cbits():
        proposition = cbit.proposition
        if proposition.context != query.context:
            continue
        if scanned_count >= max_facts:
            truncated = True
            break
        scanned_count += 1
        if proposition.scope is not Scope.INDIVIDUAL or proposition.quantification is not Quantification.NONE:
            continue
        if len(proposition.arguments) != 2 or proposition.polarity not in (
            Polarity.POSITIVE,
            Polarity.NEGATIVE,
        ):
            continue
        subject_id = proposition.subject
        object_id = proposition.object
        if subject_id is None or object_id is None:
            continue
        evidence = core.evidence_for(proposition.id)
        facts.append(
            _Fact(
                str(proposition.id),
                str(subject_id),
                proposition.predicate,
                str(object_id),
                proposition.polarity,
                proposition.context,
                tuple(str(item.id) for item in evidence),
                frozenset(item.stance for item in evidence),
                bool(core.derivations_for(proposition.id)),
            )
        )

    labels = {
        str(concept.id): concept.label
        for concept in core.concepts()
    }
    evidence_stances = {
        str(item.id): item.stance
        for item in core.evidences()
    }
    direct_supported = [
        fact for fact in facts
        if fact.polarity is Polarity.POSITIVE
        and EvidenceStance.SUPPORTS in fact.evidence_stances
        and core.assessment_for(PropositionId(fact.proposition_id))
        is PropositionAssessment.SUPPORTED
    ]
    by_subject: dict[str, list[_Fact]] = {}
    all_outcomes: dict[tuple[str, str, str, Polarity], list[_Fact]] = {}
    for fact in facts:
        all_outcomes.setdefault(
            (fact.subject_id, fact.predicate.casefold(), fact.object_id, fact.polarity),
            [],
        ).append(fact)
    for fact in direct_supported:
        by_subject.setdefault(fact.subject_id, []).append(fact)

    generated: dict[
        tuple[tuple[tuple[str, str], ...], str, str],
        dict[str, tuple[tuple[_Fact, ...], _Fact]],
    ] = {}
    chained_generated: dict[
        tuple[str, str, str, str, str],
        dict[str, tuple[tuple[_Fact, _Fact], _Fact]],
    ] = {}
    generation_truncated = False

    def record_example(
        signature: tuple[tuple[tuple[str, str], ...], str, str],
        subject_id: str,
        premises: tuple[_Fact, ...],
        conclusion: _Fact,
    ) -> None:
        nonlocal generation_truncated
        if signature not in generated and len(generated) >= max_generated_candidates:
            generation_truncated = True
            return
        generated.setdefault(signature, {})[subject_id] = (premises, conclusion)

    for subject_id, subject_facts in by_subject.items():
        for conclusion in subject_facts:
            if not _matches_query(conclusion, query, labels):
                continue
            unique_premises = {
                (premise.predicate.casefold(), premise.object_id): premise
                for premise in subject_facts
                if (
                    premise.predicate.casefold() != conclusion.predicate.casefold()
                    or premise.object_id != conclusion.object_id
                )
            }
            candidates = sorted(
                unique_premises.values(),
                key=lambda item: (item.predicate.casefold(), item.object_id),
            )
            for premise in candidates:
                signature = (
                    ((premise.predicate, premise.object_id),),
                    conclusion.predicate,
                    conclusion.object_id,
                )
                record_example(signature, subject_id, (premise,), conclusion)

            premise_pairs = list(
                islice(
                    combinations(candidates, 2),
                    max_premise_pairs_per_conclusion + 1,
                )
            )
            if len(premise_pairs) > max_premise_pairs_per_conclusion:
                generation_truncated = True
                premise_pairs = premise_pairs[:max_premise_pairs_per_conclusion]
            for first, second in premise_pairs:
                premises = (first, second)
                signature = (
                    tuple(
                        (premise.predicate, premise.object_id)
                        for premise in premises
                    ),
                    conclusion.predicate,
                    conclusion.object_id,
                )
                record_example(signature, subject_id, premises, conclusion)

    def record_chained_example(
        signature: tuple[str, str, str, str, str],
        subject_id: str,
        first: _Fact,
        second: _Fact,
        conclusion: _Fact,
    ) -> None:
        nonlocal generation_truncated
        if (
            signature not in chained_generated
            and len(chained_generated) >= max_generated_candidates
        ):
            generation_truncated = True
            return
        chained_generated.setdefault(signature, {}).setdefault(
            subject_id, ((first, second), conclusion)
        )

    facts_by_subject = {
        subject_id: sorted(
            subject_facts,
            key=lambda item: (item.predicate.casefold(), item.object_id),
        )
        for subject_id, subject_facts in by_subject.items()
    }
    supported_fact_keys = {
        (fact.subject_id, fact.predicate.casefold(), fact.object_id)
        for fact in direct_supported
    }
    for conclusion in direct_supported:
        if not _matches_query(conclusion, query, labels):
            continue
        chains = list(
            islice(
                (
                    (first, second)
                    for first in facts_by_subject.get(conclusion.subject_id, ())
                    for second in facts_by_subject.get(first.object_id, ())
                    if (
                        first.proposition_id != conclusion.proposition_id
                        and second.proposition_id != conclusion.proposition_id
                    )
                ),
                max_premise_pairs_per_conclusion + 1,
            )
        )
        if len(chains) > max_premise_pairs_per_conclusion:
            generation_truncated = True
        for first, second in chains[:max_premise_pairs_per_conclusion]:
            signature = (
                first.predicate,
                second.predicate,
                second.object_id,
                conclusion.predicate,
                conclusion.object_id,
            )
            record_chained_example(
                signature,
                conclusion.subject_id,
                first,
                second,
                conclusion,
            )

    candidate_groups = {
        premise_count: sorted(
            (
                (signature, examples)
                for signature, examples in generated.items()
                if len(signature[0]) == premise_count
                and len(examples) >= min_examples
            ),
            key=lambda item: (-len(item[1]), item[0]),
        )
        for premise_count in (1, 2)
    }
    chained_candidates = sorted(
        (
            (signature, examples)
            for signature, examples in chained_generated.items()
            if len(examples) >= min_examples
        ),
        key=lambda item: (-len(item[1]), item[0]),
    )
    ordered_candidates = []
    for index in range(max(map(len, candidate_groups.values()), default=0)):
        for premise_count in (1, 2):
            group = candidate_groups[premise_count]
            if index < len(group):
                ordered_candidates.append(group[index])

    evaluated: list[DeliberatedRule] = []
    simple_candidate_limit = (
        max_candidates
        if not chained_candidates
        else max(1, max_candidates // 2)
    )
    for (premise_signature, conclusion_predicate, conclusion_object), examples in ordered_candidates:
        conclusion_label = _safe_label(labels.get(conclusion_object, conclusion_object))
        premise_labels = tuple(
            _safe_label(labels.get(object_id, object_id))
            for _, object_id in premise_signature
        )
        if conclusion_label is None or any(label is None for label in premise_labels):
            continue
        premise_text = " AND ".join(
            f"(?SUBJECT {predicate} {label})"
            for (predicate, _), label in zip(
                premise_signature, premise_labels, strict=True
            )
        )
        readable_rule = (
            f"{premise_text} => "
            f"(?SUBJECT {conclusion_predicate} {conclusion_label})"
        )
        premise_patterns = tuple(
            TriplePattern(
                Variable("SUBJECT"),
                predicate,
                object_id,
                scope=Scope.INDIVIDUAL,
                quantification=Quantification.NONE,
                polarity=Polarity.POSITIVE,
                context=query.context,
                context_is_set=True,
            )
            for predicate, object_id in premise_signature
        )
        conclusion_pattern = TriplePattern(
            Variable("SUBJECT"),
            conclusion_predicate,
            conclusion_object,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            polarity=Polarity.POSITIVE,
            context=query.context,
            context_is_set=True,
        )
        digest_premises: object = (
            list(premise_signature[0])
            if len(premise_signature) == 1
            else premise_signature
        )
        rule_digest = hashlib.sha256(
            json.dumps(
                [
                    digest_premises,
                    conclusion_predicate,
                    conclusion_object,
                    query.context,
                ],
                ensure_ascii=True,
            ).encode("utf-8")
        ).hexdigest()[:16]
        rule = TripleRule(
            f"learned:{rule_digest}",
            premise_patterns,
            conclusion_pattern,
            safety=RuleSafety.DEFEASIBLE,
        )

        premise_subject_sets = [
            {
                fact.subject_id
                for fact in direct_supported
                if fact.predicate.casefold() == predicate.casefold()
                and fact.object_id == object_id
            }
            for predicate, object_id in premise_signature
        ]
        applicable_subjects = set.intersection(*premise_subject_sets)
        confirming_subjects: set[str] = set()
        counterexample_cases: set[str] = set()
        open_subjects: set[str] = set()
        already_inferred_subjects: set[str] = set()
        challenging_evidence: list[str] = []
        for subject_id in applicable_subjects:
            positive_outcomes = all_outcomes.get(
                (subject_id, conclusion_predicate.casefold(), conclusion_object, Polarity.POSITIVE),
                [],
            )
            negative_outcomes = all_outcomes.get(
                (subject_id, conclusion_predicate.casefold(), conclusion_object, Polarity.NEGATIVE),
                [],
            )
            positive_challenges = [
                outcome for outcome in positive_outcomes
                if EvidenceStance.CHALLENGES in outcome.evidence_stances
            ]
            negative_support = [
                outcome for outcome in negative_outcomes
                if EvidenceStance.SUPPORTS in outcome.evidence_stances
            ]
            positive_assessment = (
                core.assessment_for(PropositionId(positive_outcomes[0].proposition_id))
                if positive_outcomes
                else PropositionAssessment.UNKNOWN
            )
            if (
                positive_assessment is PropositionAssessment.SUPPORTED
                and not negative_support
            ):
                confirming_subjects.add(subject_id)
            elif (
                positive_assessment
                in {PropositionAssessment.CHALLENGED, PropositionAssessment.CONFLICTING}
                or negative_support
            ):
                subject_label = _safe_label(labels.get(subject_id, subject_id)) or subject_id
                object_label = _safe_label(labels.get(conclusion_object, conclusion_object)) or conclusion_object
                for _ in positive_challenges:
                    counterexample_cases.add(
                        f"challenge recorded for ({subject_label} "
                        f"{conclusion_predicate} {object_label})"
                    )
                for outcome in negative_support:
                    counterexample_cases.add(
                        f"explicit negative evidence for ({subject_label} "
                        f"{conclusion_predicate} {object_label})"
                    )
                for outcome in (*positive_challenges, *negative_support):
                    challenging_evidence.extend(outcome.evidence_ids)
            elif positive_assessment is PropositionAssessment.INFERRED:
                already_inferred_subjects.add(subject_id)
            else:
                open_subjects.add(subject_id)

        support_evidence = [
            evidence_id
            for premises, conclusion in examples.values()
            for evidence_id in (
                *(item for premise in premises for item in premise.evidence_ids),
                *conclusion.evidence_ids,
            )
            if (
                evidence_id not in challenging_evidence
                and evidence_stances[evidence_id] is EvidenceStance.SUPPORTS
            )
        ]
        hypothesis = interface.propose_inductive_rule(
            rule,
            interpretation=readable_rule,
            supporting_evidence_ids=support_evidence,
            challenging_evidence_ids=challenging_evidence,
        )

        predictions = _predictions_for_query(
            query,
            applicable_subjects,
            open_subjects,
            labels,
            conclusion_predicate,
            conclusion_object,
            query.context,
        )
        rendered_examples = tuple(
            _render_example(
                subject_id,
                premises,
                conclusion,
                labels,
            )
            for subject_id, (premises, conclusion) in sorted(
                examples.items(),
                key=lambda item: labels.get(item[0], item[0]).casefold(),
            )[:5]
        )
        evaluated.append(
            DeliberatedRule(
                hypothesis.id,
                hypothesis.status.value,
                rule.name,
                readable_rule,
                len(examples),
                rendered_examples,
                len(applicable_subjects),
                len(confirming_subjects),
                tuple(sorted(counterexample_cases)),
                tuple(sorted(labels.get(item, item) for item in open_subjects)),
                tuple(sorted(labels.get(item, item) for item in already_inferred_subjects)),
                predictions,
                _rule_strategy(rule),
                *_reasoning_feedback(interface, rule.name, _rule_strategy(rule), query.context),
            )
        )
        if len(evaluated) >= simple_candidate_limit:
            truncated = True
            break

    for signature, examples in chained_candidates:
        if len(evaluated) >= max_candidates:
            truncated = True
            break
        (
            first_predicate,
            second_predicate,
            second_object,
            conclusion_predicate,
            conclusion_object,
        ) = signature
        middle_label = "MIDPOINT"
        second_object_label = _safe_label(labels.get(second_object, second_object))
        conclusion_label = _safe_label(labels.get(conclusion_object, conclusion_object))
        if second_object_label is None or conclusion_label is None:
            continue
        rule_text = (
            f"(?SUBJECT {first_predicate} ?{middle_label}) AND "
            f"(?{middle_label} {second_predicate} {second_object_label}) => "
            f"(?SUBJECT {conclusion_predicate} {conclusion_label})"
        )
        premise_patterns = (
            TriplePattern(
                Variable("SUBJECT"),
                first_predicate,
                Variable(middle_label),
                scope=Scope.INDIVIDUAL,
                quantification=Quantification.NONE,
                polarity=Polarity.POSITIVE,
                context=query.context,
                context_is_set=True,
            ),
            TriplePattern(
                Variable(middle_label),
                second_predicate,
                second_object,
                scope=Scope.INDIVIDUAL,
                quantification=Quantification.NONE,
                polarity=Polarity.POSITIVE,
                context=query.context,
                context_is_set=True,
            ),
        )
        conclusion_pattern = TriplePattern(
            Variable("SUBJECT"),
            conclusion_predicate,
            conclusion_object,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            polarity=Polarity.POSITIVE,
            context=query.context,
            context_is_set=True,
        )
        digest = hashlib.sha256(
            json.dumps([signature, query.context], ensure_ascii=True).encode("utf-8")
        ).hexdigest()[:16]
        rule = TripleRule(
            f"learned:{digest}",
            premise_patterns,
            conclusion_pattern,
            safety=RuleSafety.DEFEASIBLE,
        )

        applicable_subjects: set[str] = set()
        for first in direct_supported:
            if (
                first.predicate.casefold() == first_predicate.casefold()
                and (
                    first.object_id,
                    second_predicate.casefold(),
                    second_object,
                )
                in supported_fact_keys
            ):
                applicable_subjects.add(first.subject_id)

        confirming_subjects: set[str] = set()
        counterexample_cases: set[str] = set()
        open_subjects: set[str] = set()
        already_inferred_subjects: set[str] = set()
        challenging_evidence: list[str] = []
        for subject_id in applicable_subjects:
            positive_outcomes = all_outcomes.get(
                (subject_id, conclusion_predicate.casefold(), conclusion_object, Polarity.POSITIVE),
                [],
            )
            negative_outcomes = all_outcomes.get(
                (subject_id, conclusion_predicate.casefold(), conclusion_object, Polarity.NEGATIVE),
                [],
            )
            positive_challenges = [
                outcome for outcome in positive_outcomes
                if EvidenceStance.CHALLENGES in outcome.evidence_stances
            ]
            negative_support = [
                outcome for outcome in negative_outcomes
                if EvidenceStance.SUPPORTS in outcome.evidence_stances
            ]
            subject_label = _safe_label(labels.get(subject_id, subject_id)) or subject_id
            object_label = (
                _safe_label(labels.get(conclusion_object, conclusion_object))
                or conclusion_object
            )
            positive_assessment = (
                core.assessment_for(PropositionId(positive_outcomes[0].proposition_id))
                if positive_outcomes
                else PropositionAssessment.UNKNOWN
            )
            if (
                positive_assessment is PropositionAssessment.SUPPORTED
                and not negative_support
            ):
                confirming_subjects.add(subject_id)
            elif (
                positive_assessment
                in {PropositionAssessment.CHALLENGED, PropositionAssessment.CONFLICTING}
                or negative_support
            ):
                for _ in positive_challenges:
                    counterexample_cases.add(
                        f"challenge recorded for ({subject_label} "
                        f"{conclusion_predicate} {object_label})"
                    )
                for _ in negative_support:
                    counterexample_cases.add(
                        f"explicit negative evidence for ({subject_label} "
                        f"{conclusion_predicate} {object_label})"
                    )
                for outcome in (*positive_challenges, *negative_support):
                    challenging_evidence.extend(outcome.evidence_ids)
            elif positive_assessment is PropositionAssessment.INFERRED:
                already_inferred_subjects.add(subject_id)
            else:
                open_subjects.add(subject_id)

        support_evidence = [
            evidence_id
            for (premises, conclusion) in examples.values()
            for evidence_id in (
                *(item for premise in premises for item in premise.evidence_ids),
                *conclusion.evidence_ids,
            )
            if (
                evidence_id not in challenging_evidence
                and evidence_stances[evidence_id] is EvidenceStance.SUPPORTS
            )
        ]
        hypothesis = interface.propose_inductive_rule(
            rule,
            interpretation=rule_text,
            supporting_evidence_ids=support_evidence,
            challenging_evidence_ids=challenging_evidence,
        )
        predictions = _predictions_for_query(
            query,
            applicable_subjects,
            open_subjects,
            labels,
            conclusion_predicate,
            conclusion_object,
            query.context,
        )
        rendered_examples = tuple(
            _render_example(subject_id, premises, conclusion, labels)
            for subject_id, (premises, conclusion) in sorted(
                examples.items(),
                key=lambda item: labels.get(item[0], item[0]).casefold(),
            )[:5]
        )
        evaluated.append(
            DeliberatedRule(
                hypothesis.id,
                hypothesis.status.value,
                rule.name,
                rule_text,
                len(examples),
                rendered_examples,
                len(applicable_subjects),
                len(confirming_subjects),
                tuple(sorted(counterexample_cases)),
                tuple(sorted(labels.get(item, item) for item in open_subjects)),
                tuple(sorted(labels.get(item, item) for item in already_inferred_subjects)),
                predictions,
                _rule_strategy(rule),
                *_reasoning_feedback(interface, rule.name, _rule_strategy(rule), query.context),
            )
        )

    evaluated.sort(
        key=lambda item: (
            -item.feedback_score,
            -len(item.predictions),
            -item.example_count,
            len(item.counterexamples),
            item.rule_name,
        )
    )
    return DeliberationReport(
        tuple(evaluated[:max_results]),
        scanned_count,
        truncated or generation_truncated or len(evaluated) > max_results,
    )


def _rule_strategy(rule: TripleRule) -> str:
    if len(rule.premises) == 1:
        return "single-premise"
    first, second = rule.premises
    if (
        isinstance(first.object, Variable)
        and isinstance(second.subject, Variable)
        and first.object.name == second.subject.name
    ):
        return "relationship-chain"
    return "two-premise"


def _reasoning_feedback(
    interface: DeveloperInterface,
    rule_name: str,
    strategy: str,
    context: str | None,
) -> tuple[int, float, str]:
    count, score, scope = interface.workspace.adaptation.reasoning_feedback_value(
        context=context or "__unscoped__",
        action=f"reasoning-rule:{rule_name}",
        strategy=strategy,
    )
    return count, float(score), scope


def _matches_query(
    fact: _Fact,
    query: QueryPattern,
    labels: dict[str, str],
) -> bool:
    if query.predicate is not None and fact.predicate.casefold() != query.predicate.casefold():
        return False
    if query.object is not None and labels.get(fact.object_id, "").casefold() != query.object.casefold():
        return False
    return True


def _predictions_for_query(
    query: QueryPattern,
    applicable_subjects: set[str],
    open_subjects: set[str],
    labels: dict[str, str],
    conclusion_predicate: str,
    conclusion_object: str,
    context: str | None,
) -> tuple[str, ...]:
    if query.predicate is not None and conclusion_predicate.casefold() != query.predicate.casefold():
        return ()
    object_label = labels.get(conclusion_object, "")
    if query.object is not None and object_label.casefold() != query.object.casefold():
        return ()

    if query.subject is None:
        selected = sorted(open_subjects)[:5]
    else:
        selected = [
            subject_id for subject_id in applicable_subjects
            if labels.get(subject_id, "").casefold() == query.subject.casefold()
            and subject_id in open_subjects
        ]
    results = []
    for subject_id in selected:
        subject_label = _safe_label(labels.get(subject_id, subject_id))
        if subject_label is None:
            continue
        statement = f"({subject_label} {conclusion_predicate} {_safe_label(object_label)})"
        if context is not None:
            statement = f"context={json.dumps(context)} {statement}"
        results.append(statement)
    return tuple(results)


def _safe_label(value: str | None) -> str | None:
    if not value:
        return None
    normalized = re.sub(r"[^A-Z0-9_]+", "_", value.strip().upper()).strip("_")
    if not normalized or not normalized[0].isalpha():
        return None
    return normalized


def _render_example(
    subject_id: str,
    premises: tuple[_Fact, ...],
    conclusion: _Fact,
    labels: dict[str, str],
) -> str:
    subject = _safe_label(labels.get(subject_id, subject_id)) or subject_id
    premise_text = " AND ".join(
        f"({subject} {premise.predicate} "
        f"{_safe_label(labels.get(premise.object_id, premise.object_id)) or premise.object_id})"
        for premise in premises
    )
    conclusion_object = (
        _safe_label(labels.get(conclusion.object_id, conclusion.object_id))
        or conclusion.object_id
    )
    return (
        f"{premise_text} AND "
        f"({subject} {conclusion.predicate} {conclusion_object})"
    )
