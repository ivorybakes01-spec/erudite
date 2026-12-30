"""Local browser workbench for developing and testing Eru reasoning."""

from __future__ import annotations

import inspect
import json
import threading
from pathlib import Path
from typing import Any, get_type_hints
from uuid import uuid4

from eru.dev.interface import CBitInput, DeveloperInterface, PropositionRecord
from eru.dev.scenarios import list_scenarios, run_scenario
from eru.dev.workbench_knowledge import WorkbenchKnowledgeService
from eru.dev.workbench_api import handle_workbench_request
from eru.dev.workbench_dialogue import CBitDialogueService
from eru.knowledge.core.reasoning_workspace import ReasoningWorkspace
from eru.knowledge.lexical_base import DEFAULT_DATABASE, OpenEnglishWordNet
from eru.knowledge.core.inference_rules import (
    category_transitivity_rule,
    transitivity_rule,
)
from eru.knowledge.core.deliberation import deliberate_on_query
from eru.knowledge.core.semantic_core import (
    EvidenceOrigin,
    EvidenceStance,
    FrequencyQualifier,
    Polarity,
    PrevalenceQualifier,
    Quantification,
    Scope,
)
from eru.knowledge.core.structured_data import (
    describe_structured_data,
    parse_structured_data,
)
from eru.knowledge.conceptnet_base import DEFAULT_DATABASE as DEFAULT_CONCEPTNET_DATABASE
from eru.knowledge.native_cbit_dataset import DEFAULT_OUTPUT
from eru.knowledge.core.triple_rules import InferenceRun, Variable
from eru.runtime.cbit_conversation import (
    find_explicit_causal_links,
    find_explicit_causal_paths,
    find_supported_temporal_cycles,
    find_matching_cbits,
    find_matching_cbit_patterns,
    format_cbit,
    parse_context_prefix,
    parse_contextual_label,
    parse_cbit_query_pattern,
    parse_cbit_tuple,
)
from eru.runtime.cbit_response import plan_cbit_response, realize_simple_english
from eru.runtime.natural_questions import answer_natural_question
from eru.runtime.cbit_abduction import abduce_for_cbit, parse_abduction_rule
from eru.runtime.cbit_planning import parse_action_schema, parse_goals
from eru.runtime.cbit_imagination import imagine_from_cbit
from eru.runtime.cbit_question import answer_cbit_question, parse_cbit_question
from eru.runtime.counterfactual import (
    compare_assuming_absent,
    compare_assuming_replacement,
)
from eru.translation.english_to_cbit import translate_sentence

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

_READ_ONLY_POST_ENDPOINTS = frozenset({
    "/api/scenarios/run", "/api/lexicon/lookup", "/api/translation/english-to-cbit", "/api/native-cbit/search",
    "/api/native-cbit/category", "/api/native-cbit/senses", "/api/native-cbit/ask",
    "/api/inspect", "/api/compare",
})



from eru.dev.workbench_page import PAGE as _PAGE
from eru.dev.workbench_serialization import (
    _decode_tool_value,
    _json_template,
    _json_value,
    _type_name,
)

def _split_counterfactual_replacement(text: str) -> tuple[str, str]:
    delimiter = " INSTEAD OF "
    depth = 0
    quote: str | None = None
    escaped = False
    for index, character in enumerate(text):
        if quote is not None:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == quote:
                quote = None
            continue
        if character in {"'", '"'}:
            quote = character
            continue
        if character == "(":
            depth += 1
            continue
        if character == ")":
            depth -= 1
            continue
        if depth == 0 and text[index:index + len(delimiter)].upper() == delimiter:
            replacement = text[:index].strip()
            original = text[index + len(delimiter):].strip()
            if replacement and original:
                return replacement, original
            break
    raise ValueError(
        "use WHAT IF <replacement CBIT> INSTEAD OF <supported CBIT>"
    )


class DeveloperWorkbench:
    """Request-level actions for the local development workbench."""

    def __init__(
        self,
        interface: DeveloperInterface | None = None,
        *,
        lexical_database: str | None = None,
        native_dataset: str | None = None,
        workspace_path: str | Path | None = None,
        conceptnet_database: str | None = None,
    ) -> None:
        self.lexical_database = lexical_database or str(DEFAULT_DATABASE)
        self.conceptnet_database = conceptnet_database or str(DEFAULT_CONCEPTNET_DATABASE)
        self.native_dataset = native_dataset or str(
            Path(__file__).resolve().parents[2] / DEFAULT_OUTPUT
        )
        self.workspace_path = (
            None if workspace_path is None else Path(workspace_path).expanduser()
        )
        self.interface = interface or self._load_or_create_interface()
        self.knowledge_sources = WorkbenchKnowledgeService(
            lambda: self.interface,
            lexical_database=self.lexical_database,
            native_dataset=self.native_dataset,
            conceptnet_database=self.conceptnet_database,
        )
        self.lock = threading.RLock()
        self.dialogue = CBitDialogueService(self)
        self.interface.set_checkpoint_callback(self.persist)

    def _load_or_create_interface(self) -> DeveloperInterface:
        if self.workspace_path is not None and self.workspace_path.is_file():
            lexical_base = None
            if Path(self.lexical_database).is_file():
                lexical_base = OpenEnglishWordNet(self.lexical_database)
            return DeveloperInterface.load(
                str(self.workspace_path), lexical_base=lexical_base
            )
        return self._new_interface()

    def persist(self) -> None:
        with self.lock:
            if self.workspace_path is not None:
                self.interface.save(str(self.workspace_path))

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
            key: _decode_tool_value(value, hints.get(
                key, signature.parameters[key].annotation
            ))
            for key, value in arguments.items()
        }
        return method(**decoded)

    def _ensure_native_base(self) -> DeveloperInterface:
        return self.knowledge_sources._ensure_native_base()

    @staticmethod
    def _argument_label(core: Any, referent: Any) -> str:
        return WorkbenchKnowledgeService._argument_label(core, referent)

    def _native_lexical_senses(
        self, core: Any, term: str, *, part_of_speech: str = "n"
    ) -> list[dict[str, Any]]:
        return self.knowledge_sources._native_lexical_senses(
            core, term, part_of_speech=part_of_speech
        )

    def _native_category_check(self, term: str, category: str) -> dict[str, Any]:
        return self.knowledge_sources._native_category_check(term, category)

    def _native_check_senses(
        self, core: Any, sources: list[dict[str, Any]],
        targets: list[dict[str, Any]], question: dict[str, str],
        *, noun_taxonomy: bool = True,
    ) -> dict[str, Any]:
        return self.knowledge_sources._native_check_senses(
            core, sources, targets, question, noun_taxonomy=noun_taxonomy
        )

    def _native_sense_options(self, term: str) -> dict[str, Any]:
        return self.knowledge_sources._native_sense_options(term)

    def _native_ask_cbit(
        self, subject_id: str, predicate: str, object_id: str
    ) -> dict[str, Any]:
        return self.knowledge_sources._native_ask_cbit(
            subject_id, predicate, object_id
        )

    def _import_native_cbit(self, cbit_id: str) -> dict[str, Any]:
        return self.knowledge_sources._import_native_cbit(cbit_id)

    def _search_conceptnet(
        self, term: str, *, relation: str | None, limit: int
    ) -> dict[str, Any]:
        return self.knowledge_sources._search_conceptnet(
            term, relation=relation, limit=limit
        )

    def _knowledge_status(self) -> dict[str, Any]:
        return self.knowledge_sources._knowledge_status()

    def _import_conceptnet_assertion(self, assertion_uri: str) -> dict[str, Any]:
        return self.knowledge_sources._import_conceptnet_assertion(assertion_uri)

    def _import_conceptnet_assertions(
        self, assertions: Any, *, include_records: bool = False
    ) -> dict[str, Any]:
        return self.knowledge_sources._import_conceptnet_assertions(
            assertions, include_records=include_records
        )

    def _import_all_conceptnet_for_term(self, term: str) -> dict[str, Any]:
        return self.knowledge_sources._import_all_conceptnet_for_term(term)

    def _search_native_base(
        self, term: str, part_of_speech: str | None = None
    ) -> dict[str, Any]:
        return self.knowledge_sources._search_native_base(term, part_of_speech)


    def _new_interface(self) -> DeveloperInterface:
        lexical_base = None
        if Path(self.lexical_database).is_file():
            lexical_base = OpenEnglishWordNet(self.lexical_database)
        return DeveloperInterface(ReasoningWorkspace(lexical_base=lexical_base))

    def state(self) -> dict[str, Any]:
        with self.lock:
            core = self.interface.workspace.reasoner.core
            propositions = []
            for item in core.propositions():
                def label(referent: str) -> str:
                    resolved = core.resolve_referent(referent)
                    value = getattr(resolved, "label", None) or str(referent)
                    return value.rsplit(" [ConceptNet", 1)[0]

                args = {argument.role: label(str(argument.referent)) for argument in item.arguments}
                statement = f"({args.get('SUBJECT', '?')} {item.predicate} {args.get('OBJECT', '?')})"
                display_statement = (
                    f"{args.get('SUBJECT', '?')} — "
                    f"{item.predicate.replace('_', ' ').lower()} → "
                    f"{args.get('OBJECT', '?')}"
                )
                extra = [f"{role}={value}" for role, value in args.items() if role not in {"SUBJECT", "OBJECT"}]
                if extra:
                    statement = statement[:-1] + " " + " ".join(extra) + ")"
                    display_statement += " · " + " · ".join(extra)
                evidence = core.evidence_for(item.id)
                propositions.append({
                    "id": str(item.id),
                    "statement": statement,
                    "display_statement": display_statement,
                    "context": item.context,
                    "assessment": core.assessment_for(item.id).value,
                    "evidence_count": len(evidence),
                    "evidence_sources": sorted({record.source for record in evidence}),
                })
            return {
                "propositions": propositions,
                "rules": [rule.name for rule in self.interface.rules()],
                "hypotheses": [
                    {
                        "id": item.id,
                        "target_kind": item.target_kind,
                        "target_id": item.target_id,
                        "interpretation": item.interpretation,
                        "status": item.status.value,
                    }
                    for item in self.interface.workspace.hypotheses.all()
                ],
                "persistence": {
                    "enabled": self.workspace_path is not None,
                    "saved": (
                        self.workspace_path is not None
                        and self.workspace_path.is_file()
                    ),
                    "path": (
                        str(self.workspace_path)
                        if self.workspace_path is not None
                        else None
                    ),
                },
            }

    def snapshot(self) -> dict[str, object]:
        with self.lock:
            return self.interface.snapshot()

    def _cbit_text(
        self,
        record: PropositionRecord,
        *,
        interface: DeveloperInterface | None = None,
    ) -> str:
        return self.dialogue._cbit_text(record, interface=interface)

    def _cbit_dialogue_result(
        self,
        record: PropositionRecord,
        *,
        include_explanation: bool = False,
        interface: DeveloperInterface | None = None,
    ) -> dict[str, Any]:
        return self.dialogue._cbit_dialogue_result(
            record,
            include_explanation=include_explanation,
            interface=interface,
        )

    def _handle_cbit_command(self, text: str) -> dict[str, Any] | None:
        return self.dialogue._handle_cbit_command(text)

    def _dialogue_inference(self) -> InferenceRun | None:
        return self.dialogue._dialogue_inference()

    def _dialogue_referents(self, record: PropositionRecord) -> set[str]:
        return self.dialogue._dialogue_referents(record)

    def handle(self, path: str, payload: dict[str, Any]) -> tuple[int, Any]:
        return handle_workbench_request(self, path, payload)



from eru.dev.workbench_http import (
    _READ_ONLY_POST_ENDPOINTS,
    _is_read_only_reasoning_command,
    main,
    make_handler,
    serve,
)


if __name__ == "__main__":
    main()
