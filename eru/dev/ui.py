"""Local browser workbench for developing and testing Eru reasoning."""

from __future__ import annotations

import argparse
import inspect
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, get_type_hints
from urllib.parse import urlparse
from uuid import uuid4

from eru.dev.interface import CBitInput, DeveloperInterface, PropositionRecord
from eru.dev.scenarios import list_scenarios, run_scenario
from eru.knowledge.core.reasoning_workspace import ReasoningWorkspace
from eru.knowledge.lexical_base import DEFAULT_DATABASE, OpenEnglishWordNet
from eru.knowledge.core.inference_rules import (
    category_transitivity_rule,
    transitivity_rule,
)
from eru.knowledge.core.deliberation import deliberate_on_query
from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceOrigin,
    EvidenceStance,
    FrequencyQualifier,
    Polarity,
    PrevalenceQualifier,
    ReferentId,
    PropositionId,
    Quantification,
    Scope,
)
from eru.knowledge.core.structured_data import (
    describe_structured_data,
    parse_structured_data,
)
from eru.knowledge.conceptnet_base import (
    ConceptNetEnglish,
    DEFAULT_DATABASE as DEFAULT_CONCEPTNET_DATABASE,
    concept_label,
)
from eru.knowledge.native_cbit_dataset import DEFAULT_OUTPUT
from eru.knowledge.native_cbit_index import NativeCBitIndex, normalize_lexical_form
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


def _is_read_only_reasoning_command(path: str, payload: dict[str, Any]) -> bool:
    if path != "/api/cbit/talk":
        return False
    cbit = payload.get("cbit")
    if not isinstance(cbit, str):
        return False
    command = cbit.strip().upper()
    return (
        command.startswith("WHAT IF ")
        or command.startswith("TRACE ")
        or command == "CHECK TIME"
        or command.startswith("CHECK TIME ")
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
        self._native_base: DeveloperInterface | None = None
        self._native_cbits: tuple[Any, ...] = ()
        self._native_index: NativeCBitIndex | None = None
        self._native_cbits_by_component: dict[str, list[Any]] = {}
        self._native_hypernyms: dict[str, list[Any]] = {}
        self.lock = threading.RLock()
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
        if self._native_base is not None:
            return self._native_base
        if not Path(self.native_dataset).is_file():
            raise FileNotFoundError(f"native CBit dataset not found: {self.native_dataset}")
        base = DeveloperInterface()
        counts = base.load_native_knowledge(self.native_dataset)
        self._native_base = base
        self._native_counts = counts
        core = base.workspace.reasoner.core
        self._native_cbits = core.cbits()
        self._native_index = NativeCBitIndex(core, self._native_cbits)
        for cbit in self._native_cbits:
            proposition = cbit.proposition
            subject = str(proposition.subject)
            for argument in proposition.arguments:
                self._native_cbits_by_component.setdefault(
                    str(argument.referent), []
                ).append(cbit)
            if (
                proposition.predicate == "IS_A"
                and proposition.polarity is Polarity.POSITIVE
                and proposition.scope is Scope.KIND
                and proposition.quantification is Quantification.EVERY
            ):
                self._native_hypernyms.setdefault(subject, []).append(cbit)
        return base

    @staticmethod
    def _argument_label(core: Any, referent: Any) -> str:
        resolved = core.resolve_referent(referent)
        return getattr(resolved, "label", None) or str(referent)

    def _native_lexical_senses(
        self, core: Any, term: str, *, part_of_speech: str = "n"
    ) -> list[dict[str, Any]]:
        assert self._native_index is not None
        return [
            {"concept": item.sense, "lexical_concept": item.lexical_concept,
             "cbit": item.cbit}
            for item in self._native_index.lookup(
                term, part_of_speech=part_of_speech
            )
        ]

    def _native_category_check(self, term: str, category: str) -> dict[str, Any]:
        if not term.strip() or not category.strip():
            raise ValueError("word and category must not be empty")
        base = self._ensure_native_base()
        core = base.workspace.reasoner.core
        sources = self._native_lexical_senses(core, term)
        targets = self._native_lexical_senses(core, category)
        return self._native_check_senses(
            core, sources, targets, {"word": term.strip(), "category": category.strip()}
        )

    def _native_check_senses(
        self, core: Any, sources: list[dict[str, Any]],
        targets: list[dict[str, Any]], question: dict[str, str],
        *, noun_taxonomy: bool = True,
    ) -> dict[str, Any]:
        target_ids = {str(item["concept"].id) for item in targets}
        target_labels = [item["concept"].label for item in targets]
        paths = []
        for source in sources:
            start = str(source["concept"].id)
            queue: list[tuple[str, list[Any]]] = [(start, [])]
            visited = {start}
            found = None
            cursor = 0
            while cursor < len(queue):
                current, path = queue[cursor]
                cursor += 1
                if current in target_ids:
                    found = path
                    break
                for edge in self._native_hypernyms.get(current, ()):
                    next_id = str(edge.proposition.object)
                    if next_id not in visited:
                        visited.add(next_id)
                        queue.append((next_id, [*path, edge]))
            if found is not None:
                paths.append({
                    "word_sense": source["concept"].label,
                    "sense_link": (
                        None if source.get("cbit") is None else {
                            "predicate": source["cbit"].proposition.predicate,
                            "cbit_id": str(source["cbit"].id),
                        }
                    ),
                    "category_path": [
                        {
                            "predicate": edge.proposition.predicate,
                            "subject": self._argument_label(core, edge.proposition.subject),
                            "object": self._argument_label(core, edge.proposition.object),
                            "cbit_id": str(edge.id),
                            "evidence": [
                                {"source": item.source, "stance": item.stance.value,
                                 "content": item.content}
                                for item in core.evidence_for(edge.id)
                            ],
                        }
                        for edge in found
                    ],
                    "matched_category_sense": (
                        self._argument_label(core, found[-1].proposition.object)
                        if found else source["concept"].label
                    ),
                })
        if paths:
            result = "SUPPORTED_BY_TAXONOMY"
        elif sources and targets:
            result = "NOT_FOUND_IN_TAXONOMY"
        else:
            result = (
                "TERM_OR_CATEGORY_NOT_IN_NOUN_BASE"
                if noun_taxonomy else "SENSE_NOT_IN_BASE"
            )
        return {
            "question": question,
            "result": result,
            "source_senses": [item["concept"].label for item in sources],
            "category_senses": target_labels,
            "supporting_paths": paths,
            "dataset_counts": self._native_counts,
            "meaning": (
                "SUPPORTED_BY_TAXONOMY means at least one selected source sense has an "
                "IS_A path to the category. NOT_FOUND_IN_TAXONOMY is not proof of negation."
            ),
            "method": "Followed source HAS_SENSE links and positive IS_A KIND/EVERY CBits; each displayed edge is a stored CBit.",
        }

    def _native_sense_options(self, term: str) -> dict[str, Any]:
        base = self._ensure_native_base()
        assert self._native_index is not None
        exact = self._native_index.lookup(term)
        terms = (normalize_lexical_form(term),) if exact else self._native_index.suggest(term)
        entries = exact or tuple(
            entry
            for suggested_term in terms
            for entry in self._native_index.lookup(suggested_term)
        )[:40]
        return {
            "term": term.strip(),
            "match_type": "exact" if exact else ("prefix" if entries else "none"),
            "suggested_terms": [] if exact else list(terms),
            "senses": [
                {"id": str(item.sense.id),
                 "label": item.sense.label,
                 "description": item.sense.description,
                 "lexical_form": item.lexical_form,
                 "part_of_speech": item.part_of_speech}
                for item in entries
            ],
            "dataset_counts": self._native_counts,
        }

    def _native_ask_cbit(
        self, subject_id: str, predicate: str, object_id: str
    ) -> dict[str, Any]:
        if not subject_id or not object_id or not predicate.strip():
            raise ValueError("choose a database sense for both words and enter a predicate")
        base = self._ensure_native_base()
        core = base.workspace.reasoner.core
        try:
            subject = core.resolve_referent(subject_id)
            obj = core.resolve_referent(object_id)
        except KeyError as error:
            raise ValueError("the selected sense is not in the native CBit database") from error
        if not hasattr(subject, "label") or not hasattr(obj, "label"):
            raise ValueError("CBit query selections must be lexical concepts")
        if predicate.strip().upper() == "IS_A":
            result = self._native_check_senses(
                core,
                [{"concept": subject, "cbit": None}],
                [{"concept": obj, "cbit": None}],
                {"subject": subject.label, "predicate": "IS_A", "object": obj.label},
                noun_taxonomy=False,
            )
            result["query_type"] = "category taxonomy path"
            return result
        direct = [
            cbit for cbit in self._native_cbits
            if cbit.proposition.predicate.casefold() == predicate.strip().casefold()
            and str(cbit.proposition.subject) == subject_id
            and str(cbit.proposition.object) == object_id
        ]
        return {
            "question": {"subject": subject.label, "predicate": predicate.strip(),
                         "object": obj.label},
            "result": "SUPPORTED_BY_STORED_CBIT" if direct else "NOT_FOUND_AS_DIRECT_CBIT",
            "matching_cbits": [
                {"id": str(cbit.id), "predicate": cbit.proposition.predicate,
                 "scope": cbit.proposition.scope.value,
                 "quantification": cbit.proposition.quantification.value,
                 "context": cbit.proposition.context,
                 "evidence": [
                     {"source": item.source, "stance": item.stance.value,
                      "content": item.content}
                     for item in core.evidence_for(cbit.id)
                 ]}
                for cbit in direct
            ],
            "meaning": "Only exact stored CBits are checked for predicates without a declared query rule.",
        }

    def _import_native_cbit(self, cbit_id: str) -> dict[str, Any]:
        if not cbit_id.strip():
            raise ValueError("native CBit ID must not be empty")
        base = self._ensure_native_base()
        source_core = base.workspace.reasoner.core
        target_reasoner = self.interface.workspace.reasoner
        target_core = target_reasoner.core
        source_cbit = source_core.get_cbit(PropositionId(cbit_id))
        if source_cbit is None:
            raise ValueError("CBit ID is not present in the native WordNet dataset")
        source_evidence = source_core.evidence_for(source_cbit.id)
        if not source_evidence:
            raise ValueError("native WordNet CBit has no source evidence to import")

        arguments = []
        for argument in source_cbit.proposition.arguments:
            source_concept = source_core.resolve_referent(argument.referent)
            label = getattr(source_concept, "label", None)
            if not isinstance(label, str) or not label.strip():
                raise ValueError("native CBit contains a non-labeled lexical referent")
            target_concept = target_reasoner.entity(label)
            description = getattr(source_concept, "description", None)
            if description and not target_concept.description:
                target_core.update_concept(
                    target_concept.id, description=description
                )
            arguments.append(Argument(argument.role, target_concept.id))

        proposition = target_core.create_proposition(
            source_cbit.predicate,
            tuple(arguments),
            polarity=source_cbit.proposition.polarity,
            scope=source_cbit.proposition.scope,
            quantification=source_cbit.proposition.quantification,
            context=source_cbit.proposition.context,
        )
        imported_cbit = target_core.get_cbit(proposition.id)
        if imported_cbit is None:
            raise ValueError("source record is not a valid CBit shape")

        existing_evidence = {
            (item.proposition_id, item.stance, item.source, item.content, item.origin)
            for item in target_core.evidences()
        }
        added_evidence = 0
        for item in source_evidence:
            content = f"Imported from OEWN CBit {source_cbit.id}: {item.content or ''}".strip()
            signature = (
                proposition.id,
                item.stance,
                item.source,
                content,
                EvidenceOrigin.DOCUMENT,
            )
            if signature in existing_evidence:
                continue
            self.interface.add_evidence(
                proposition.id,
                item.stance,
                item.source,
                item.confidence,
                origin=EvidenceOrigin.DOCUMENT,
                content=content,
            )
            existing_evidence.add(signature)
            added_evidence += 1
        return {
            "cbit_id": str(imported_cbit.id),
            "predicate": imported_cbit.predicate,
            "context": imported_cbit.proposition.context,
            "evidence_added": added_evidence,
            "assessment": target_core.assessment_for(imported_cbit.id).value,
            "source": "Open English WordNet 2025",
            "note": "Imported only the selected CBit. It remains source-attributed evidence, not an independently verified world fact.",
        }

    def _search_conceptnet(
        self, term: str, *, relation: str | None, limit: int
    ) -> dict[str, Any]:
        resource = ConceptNetEnglish(self.conceptnet_database)
        assertions = resource.lookup(term, limit=limit, relation=relation)
        return {
            "input": {"term": term, "relation": relation, "limit": limit},
            "dataset": resource.metadata(),
            "result_count": len(assertions),
            "all_direct_assertions": resource.count_for_term(term),
            "assertions": assertions,
            "note": (
                "ConceptNet assertions are sourced claims with heterogeneous origins. "
                "Weights are retained as source metadata and are not calibrated truth probabilities."
            ),
        }

    def _knowledge_status(self) -> dict[str, Any]:
        wordnet: dict[str, Any]
        try:
            metadata = OpenEnglishWordNet(self.lexical_database).metadata()
            wordnet = {
                "ready": True,
                "name": "Open English WordNet",
                "release": metadata.get("source_release", "unknown"),
                "items": int(metadata.get("synset_count", 0)),
            }
        except FileNotFoundError:
            wordnet = {
                "ready": False,
                "name": "Open English WordNet",
                "message": "Dictionary index is not built on this computer.",
            }
        try:
            metadata = ConceptNetEnglish(self.conceptnet_database).metadata()
            conceptnet = {
                "ready": True,
                "name": "ConceptNet",
                "release": "5.7.0",
                "items": int(metadata.get("english_assertion_count", 0)),
            }
        except FileNotFoundError:
            conceptnet = {
                "ready": False,
                "name": "ConceptNet",
                "message": "Everyday knowledge index is not installed on this computer.",
            }
        return {"datasets": [wordnet, conceptnet]}

    def _import_conceptnet_assertion(self, assertion_uri: str) -> dict[str, Any]:
        if not assertion_uri.strip():
            raise ValueError("ConceptNet assertion URI must not be empty")
        resource = ConceptNetEnglish(self.conceptnet_database)
        assertion = resource.get_assertion(assertion_uri)
        if assertion is None:
            raise ValueError("assertion URI is not present in the local ConceptNet index")
        result = self._import_conceptnet_assertions(
            (assertion,), include_records=True
        )
        imported = result.pop("records")[0]
        result.update(imported)
        result["assertion_uri"] = assertion_uri
        return result

    def _import_conceptnet_assertions(
        self, assertions: Any, *, include_records: bool = False
    ) -> dict[str, Any]:
        reasoner = self.interface.workspace.reasoner
        core = reasoner.core
        existing = {
            (item.proposition_id, item.source, item.content, item.origin)
            for item in core.evidences()
        }
        imported_assertions = 0
        added_evidence = 0
        proposition_ids: set[str] = set()
        records = []
        for assertion in assertions:
            subject = reasoner.entity(
                concept_label(assertion["start_uri"], assertion["start_term"])
            )
            obj = reasoner.entity(
                concept_label(assertion["end_uri"], assertion["end_term"])
            )
            proposition = core.create_proposition(
                assertion["predicate"],
                (Argument("SUBJECT", subject.id), Argument("OBJECT", obj.id)),
                polarity=Polarity.POSITIVE,
                scope=Scope.INDIVIDUAL,
                quantification=Quantification.NONE,
                context="CONCEPTNET",
            )
            previous_evidence_count = len(core.evidence_for(proposition.id))
            content = (
                f"ConceptNet assertion {assertion['assertion_uri']}; "
                f"source weight={assertion['weight']}; "
                f"source metadata={json.dumps(assertion['metadata'], ensure_ascii=False, sort_keys=True)}"
            )
            signature = (
                proposition.id,
                "ConceptNet 5.7.0",
                content,
                EvidenceOrigin.DOCUMENT,
            )
            if signature not in existing:
                self.interface.add_evidence(
                    proposition.id,
                    EvidenceStance.SUPPORTS,
                    "ConceptNet 5.7.0",
                    1.0,
                    origin=EvidenceOrigin.DOCUMENT,
                    content=content,
                )
                existing.add(signature)
                added_evidence += 1
            proposition_ids.add(str(proposition.id))
            imported_assertions += 1
            if include_records:
                cbit = core.get_cbit(proposition.id)
                if cbit is None:
                    raise ValueError("ConceptNet assertion could not be represented as a CBit")
                records.append({
                    "cbit_id": str(cbit.id),
                    "subject": subject.label,
                    "predicate": cbit.predicate,
                    "object": obj.label,
                    "source_weight": assertion["weight"],
                    "assessment": core.assessment_for(cbit.id).value,
                    "evidence_added": len(core.evidence_for(proposition.id)) - previous_evidence_count,
                })
        result = {
            "assertions_processed": imported_assertions,
            "propositions_in_workspace": len(proposition_ids),
            "evidence_added": added_evidence,
            "source": "ConceptNet 5.7.0",
            "license": "CC BY-SA 4.0",
            "assessment": "SUPPORTED" if added_evidence else "UNCHANGED",
            "note": "Each imported assertion remains attributed DOCUMENT evidence; source weights are not calibrated probabilities.",
        }
        if include_records:
            result["records"] = records
        return result

    def _import_all_conceptnet_for_term(self, term: str) -> dict[str, Any]:
        if not term.strip():
            raise ValueError("term must not be empty")
        resource = ConceptNetEnglish(self.conceptnet_database)
        assertions = resource.lookup(term, limit=None)
        if not assertions:
            raise ValueError(f"no direct ConceptNet assertions found for {term.strip()!r}")
        result = self._import_conceptnet_assertions(assertions)
        result["term"] = term.strip()
        result["all_direct_assertions"] = len(assertions)
        return result

    def _search_native_base(
        self, term: str, part_of_speech: str | None = None
    ) -> dict[str, Any]:
        if not term.strip():
            raise ValueError("word or phrase must not be empty")
        self._ensure_native_base()
        assert self._native_index is not None
        exact = self._native_index.lookup(term, part_of_speech=part_of_speech)
        terms = (
            (normalize_lexical_form(term),)
            if exact
            else self._native_index.suggest(
                term, part_of_speech=part_of_speech
            )
        )
        entries = exact or tuple(
            entry
            for suggested_term in terms
            for entry in self._native_index.lookup(
                suggested_term, part_of_speech=part_of_speech
            )
        )
        core = self._native_base.workspace.reasoner.core
        results = []
        for entry in entries[:12]:
            concept = entry.sense
            related = []
            for cbit in self._native_cbits_by_component.get(str(concept.id), ())[:8]:
                args = []
                for argument in cbit.proposition.arguments:
                    referent = core.resolve_referent(argument.referent)
                    args.append({
                        "role": argument.role,
                        "label": getattr(referent, "label", None) or str(argument.referent),
                    })
                proposition = cbit.proposition
                related.append({
                    "id": str(proposition.id),
                    "predicate": proposition.predicate,
                    "arguments": args,
                    "polarity": proposition.polarity.value,
                    "scope": proposition.scope.value,
                    "quantification": proposition.quantification.value,
                    "context": proposition.context,
                })
                if len(related) == 8:
                    break
            results.append({
                "concept": concept.label,
                "description": concept.description,
                "lexical_form": entry.lexical_form,
                "cbit_count_shown": len(related),
                "cbits": related,
            })
        return {
            "input": term.strip(),
            "match_type": "exact" if exact else ("prefix" if entries else "none"),
            "suggested_terms": [] if exact else list(terms),
            "dataset": "Eru-native Open English WordNet CBits",
            "part_of_speech": part_of_speech,
            "dataset_counts": self._native_counts,
            "matching_concepts": len(entries),
            "shown_concepts": len(results),
            "results": results,
            "note": "Read-only database lookup; word senses are separate concepts.",
        }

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
        selected_interface = interface or self.interface
        core = selected_interface.workspace.reasoner.core
        return format_cbit(core, record.proposition)

    def _cbit_dialogue_result(
        self,
        record: PropositionRecord,
        *,
        include_explanation: bool = False,
        interface: DeveloperInterface | None = None,
    ) -> dict[str, Any]:
        selected_interface = interface or self.interface
        balance = selected_interface.workspace.reasoner.core.evidence_balance_for(
            record.proposition.id
        )
        evidence = [
            {
                "stance": item.stance.value,
                "source": item.source,
                "confidence": item.confidence,
            }
            for item in record.evidence
        ]
        result: dict[str, Any] = {
            "cbit": self._cbit_text(record, interface=selected_interface),
            "assessment": record.assessment.value,
            "evidence": evidence,
            "evidence_balance": {
                "supporting": str(balance.direct_support_weight),
                "challenging": str(balance.challenging_weight),
                "derivation": str(balance.derivation_weight),
                "total_supporting": str(balance.supporting_weight),
            },
        }
        if record.proposition.data is not None:
            result["structured_data"] = {
                "kind": record.proposition.data.kind,
                "value": record.proposition.data.value,
                "interpretation": describe_structured_data(record.proposition.data),
            }
        if include_explanation or record.assessment.value == "INFERRED":
            explanation = selected_interface.explain(record.proposition.id)
            result["explanation"] = {
                "steps": explanation.steps,
                "uncertainty": explanation.uncertainty,
            }
        return result

    def _handle_cbit_command(self, text: str) -> dict[str, Any] | None:
        normalized = text.strip()
        what_if_prefix = "WHAT IF NOT"
        if normalized.upper() == what_if_prefix or normalized.upper().startswith(
            what_if_prefix + " "
        ):
            command = what_if_prefix
            argument = normalized[len(what_if_prefix):].strip()
            separator = " "
        elif normalized.upper() == "WHAT IF" or normalized.upper().startswith(
            "WHAT IF "
        ):
            command = "WHAT IF"
            argument = normalized[len("WHAT IF"):].strip()
            separator = " "
        else:
            command, separator, argument = normalized.partition(" ")
            command = command.upper()
        if command not in {
            "HELP", "WHY", "CHALLENGE", "CAUSES", "EFFECTS",
            "TRACE", "CHECK", "RULE", "ACTION", "ABDUCE", "INDUCE", "PLAN", "THINK", "APPROVE",
            "IMAGINE", "WHAT IF", "WHAT IF NOT",
        }:
            return None

        if command == "WHY" and argument:
            _, statement = parse_context_prefix(argument)
            if not statement.startswith("("):
                return None

        if command not in {"WHAT IF", "WHAT IF NOT"}:
            argument = argument.strip() if separator else ""
        if command == "HELP":
            return {
                "cbit": text.strip(),
                "message": (
                    "Send a complete CBIT to report evidence or use one ? slot to query. "
                    "Commands: WHY (CBIT), CHALLENGE (CBIT), CAUSES LABEL, EFFECTS LABEL, "
                    "TRACE CAUSES START TO END, CHECK TIME [context=\"...\"], "
                    "RULE TRANSITIVE PREDICATE, RULE name (condition) => (effect), "
                    "ABDUCE (supported CBIT), INDUCE [PREDICATE], ACTION name "
                    "(precondition) => (effect), PLAN (grounded goal), "
                    "THINK (CBIT question), IMAGINE IF (assumed CBIT), "
                    "WHAT IF NOT (supported CBIT), "
                    "WHAT IF (replacement CBIT) INSTEAD OF (supported CBIT), "
                    "IMAGINE IF (assumed CBIT), "
                    "APPROVE RULE <hypothesis-id>."
                ),
            }
        if not argument and command != "INDUCE":
            raise ValueError(f"{command} needs an argument")

        if command == "IMAGINE":
            premise = argument
            if premise[:3].upper() == "IF ":
                premise = premise[3:].strip()
            result = imagine_from_cbit(
                self.interface,
                premise,
                max_inferences=1_000,
            )
            conclusions = [
                {
                    "cbit": item.cbit,
                    "rule": item.rule,
                    "premise_ids": item.premise_ids,
                }
                for item in result.conclusions[:20]
            ]
            message = (
                "I treated the CBIT as a temporary assumption, then applied the "
                "registered rules in an isolated copy. No inferred conclusion was "
                "added to saved knowledge. "
            )
            if result.inference_run.converged:
                message += "The rule search reached a fixed point."
            else:
                message += (
                    "The 1,000-inference budget was reached; further possibilities "
                    "may remain."
                )
            return {
                "cbit": text.strip(),
                "message": message,
                "scenario": {
                    "id": result.scenario.id,
                    "assumption": result.assumption,
                    "assumptions": result.scenario.assumptions,
                    "possibilities": result.scenario.possibilities,
                    "context": result.scenario.context,
                    "inference_count": len(result.inference_run.inferences),
                    "converged": result.inference_run.converged,
                    "stopped_reason": result.inference_run.stopped_reason,
                    "conclusions": conclusions,
                    "saved_as_fact": False,
                },
                "changed": True,
            }

        if command in {"WHAT IF", "WHAT IF NOT"}:
            replacement_input = None
            if command == "WHAT IF":
                replacement_text, original_text = _split_counterfactual_replacement(
                    argument
                )
                replacement_input = parse_cbit_tuple(replacement_text)
                value = parse_cbit_tuple(original_text)
            else:
                value = parse_cbit_tuple(argument)
            matches = find_matching_cbits(self.interface, value)
            eligible = [
                record
                for record in matches
                if record.proposition.polarity is Polarity.POSITIVE
                and record.assessment.value in {"SUPPORTED", "INFERRED"}
            ]
            if not eligible:
                if not matches:
                    raise ValueError(
                        f"{command} needs an existing exact CBIT; an unknown claim "
                        "cannot be treated as an established fact."
                    )
                assessments = ", ".join(sorted({record.assessment.value for record in matches}))
                raise ValueError(
                    f"{command} needs a currently supported positive CBIT. "
                    f"The matching record(s) are {assessments}; challenges are evidence, "
                    "not an assumption that the claim is false."
                )

            proposition_ids = tuple(record.proposition.id for record in eligible)
            if replacement_input is None:
                comparison = compare_assuming_absent(
                    self.interface,
                    proposition_ids,
                    max_inferences=1_000,
                )
                assumption = "The selected positive proposition(s) are withheld."
                semantics = (
                    "No negative proposition was asserted; direct support is removed "
                    "only in the hypothetical branch."
                )
            else:
                comparison = compare_assuming_replacement(
                    self.interface,
                    proposition_ids,
                    replacement_input,
                    max_inferences=1_000,
                )
                assumption = (
                    f"{replacement_text} is assumed instead of {original_text}."
                )
                semantics = (
                    "Direct support for the original is removed and the replacement "
                    "is assumed only in the hypothetical branch."
                )
            lost = [
                {"cbit": item.cbit, "baseline_assessment": item.assessment.value}
                for item in comparison.lost[:20]
            ]
            gained = [
                {"cbit": item.cbit, "hypothetical_assessment": item.assessment.value}
                for item in comparison.gained[:20]
            ]
            reassessed = [
                {
                    "cbit": item.cbit,
                    "baseline_assessment": item.baseline.value,
                    "hypothetical_assessment": item.hypothetical.value,
                }
                for item in comparison.reassessed[:20]
            ]
            converged = (
                comparison.baseline_converged
                and comparison.hypothetical_converged
            )
            action = (
                f"replaced {len(eligible)} supported positive CBIT(s)"
                if replacement_input is not None
                else f"withheld {len(eligible)} supported positive CBIT(s)"
            )
            message = (
                f"I {action} in an isolated hypothetical branch and reran the registered "
                "rules. This does not change saved knowledge. "
            )
            if converged:
                message += "Both branches reached a fixed point."
            else:
                message += (
                    "At least one branch reached the 1,000-inference budget before a "
                    "fixed point; these differences may be incomplete."
                )
            return {
                "cbit": text.strip(),
                "message": message,
                "counterfactual": {
                    "assumption": assumption,
                    "semantics": semantics,
                    "lost_count": len(comparison.lost),
                    "lost": lost,
                    "gained_count": len(comparison.gained),
                    "gained": gained,
                    "reassessed_count": len(comparison.reassessed),
                    "reassessed": reassessed,
                    "retained_count": comparison.retained_count,
                    "baseline_converged": comparison.baseline_converged,
                    "hypothetical_converged": comparison.hypothetical_converged,
                    "baseline_stop_reason": comparison.baseline_stop_reason,
                    "hypothetical_stop_reason": comparison.hypothetical_stop_reason,
                },
            }

        if command == "WHY":
            inference = self._dialogue_inference()
            value = parse_cbit_tuple(argument)
            records = find_matching_cbits(self.interface, value)
            matches = [
                self._cbit_dialogue_result(record, include_explanation=True)
                for record in records[:20]
            ]
            if not matches:
                message = "I don't have this exact CBIT in this context; that is unknown, not false."
            else:
                conflicts = sum(item["assessment"] == "CONFLICTING" for item in matches)
                message = f"I found {len(records)} matching CBIT(s) and their evidence or derivations."
                if conflicts:
                    message += f" {conflicts} has conflicting support and challenge evidence."
            derived_count = 0 if inference is None else len(inference.inferences)
            if derived_count:
                message += f" Registered rules also saved {derived_count} new derived CBIT(s)."
            return {
                "cbit": text.strip(),
                "message": message,
                "matches": matches,
                "changed": bool(derived_count),
            }

        if command == "CHALLENGE":
            value = parse_cbit_tuple(argument)
            records = find_matching_cbits(self.interface, value)
            if not records:
                raise ValueError(
                    "CHALLENGE needs an existing exact CBIT; first report or observe it"
                )
            for record in records:
                self.interface.add_evidence(
                    record.proposition.id,
                    EvidenceStance.CHALLENGES,
                    "workbench:user-challenge",
                    1.0,
                    origin=EvidenceOrigin.TESTIMONY,
                    content="The user explicitly challenged this CBIT.",
                )
            refreshed = [
                self._cbit_dialogue_result(self.interface.inspect(record.proposition.id))
                for record in records
            ]
            assessments = {item["assessment"] for item in refreshed}
            message = (
                "I recorded your challenge as evidence; I did not erase the earlier evidence."
            )
            if "CONFLICTING" in assessments:
                message += " Supporting and challenging weights are tied, so this CBIT is CONFLICTING."
            elif "SUPPORTED" in assessments:
                message += " Supporting evidence still has greater total confidence than the challenge."
            elif "INFERRED" in assessments:
                message += " The derivation still outweighs the direct challenge."
            else:
                message += " The CBIT is challenged, not established as false."
            return {
                "cbit": text.strip(),
                "message": message,
                "matches": refreshed,
                "changed": True,
            }

        if command in {"CAUSES", "EFFECTS"}:
            context, concept = parse_contextual_label(argument)
            records = find_explicit_causal_links(
                self.interface,
                concept,
                direction="causes" if command == "CAUSES" else "effects",
                context=context,
            )
            matches = [self._cbit_dialogue_result(record) for record in records[:20]]
            if command == "CAUSES":
                message = (
                    f"I found {len(records)} explicitly supported cause link(s) for {concept}."
                    if records
                    else f"I found no explicit supported cause links for {concept} in this context; I did not infer one."
                )
            else:
                message = (
                    f"I found {len(records)} explicitly supported effect link(s) for {concept}."
                    if records
                    else f"I found no explicit supported effect links for {concept} in this context; I did not infer one."
                )
            return {"cbit": text.strip(), "message": message, "matches": matches}

        if command == "TRACE":
            relation, relation_separator, endpoints = argument.partition(" ")
            if not relation_separator or relation.upper() != "CAUSES":
                raise ValueError("usage: TRACE CAUSES START TO END")
            start_text, delimiter, target_text = endpoints.partition(" TO ")
            if not delimiter:
                raise ValueError(
                    "usage: TRACE CAUSES [context=\"...\"] START TO END"
                )
            context, start = parse_contextual_label(start_text)
            target_context, target = parse_contextual_label(target_text)
            if target_context is not None:
                raise ValueError(
                    "put an optional context prefix before START, not before END"
                )
            search = find_explicit_causal_paths(
                self.interface,
                start,
                target,
                context=context,
                max_depth=5,
                max_paths=20,
                max_expansions=10_000,
            )
            paths = [
                {
                    "links": [
                        self._cbit_dialogue_result(record)
                        for record in path
                    ],
                    "chain": [format_cbit(
                        self.interface.workspace.reasoner.core,
                        record.proposition,
                    ) for record in path],
                }
                for path in search.paths
            ]
            message = (
                f"Found {len(paths)} explicitly supported causal path(s) from "
                f"{start} to {target} in this context. Each path is a chain of "
                "separately supported links, not proof of a direct cause."
                if paths
                else (
                    f"Found no explicitly supported causal path from {start} to "
                    f"{target} in this context within {5} links."
                )
            )
            if search.truncated:
                message += " The search reached its path or exploration limit; results may be incomplete."
            return {
                "cbit": text.strip(),
                "message": message,
                "paths": paths,
                "path_count": len(paths),
                "explored_states": search.explored_states,
                "truncated": search.truncated,
                "max_depth": 5,
                "context": context,
            }

        if command == "CHECK":
            check_kind, check_separator, check_argument = argument.partition(" ")
            if not check_separator or check_kind.upper() != "TIME":
                raise ValueError("usage: CHECK TIME [context=\"...\"]")
            context, remainder = parse_context_prefix(check_argument)
            if remainder:
                raise ValueError("usage: CHECK TIME [context=\"...\"]")
            search = find_supported_temporal_cycles(
                self.interface,
                context=context,
                all_contexts=context is None,
                max_depth=20,
                max_cycles=20,
                max_expansions=10_000,
            )
            cycles = [
                {
                    "context": cycle[0].proposition.context,
                    "links": [
                        self._cbit_dialogue_result(record)
                        for record in cycle
                    ],
                    "chain": [
                        format_cbit(
                            self.interface.workspace.reasoner.core,
                            record.proposition,
                        )
                        for record in cycle
                    ],
                }
                for cycle in search.cycles
            ]
            message = (
                f"Found {len(cycles)} supported strict-order cycle(s). Each cycle "
                "shows the exact BEFORE links that cannot all hold in a strict "
                "timeline; I did not alter or reject any saved claim."
                if cycles
                else (
                    "Found no supported strict-order BEFORE cycles "
                    f"{'across contexts' if context is None else f'in context {context!r}'}."
                )
            )
            if search.truncated:
                message += " The search reached a depth, cycle, or exploration limit; results may be incomplete."
            return {
                "cbit": text.strip(),
                "message": message,
                "cycles": cycles,
                "cycle_count": len(cycles),
                "explored_states": search.explored_states,
                "truncated": search.truncated,
                "context": context,
                "all_contexts": context is None,
                "max_depth": 20,
            }

        if command == "RULE":
            rule_kind, rule_separator, rule_body = argument.partition(" ")
            if not rule_separator:
                raise ValueError(
                    "usage: RULE TRANSITIVE <PREDICATE> or RULE <name> (<condition>) => (<effect>)"
                )
            if rule_kind.casefold() == "transitive":
                context, predicate = parse_contextual_label(rule_body)
                if context is not None:
                    raise ValueError("transitivity rules are context-scoped by their CBIT premises, not by declaration")
                rule = transitivity_rule(
                    predicate=predicate,
                    name=f"transitivity: {predicate}",
                    polarity=Polarity.POSITIVE,
                )
            else:
                rule = parse_abduction_rule(self.interface, argument)
            self.interface.register_rule(rule)
            return {
                "cbit": text.strip(),
                "message": (
                    f"Registered explicit rule {rule.name!r}. It is listed in More tools; "
                    "registering the rule enables it for matching CBITs."
                ),
                "changed": True,
            }

        if command == "ACTION":
            action = parse_action_schema(argument)
            self.interface.register_action(action)
            return {
                "cbit": text.strip(),
                "message": (
                    f"Registered hypothetical action {action.name!r}. It is only used to "
                    "search for plans; it will never be executed or assert its effects."
                ),
                "changed": True,
            }

        if command == "THINK":
            pattern = parse_cbit_query_pattern(argument)
            inference = self._dialogue_inference()
            report = deliberate_on_query(self.interface, pattern)
            candidates = [
                {
                    "text": item.rule_text,
                    "hypothesis_id": item.hypothesis_id,
                    "status": item.status,
                    "strategy": item.strategy,
                    "feedback_count": item.feedback_count,
                    "feedback_score": item.feedback_score,
                    "feedback_scope": item.feedback_scope,
                    "detail": (
                        f"Candidate rule {item.rule_name}; status {item.status}; "
                        f"learned from {item.example_count} direct examples; checked "
                        f"{item.tested_subject_count} applicable subjects, with "
                        f"{item.confirmed_case_count} direct confirmations. "
                        + (
                            f"Prior feedback for this {item.feedback_scope} averages "
                            f"{item.feedback_score:+.2f} across {item.feedback_count} "
                            "review(s). "
                            if item.feedback_scope != "none"
                            else ""
                        )
                        + (
                            "Examples: " + "; ".join(item.examples) + ". "
                            if item.examples
                            else ""
                        )
                        + (
                            "Counterexamples/challenges: "
                            + ", ".join(item.counterexamples)
                            + ". "
                            if item.counterexamples
                            else "No explicit counterexample was found in the checked cases. "
                        )
                        + (
                            "Other applicable cases without a known outcome: "
                            + ", ".join(item.open_cases)
                            + ". "
                            if item.open_cases
                            else ""
                        )
                        + (
                            f"{len(item.already_inferred_cases)} case(s) already have "
                            "rule-derived outcomes, which are not independent validation. "
                            if item.already_inferred_cases
                            else ""
                        )
                        + f"Review hypothesis {item.hypothesis_id}. "
                        + (
                            "This rule is already active."
                            if item.status == "CONFIRMED"
                            else "This rule is not active."
                        )
                    ),
                }
                for item in report.candidates
            ]
            predictions = [
                {
                    "text": statement,
                    "hypothesis_id": candidate.hypothesis_id,
                    "strategy": candidate.strategy,
                    "detail": (
                        f"Candidate consequence of rule {candidate.rule_name}; "
                        f"hypothesis {candidate.hypothesis_id}. Not asserted as fact. "
                        "Review truth and reasoning quality separately."
                    ),
                }
                for candidate in report.candidates
                for statement in candidate.predictions
            ]
            active_candidate_count = sum(
                item["status"] == "CONFIRMED" for item in candidates
            )
            message = (
                f"I checked {report.scanned_claim_count} simple CBIT record(s) "
                f"and proposed {len(candidates)} candidate rule(s). "
                "I tested those patterns against available direct evidence. "
            )
            if active_candidate_count:
                message += (
                    f"{active_candidate_count} candidate rule(s) were already approved; "
                    "any new predictions remain provisional."
                )
            else:
                message += (
                    "These rules are not active and predicted conclusions were not asserted."
                )
            if report.truncated:
                message += " The search reached its configured limit, so this is not exhaustive."
            if inference is not None and inference.inferences:
                message += (
                    f" Separately, registered rules saved "
                    f"{len(inference.inferences)} derived CBIT(s)."
                )
            if not candidates:
                message += " No repeated, query-relevant pattern met the minimum example count."
            matches = [
                self._cbit_dialogue_result(record)
                for record in find_matching_cbit_patterns(self.interface, pattern)[:20]
            ]
            return {
                "cbit": text.strip(),
                "message": message,
                "matches": matches,
                "candidates": candidates,
                "predictions": predictions,
                "changed": bool(candidates) or bool(inference and inference.inferences),
            }

        if command == "APPROVE":
            approval_kind, approval_separator, hypothesis_id = argument.partition(" ")
            if (
                not approval_separator
                or approval_kind.casefold() != "rule"
                or not hypothesis_id.strip()
            ):
                raise ValueError("usage: APPROVE RULE <hypothesis-id>")
            hypothesis = self.interface.workspace.hypotheses.get(hypothesis_id.strip())
            counterexample_count = sum(
                item.stance == "CHALLENGES" for item in hypothesis.evidence
            )
            rule = self.interface.approve_candidate_rule(hypothesis_id.strip())
            inference = self._dialogue_inference()
            derived = []
            if inference is not None:
                derived = [
                    self._cbit_dialogue_result(self.interface.inspect(item.conclusion.id))
                    for item in inference.inferences[:20]
                ]
            message = (
                f"Approved and activated candidate rule {rule.name!r}. "
                f"Hypothesis {hypothesis_id.strip()} is CONFIRMED for use; this "
                "does not establish the rule as universally true."
            )
            if counterexample_count:
                message += (
                    f" Note: it had {counterexample_count} challenging evidence item(s); "
                    "those remain visible and may make derived conclusions conflicting."
                )
            if derived:
                message += f" The rule produced {len(inference.inferences)} derived CBIT(s)."
            else:
                message += " No new conclusion followed from the current facts."
            return {
                "cbit": text.strip(),
                "message": message,
                "derived": derived,
                "changed": True,
            }

        if command == "ABDUCE":
            candidates = abduce_for_cbit(self.interface, argument)
            rendered = [
                {
                    "text": f"Candidate explanation under {candidate.rule_name!r}",
                    "detail": (
                        f"Conditions: {' AND '.join(candidate.conditions)}. "
                        f"Missing: {' AND '.join(candidate.missing_conditions)}. "
                        f"Status: {candidate.hypothesis.status.value}; hypothesis ID: "
                        f"{candidate.hypothesis.id}. Candidate only; no condition or "
                        "new proposition was asserted."
                    ),
                }
                for _, candidate in candidates[:20]
            ]
            message = (
                f"I found {len(candidates)} candidate explanation(s). They are hypotheses, not facts."
                if candidates
                else "No candidate explanation was generated from the registered rules."
            )
            return {
                "cbit": text.strip(),
                "message": message,
                "candidates": rendered,
                "changed": bool(candidates),
            }

        if command == "INDUCE":
            context, predicate = (None, None)
            if argument:
                context, predicate = parse_contextual_label(argument)
            candidates = self.interface.induce_patterns(predicate=predicate)
            if context is not None:
                candidates = tuple(
                    candidate for candidate in candidates
                    if candidate.hypothesis.context == context
                )
            rendered = [
                {
                    "text": candidate.pattern,
                    "detail": (
                        f"{candidate.example_count} examples; varying role "
                        f"{candidate.varying_role}; status "
                        f"{candidate.hypothesis.status.value}; hypothesis ID "
                        f"{candidate.hypothesis.id}. Candidate pattern only; it is "
                        "not an installed rule or established fact."
                    ),
                }
                for candidate in candidates[:20]
            ]
            message = (
                f"I found {len(candidates)} recurring pattern candidate(s)."
                if candidates
                else "I found no recurring supported pattern meeting the minimum example count."
            )
            return {
                "cbit": text.strip(),
                "message": message,
                "candidates": rendered,
                "changed": bool(candidates),
            }

        if command == "PLAN":
            goals, context = parse_goals(argument)
            result = self.interface.plan_all(goals, context=context)
            if not result.found:
                detail = (
                    f"No plan found. Search stopped because: {result.stop_reason or 'no registered action sequence reached the goal'}. "
                    "Planning did not change stored facts."
                )
                message = "I couldn't find a plan using only the registered hypothetical actions and supported facts."
            else:
                steps = [
                    f"{index}. {step.action} "
                    f"({', '.join(f'{name}={value}' for name, value in step.bindings)})"
                    for index, step in enumerate(result.steps, start=1)
                ]
                cost = (
                    "unknown"
                    if result.total_cost is None
                    else f"{result.total_cost:g}"
                )
                detail = (
                    f"Plan steps: {'; '.join(steps)}. Estimated cost: "
                    f"{cost}. This is hypothetical; it was not executed "
                    "and no effects were asserted."
                )
                message = "I found a hypothetical plan using registered actions and supported facts."
            return {
                "cbit": text.strip(),
                "message": message,
                "plans": [{"text": result.goal, "detail": detail}],
            }

        raise AssertionError(f"unhandled CBIT command: {command}")

    def _dialogue_inference(self) -> InferenceRun | None:
        if not self.interface.rules():
            return None
        return self.interface.infer(max_inferences=1_000)

    def _dialogue_referents(self, record: PropositionRecord) -> set[str]:
        core = self.interface.workspace.reasoner.core
        return {
            str(
                getattr(core.resolve_referent(argument.referent), "label", None)
                or argument.referent
            ).casefold()
            for argument in record.proposition.arguments
            if argument.role in {"SUBJECT", "OBJECT"}
        }

    def handle(self, path: str, payload: dict[str, Any]) -> tuple[int, Any]:
        with self.lock:
            if path == "/api/state":
                return 200, self.state()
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
            if path == "/api/tools/invoke":
                return 200, self.invoke_tool(payload)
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
                    cbit = self.interface.observe(value).cbit
                    evidence = self.interface.add_evidence(
                        cbit.id,
                        EvidenceStance.SUPPORTS
                        if direction == "positive"
                        else EvidenceStance.CHALLENGES,
                        "workbench:human-reasoning-review",
                        confidence,
                        origin=EvidenceOrigin.HUMAN_REVIEW,
                        content=rationale.strip(),
                    )
                    record = self.interface.inspect(cbit.id)
                    balance = self.interface.workspace.reasoner.core.evidence_balance_for(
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
                        "statement": self._cbit_text(record),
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
                hypothesis = self.interface.workspace.hypotheses.get(hypothesis_id)
                if hypothesis.target_kind != "INDUCTIVE_RULE":
                    raise ValueError("reasoning feedback must target a learned rule candidate")
                if hypothesis.context != value.context:
                    raise ValueError("reasoning feedback must stay in the candidate's context")
                rule = self.interface.candidate_rule(hypothesis_id)
                conclusion_object = rule.conclusion.object
                if (
                    value.predicate.casefold() != rule.conclusion.predicate.casefold()
                    or not isinstance(conclusion_object, str)
                ):
                    raise ValueError("feedback statement does not match the candidate conclusion")
                resolved_object = self.interface.workspace.reasoner.core.resolve_referent(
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
                    for item in self.interface.workspace.reasoner.core.evidences()
                }
                linked_evidence = tuple(
                    item.evidence_id for item in hypothesis.evidence
                    if item.evidence_id in known_evidence_ids
                )
                outcome = self.interface.record_decision_outcome(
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
                    self.interface.workspace.adaptation.reasoning_feedback_value(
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
            if path == "/api/cbit/talk":
                text = payload.get("cbit")
                if not isinstance(text, str):
                    raise TypeError("cbit must be a string")
                command_result = self._handle_cbit_command(text)
                if command_result is not None:
                    return 200, command_result
                cbit_question = parse_cbit_question(text)
                if cbit_question is not None:
                    result = answer_cbit_question(self.interface, cbit_question)
                    matches = []
                    for record in result.matches[:20]:
                        item = self._cbit_dialogue_result(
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
                natural_answer = answer_natural_question(self.interface, text)
                if natural_answer is not None:
                    inference = None
                    if natural_answer.status not in {
                        "UNSUPPORTED",
                        "INSTRUCTION_IGNORED",
                    }:
                        inference = self._dialogue_inference()
                        natural_answer = (
                            answer_natural_question(self.interface, text)
                            or natural_answer
                        )
                    matches = [
                        self._cbit_dialogue_result(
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
                        interface=self.interface,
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
                    inference = self._dialogue_inference()
                    records = find_matching_cbit_patterns(self.interface, pattern)
                    matches = [
                        self._cbit_dialogue_result(record)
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
                        interface=self.interface,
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
                cbit, _ = self.interface.assert_cbit(
                    value,
                    source="workbench:user-reported",
                    confidence=1.0,
                    origin=EvidenceOrigin.TESTIMONY,
                )
                asserted = self.interface.inspect(cbit.id)
                inference = self._dialogue_inference()
                input_labels = {value.subject.casefold(), value.object.casefold()}
                derived_records = []
                derived_ids: set[str] = set()
                if inference is not None:
                    for result in inference.inferences:
                        identifier = str(result.conclusion.id)
                        if identifier in derived_ids or result.conclusion.context != value.context:
                            continue
                        record = self.interface.inspect(identifier)
                        if not self._dialogue_referents(record).intersection(input_labels):
                            continue
                        derived_ids.add(identifier)
                        derived_records.append(self._cbit_dialogue_result(record))

                related_records = []
                for stored_cbit in self.interface.workspace.reasoner.core.cbits():
                    if stored_cbit.id == cbit.id:
                        continue
                    if stored_cbit.proposition.context != value.context:
                        continue
                    record = self.interface.inspect(stored_cbit.id)
                    if not self._dialogue_referents(record).intersection(input_labels):
                        continue
                    if str(record.proposition.id) in derived_ids:
                        continue
                    related_records.append(self._cbit_dialogue_result(record))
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
                        [self._cbit_dialogue_result(asserted)]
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
                    return 200, self.interface.observe(value, markers=tuple(payload.get("markers", ())))
                cbit, evidence = self.interface.assert_cbit(
                    value,
                    source=str(payload.get("source", "")),
                    confidence=float(payload.get("confidence", 1.0)),
                )
                return 200, {"cbit": cbit, "evidence": evidence}
            if path == "/api/assert-text":
                return 200, self.interface.assert_text(
                    str(payload.get("text", "")),
                    source=str(payload.get("source", "developer-workbench")),
                )
            if path == "/api/register-category-rule":
                predicate = str(payload.get("predicate", "")).strip()
                rule = category_transitivity_rule(predicate=predicate)
                self.interface.register_rule(rule)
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
                self.interface.register_rule(rule)
                return 200, rule.review_summary()
            if path == "/api/infer":
                result = self.interface.infer(
                    max_inferences=int(payload.get("max_inferences", 1000))
                )
                return 200, result
            if path == "/api/inspect":
                identifier = str(payload.get("id", ""))
                record = self.interface.inspect(identifier)
                explanation = self.interface.explain(identifier)
                return 200, {"record": record, "explanation": explanation}
            if path == "/api/compare":
                return 200, self.interface.compare(
                    str(payload.get("left_id", "")),
                    str(payload.get("right_id", "")),
                )
            if path == "/api/hypothesize":
                return 200, self.interface.hypothesize(
                    str(payload.get("target_kind", "")),
                    str(payload.get("target_id", "")),
                    str(payload.get("interpretation", "")),
                    context=payload.get("context"),
                )
            if path == "/api/scenarios/run":
                return 200, run_scenario(str(payload.get("id", "")))
            if path == "/api/lexicon/lookup":
                try:
                    lexicon = OpenEnglishWordNet(self.lexical_database)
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
                return 200, self._search_native_base(
                    str(payload.get("term", "")),
                    str(payload.get("part_of_speech", "")) or None,
                )
            if path == "/api/conceptnet/search":
                return 200, self._search_conceptnet(
                    str(payload.get("term", "")),
                    relation=str(payload.get("relation", "")) or None,
                    limit=int(payload.get("limit", 100)),
                )
            if path == "/api/knowledge/status":
                return 200, self._knowledge_status()
            if path == "/api/conceptnet/import":
                result = self._import_conceptnet_assertion(
                    str(payload.get("assertion_uri", ""))
                )
                self.persist()
                return 200, result
            if path == "/api/conceptnet/import-all":
                result = self._import_all_conceptnet_for_term(
                    str(payload.get("term", ""))
                )
                self.persist()
                return 200, result
            if path == "/api/native-cbit/import":
                result = self._import_native_cbit(str(payload.get("cbit_id", "")))
                self.persist()
                return 200, result
            if path == "/api/native-cbit/category":
                return 200, self._native_category_check(
                    str(payload.get("term", "")), str(payload.get("category", ""))
                )
            if path == "/api/native-cbit/senses":
                return 200, self._native_sense_options(str(payload.get("term", "")))
            if path == "/api/native-cbit/ask":
                return 200, self._native_ask_cbit(
                    str(payload.get("subject_id", "")),
                    str(payload.get("predicate", "")),
                    str(payload.get("object_id", "")),
                )
            if path == "/api/restore":
                lexical_base = (
                    OpenEnglishWordNet(self.lexical_database)
                    if Path(self.lexical_database).is_file()
                    else None
                )
                interface = DeveloperInterface.restore(payload, lexical_base=lexical_base)
                self.interface = interface
                return 200, {"restored": True, **self.state()}
            if path == "/api/reset":
                self.interface = self._new_interface()
                return 200, {"reset": True}
            return 404, {"error": "endpoint not found"}


def make_handler(workbench: DeveloperWorkbench):
    class Handler(BaseHTTPRequestHandler):
        server_version = "EruWorkbench/1.0"

        def log_message(self, fmt: str, *args: Any) -> None:
            # Keep the local dev server quiet except for explicit errors.
            return

        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path == "/":
                self._send(200, _PAGE.encode("utf-8"), "text/html; charset=utf-8")
                return
            if path == "/guide":
                guide_path = Path(__file__).resolve().parents[2] / "docs" / "WORKBENCH_USER_GUIDE.md"
                try:
                    guide = guide_path.read_bytes()
                except OSError as error:
                    self._json(500, {"error": f"could not read workbench guide: {error}"})
                    return
                self._send(200, guide, "text/markdown; charset=utf-8")
                return
            if path == "/api/state":
                status, value = workbench.handle(path, {})
                self._json(status, value)
                return
            if path == "/api/knowledge/status":
                status, value = workbench.handle(path, {})
                self._json(status, value)
                return
            if path == "/api/tools":
                self._json(200, workbench.tool_catalog())
                return
            if path == "/api/scenarios":
                self._json(200, list_scenarios())
                return
            if path == "/api/snapshot":
                snapshot = workbench.snapshot()
                body = json.dumps(snapshot, indent=2).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Disposition", "attachment; filename=eru-workspace.json")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(body)
                return
            self._json(404, {"error": "endpoint not found"})

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length < 1 or length > 1_000_000:
                    raise ValueError("request body must be between 1 byte and 1 MB")
                raw = self.rfile.read(length)
                payload = json.loads(raw)
                if not isinstance(payload, dict):
                    raise TypeError("request body must be a JSON object")
                status, result = workbench.handle(path, payload)
                if (
                    status == 200
                    and path not in _READ_ONLY_POST_ENDPOINTS
                    and not _is_read_only_reasoning_command(path, payload)
                ):
                    workbench.persist()
                self._json(status, result)
            except (ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
                self._json(400, {"error": str(error)})
            except Exception as error:  # return useful dev feedback, keep server alive
                self._json(500, {"error": f"{type(error).__name__}: {error}"})

        def _json(self, status: int, value: Any) -> None:
            body = json.dumps(_json_value(value), indent=2).encode("utf-8")
            self._send(status, body, "application/json; charset=utf-8")

    return Handler


def serve(
    host: str = "127.0.0.1",
    port: int = 8765,
    workspace_path: str | Path = "data/eru_workbench_workspace.json",
) -> None:
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("the developer workbench only binds to loopback addresses")
    workbench = DeveloperWorkbench(workspace_path=workspace_path)
    server = ThreadingHTTPServer((host, port), make_handler(workbench))
    print(f"Eru Developer Workbench running at http://{host}:{port}/")
    print(f"Workspace autosaves to {workbench.workspace_path}")
    print("Press Ctrl+C to stop the local server.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Eru Developer Workbench.")
    finally:
        server.server_close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local Eru developer workbench")
    parser.add_argument("--host", default="127.0.0.1", help="loopback host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--workspace",
        default="data/eru_workbench_workspace.json",
        help="local autosave snapshot path (default: data/eru_workbench_workspace.json)",
    )
    args = parser.parse_args()
    serve(args.host, args.port, args.workspace)


if __name__ == "__main__":
    main()
