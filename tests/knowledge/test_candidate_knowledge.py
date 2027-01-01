from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from eru.knowledge.candidate_corpus_validator import CandidateCorpusValidationError
from eru.knowledge.candidate_knowledge import (
    CandidateKnowledgeIndex,
    CandidateKnowledgeRecord,
)
from eru.knowledge.core.reasoning_workspace import ReasoningWorkspace


def candidate_record(
    candidate_id: str,
    cbit: str,
    status: str = "DRAFT",
) -> dict[str, object]:
    return {
        "record_type": "candidate_proposition",
        "candidate_id": candidate_id,
        "cbit": cbit,
        "status": status,
        "provenance_ids": [f"{candidate_id}-p001"],
        "batch_id": "fixture-batch",
    }


def envelope_record(candidate_id: str, cbit: str) -> dict[str, object]:
    return {
        "record_type": "candidate_envelope",
        "envelope_version": 2,
        "candidate_id": candidate_id,
        "cbit": cbit,
        "semantic": {
            "status": "ASSERTED",
            "polarity": "POSITIVE",
            "scope": "KIND",
            "quantification": "SOME",
            "context": "FIXTURE_CONTEXT",
            "modality": None,
            "qualifiers": {"source_locator": "Fixture section 2"},
        },
        "source": {
            "assertion_uri": None,
            "relation_uri": None,
            "weight": None,
            "metadata": {
                "source_id": "fixture-source-001",
                "source_url": "https://example.org/source",
            },
        },
        "truth_status": "NOT_ADJUDICATED",
    }


def write_jsonl(path: Path, records: list[dict[str, object]]) -> None:
    path.write_text(
        "".join(json.dumps(record) + "\n" for record in records),
        encoding="utf-8",
    )


class CandidateKnowledgeIndexTests(unittest.TestCase):
    def make_index(self) -> CandidateKnowledgeIndex:
        records = (
            CandidateKnowledgeRecord(
                candidate_id="c001",
                batch_id="fixture",
                cbit="(OVULE CAN DEVELOP_INTO SEED)",
                subject="OVULE",
                predicate="CAN DEVELOP_INTO",
                object="SEED",
                lifecycle_status="DRAFT",
                scope="KIND",
                quantification="SOME",
                polarity="POSITIVE",
                semantic_status="ASSERTED",
                context="PLANT_REPRODUCTION",
                modality=None,
                qualifiers={},
                source_metadata={"source_id": "s001"},
                provenance_ids=("p001",),
            ),
            CandidateKnowledgeRecord(
                candidate_id="c002",
                batch_id="fixture",
                cbit="(OVULE CAN DEVELOP_INTO SEED)",
                subject="OVULE",
                predicate="CAN DEVELOP_INTO",
                object="SEED",
                lifecycle_status="NEEDS_REVIEW",
                scope="KIND",
                quantification="SOME",
                polarity="POSITIVE",
                semantic_status="ASSERTED",
                context="PLANT_REPRODUCTION",
                modality=None,
                qualifiers={},
                source_metadata={"source_id": "s002"},
                provenance_ids=("p002",),
            ),
            CandidateKnowledgeRecord(
                candidate_id="c003",
                batch_id="fixture",
                cbit="(OVULE CAN DEVELOP_INTO SEED)",
                subject="OVULE",
                predicate="CAN DEVELOP_INTO",
                object="SEED",
                lifecycle_status="REJECTED",
                scope="KIND",
                quantification="SOME",
                polarity="POSITIVE",
                semantic_status="ASSERTED",
                context="PLANT_REPRODUCTION",
                modality=None,
                qualifiers={},
                source_metadata={},
                provenance_ids=(),
            ),
        )
        return CandidateKnowledgeIndex(records)

    def test_exact_query_accepts_open_multiword_predicate(self) -> None:
        results = self.make_index().query(
            subject=" ovule ",
            predicate="can   develop_into",
            object="seed",
        )
        self.assertEqual([item.candidate_id for item in results], ["c001"])

    def test_needs_review_is_excluded_unless_explicitly_requested(self) -> None:
        index = self.make_index()
        self.assertEqual(len(index.query(subject="OVULE")), 1)
        self.assertEqual(
            len(index.query(subject="OVULE", include_needs_review=True)), 2
        )

    def test_rejected_records_are_never_returned_as_active_candidates(self) -> None:
        results = self.make_index().query(include_needs_review=True)
        self.assertNotIn("c003", {item.candidate_id for item in results})

    def test_candidate_remains_explicitly_unadjudicated(self) -> None:
        record = self.make_index().get("c001")
        assert record is not None
        self.assertEqual(record.epistemic_status, "NOT_ADJUDICATED")
        self.assertEqual(record.lifecycle_status, "DRAFT")

    def test_explanation_preserves_provenance_and_uncertainty(self) -> None:
        explanation = self.make_index().explain("c001")
        self.assertIn("NOT_ADJUDICATED", explanation)
        self.assertIn("p001", explanation)
        self.assertIn("not an adjudicated or established world fact", explanation)

    def test_loader_reads_candidate_and_envelope_without_promotion(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            batch = Path(temporary) / "fixture-batch"
            batch.mkdir()
            cbit = "(OVULE CAN DEVELOP_INTO SEED)"
            write_jsonl(
                batch / "candidates.jsonl",
                [candidate_record("c001", cbit)],
            )
            write_jsonl(
                batch / "candidate_envelopes.jsonl",
                [envelope_record("c001", cbit)],
            )
            index = CandidateKnowledgeIndex.from_directory(temporary)

        self.assertEqual(len(index.records), 1)
        record = index.records[0]
        self.assertEqual(record.predicate, "CAN DEVELOP_INTO")
        self.assertEqual(record.scope, "KIND")
        self.assertEqual(record.quantification, "SOME")
        self.assertEqual(record.source_ids, ("fixture-source-001",))
        self.assertEqual(record.epistemic_status, "NOT_ADJUDICATED")

    def test_loader_rejects_malformed_candidate_envelope_pair(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            batch = Path(temporary) / "fixture-batch"
            batch.mkdir()
            write_jsonl(
                batch / "candidates.jsonl",
                [candidate_record("c001", "(OVULE CAN DEVELOP_INTO SEED)")],
            )
            write_jsonl(
                batch / "candidate_envelopes.jsonl",
                [envelope_record("c001", "(OVULE CAN DEVELOP_INTO SEED)")],
            )
            path = batch / "candidate_envelopes.jsonl"
            path.write_text("{not-json}\n", encoding="utf-8")
            with self.assertRaises(CandidateCorpusValidationError):
                CandidateKnowledgeIndex.from_directory(temporary)

    def test_workspace_can_attach_read_only_candidate_index(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            batch = Path(temporary) / "fixture-batch"
            batch.mkdir()
            cbit = "(OVULE CAN DEVELOP_INTO SEED)"
            write_jsonl(batch / "candidates.jsonl", [candidate_record("c001", cbit)])
            write_jsonl(
                batch / "candidate_envelopes.jsonl",
                [envelope_record("c001", cbit)],
            )
            workspace = ReasoningWorkspace()
            index = workspace.load_candidate_knowledge(temporary)

        self.assertIs(workspace.candidate_knowledge, index)
        self.assertEqual(len(index.query(predicate="CAN DEVELOP_INTO")), 1)
        self.assertEqual(len(workspace.reasoner.core.propositions()), 0)

    def test_full_beta_corpus_loads_into_workspace_as_candidate_knowledge(self) -> None:
        index = CandidateKnowledgeIndex.from_directory(Path("knowledge/candidates"))
        self.assertEqual(len(index.records), 1737)
        matches = index.query(
            subject="PHOTOSYNTHESIS",
            predicate="CAUSES",
            object="SUGAR_PRODUCTION",
        )
        self.assertTrue(matches)
        self.assertTrue(
            all(item.epistemic_status == "NOT_ADJUDICATED" for item in matches)
        )

        workspace = ReasoningWorkspace()
        workspace.candidate_knowledge = index
        self.assertEqual(len(workspace.reasoner.core.propositions()), 0)
        self.assertIs(workspace.candidate_knowledge, index)

    def test_registered_inheritance_returns_candidate_only_derivation(self) -> None:
        membership = CandidateKnowledgeRecord(
            candidate_id="membership-001",
            batch_id="fixture",
            cbit="(DOG IS_A MAMMAL)",
            subject="DOG",
            predicate="IS_A",
            object="MAMMAL",
            lifecycle_status="DRAFT",
            scope="KIND",
            quantification="GENERIC",
            polarity="POSITIVE",
            semantic_status="ASSERTED",
            context="BIOLOGY",
            modality=None,
            qualifiers={},
            source_metadata={},
            provenance_ids=("membership-source",),
        )
        property_fact = CandidateKnowledgeRecord(
            candidate_id="property-001",
            batch_id="fixture",
            cbit="(MAMMAL CAN BREATHE)",
            subject="MAMMAL",
            predicate="CAN",
            object="BREATHE",
            lifecycle_status="DRAFT",
            scope="KIND",
            quantification="GENERIC",
            polarity="POSITIVE",
            semantic_status="ASSERTED",
            context="BIOLOGY",
            modality=None,
            qualifiers={},
            source_metadata={},
            provenance_ids=("property-source",),
        )
        index = CandidateKnowledgeIndex((membership, property_fact))
        inferred = index.infer_inheritable(
            subject="DOG", predicate="CAN", object="BREATHE"
        )

        self.assertEqual(len(inferred), 1)
        self.assertEqual(inferred[0].premise_candidate_ids, (
            "membership-001", "property-001"
        ))
        self.assertEqual(inferred[0].provenance_ids, (
            "membership-source", "property-source"
        ))
        self.assertEqual(inferred[0].epistemic_status, "INFERRED_NOT_ADJUDICATED")
        self.assertEqual(inferred[0].rule, "IS_A inheritance for registered inheritable predicate")

    def test_open_predicates_do_not_gain_inheritance_semantics_automatically(self) -> None:
        membership = CandidateKnowledgeRecord(
            candidate_id="membership-002",
            batch_id="fixture",
            cbit="(OVULE IS_A PLANT_STRUCTURE)",
            subject="OVULE",
            predicate="IS_A",
            object="PLANT_STRUCTURE",
            lifecycle_status="DRAFT",
            scope="KIND",
            quantification="GENERIC",
            polarity="POSITIVE",
            semantic_status="ASSERTED",
            context="PLANTS",
            modality=None,
            qualifiers={},
            source_metadata={},
            provenance_ids=(),
        )
        property_fact = CandidateKnowledgeRecord(
            candidate_id="property-002",
            batch_id="fixture",
            cbit="(PLANT_STRUCTURE CAN DEVELOP_INTO SEED)",
            subject="PLANT_STRUCTURE",
            predicate="CAN DEVELOP_INTO",
            object="SEED",
            lifecycle_status="DRAFT",
            scope="KIND",
            quantification="GENERIC",
            polarity="POSITIVE",
            semantic_status="ASSERTED",
            context="PLANTS",
            modality=None,
            qualifiers={},
            source_metadata={},
            provenance_ids=(),
        )
        index = CandidateKnowledgeIndex((membership, property_fact))
        self.assertEqual(
            index.infer_inheritable(
                subject="OVULE", predicate="CAN DEVELOP_INTO", object="SEED"
            ),
            (),
        )

    def test_workspace_exposes_candidate_inference_without_core_write(self) -> None:
        membership = CandidateKnowledgeRecord(
            candidate_id="membership-003",
            batch_id="fixture",
            cbit="(DOG IS_A MAMMAL)",
            subject="DOG",
            predicate="IS_A",
            object="MAMMAL",
            lifecycle_status="DRAFT",
            scope="KIND",
            quantification="GENERIC",
            polarity="POSITIVE",
            semantic_status="ASSERTED",
            context="BIOLOGY",
            modality=None,
            qualifiers={},
            source_metadata={},
            provenance_ids=(),
        )
        property_fact = CandidateKnowledgeRecord(
            candidate_id="property-003",
            batch_id="fixture",
            cbit="(MAMMAL CAN BREATHE)",
            subject="MAMMAL",
            predicate="CAN",
            object="BREATHE",
            lifecycle_status="DRAFT",
            scope="KIND",
            quantification="GENERIC",
            polarity="POSITIVE",
            semantic_status="ASSERTED",
            context="BIOLOGY",
            modality=None,
            qualifiers={},
            source_metadata={},
            provenance_ids=(),
        )
        workspace = ReasoningWorkspace(
            candidate_knowledge=CandidateKnowledgeIndex((membership, property_fact))
        )
        result = workspace.infer_candidate_knowledge(
            subject="DOG", predicate="CAN", object="BREATHE"
        )
        self.assertEqual(len(result), 1)
        self.assertEqual(len(workspace.reasoner.core.propositions()), 0)

    def test_query_matches_free_form_predicate_without_registry_membership(self) -> None:
        record = CandidateKnowledgeRecord(
            candidate_id="free-form-001",
            batch_id="fixture",
            cbit="(DOG is-connected-to / adjacent to FOOD)",
            subject="DOG",
            predicate="is-connected-to / adjacent to",
            object="FOOD",
            lifecycle_status="DRAFT",
            scope="KIND",
            quantification="GENERIC",
            polarity="POSITIVE",
            semantic_status="ASSERTED",
            context=None,
            modality=None,
            qualifiers={},
            source_metadata={},
            provenance_ids=(),
        )
        index = CandidateKnowledgeIndex((record,))
        results = index.query(predicate="IS-CONNECTED-TO / ADJACENT TO")
        self.assertEqual([item.candidate_id for item in results], ["free-form-001"])

    def test_registered_transitive_time_relation_preserves_both_premises(self) -> None:
        first = CandidateKnowledgeRecord(
            candidate_id="before-001",
            batch_id="fixture",
            cbit="(EVENT_A BEFORE EVENT_B)",
            subject="EVENT_A",
            predicate="BEFORE",
            object="EVENT_B",
            lifecycle_status="DRAFT",
            scope="KIND",
            quantification="GENERIC",
            polarity="POSITIVE",
            semantic_status="ASSERTED",
            context="TIMELINE_1",
            modality=None,
            qualifiers={},
            source_metadata={},
            provenance_ids=("time-source-a",),
        )
        second = CandidateKnowledgeRecord(
            candidate_id="before-002",
            batch_id="fixture",
            cbit="(EVENT_B BEFORE EVENT_C)",
            subject="EVENT_B",
            predicate="BEFORE",
            object="EVENT_C",
            lifecycle_status="DRAFT",
            scope="KIND",
            quantification="GENERIC",
            polarity="POSITIVE",
            semantic_status="ASSERTED",
            context="TIMELINE_1",
            modality=None,
            qualifiers={},
            source_metadata={},
            provenance_ids=("time-source-b",),
        )
        index = CandidateKnowledgeIndex((first, second))
        inferred = index.infer_transitive(
            subject="EVENT_A", predicate="BEFORE", object="EVENT_C"
        )
        self.assertEqual(len(inferred), 1)
        self.assertEqual(inferred[0].premise_candidate_ids, ("before-001", "before-002"))
        self.assertEqual(inferred[0].provenance_ids, ("time-source-a", "time-source-b"))
        self.assertEqual(inferred[0].epistemic_status, "INFERRED_NOT_ADJUDICATED")

    def test_registered_modal_implication_keeps_single_premise_provenance(self) -> None:
        premise = CandidateKnowledgeRecord(
            candidate_id="will-001",
            batch_id="fixture",
            cbit="(DOG WILL RUN)",
            subject="DOG",
            predicate="WILL",
            object="RUN",
            lifecycle_status="DRAFT",
            scope="KIND",
            quantification="GENERIC",
            polarity="POSITIVE",
            semantic_status="ASSERTED",
            context="MODAL_EXAMPLE",
            modality=None,
            qualifiers={},
            source_metadata={},
            provenance_ids=("modal-source",),
        )
        index = CandidateKnowledgeIndex((premise,))
        inferred = index.infer_registered_implications(
            subject="DOG", predicate="CAN", object="RUN"
        )
        self.assertEqual(len(inferred), 1)
        self.assertEqual(inferred[0].premise_candidate_ids, ("will-001",))
        self.assertEqual(inferred[0].provenance_ids, ("modal-source",))
        self.assertEqual(inferred[0].rule, "WILL implies CAN")

    def test_transitive_inference_rejects_mismatched_contexts(self) -> None:
        first = CandidateKnowledgeRecord(
            candidate_id="before-003",
            batch_id="fixture",
            cbit="(EVENT_A BEFORE EVENT_B)",
            subject="EVENT_A",
            predicate="BEFORE",
            object="EVENT_B",
            lifecycle_status="DRAFT",
            scope="KIND",
            quantification="GENERIC",
            polarity="POSITIVE",
            semantic_status="ASSERTED",
            context="TIMELINE_1",
            modality=None,
            qualifiers={},
            source_metadata={},
            provenance_ids=(),
        )
        second = CandidateKnowledgeRecord(
            candidate_id="before-004",
            batch_id="fixture",
            cbit="(EVENT_B BEFORE EVENT_C)",
            subject="EVENT_B",
            predicate="BEFORE",
            object="EVENT_C",
            lifecycle_status="DRAFT",
            scope="KIND",
            quantification="GENERIC",
            polarity="POSITIVE",
            semantic_status="ASSERTED",
            context="TIMELINE_2",
            modality=None,
            qualifiers={},
            source_metadata={},
            provenance_ids=(),
        )
        index = CandidateKnowledgeIndex((first, second))
        self.assertEqual(
            index.infer_transitive(
                subject="EVENT_A", predicate="BEFORE", object="EVENT_C"
            ),
            (),
        )


if __name__ == "__main__":
    unittest.main()
