"""Typed tool catalog and invocation for the developer workbench."""

from __future__ import annotations

import inspect
from typing import Any, Callable, get_type_hints

from eru.dev.workbench_serialization import (
    _decode_tool_value,
    _json_template,
    _type_name,
)

_TOOL_METHODS = frozenset({
    "observe", "assert_cbit", "add_evidence", "record_belief", "record_invention",
    "assert_text", "register_rule", "rules", "infer", "abduce", "induce_patterns",
    "register_action", "actions", "plan", "plan_all", "create_goal", "goals",
    "plan_goal_agenda", "evaluate_plan_risk", "evaluate_decisions", "replan",
    "record_quantity", "quantity_measurements", "compare_quantities", "add_quantities",
    "subtract_quantities", "ratio_quantities", "record_position", "spatial_positions",
    "compare_positions", "record_region", "spatial_regions", "point_within_region",
    "regions_overlap", "inspect", "evidence_summary", "uncertain_propositions",
    "explain", "polarity_conflicts", "compare", "hypothesize", "associate_concepts",
    "generate_ideas", "combine_concepts", "imagine", "create_design",
    "evaluate_design", "generate_design_alternatives", "assess_innovation",
    "recognize_intent_candidates", "record_perspective", "perspective",
    "propose_social_inference", "record_relationship", "relationships",
    "guide_conversation", "interpret_emotion_candidates", "remember_interaction",
    "negotiate", "record_reputation_rating", "reputation_summary",
    "introspect_proposition", "self_reflection_report",
    "record_self_model_candidate", "self_model",
    "assess_capability", "capability_assessments", "record_motivation",
    "evaluate_own_decision", "revise_self_model", "revise_belief",
    "record_emotional_state", "emotional_state_history", "interpret_emotional_signal",
    "form_preference", "record_motivation_state", "develop_interest",
    "motivation_conflicts", "suggest_emotional_regulation", "evaluate_motivated_decisions",
    "draft_factual_response", "answer_factual_query",
    "plan_communication",
    "run_reasoning_task", "run_reasoning_question", "run_reasoning_pattern_query",
    "reasoning_tasks", "reasoning_task",
    "resume_reasoning_task", "record_reasoning_operation_outcome",
    "communication_plan", "compare_hypotheses", "attach_hypothesis_evidence",
    "adjudicate_hypothesis", "record_feedback", "record_decision_outcome",
    "action_values", "recommend_action", "learn_rule_candidate", "analyze_error",
    "propose_transfer", "learning_gaps", "supersede_hypothesis",
})


class WorkbenchToolService:
    """Expose a fixed allowlist of DeveloperInterface operations."""

    def __init__(self, interface_provider: Callable[[], Any]) -> None:
        self._interface_provider = interface_provider

    @property
    def interface(self) -> Any:
        return self._interface_provider()

    def tool_catalog(self) -> list[dict[str, Any]]:
        catalog = []
        for name in sorted(_TOOL_METHODS):
            method = getattr(self.interface, name)
            signature = inspect.signature(method)
            hints = get_type_hints(method)
            parameters = []
            arguments_template: dict[str, Any] = {}
            for parameter in signature.parameters.values():
                annotation = hints.get(parameter.name, parameter.annotation)
                required = parameter.default is inspect.Parameter.empty
                parameters.append({
                    "name": parameter.name,
                    "type": _type_name(annotation),
                    "required": required,
                })
                if required:
                    arguments_template[parameter.name] = _json_template(annotation)
            catalog.append({
                "name": name,
                "description": inspect.getdoc(method) or "",
                "parameters": parameters,
                "arguments_template": arguments_template,
            })
        return catalog

    def invoke_tool(self, payload: dict[str, Any]) -> Any:
        name = payload.get("operation")
        if not isinstance(name, str) or name not in _TOOL_METHODS:
            raise ValueError("unknown or unavailable reasoning operation")
        arguments = payload.get("arguments", {})
        if not isinstance(arguments, dict):
            raise TypeError("operation arguments must be a JSON object")
        method = getattr(self.interface, name)
        signature = inspect.signature(method)
        hints = get_type_hints(method)
        unknown = set(arguments) - set(signature.parameters)
        if unknown:
            raise TypeError(f"unknown argument(s): {', '.join(sorted(unknown))}")
        decoded = {
            key: _decode_tool_value(
                value, hints.get(key, signature.parameters[key].annotation)
            )
            for key, value in arguments.items()
        }
        return method(**decoded)
