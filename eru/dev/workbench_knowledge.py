"""Read-only lexical and sourced-knowledge operations for the developer workbench."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from eru.dev.interface import DeveloperInterface
from eru.knowledge.conceptnet_base import ConceptNetEnglish, concept_label
from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceOrigin,
    EvidenceStance,
    Polarity,
    PropositionId,
    Quantification,
    Scope,
)
from eru.knowledge.lexical_base import OpenEnglishWordNet
from eru.knowledge.native_cbit_index import NativeCBitIndex, normalize_lexical_form


class WorkbenchKnowledgeService:
    """Own external knowledge lookup, provenance-preserving import, and native indexes."""

    def __init__(
        self,
        interface_provider: Callable[[], DeveloperInterface],
        *,
        lexical_database: str,
        native_dataset: str,
        conceptnet_database: str,
    ) -> None:
        self._interface_provider = interface_provider
        self.lexical_database = lexical_database
        self.native_dataset = native_dataset
        self.conceptnet_database = conceptnet_database
        self._native_base: DeveloperInterface | None = None
        self._native_cbits: tuple[Any, ...] = ()
        self._native_index: NativeCBitIndex | None = None
        self._native_cbits_by_component: dict[str, list[Any]] = {}
        self._native_hypernyms: dict[str, list[Any]] = {}

    @property
    def interface(self) -> DeveloperInterface:
        """Resolve the current workbench interface, including after reset/restore."""
        return self._interface_provider()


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


__all__ = ["WorkbenchKnowledgeService"]
