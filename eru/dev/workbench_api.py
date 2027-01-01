"""HTTP API request dispatch for the local developer workbench.

The dispatcher owns endpoint-to-operation mapping and request validation.
Domain operations remain on the workbench facade and its dedicated services.
"""

from __future__ import annotations

from pathlib import Path
import json
from decimal import Decimal
from typing import Any
from uuid import uuid4

from eru.dev.interface import CBitInput, DeveloperInterface
from eru.dev.scenarios import run_scenario
from eru.knowledge.core.inference_rules import category_transitivity_rule, transitivity_rule
from eru.knowledge.core.mathematical_expression import parse_equation, solve_polynomial_equation
from eru.knowledge.core.cbit_mathematical_derivation import CBitMathematicalDeriver
from eru.knowledge.core.cbit_math_expression import CBitMathExpressionDeriver
from eru.knowledge.core.mathematical_algebra import Polynomial, solve_polynomial_equation_with_rational_roots
from eru.knowledge.core.semantic_core import (
    EvidenceOrigin,
    EvidenceStance,
    FrequencyQualifier,
    Polarity,
    PrevalenceQualifier,
    Quantification,
    Scope,
)
from eru.knowledge.core.structured_data import describe_structured_data, parse_structured_data
from eru.knowledge.lexical_base import OpenEnglishWordNet
from eru.knowledge.core.triple_rules import Variable
from eru.runtime.cbit_conversation import find_matching_cbits, find_matching_cbit_patterns, parse_cbit_query_pattern, parse_cbit_tuple
from eru.runtime.cbit_response import plan_cbit_response, realize_simple_english
from eru.runtime.natural_questions import answer_natural_question
from eru.runtime.cbit_question import answer_cbit_question, parse_cbit_question
from eru.translation.english_to_cbit import translate_sentence


def handle_workbench_request(
    workbench: Any, path: str, payload: dict[str, Any]
) -> tuple[int, Any]:
    with workbench.lock:
        if path == "/api/state":
            return 200, workbench.state()
        if path == "/api/translation/english-to-cbit":
            sentence = payload.get("sentence")
            if not isinstance(sentence, str) or not sentence.strip():
                raise ValueError("enter an English sentence")
            advanced = payload.get("advanced", False)
            if not isinstance(advanced, bool):
                raise TypeError("advanced must be a boolean")
            try:
                result = translate_sentence(sentence.strip(), include_debug=advanced)
            except (FileNotFoundError, RuntimeError) as error:
                return 503, {"error": str(error)}
            return 200, result
        if path == "/api/mathematics/solve-cbit":
            problem_id = payload.get("relationship_cbit_id")
            if not isinstance(problem_id, str) or not problem_id.strip():
                raise ValueError("enter the ID of a supported MATHEMATICAL_RELATION CBit")
            core = workbench.interface.workspace.reasoner.core
            outcome = CBitMathematicalDeriver(core).derive(problem_id.strip())
            result = outcome.calculation.result
            return 200, {
                "status": "SOLVED",
                "relationship_cbit_id": str(outcome.calculation.relationship_cbit_id),
                "operand_cbit_ids": [str(item) for item in outcome.calculation.operand_ids],
                "result_cbit_id": str(outcome.result_cbit_id),
                "derivation_id": str(outcome.derivation_id),
                "knowledge_assessment": core.assessment_for(outcome.result_cbit_id).value,
                "knowledge_status": core.status_for(outcome.result_cbit_id).value,
                "direct_evidence_count": len(core.evidence_for(outcome.result_cbit_id)),
                "relationship": result.relationship.value,
                "operation": result.operation,
                "operand_roles": list(result.operand_roles),
                "operand_values": [str(item) for item in result.operand_values],
                "operand_units": list(result.operand_units),
                "expression": result.trace.expression,
                "calculation_steps": [
                    {
                        "operator": step.operator,
                        "operands": [str(value) for value in step.operands],
                        "result": str(step.result),
                    }
                    for step in result.trace.steps
                ],
                "result": str(result.result),
                "result_unit": result.result_unit,
                "verified": outcome.verify(core),
                "premises": [
                    {"proposition_id": str(proposition_id), "evidence_id": str(evidence_id)}
                    for proposition_id, evidence_id in result.premises
                ],
            }
        if path == "/api/mathematics/solve-cbit-expression":
            source_id = payload.get("source_cbit_id")
            if not isinstance(source_id, str) or not source_id.strip():
                raise ValueError("enter the ID of a supported mathematical expression or equation CBit")
            core = workbench.interface.workspace.reasoner.core
            outcome = CBitMathExpressionDeriver(core).solve(source_id.strip())
            result = json.loads(outcome.payload)
            return 200, {
                "status": outcome.status,
                "source_cbit_id": str(outcome.source_cbit_id),
                "result_cbit_id": str(outcome.result_cbit_id),
                "derivation_id": str(outcome.derivation_id),
                "knowledge_assessment": core.assessment_for(outcome.result_cbit_id).value,
                "knowledge_status": core.status_for(outcome.result_cbit_id).value,
                "direct_evidence_count": len(core.evidence_for(outcome.result_cbit_id)),
                "result_data": result,
                "verified": outcome.verify(core),
            }
        if path == "/api/mathematics/solve":
            source = payload.get("equation")
            variable = payload.get("variable", "x")
            if not isinstance(source, str) or not source.strip():
                raise ValueError("enter an equation to solve")
            if not isinstance(variable, str) or not variable.isidentifier():
                raise ValueError("the variable must be a valid identifier")
            equation = parse_equation(source.strip())
            left = Polynomial.from_expression(equation.left, variable)
            right = Polynomial.from_expression(equation.right, variable)
            difference = left - right
            if difference.is_zero:
                raise ValueError("the equation is an identity with infinitely many solutions")
            if difference.degree <= 2:
                solution = solve_polynomial_equation(equation, variable)
                method = solution.method
            else:
                solution = solve_polynomial_equation_with_rational_roots(equation, variable)
                method = solution.method
            normalized_left = left.to_expression().to_notation()
            normalized_right = right.to_expression().to_notation()
            moved = difference.to_expression().to_notation()
            checks = []
            for value in solution.values:
                checks.append({
                    "value": str(value),
                    "left": str(equation.left.evaluate({variable: value})),
                    "right": str(equation.right.evaluate({variable: value})),
                    "verified": solution.verify(),
                })
            return 200, {
                "status": "SOLVED",
                "input": source.strip(),
                "variable": variable,
                "normalized_equation": f"{normalized_left} = {normalized_right}",
                "zero_form": f"{moved} = 0",
                "degree": difference.degree,
                "method": method,
                "steps": [
                    {"step": 1, "title": "Parse", "detail": "Convert both sides into a bounded mathematical expression tree."},
                    {"step": 2, "title": "Normalize", "detail": f"Left: {normalized_left}; right: {normalized_right}."},
                    {"step": 3, "title": "Rearrange", "detail": f"Move all terms to the left: {moved} = 0."},
                    {"step": 4, "title": "Solve", "detail": f"Use {method.replace('_', ' ').lower()} for a degree-{difference.degree} polynomial."},
                    {"step": 5, "title": "Verify", "detail": "Substitute every reported solution into the original equation."},
                ],
                "solutions": [str(value) for value in solution.values],
                "verification": checks,
                "verified": solution.verify(),
                "limitations": (
                    ["Higher-degree equations are solved only when rational-root extraction resolves every root."]
                    if difference.degree > 2 else
                    ["This solver handles real, univariate polynomial equations of degree one or two."]
                ),
            }
        if path == "/api/tools/invoke":
            return 200, workbench.invoke_tool(payload)
        if path == "/api/cbit/feedback":
            kind = payload.get("kind")
            direction = payload.get("direction")
            statement = payload.get("statement")
            rationale = payload.get("rationale")
            strength = payload.get("strength")
            if kind not in {"conclusion", "reasoning"}:
                raise ValueError("feedback kind must be conclusion or reasoning")
            if direction not in {"positive", "negative"}:
                raise ValueError("feedback direction must be positive or negative")
            if not isinstance(statement, str):
                raise TypeError("feedback statement must be a string")
            if not isinstance(rationale, str) or not rationale.strip():
                raise ValueError("explain why this conclusion or reasoning was good or bad")
            strengths = {"light": 0.25, "medium": 0.6, "strong": 1.0}
            if strength not in strengths:
                raise ValueError("feedback strength must be light, medium, or strong")

            value = parse_cbit_tuple(statement)
            if (
                value.extra_role is not None
                or value.extra_value is not None
                or value.extra_proposition is not None
                or value.modifier is not None
            ):
                raise ValueError("feedback currently applies to simple triple conclusions")
            confidence = strengths[strength]
            if kind == "conclusion":
                cbit = workbench.interface.observe(value).cbit
                evidence = workbench.interface.add_evidence(
                    cbit.id,
                    EvidenceStance.SUPPORTS
                    if direction == "positive"
                    else EvidenceStance.CHALLENGES,
                    "workbench:human-reasoning-review",
                    confidence,
                    origin=EvidenceOrigin.HUMAN_REVIEW,
                    content=rationale.strip(),
                )
                record = workbench.interface.inspect(cbit.id)
                balance = workbench.interface.workspace.reasoner.core.evidence_balance_for(
                    cbit.id
                )
                return 200, {
                    "message": (
                        f"Recorded {direction} conclusion feedback at {strength} "
                        f"strength. Support totals {balance.supporting_weight}; "
                        f"challenges total {balance.challenging_weight}. The CBIT "
                        f"is {record.assessment.value}."
                    ),
                    "kind": kind,
                    "statement": workbench._cbit_text(record),
                    "assessment": record.assessment.value,
                    "evidence_id": str(evidence.id),
                    "confidence": evidence.confidence,
                    "evidence_balance": {
                        "supporting": str(balance.direct_support_weight),
                        "challenging": str(balance.challenging_weight),
                        "derivation": str(balance.derivation_weight),
                        "total_supporting": str(balance.supporting_weight),
                    },
                    "rationale": rationale.strip(),
                }

            hypothesis_id = payload.get("hypothesis_id")
            if not isinstance(hypothesis_id, str) or not hypothesis_id.strip():
                raise ValueError("reasoning feedback needs its candidate hypothesis ID")
            hypothesis = workbench.interface.workspace.hypotheses.get(hypothesis_id)
            if hypothesis.target_kind != "INDUCTIVE_RULE":
                raise ValueError("reasoning feedback must target a learned rule candidate")
            if hypothesis.context != value.context:
                raise ValueError("reasoning feedback must stay in the candidate's context")
            rule = workbench.interface.candidate_rule(hypothesis_id)
            conclusion_object = rule.conclusion.object
            if (
                value.predicate.casefold() != rule.conclusion.predicate.casefold()
                or not isinstance(conclusion_object, str)
            ):
                raise ValueError("feedback statement does not match the candidate conclusion")
            resolved_object = workbench.interface.workspace.reasoner.core.resolve_referent(
                conclusion_object
            )
            object_label = getattr(resolved_object, "label", None) or str(conclusion_object)
            if object_label.casefold() != value.object.casefold():
                raise ValueError("feedback statement does not match the candidate conclusion")
            if len(rule.premises) == 1:
                strategy = "single-premise"
            elif (
                isinstance(rule.premises[0].object, Variable)
                and isinstance(rule.premises[1].subject, Variable)
                and rule.premises[0].object.name == rule.premises[1].subject.name
            ):
                strategy = "relationship-chain"
            else:
                strategy = "two-premise"
            if payload.get("strategy") != strategy:
                raise ValueError("feedback strategy does not match the candidate rule")
            context = value.context or "__unscoped__"
            reward = confidence if direction == "positive" else -confidence
            known_evidence_ids = {
                str(item.id)
                for item in workbench.interface.workspace.reasoner.core.evidences()
            }
            linked_evidence = tuple(
                item.evidence_id for item in hypothesis.evidence
                if item.evidence_id in known_evidence_ids
            )
            outcome = workbench.interface.record_decision_outcome(
                str(uuid4()),
                context,
                f"reasoning-rule:{rule.name}",
                reward,
                source="workbench:human-reasoning-review",
                evidence_ids=linked_evidence,
                notes=rationale.strip(),
                strategy=strategy,
            )
            count, score, scope = (
                workbench.interface.workspace.adaptation.reasoning_feedback_value(
                    context=context,
                    action=f"reasoning-rule:{rule.name}",
                    strategy=strategy,
                )
            )
            return 200, {
                "message": (
                    f"Recorded {direction} feedback about the reasoning approach "
                    f"at {strength} strength. This {scope} feedback now averages "
                    f"{score:+.2f} across {count} review(s); it changes future "
                    "candidate ranking, not the truth of the conclusion."
                ),
                "kind": kind,
                "hypothesis_id": hypothesis_id,
                "strategy": strategy,
                "reward": str(outcome.reward),
                "feedback_count": count,
                "feedback_score": str(score),
                "feedback_scope": scope,
                "rationale": rationale.strip(),
            }
        if path == "/api/cbit/validate":
            statement = payload.get("cbit")
            if not isinstance(statement, str) or not statement.strip():
                raise ValueError("enter one CBit tuple to validate")
            value = parse_cbit_tuple(statement.strip())
            core = workbench.interface.workspace.reasoner.core
            predicate_known = any(
                item.predicate.casefold() == value.predicate.casefold()
                for item in core.propositions()
            )
            matches = find_matching_cbits(workbench.interface, value)
            return 200, {
                "syntax_status": "VALID",
                "tuple": statement.strip(),
                "components": {
                    "subject": value.subject,
                    "predicate": value.predicate,
                    "object": value.object,
                    "context": value.context,
                    "fourth_role": value.extra_role,
                    "fourth_value": value.extra_value,
                    "fourth_proposition": (
                        None if value.extra_proposition is None
                        else list(value.extra_proposition)
                    ),
                    "modifier": value.modifier,
                    "frequency": (
                        None if value.frequency is None else value.frequency.value
                    ),
                    "prevalence": (
                        None if value.prevalence is None else value.prevalence.value
                    ),
                    "data": (
                        None if value.data is None
                        else {"kind": value.data.kind, "value": value.data.value}
                    ),
                },
                "predicate_seen_in_workspace": predicate_known,
                "exact_matches": len(matches),
                "interpretation": (
                    "The tuple is syntactically valid. This does not establish "
                    "that its predicate, roles, or claim are semantically correct."
                ),
                "storage_changed": False,
            }
        if path == "/api/cbit/talk":
            text = payload.get("cbit")
            if not isinstance(text, str):
                raise TypeError("cbit must be a string")
            command_result = workbench._handle_cbit_command(text)
            if command_result is not None:
                return 200, command_result
            cbit_question = parse_cbit_question(text)
            if cbit_question is not None:
                result = answer_cbit_question(workbench.interface, cbit_question)
                matches = []
                for record in result.matches[:20]:
                    item = workbench._cbit_dialogue_result(
                        record,
                        include_explanation=record.assessment.value == "INFERRED",
                        interface=result.branch,
                    )
                    item.update(
                        {
                            "polarity": record.proposition.polarity.value,
                            "scope": record.proposition.scope.value,
                            "quantification": (
                                record.proposition.quantification.value
                            ),
                        }
                    )
                    matches.append(item)
                response_plan = plan_cbit_response(
                    text,
                    status=result.status,
                    answer=result.answer,
                    matches=result.matches,
                    fallback=result.message,
                )
                simple_response = realize_simple_english(
                    response_plan,
                    question=text,
                    interface=result.branch,
                )
                return 200, {
                    "cbit": text.strip(),
                    "message": result.message,
                    "response": simple_response.response,
                    "reasoning": simple_response.reasoning,
                    "question_status": result.status,
                    "answer": result.answer,
                    "assumptions": result.assumptions,
                    "matches": matches,
                    "match_count": len(result.matches),
                    "changed": False,
                }
            natural_answer = answer_natural_question(workbench.interface, text)
            if natural_answer is not None:
                inference = None
                if natural_answer.status not in {
                    "UNSUPPORTED",
                    "INSTRUCTION_IGNORED",
                }:
                    inference = workbench._dialogue_inference()
                    natural_answer = (
                        answer_natural_question(workbench.interface, text)
                        or natural_answer
                    )
                matches = [
                    workbench._cbit_dialogue_result(
                        record,
                        include_explanation=record.assessment.value == "INFERRED",
                    )
                    for record in natural_answer.matches[:20]
                ]
                response_plan = plan_cbit_response(
                    text,
                    status=natural_answer.status,
                    answer=natural_answer.answer,
                    matches=natural_answer.matches,
                    fallback=natural_answer.message,
                )
                simple_response = realize_simple_english(
                    response_plan,
                    question=text,
                    interface=workbench.interface,
                )
                message = natural_answer.message
                derived_count = (
                    0 if inference is None else len(inference.inferences)
                )
                if derived_count:
                    message += (
                        f" Registered rules also saved {derived_count} "
                        "new derived CBIT(s)."
                    )
                return 200, {
                    "cbit": text.strip(),
                    "message": message,
                    "response": simple_response.response,
                    "reasoning": simple_response.reasoning,
                    "question_status": natural_answer.status,
                    "answer": natural_answer.answer,
                    "matches": matches,
                    "match_count": len(natural_answer.matches),
                    "changed": bool(derived_count),
                }
            try:
                pattern = parse_cbit_query_pattern(text)
            except ValueError:
                pattern = None

            if pattern is not None:
                inference = workbench._dialogue_inference()
                records = find_matching_cbit_patterns(workbench.interface, pattern)
                matches = [
                    workbench._cbit_dialogue_result(record)
                    for record in records[:20]
                ]
                message = (
                    f"I found {len(records)} matching CBIT(s)."
                    if records
                    else "I couldn't find a matching CBIT in this context. "
                    "That means unknown here, not false."
                )
                conflicts = sum(
                    record.assessment.value == "CONFLICTING"
                    for record in records
                )
                if conflicts:
                    message += (
                        f" {conflicts} matching CBIT(s) have conflicting evidence; "
                        "I will not choose one side as simply true."
                    )
                derived_count = 0 if inference is None else len(inference.inferences)
                response_plan = plan_cbit_response(
                    text,
                    status="ANSWERED" if records else "UNKNOWN",
                    answer=None,
                    matches=records,
                    fallback=message,
                )
                simple_response = realize_simple_english(
                    response_plan,
                    question=text,
                    interface=workbench.interface,
                )
                if derived_count:
                    message += (
                        f" Registered rules also saved {derived_count} new derived CBIT(s)."
                    )
                return 200, {
                    "cbit": text.strip(),
                    "message": message,
                    "response": simple_response.response,
                    "reasoning": simple_response.reasoning,
                    "matches": matches,
                    "match_count": len(records),
                    "changed": bool(derived_count),
                }

            value = parse_cbit_tuple(text)
            cbit, _ = workbench.interface.assert_cbit(
                value,
                source="workbench:user-reported",
                confidence=1.0,
                origin=EvidenceOrigin.TESTIMONY,
            )
            asserted = workbench.interface.inspect(cbit.id)
            inference = workbench._dialogue_inference()
            input_labels = {value.subject.casefold(), value.object.casefold()}
            derived_records = []
            derived_ids: set[str] = set()
            if inference is not None:
                for result in inference.inferences:
                    identifier = str(result.conclusion.id)
                    if identifier in derived_ids or result.conclusion.context != value.context:
                        continue
                    record = workbench.interface.inspect(identifier)
                    if not workbench._dialogue_referents(record).intersection(input_labels):
                        continue
                    derived_ids.add(identifier)
                    derived_records.append(workbench._cbit_dialogue_result(record))

            related_records = []
            for stored_cbit in workbench.interface.workspace.reasoner.core.cbits():
                if stored_cbit.id == cbit.id:
                    continue
                if stored_cbit.proposition.context != value.context:
                    continue
                record = workbench.interface.inspect(stored_cbit.id)
                if not workbench._dialogue_referents(record).intersection(input_labels):
                    continue
                if str(record.proposition.id) in derived_ids:
                    continue
                related_records.append(workbench._cbit_dialogue_result(record))
                if len(related_records) == 10:
                    break

            message = (
                f"I recorded {text.strip()} as your reported evidence. "
                "This is what you told me, not independent verification."
            )
            if value.data is not None:
                message += " " + describe_structured_data(value.data)
            if asserted.assessment.value == "CONFLICTING":
                message += (
                    " The CBIT is CONFLICTING because earlier challenge evidence remains; "
                    "I will not treat the claim as simply true."
                )
            if derived_records:
                message += f" I derived {len(derived_records)} related CBIT(s) using registered rules."
            elif inference is None:
                message += " No reasoning rules are registered, so I couldn't derive anything new."
            else:
                message += " No new related conclusion followed from the registered rules."
            return 200, {
                "cbit": text.strip(),
                "message": message,
                "matches": (
                    [workbench._cbit_dialogue_result(asserted)]
                    if asserted.assessment.value == "CONFLICTING"
                    else []
                ),
                "changed": True,
                "derived": derived_records[:20],
                "related": related_records,
            }
        if path in {"/api/observe", "/api/assert-cbit"}:
            context_value = payload.get("context")
            nested_value = payload.get("extra_proposition")
            nested_proposition = (
                None
                if nested_value is None
                else parse_cbit_tuple(str(nested_value))
            )
            data_kind = payload.get("data_kind")
            data_value = payload.get("data_value")
            if data_kind is None and data_value is None:
                data = None
            elif (
                not isinstance(data_kind, str)
                or not data_kind.strip()
                or not isinstance(data_value, str)
                or not data_value.strip()
            ):
                raise ValueError(
                    "typed data kind and value must be provided together"
                )
            else:
                data = parse_structured_data(data_kind, data_value)
            if (
                nested_proposition is not None
                and nested_proposition.context is not None
                and nested_proposition.context != context_value
            ):
                raise ValueError(
                    "the shared proposition must use the outer CBIT context"
                )
            frequency_value = payload.get("frequency")
            prevalence_value = payload.get("prevalence")
            try:
                frequency = (
                    None
                    if not frequency_value
                    else FrequencyQualifier(str(frequency_value))
                )
            except ValueError as error:
                allowed = ", ".join(item.value for item in FrequencyQualifier)
                raise ValueError(
                    f"frequency must be one of: {allowed}"
                ) from error
            try:
                prevalence = (
                    None
                    if not prevalence_value
                    else PrevalenceQualifier(str(prevalence_value))
                )
            except ValueError as error:
                allowed = ", ".join(item.value for item in PrevalenceQualifier)
                raise ValueError(
                    f"prevalence must be one of: {allowed}"
                ) from error
            value = CBitInput(
                str(payload.get("subject", "")),
                str(payload.get("predicate", "")),
                str(payload.get("object", "")),
                payload.get("extra_role"),
                payload.get("extra_value"),
                payload.get("modifier"),
                context_value,
                nested_proposition,
                data,
                frequency,
                prevalence,
            )
            if path == "/api/observe":
                return 200, workbench.interface.observe(value, markers=tuple(payload.get("markers", ())))
            cbit, evidence = workbench.interface.assert_cbit(
                value,
                source=str(payload.get("source", "")),
                confidence=float(payload.get("confidence", 1.0)),
            )
            return 200, {"cbit": cbit, "evidence": evidence}
        if path == "/api/assert-text":
            return 200, workbench.interface.assert_text(
                str(payload.get("text", "")),
                source=str(payload.get("source", "developer-workbench")),
            )
        if path == "/api/register-category-rule":
            predicate = str(payload.get("predicate", "")).strip()
            rule = category_transitivity_rule(predicate=predicate)
            workbench.interface.register_rule(rule)
            return 200, rule.review_summary()
        if path == "/api/register-transitivity-rule":
            predicate = str(payload.get("predicate", "")).strip()
            scope_value = payload.get("scope")
            quantification_value = payload.get("quantification")
            rule = transitivity_rule(
                predicate=predicate,
                name=str(payload.get("name", f"transitivity: {predicate}")),
                scope=None if not scope_value else Scope(str(scope_value)),
                quantification=(
                    None
                    if not quantification_value
                    else Quantification(str(quantification_value))
                ),
                polarity=Polarity.POSITIVE,
            )
            workbench.interface.register_rule(rule)
            return 200, rule.review_summary()
        if path == "/api/infer":
            result = workbench.interface.infer(
                max_inferences=int(payload.get("max_inferences", 1000))
            )
            return 200, result
        if path == "/api/inspect":
            identifier = str(payload.get("id", ""))
            record = workbench.interface.inspect(identifier)
            explanation = workbench.interface.explain(identifier)
            return 200, {"record": record, "explanation": explanation}
        if path == "/api/compare":
            return 200, workbench.interface.compare(
                str(payload.get("left_id", "")),
                str(payload.get("right_id", "")),
            )
        if path == "/api/hypothesize":
            return 200, workbench.interface.hypothesize(
                str(payload.get("target_kind", "")),
                str(payload.get("target_id", "")),
                str(payload.get("interpretation", "")),
                context=payload.get("context"),
            )
        if path == "/api/scenarios/run":
            return 200, run_scenario(str(payload.get("id", "")))
        if path == "/api/lexicon/lookup":
            try:
                lexicon = OpenEnglishWordNet(workbench.lexical_database)
            except FileNotFoundError as error:
                return 409, {"error": str(error)}
            term = str(payload.get("term", ""))
            pos = str(payload.get("part_of_speech", "")) or None
            senses = lexicon.lookup(term, part_of_speech=pos)
            results = []
            for sense in senses:
                hierarchy = None
                if sense.part_of_speech == "n":
                    closure = lexicon.hypernym_closure(sense.synset_id, max_nodes=100)
                    hierarchy = {
                        "complete": closure.complete,
                        "stop_reason": closure.stop_reason,
                        "ancestors": [
                            {"depth": depth, "synset_id": parent.synset_id,
                             "members": parent.members, "definition": parent.definition}
                            for depth, parent in closure.ancestors
                        ],
                    }
                results.append({
                    "sense_id": sense.sense_id, "synset_id": sense.synset_id,
                    "lemma": sense.lemma, "part_of_speech": sense.part_of_speech,
                    "definition": sense.definition, "examples": sense.examples,
                    "members": sense.members, "relations": sense.relations,
                    "sense_metadata": sense.sense_metadata, "hypernym_hierarchy": hierarchy,
                })
            return 200, {"input": {"term": term, "part_of_speech": pos},
                          "source": lexicon.metadata(), "sense_count": len(results),
                          "senses": results,
                          "note": "Lexical reference data; candidate senses are not asserted facts."}
        if path == "/api/native-cbit/search":
            return 200, workbench._search_native_base(
                str(payload.get("term", "")),
                str(payload.get("part_of_speech", "")) or None,
            )
        if path == "/api/conceptnet/search":
            return 200, workbench._search_conceptnet(
                str(payload.get("term", "")),
                relation=str(payload.get("relation", "")) or None,
                limit=int(payload.get("limit", 100)),
            )
        if path == "/api/knowledge/status":
            return 200, workbench._knowledge_status()
        if path == "/api/conceptnet/import":
            result = workbench._import_conceptnet_assertion(
                str(payload.get("assertion_uri", ""))
            )
            workbench.persist()
            return 200, result
        if path == "/api/conceptnet/import-all":
            result = workbench._import_all_conceptnet_for_term(
                str(payload.get("term", ""))
            )
            workbench.persist()
            return 200, result
        if path == "/api/native-cbit/import":
            result = workbench._import_native_cbit(str(payload.get("cbit_id", "")))
            workbench.persist()
            return 200, result
        if path == "/api/native-cbit/category":
            return 200, workbench._native_category_check(
                str(payload.get("term", "")), str(payload.get("category", ""))
            )
        if path == "/api/native-cbit/senses":
            return 200, workbench._native_sense_options(str(payload.get("term", "")))
        if path == "/api/native-cbit/ask":
            return 200, workbench._native_ask_cbit(
                str(payload.get("subject_id", "")),
                str(payload.get("predicate", "")),
                str(payload.get("object_id", "")),
            )
        if path == "/api/restore":
            workbench.restore(payload)
            return 200, {"restored": True, **workbench.state()}
        if path == "/api/reset":
            workbench.reset()
            return 200, {"reset": True}
        return 404, {"error": "endpoint not found"}
