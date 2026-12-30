"""Local browser workbench for developing and testing Eru reasoning."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any
from uuid import uuid4

from eru.dev.interface import CBitInput, DeveloperInterface, PropositionRecord
from eru.dev.scenarios import list_scenarios, run_scenario
from eru.dev.workbench_knowledge import WorkbenchKnowledgeService
from eru.dev.workbench_api import handle_workbench_request
from eru.dev.workbench_tools import WorkbenchToolService, _TOOL_METHODS
from eru.dev.workbench_dialogue import (
    CBitDialogueService,
    _split_counterfactual_replacement,
)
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
from eru.translation.enrning_gaps", "supersede_hypothesis",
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
        self.tools = WorkbenchToolService(lambda: self.interface)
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
        return self.tools.tool_catalog()

    def invoke_tool(self, payload: dict[str, Any]) -> Any:
        return self.tools.invoke_tool(payload)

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
