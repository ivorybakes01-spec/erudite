"""Rule-revision validation and bounded prediction comparison helpers."""

"""Bounded, inspectable orchestration of existing reasoning services."""

from __future__ import annotations

from dataclasses import dataclass, replace
import json
import re
from typing import TYPE_CHECKING, Callable
from uuid import uuid4

if TYPE_CHECKING:
    from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.adaptation import (
    CorrectionDiagnosisRating,
    ErrorAnalysis,
    FeedbackRecord,
    ReasoningTraceSnapshot,
    RuleRevisionTestRecord,
    snapshot_reasoning_trace,
)
from eru.knowledge.core.abduction import AbductiveCandidate
from eru.knowledge.core.deliberation import (
    DeliberatedRule,
    deliberate_on_query,
)
from eru.knowledge.core.planning import PlanResult, PlanningPattern
from eru.knowledge.core.operation_selection import OperationProposal
from eru.knowledge.core.semantic_core import (
    Argument,
    Concept,
    Evidence,
    EvidenceOrigin,
    EvidenceStance,
    Polarity,
    Proposition,
    PropositionAssessment,
    PropositionId,
    Quantification,
    ReferentId,
    SemanticCore,
    Scope,
)
from eru.knowledge.core.triple_rules import (
    InferenceRun,
    PatternTerm,
    TriplePattern,
    TripleRule,
    TripleRuleEngine,
    Variable,
)
from eru.knowledge.core.triple_reasoner import TripleReasoner
from eru.knowledge.core.reasoning_models import (
    CorrectionReview,
    EvidenceContrast,
    EvidenceSourceProfile,
    GoalAssessment,
    InformationGap,
    OperationApplicabilityDiagnostic,
    OperationCandidateScore,
    OperationOutcome,
    OperationSelectionRecord,
    PotentialReasoningError,
    QueryMatch,
    QueryPatternResult,
    ReasoningAdequacyReview,
    ReasoningAdequacyStatus,
    ReasoningOperation,
    ReasoningPlan,
    ReasoningQueryPattern,
    ReasoningReport,
    ReasoningState,
    ReasoningStatus,
    ReasoningStep,
    ReasoningTask,
    RuleRevisionTestResult,
    RuleValidationResult,
    StopReason,
)


from eru.knowledge.core.reasoning_support import (
    _are_opposite_claims,
    _has_direct_support,
    _matching_proposition,
    _referent_label,
    _render_proposition,
    _rules_scoped_to,
)

def _validate_feedback_rules(
    interface: DeveloperInterface,
    feedback: FeedbackRecord,
) -> tuple[RuleValidationResult, ...]:
    if feedback.previous_trace is None:
        return ()
    prior_rule_names = {
        derivation.rule
        for node in feedback.previous_trace.nodes
        for derivation in node.derivations
    }
    definitions = dict(feedback.previous_rule_definitions)
    if not prior_rule_names or not definitions:
        return ()

    original_core = interface.workspace.reasoner.core
    target = original_core.get_proposition(
        PropositionId(feedback.actual_proposition_id)
    )
    if target is None:
        raise RuntimeError(f"feedback target disappeared: {feedback.actual_proposition_id}")

    registered_rules = {rule.name: rule for rule in interface.rules()}
    validations: list[RuleValidationResult] = []
    for rule_name in sorted(prior_rule_names & definitions.keys()):
        saved = json.loads(definitions[rule_name])
        if not isinstance(saved, dict):
            raise RuntimeError(f"saved rule definition is invalid: {rule_name}")
        rule = TripleRule.from_dict(saved)
        if not _rules_scoped_to((rule,), target.context):
            validations.append(
                RuleValidationResult(
                    rule_name,
                    False,
                    0,
                    (),
                    (),
                    "Rule validation was skipped because its patterns are not all explicitly scoped to the feedback context.",
                )
            )
            continue

        current_rule = registered_rules.get(rule_name)
        if current_rule is None:
            validations.append(
                RuleValidationResult(
                    rule_name,
                    False,
                    0,
                    (),
                    (),
                    "Rule validation was skipped because the feedback-time rule is no longer registered.",
                )
            )
            continue
        if current_rule != rule:
            validations.append(
                RuleValidationResult(
                    rule_name,
                    False,
                    0,
                    (),
                    (),
                    "Rule validation was skipped because its current definition differs from the feedback-time rule.",
                )
            )
            continue

        sandbox = TripleReasoner.from_dict(interface.workspace.reasoner.to_dict())
        sandbox.core.remove_rule_engine_derivations(
            (rule_name,),
            context_scope=(target.context,),
        )
        engine = TripleRuleEngine(sandbox)
        results = engine.apply(rule, max_new=100)
        predictions = tuple(
            _render_proposition(sandbox, result.conclusion.id)
            for result in results
        )
        counterexamples = tuple(
            sorted(
                str(candidate.id)
                for result in results
                for candidate in original_core.propositions()
                if _are_opposite_claims(
                    candidate,
                    result.conclusion,
                )
                and original_core.assessment_for(candidate.id)
                is PropositionAssessment.SUPPORTED
                and any(
                    evidence.stance is EvidenceStance.SUPPORTS
                    for evidence in original_core.evidence_for(candidate.id)
                )
            )
        )
        validations.append(
            RuleValidationResult(
                rule_name,
                True,
                len(results),
                predictions,
                counterexamples,
                "Rule was applied in an isolated copy using current supported/inferred premises; counterexamples are directly supported opposite claims in the original workspace. This is a bounded diagnostic, not rule approval.",
            )
        )
    return tuple(validations)


def _are_opposite_claims(
    candidate: Proposition,
    predicted: Proposition,
) -> bool:
    return (
        candidate.context == predicted.context
        and candidate.predicate.casefold() == predicted.predicate.casefold()
        and candidate.polarity is not predicted.polarity
        and candidate.scope is predicted.scope
        and candidate.quantification is predicted.quantification
        and candidate.data == predicted.data
        and tuple(
            (argument.role, str(argument.referent))
            for argument in candidate.arguments
        )
        == tuple(
            (argument.role, str(argument.referent))
            for argument in predicted.arguments
        )
    )


def _has_direct_support(
    core: SemanticCore,
    proposition_id: PropositionId,
) -> bool:
    return any(
        evidence.stance is EvidenceStance.SUPPORTS
        for evidence in core.evidence_for(proposition_id)
    )


def _matching_proposition(
    core: SemanticCore,
    proposed: Proposition,
) -> Proposition | None:
    return next(
        (
            candidate
            for candidate in core.propositions()
            if candidate.predicate == proposed.predicate
            and candidate.arguments == proposed.arguments
            and candidate.polarity is proposed.polarity
            and candidate.scope is proposed.scope
            and candidate.quantification is proposed.quantification
            and candidate.context == proposed.context
            and candidate.data == proposed.data
        ),
        None,
    )


def _test_held_out_predictions(
    interface: DeveloperInterface,
    revised_rule: TripleRule,
    context: str | None,
    directly_supported_prediction_ids: tuple[str, ...],
    *,
    max_conclusions: int,
    max_examples: int = 20,
) -> tuple[str, ...]:
    """Leave out direct conclusion evidence, then check whether premises predict it."""
    core = interface.workspace.reasoner.core
    targets = tuple(
        proposition
        for proposition_id in directly_supported_prediction_ids[:max_examples]
        if (proposition := core.get_proposition(PropositionId(proposition_id)))
        is not None
    )
    if not targets:
        return (
            "No directly supported revised-rule prediction was available for leave-one-conclusion-evidence-out checks.",
        )

    scoped_rule_names = tuple(
        rule.name for rule in _rules_scoped_to(interface.rules(), context)
    )
    results = [
        f"Held out conclusion evidence for {len(targets)} directly supported prediction(s) "
        f"(maximum {max_examples}); each replay is capped at {max_conclusions} conclusions."
    ]
    for target in targets:
        snapshot = interface.workspace.reasoner.to_dict()
        core_snapshot = snapshot.get("core")
        if not isinstance(core_snapshot, dict):
            raise RuntimeError("reasoner snapshot has no semantic core")
        target_id = str(target.id)
        evidence = core_snapshot.get("evidence")
        if not isinstance(evidence, list):
            raise RuntimeError("semantic core snapshot evidence is invalid")
        held_out_evidence_ids = {
            item.get("id")
            for item in evidence
            if isinstance(item, dict) and item.get("proposition_id") == target_id
        }
        core_snapshot["evidence"] = [
            item
            for item in evidence
            if not isinstance(item, dict) or item.get("proposition_id") != target_id
        ]
        for collection_name in (
            "quantity_measurements",
            "spatial_positions",
            "spatial_regions",
        ):
            collection = core_snapshot.get(collection_name, [])
            if isinstance(collection, list):
                core_snapshot[collection_name] = [
                    item
                    for item in collection
                    if not isinstance(item, dict)
                    or item.get("evidence_id") not in held_out_evidence_ids
                ]
        derivations = core_snapshot.get("derivations")
        if not isinstance(derivations, list):
            raise RuntimeError("semantic core snapshot derivations are invalid")
        core_snapshot["derivations"] = [
            item
            for item in derivations
            if not isinstance(item, dict) or item.get("conclusion") != target_id
        ]
        sandbox = TripleReasoner.from_dict(snapshot)
        sandbox.core.remove_rule_engine_derivations(
            scoped_rule_names,
            context_scope=(context,),
        )
        predictions = TripleRuleEngine(sandbox).apply(
            revised_rule,
            max_new=max_conclusions + 1,
        )
        matched = any(
            _matching_proposition(core, item.conclusion) is not None
            and str(_matching_proposition(core, item.conclusion).id) == target_id
            for item in predictions
        )
        label = _render_proposition(interface.workspace.reasoner, target.id)
        result = "PREDICTED_WITH_EVIDENCE_WITHHELD" if matched else "NOT_PREDICTED"
        results.append(f"{target_id}: {result} {label}")
        if len(predictions) > max_conclusions:
            results.append(f"{target_id}: replay exceeded its conclusion cap.")
    if len(directly_supported_prediction_ids) > len(targets):
        results.append("Held-out checking stopped at its example cap.")
    return tuple(results)


def _compare_related_rule_predictions(
    interface: DeveloperInterface,
    original_rule: TripleRule,
    revised_rule: TripleRule,
    context: str | None,
    *,
    max_conclusions: int,
) -> tuple[str, ...]:
    """Compare linked rule outputs after replaying each revision in isolation."""
    scoped_rules = _rules_scoped_to(interface.rules(), context)
    def rule_predicates(rule: TripleRule) -> set[str]:
        return {
            pattern.predicate.casefold()
            for pattern in (*rule.premises, rule.conclusion, *rule.exceptions)
        }

    connected_predicates = rule_predicates(revised_rule)
    unvisited_rules = {
        rule.name: rule
        for rule in scoped_rules
        if rule.name != original_rule.name
    }
    related_rules_list: list[TripleRule] = []
    related_rules_truncated = False
    while True:
        newly_connected = sorted(
            (
                rule
                for rule in unvisited_rules.values()
                if rule_predicates(rule) & connected_predicates
            ),
            key=lambda item: item.name,
        )
        if not newly_connected:
            break
        for rule in newly_connected:
            unvisited_rules.pop(rule.name)
            if len(related_rules_list) >= 20:
                related_rules_truncated = True
                continue
            related_rules_list.append(rule)
            connected_predicates.update(rule_predicates(rule))
    related_rules = tuple(related_rules_list)
    if not related_rules:
        return (
            "No other context-scoped registered rule shares a premise or conclusion predicate with this revision.",
        )

    managed_rule_names = tuple(rule.name for rule in scoped_rules)

    def replay(primary_rule: TripleRule) -> tuple[dict[str, set[str]], bool]:
        reasoner = TripleReasoner.from_dict(
            interface.workspace.reasoner.to_dict()
        )
        reasoner.core.remove_rule_engine_derivations(
            managed_rule_names,
            context_scope=(context,),
        )
        TripleRuleEngine(reasoner).apply(
            primary_rule,
            max_new=max_conclusions + 1,
        )
        predictions: dict[str, set[str]] = {
            rule.name: set() for rule in related_rules
        }
        used = 0
        truncated = False
        for _ in range(max(1, len(related_rules))):
            pass_progress = False
            for rule in related_rules:
                remaining = max_conclusions - used
                if remaining <= 0:
                    truncated = True
                    break
                run = TripleRuleEngine(reasoner).apply(
                    rule,
                    max_new=remaining + 1,
                )
                accepted = run[:remaining]
                for inference in accepted:
                    predictions[rule.name].add(
                        _render_proposition(reasoner, inference.conclusion.id)
                    )
                used += len(accepted)
                pass_progress = pass_progress or bool(accepted)
                if len(run) > remaining:
                    truncated = True
                    break
            if truncated or not pass_progress:
                break
        return predictions, truncated

    original_predictions, original_truncated = replay(original_rule)
    revised_predictions, revised_truncated = replay(revised_rule)
    results = [
        (
            f"Related-rule replay compared {len(related_rules)} transitively "
            f"predicate-connected rule(s) with a budget of {max_conclusions} "
            "new conclusions per replay and a 20-rule cap."
        )
    ]
    for rule in related_rules:
        before = original_predictions[rule.name]
        after = revised_predictions[rule.name]
        added = sorted(after - before)
        removed = sorted(before - after)
        if added or removed:
            parts = []
            if added:
                parts.append("candidate adds " + " | ".join(added))
            if removed:
                parts.append("candidate removes " + " | ".join(removed))
            results.append(f"{rule.name}: " + "; ".join(parts))
        else:
            results.append(
                f"{rule.name}: no changed predictions under the bounded replay."
            )
    if original_truncated or revised_truncated or related_rules_truncated:
        results.append("Related-rule replay was truncated by its rule or conclusion budget.")
    return tuple(results)


def _test_generated_rule_examples(
    interface: DeveloperInterface,
    rule: TripleRule,
    context: str | None,
    example_count: int,
) -> tuple[str, ...]:
    if rule.exceptions and example_count < 2:
        raise ValueError(
            "rules with exceptions require at least two generated examples"
        )
    patterns = (*rule.premises, *rule.exceptions, rule.conclusion)
    if any(
        isinstance(term, TriplePattern)
        for pattern in patterns
        for term in (pattern.subject, pattern.object, *(value for _, value in pattern.roles))
    ):
        raise ValueError(
            "generated rule tests currently require flat, non-nested patterns"
        )

    scenarios: list[
        tuple[str, int | None, bool, int | None, tuple[int, str] | None]
    ] = [("positive-control", None, False, None, None)]
    if rule.exceptions:
        scenarios.append(("exception-block", None, True, None, None))
    for premise_index in range(len(rule.premises)):
        scenarios.append(
            (f"missing-premise-{premise_index + 1}", premise_index, False, None, None)
        )
    for premise_index in range(len(rule.premises)):
        scenarios.append(
            (f"wrong-context-premise-{premise_index + 1}", None, False, premise_index, None)
        )
    premise_variables = [
        {
            term.name
            for term in (
                pattern.subject,
                pattern.object,
                *(value for _, value in pattern.roles),
            )
            if isinstance(term, Variable)
        }
        for pattern in rule.premises
    ]
    for variable in sorted(set.union(*premise_variables) if premise_variables else set()):
        occurrences = [
            index
            for index, variables in enumerate(premise_variables)
            if variable in variables
        ]
        if len(occurrences) > 1:
            for premise_index in occurrences[1:]:
                scenarios.append(
                    (
                        f"binding-mismatch-{variable}-premise-{premise_index + 1}",
                        None,
                        False,
                        None,
                        (premise_index, variable),
                    )
                )
    scenario_index = 0
    while len(scenarios) < example_count:
        scenario_index += 1
        scenario_name = (
            f"positive-alias-all-{scenario_index}"
            if scenario_index == 1
            else f"positive-alias-groups-{scenario_index}"
        )
        scenarios.append(
            (scenario_name, None, False, None, None)
        )
    scenarios = scenarios[:example_count]

    results: list[str] = []
    source_core = interface.workspace.reasoner.core
    for index, (
        scenario_name,
        missing_premise,
        is_exception_case,
        wrong_context_premise,
        binding_mismatch,
    ) in enumerate(scenarios):
        sandbox = TripleReasoner()
        constant_bindings: dict[str, str] = {}
        for pattern in patterns:
            for term in (
                pattern.subject,
                pattern.object,
                *(value for _, value in pattern.roles),
            ):
                if isinstance(term, str) and term not in constant_bindings:
                    referent = source_core.resolve_referent(term)
                    if not isinstance(referent, Concept):
                        raise ValueError(
                            "generated rule tests currently require concept-valued literal terms"
                        )
                    constant_bindings[term] = str(
                        sandbox.entity(
                            f"REVISION_TEST_CONSTANT_{index + 1}_{referent.label}"
                        ).id
                    )

        def map_term(term: PatternTerm) -> PatternTerm:
            if isinstance(term, str):
                return constant_bindings[term]
            return term

        def map_pattern(pattern: TriplePattern) -> TriplePattern:
            return TriplePattern(
                map_term(pattern.subject),
                pattern.predicate,
                map_term(pattern.object),
                tuple(
                    (role, map_term(term))
                    for role, term in pattern.roles
                ),
                pattern.scope,
                pattern.quantification,
                pattern.polarity,
                pattern.context,
                pattern.context_is_set,
            )

        generated_rule = TripleRule(
            rule.name,
            tuple(map_pattern(pattern) for pattern in rule.premises),
            map_pattern(rule.conclusion),
            rule.safety,
            tuple(map_pattern(pattern) for pattern in rule.exceptions),
        )
        default_bindings = {
            variable: sandbox.entity(
                f"REVISION_TEST_{re.sub(r'[^A-Z0-9_]+', '_', rule.name.upper())}_{index + 1}_{re.sub(r'[^A-Z0-9_]+', '_', variable.upper())}"
            ).id
            for variable in generated_rule.variables
        }
        if scenario_name.startswith("positive-alias-"):
            variables = generated_rule.variables
            if len(variables) > 1:
                if scenario_name.startswith("positive-alias-all-"):
                    shared = default_bindings[variables[0]]
                    for variable in variables[1:]:
                        default_bindings[variable] = shared
                elif len(variables) > 2:
                    even_anchor = default_bindings[variables[0]]
                    odd_anchor = default_bindings[variables[1]]
                    for variable_index, variable in enumerate(variables[2:], start=2):
                        default_bindings[variable] = (
                            even_anchor if variable_index % 2 == 0 else odd_anchor
                        )
                else:
                    default_bindings[variables[-1]] = default_bindings[variables[0]]

        def referent(
            term: PatternTerm,
            bindings: dict[str, ReferentId] | None = None,
        ) -> ReferentId:
            active_bindings = bindings or default_bindings
            if isinstance(term, Variable):
                return active_bindings[term.name]
            if isinstance(term, str):
                sandbox.core.resolve_referent(term)
                return term
            raise TypeError(f"unsupported generated rule term: {term!r}")

        def add_supported_pattern(
            pattern: TriplePattern,
            label: str,
            *,
            pattern_bindings: dict[str, ReferentId] | None = None,
            evidence_context: str | None = None,
            override_context: bool = False,
        ) -> None:
            arguments = [
                Argument("SUBJECT", referent(pattern.subject, pattern_bindings)),
                Argument("OBJECT", referent(pattern.object, pattern_bindings)),
            ]
            arguments.extend(
                Argument(role, referent(term, pattern_bindings))
                for role, term in pattern.roles
            )
            proposition = sandbox.core.create_proposition(
                pattern.predicate,
                tuple(arguments),
                polarity=pattern.polarity or Polarity.POSITIVE,
                scope=pattern.scope or Scope.INDIVIDUAL,
                quantification=pattern.quantification or Quantification.NONE,
                context=(
                    evidence_context
                    if override_context
                    else pattern.context
                    if pattern.context is not None
                    else context
                ),
            )
            sandbox.add_evidence(
                proposition.id,
                EvidenceStance.SUPPORTS,
                f"generated-rule-example:{rule.name}:{index + 1}:{label}",
                1.0,
                content="Synthetic premise generated only for isolated rule-revision testing.",
                origin=EvidenceOrigin.UNSPECIFIED,
            )

        for premise_index, premise in enumerate(generated_rule.premises):
            if premise_index == missing_premise:
                continue
            premise_bindings = dict(default_bindings)
            if binding_mismatch is not None and binding_mismatch[0] == premise_index:
                variable = binding_mismatch[1]
                premise_bindings[variable] = sandbox.entity(
                    f"REVISION_TEST_{rule.name}_{index + 1}_MISMATCH_{variable}"
                ).id
            wrong_context = wrong_context_premise == premise_index
            other_context = (
                f"{context or 'UNSCOPED'}::REVISION_TEST_OTHER_CONTEXT_{index + 1}"
            )
            add_supported_pattern(
                premise,
                f"premise-{premise_index + 1}",
                pattern_bindings=premise_bindings,
                evidence_context=other_context if wrong_context else None,
                override_context=wrong_context,
            )
        if scenario_name.startswith("positive-alias-"):
            unrelated = sandbox.core.create_proposition(
                "UNRELATED_GENERATED_FACT",
                (
                    Argument(
                        "SUBJECT",
                        sandbox.entity(
                            f"REVISION_TEST_UNRELATED_SUBJECT_{index + 1}"
                        ).id,
                    ),
                    Argument(
                        "OBJECT",
                        sandbox.entity(
                            f"REVISION_TEST_UNRELATED_OBJECT_{index + 1}"
                        ).id,
                    ),
                ),
                polarity=Polarity.POSITIVE,
                scope=Scope.INDIVIDUAL,
                quantification=Quantification.NONE,
                context=context,
            )
            sandbox.add_evidence(
                unrelated.id,
                EvidenceStance.SUPPORTS,
                f"generated-rule-example:{rule.name}:{index + 1}:unrelated-fact",
                1.0,
                content="Unrelated synthetic fact for noise-resistance testing.",
                origin=EvidenceOrigin.UNSPECIFIED,
            )
        if is_exception_case:
            for exception_index, exception in enumerate(generated_rule.exceptions, start=1):
                add_supported_pattern(exception, f"exception-{exception_index}")

        inferred = TripleRuleEngine(sandbox).apply(generated_rule, max_new=1)
        if inferred:
            result = _render_proposition(sandbox, inferred[0].conclusion.id)
            results.append(f"generated-{index + 1} [{scenario_name}]: INFERRED {result}")
        elif is_exception_case:
            results.append(f"generated-{index + 1} [{scenario_name}]: BLOCKED_BY_EXCEPTION")
        else:
            results.append(f"generated-{index + 1} [{scenario_name}]: NO_CONCLUSION")
    return tuple(results)


