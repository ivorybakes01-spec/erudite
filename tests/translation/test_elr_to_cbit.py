from __future__ import annotations

import copy
import unittest

from eru.contracts.cbit import CBitInput
from eru.knowledge.core.semantic_core import FrequencyQualifier, PrevalenceQualifier
from eru.translation.elr_to_cbit import format_document, format_interpretation, format_sentence


def mention(mention_id: str, label: str, predicate_id: str, *, status="RESOLVED"):
    return {
        "mention_id": mention_id,
        "source_predicate_id": predicate_id,
        "surface_form": label,
        "normalized_form": label,
        "reference_status": status,
    }


def argument(argument_id: str, role: str, mention_id: str, *, namespace="ELR_CORE"):
    return {
        "argument_id": argument_id,
        "role": {"name": role, "namespace": namespace},
        "value": {"kind": "ENTITY_MENTION", "mention_id": mention_id},
        "resolution_status": "RESOLVED",
    }


def base_interpretation():
    event = {
        "predicate_id": "p-chase",
        "surface_form": "_chase_v_1",
        "lemma": "chase",
        "analyzer_lexical_identity": "_chase_v_1",
        "analysis_category": "EVENT",
        "arguments": [
            argument("a1", "SUBJECT", "m-dog"),
            argument("a2", "OBJECT", "m-cat"),
        ],
        "features": [
            {"name": "TENSE", "value_type": "STRING", "value": "past", "value_status": "KNOWN"},
            {"name": "PROG", "value_type": "STRING", "value": "-", "value_status": "KNOWN"},
            {"name": "PERF", "value_type": "STRING", "value": "-", "value_status": "KNOWN"},
        ],
    }
    return {
        "interpretation_id": "i1",
        "analysis_status": "COMPLETE",
        "relationships": [],
        "fragments": [],
        "features": [],
        "entity_mentions": [
            mention("m-dog", "dog", "p-dog"),
            mention("m-cat", "cat", "p-cat"),
        ],
        "clauses": [{
            "clause_id": "c1",
            "analysis_status": "COMPLETE",
            "interrogative_structure": None,
            "features": [],
            "ellipsis": [],
            "relationships": [],
            "predicates": [
                event,
                {
                    "predicate_id": "p-dog",
                    "lemma": "dog",
                    "analysis_category": "ENTITY_ANCHOR",
                    "analyzer_lexical_identity": "_dog_n_1",
                },
                {
                    "predicate_id": "p-cat",
                    "lemma": "cat",
                    "analysis_category": "ENTITY_ANCHOR",
                    "analyzer_lexical_identity": "_cat_n_1",
                },
                {
                    "predicate_id": "p-the",
                    "analysis_category": "GRAMMATICAL",
                    "analyzer_lexical_identity": "_the_q",
                },
            ],
        }],
    }


class ELRToCBitFormatterTests(unittest.TestCase):

    def test_sentence_formatter_keeps_all_interpretations_separate(self):
        first = base_interpretation()
        second = base_interpretation()
        second["interpretation_id"] = "i2"
        second["clauses"][0]["predicates"][0]["lemma"] = "follow"
        results = format_sentence({
            "sentence_id": "s1",
            "analysis_status": "COMPLETE",
            "interpretations": [first, second],
        })
        self.assertEqual([item.interpretation_id for item in results], ["i1", "i2"])
        self.assertEqual([item.status for item in results], ["COMPLETE", "COMPLETE"])
        self.assertEqual(
            [item.cbit_inputs[0].predicate for item in results],
            ["CHASE", "FOLLOW"],
        )

    def test_sentence_without_interpretations_returns_explicit_failure(self):
        results = format_sentence({
            "sentence_id": "s1",
            "analysis_status": "FAILED",
            "interpretations": [],
        })
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].status, "FAILED")
        self.assertIn("NO_INTERPRETATIONS", {item.code for item in results[0].issues})

    def test_formats_a_fully_supported_single_event(self):
        result = format_interpretation(base_interpretation())
        self.assertEqual(result.status, "COMPLETE")
        self.assertEqual(result.issues, ())
        self.assertEqual(len(result.cbit_inputs), 1)
        value = result.cbit_inputs[0]
        self.assertIsInstance(value, CBitInput)
        self.assertEqual((value.subject, value.predicate, value.object), ("DOG", "CHASE", "CAT"))
        self.assertEqual(value.modifier, "PAST")

    def test_default_erg_sentence_force_and_mood_are_explicitly_preserved(self):
        data = base_interpretation()
        event = data["clauses"][0]["predicates"][0]
        event["features"].extend([
            {"name": "SF", "value_type": "STRING", "value": "prop", "value_status": "KNOWN"},
            {"name": "MOOD", "value_type": "STRING", "value": "indicative", "value_status": "KNOWN"},
        ])

        result = format_interpretation(data)

        self.assertEqual(result.status, "COMPLETE")
        self.assertEqual(len(result.cbit_inputs), 1)
        self.assertEqual(result.cbit_inputs[0].modifier, "PAST")
        default_features = [
            entry for entry in result.accounting
            if entry.element_type == "FEATURE"
            and entry.path.endswith(("features[3]", "features[4]"))
        ]
        self.assertEqual(len(default_features), 2)
        self.assertTrue(all(entry.disposition == "PRESERVED_IN_ELR" for entry in default_features))
        self.assertTrue(all("not transferred" in entry.reason for entry in default_features))

    def test_nondefault_erg_sentence_force_is_not_collapsed_into_declarative_cbit(self):
        for value in ("ques", "comm"):
            with self.subTest(value=value):
                data = base_interpretation()
                data["clauses"][0]["predicates"][0]["features"].append({
                    "name": "SF", "value_type": "STRING", "value": value, "value_status": "KNOWN",
                })
                result = format_interpretation(data)
                self.assertEqual(result.status, "NEEDS_REVIEW")
                self.assertEqual(result.cbit_inputs, ())
                self.assertIn("UNSUPPORTED_SENTENCE_FORCE", {issue.code for issue in result.issues})
                force_entry = next(
                    entry for entry in result.accounting
                    if entry.element_type == "FEATURE" and entry.path.endswith("features[3]")
                )
                self.assertEqual(force_entry.disposition, "UNSUPPORTED")
                self.assertIn("UNSUPPORTED_SENTENCE_FORCE", force_entry.issue_codes)

    def test_nondefault_erg_mood_is_not_silently_discarded(self):
        data = base_interpretation()
        data["clauses"][0]["predicates"][0]["features"].append({
            "name": "MOOD", "value_type": "STRING", "value": "subjunctive", "value_status": "KNOWN",
        })
        result = format_interpretation(data)
        self.assertEqual(result.status, "NEEDS_REVIEW")
        self.assertEqual(result.cbit_inputs, ())
        self.assertIn("UNSUPPORTED_MOOD", {issue.code for issue in result.issues})
        mood_entry = next(
            entry for entry in result.accounting
            if entry.element_type == "FEATURE" and entry.path.endswith("features[3]")
        )
        self.assertEqual(mood_entry.disposition, "UNSUPPORTED")
        self.assertIn("UNSUPPORTED_MOOD", mood_entry.issue_codes)

    def test_scope_only_qeq_is_preserved_without_blocking_single_event_formatting(self):
        data = base_interpretation()
        data["relationships"] = [{
            "relationship_id": "c1.SCOPE1",
            "type": {"name": "SCOPE_QEQ", "namespace": "ELR_LINGUISTIC"},
            "directionality": "DIRECTED",
            "endpoints": {
                "source": {"object_type": "CLAUSE", "object_id": "c1"},
                "target": {"object_type": "PREDICATE", "object_id": "p-chase"},
            },
            "evidence": [{"analyzer_reference": "h0 qeq h1"}],
            "scope_constraint": {
                "relation": "qeq",
                "high_handle": "h0",
                "low_handle": "h1",
                "source_argument_role": "TOP",
                "operator_type": "CLAUSE_TOP",
                "interpretation": "HANDLE_SCOPE_CONSTRAINT_ONLY",
            },
        }]

        result = format_interpretation(data)

        self.assertEqual(result.status, "COMPLETE")
        self.assertEqual(len(result.cbit_inputs), 1)
        scope_entry = next(
            entry for entry in result.accounting
            if entry.object_id == "c1.SCOPE1"
        )
        self.assertEqual(scope_entry.disposition, "PRESERVED_IN_ELR")

    def test_scope_qeq_without_handle_only_marker_is_not_ignored(self):
        data = base_interpretation()
        data["relationships"] = [{
            "relationship_id": "c1.SCOPE1",
            "type": {"name": "SCOPE_QEQ", "namespace": "ELR_LINGUISTIC"},
            "directionality": "DIRECTED",
            "endpoints": {
                "source": {"object_type": "CLAUSE", "object_id": "c1"},
                "target": {"object_type": "PREDICATE", "object_id": "p-chase"},
            },
            "scope_constraint": {
                "relation": "qeq",
                "high_handle": "h0",
                "low_handle": "h1",
                "interpretation": "QUANTIFIER_SCOPE",
            },
        }]

        result = format_interpretation(data)

        self.assertEqual(result.status, "NEEDS_REVIEW")
        self.assertIn(
            "UNSUPPORTED_INTERPRETATION_STRUCTURE",
            {issue.code for issue in result.issues},
        )

    def test_scope_only_qeq_is_ignored_by_multi_clause_event_formatter(self):
        data = self._two_clause_interpretation()
        data["relationships"].append({
            "relationship_id": "c1.SCOPE1",
            "type": {"name": "SCOPE_QEQ", "namespace": "ELR_LINGUISTIC"},
            "directionality": "DIRECTED",
            "endpoints": {
                "source": {"object_type": "CLAUSE", "object_id": "c1"},
                "target": {"object_type": "PREDICATE", "object_id": "p-chase"},
            },
            "evidence": [{"analyzer_reference": "h0 qeq h1"}],
            "scope_constraint": {
                "relation": "qeq",
                "high_handle": "h0",
                "low_handle": "h1",
                "source_argument_role": "TOP",
                "operator_type": "CLAUSE_TOP",
                "interpretation": "HANDLE_SCOPE_CONSTRAINT_ONLY",
            },
        })

        result = format_interpretation(data)

        self.assertEqual(result.status, "COMPLETE")
        self.assertEqual(len(result.cbit_inputs), 2)
        scope_entry = next(
            entry for entry in result.accounting
            if entry.object_id == "c1.SCOPE1"
        )
        self.assertEqual(scope_entry.disposition, "PRESERVED_IN_ELR")

    def test_formatting_accounting_tracks_formatted_and_elr_only_records(self):
        result = format_interpretation(base_interpretation())
        entries = result.accounting
        by_id = {entry.object_id: entry for entry in entries if entry.object_id}
        self.assertEqual(by_id["p-chase"].disposition, "FORMATTED")
        self.assertEqual(by_id["a1"].disposition, "FORMATTED")
        self.assertEqual(by_id["a2"].disposition, "FORMATTED")
        self.assertEqual(by_id["m-dog"].disposition, "FORMATTED")
        self.assertEqual(by_id["m-cat"].disposition, "FORMATTED")
        self.assertEqual(by_id["p-the"].disposition, "PRESERVED_IN_ELR")
        self.assertEqual(by_id["c1"].disposition, "PRESERVED_IN_ELR")
        paths = [entry.path for entry in entries]
        self.assertEqual(len(paths), len(set(paths)))

    def test_accounting_covers_schema_records_and_declared_analysis_gaps(self):
        data = base_interpretation()
        data["analysis_coverage"] = [
            {
                "dimension": "DISCOURSE_REFERENCE_RESOLUTION",
                "status": "NOT_PROVIDED",
                "reason": "The analysis path does not resolve discourse antecedents.",
            },
            {
                "dimension": "FULL_QUANTIFIER_SCOPE",
                "status": "PARTIAL",
                "reason": "Only a limited subset is normalized.",
            },
        ]
        data["lexical_items"] = [{
            "lexical_item_id": "lex-dax",
            "surface_form": "dax",
            "source_spans": [{"start": 0, "end": 3, "coordinate_system": "UNICODE_CODE_POINTS"}],
        }]
        data["analyzer_extensions"] = {
            "ACE_ERG_MRS": {
                "handle_constraints": [{"hi": "h0", "relation": "qeq", "lo": "h1"}],
                "predications": [{"predicate_id": "native-p1", "predicate": "_chase_v_1"}],
            }
        }
        data["clauses"][0]["predicates"][0]["components"] = [{
            "component_id": "p-chase.PART1",
            "surface_form": "chase",
            "source_spans": [{"start": 4, "end": 9, "coordinate_system": "UNICODE_CODE_POINTS"}],
        }]
        data["clauses"][0]["ellipsis"] = [{"ellipsis_id": "ell-1", "status": "UNRESOLVED"}]
        data["fragments"] = [{
            "fragment_id": "frag-1",
            "surface_form": "because",
            "source_span": {"start": 0, "end": 7, "coordinate_system": "UNICODE_CODE_POINTS"},
            "predicates": [],
            "entity_mentions": [],
            "features": [],
            "relationships": [],
            "analysis_status": "PARTIAL",
        }]

        result = format_interpretation(data)
        by_path = {entry.path: entry for entry in result.accounting}
        types = {entry.element_type for entry in result.accounting}

        self.assertIn("LEXICAL_ITEM", types)
        self.assertIn("PREDICATE_COMPONENT", types)
        self.assertIn("ELLIPSIS", types)
        self.assertIn("FRAGMENT", types)
        self.assertIn("ANALYZER_EXTENSION", types)
        self.assertIn("ANALYZER_PREDICATION", types)
        self.assertIn("ANALYZER_HANDLE_CONSTRAINT", types)
        self.assertEqual(
            by_path["$.analysis_coverage[0]"].disposition,
            "NOT_PROVIDED_BY_ANALYSIS",
        )
        self.assertEqual(
            by_path["$.analysis_coverage[1]"].disposition,
            "PARTIALLY_AVAILABLE_FROM_ANALYSIS",
        )
        self.assertEqual(result.status, "NEEDS_REVIEW")
        self.assertEqual(result.cbit_inputs, ())
        self.assertEqual(
            by_path["$.fragments[0]"].disposition,
            "UNSUPPORTED",
        )
        self.assertEqual(
            by_path["$.clauses[0].ellipsis[0]"].disposition,
            "UNSUPPORTED",
        )

    def test_document_accounting_includes_source_blocks_and_raw_analysis_references(self):
        document = {
            "document_id": "doc-1",
            "source": {"original_text": "The dog chased the cat.", "language": "en"},
            "paragraphs": [{
                "paragraph_id": "para-1",
                "source_span": {"start": 0, "end": 23, "coordinate_system": "UNICODE_CODE_POINTS"},
                "sentence_ids": ["s1"],
            }],
            "document_blocks": [{
                "block_id": "block-1",
                "block_type": "PARAGRAPH",
                "paragraph_id": "para-1",
            }],
            "sentences": [{
                "sentence_id": "s1",
                "analysis_status": "COMPLETE",
                "interpretations": [base_interpretation()],
            }],
            "document_relationships": [],
            "analyzer_metadata": [{
                "analyzer_id": "ace_erg",
                "outcome": "SUCCEEDED",
                "raw_analysis_reference": {
                    "storage_kind": "EXTERNAL_ID",
                    "reference": "raw-1",
                },
            }],
            "raw_analysis_reference": {
                "storage_kind": "URI",
                "reference": "urn:raw:doc-1",
            },
            "diagnostics": [],
        }

        result = format_document(document)
        kinds = {entry.element_type for entry in result.accounting}

        self.assertIn("SOURCE", kinds)
        self.assertIn("PARAGRAPH", kinds)
        self.assertIn("DOCUMENT_BLOCK", kinds)
        self.assertIn("SENTENCE", kinds)
        self.assertIn("ANALYZER_ATTEMPT", kinds)
        self.assertIn("RAW_ANALYSIS_REFERENCE", kinds)

    def test_formatting_accounting_exposes_unsupported_event_content(self):
        data = base_interpretation()
        data["clauses"][0]["predicates"][0]["features"][1]["value"] = "+"
        result = format_interpretation(data)
        by_id = {entry.object_id: entry for entry in result.accounting if entry.object_id}
        self.assertEqual(by_id["p-chase"].disposition, "UNSUPPORTED")
        self.assertIn("UNSUPPORTED_ASPECT", by_id["p-chase"].issue_codes)
        self.assertEqual(by_id["a1"].disposition, "PRESERVED_IN_ELR")
        self.assertTrue(any(
            entry.element_type == "FEATURE"
            and entry.disposition == "UNSUPPORTED"
            and "UNSUPPORTED_ASPECT" in entry.issue_codes
            for entry in result.accounting
        ))

    def test_formatting_accounting_tolerates_malformed_optional_collections(self):
        data = base_interpretation()
        data["clauses"] = None
        data["entity_mentions"] = None
        result = format_interpretation(data)
        self.assertEqual(result.status, "NEEDS_REVIEW")
        self.assertTrue(result.accounting)
        self.assertEqual(result.accounting[0].element_type, "INTERPRETATION")

    def test_formatting_accounting_marks_explicit_relationships_separately(self):
        data = self._two_event_interpretation()
        data["relationships"] = [{
            "relationship_id": "p-chase.BEFORE",
            "type": {"name": "BEFORE", "namespace": "ELR_LINGUISTIC"},
            "directionality": "DIRECTED",
            "endpoints": {
                "source": {"object_type": "PREDICATE", "object_id": "p-chase"},
                "target": {"object_type": "PREDICATE", "object_id": "p-open"},
            },
            "evidence": [],
        }]
        result = format_interpretation(data)
        by_id = {entry.object_id: entry for entry in result.accounting if entry.object_id}
        self.assertEqual(by_id["p-chase.BEFORE"].disposition, "REPRESENTED_AS_RELATIONSHIP")


    def test_formats_a_reviewed_predicate_dependent_role(self):
        data = base_interpretation()
        data["entity_mentions"].append(mention("m-frisk", "Frisk", "p-frisk"))
        event = data["clauses"][0]["predicates"][0]
        event["predicate"] = "give"
        event["lemma"] = "give"
        event["analyzer_lexical_identity"] = "_give_v_1"
        event["arguments"].append(argument("a3", "RECIPIENT", "m-frisk"))
        data["clauses"][0]["predicates"].append({
            "predicate_id": "p-frisk",
            "lemma": "Frisk",
            "analysis_category": "ENTITY_ANCHOR",
            "analyzer_lexical_identity": "named",
        })
        result = format_interpretation(data)
        self.assertEqual(result.status, "COMPLETE")
        self.assertEqual(result.cbit_inputs[0].extra_role, "RECIPIENT")
        self.assertEqual(result.cbit_inputs[0].extra_value, "FRISK")

    def test_preserves_all_supported_qualifier_slots(self):
        data = base_interpretation()
        event = data["clauses"][0]["predicates"][0]
        event["features"] = []
        event["arguments"].extend([
            {
                "argument_id": "a3",
                "role": {"name": "FREQUENCY", "namespace": "ELR_CORE"},
                "value": {"kind": "LEXICAL_ITEM", "surface_form": "often"},
            },
            {
                "argument_id": "a4",
                "role": {"name": "PREVALENCE", "namespace": "ELR_CORE"},
                "value": {"kind": "LEXICAL_ITEM", "surface_form": "mostly"},
            },
            {
                "argument_id": "a5",
                "role": {"name": "MODIFIER", "namespace": "ELR_CORE"},
                "value": {"kind": "LEXICAL_ITEM", "surface_form": "PAST"},
            },
        ])
        result = format_interpretation(data)
        self.assertEqual(result.status, "COMPLETE")
        value = result.cbit_inputs[0]
        self.assertEqual(value.frequency, FrequencyQualifier.OFTEN)
        self.assertEqual(value.prevalence, PrevalenceQualifier.MOSTLY)
        self.assertEqual(value.modifier, "PAST")

    def test_unresolved_pronoun_abstains(self):
        data = base_interpretation()
        data["entity_mentions"][1]["reference_status"] = "UNRESOLVED"
        result = format_interpretation(data)
        self.assertEqual(result.status, "NEEDS_REVIEW")
        self.assertEqual(result.cbit_inputs, ())
        self.assertIn("UNRESOLVED_ENTITY_REFERENCE", {item.code for item in result.issues})

    def test_raw_analyzer_positions_are_not_guessed_as_semantic_roles(self):
        data = base_interpretation()
        event = data["clauses"][0]["predicates"][0]
        event["arguments"][0]["role"] = {"name": "ARG1", "namespace": "ACE_ERG"}
        event["arguments"][1]["role"] = {"name": "ARG2", "namespace": "ACE_ERG"}
        result = format_interpretation(data)
        self.assertEqual(result.status, "NEEDS_REVIEW")
        self.assertIn("UNMAPPED_ANALYZER_ROLE", {item.code for item in result.issues})
        self.assertIn("REQUIRED_ROLES", {item.code for item in result.issues})

    def test_progressive_aspect_is_not_silently_dropped(self):
        data = base_interpretation()
        data["clauses"][0]["predicates"][0]["features"][1]["value"] = "+"
        result = format_interpretation(data)
        self.assertEqual(result.status, "NEEDS_REVIEW")
        self.assertIn("UNSUPPORTED_ASPECT", {item.code for item in result.issues})

    def test_negation_or_other_unmapped_predicate_prevents_complete_formatting(self):
        data = base_interpretation()
        data["clauses"][0]["predicates"].append({
            "predicate_id": "p-neg",
            "analysis_category": "GRAMMATICAL",
            "analyzer_lexical_identity": "neg",
        })
        result = format_interpretation(data)
        self.assertEqual(result.status, "NEEDS_REVIEW")
        self.assertIn("UNSUPPORTED_PREDICATE", {item.code for item in result.issues})


    def test_indefinite_quantification_is_not_silently_discarded(self):
        data = base_interpretation()
        data["clauses"][0]["predicates"].append({
            "predicate_id": "p-udef",
            "analysis_category": "GRAMMATICAL",
            "analyzer_lexical_identity": "udef_q",
        })
        result = format_interpretation(data)
        self.assertEqual(result.status, "NEEDS_REVIEW")
        self.assertIn("UNSUPPORTED_PREDICATE", {item.code for item in result.issues})

    def test_modality_is_not_misrepresented_as_a_predicate_dependent_role(self):
        data = base_interpretation()
        data["clauses"][0]["predicates"][0]["arguments"].append({
            "argument_id": "a3",
            "role": {"name": "MODALITY", "namespace": "ELR_CORE"},
            "value": {"kind": "LEXICAL_ITEM", "surface_form": "CAN"},
        })
        result = format_interpretation(data)
        self.assertEqual(result.status, "NEEDS_REVIEW")
        self.assertIn("UNSUPPORTED_MODALITY", {item.code for item in result.issues})

    def test_multiple_unrelated_event_frames_format_without_inventing_a_connection(self):
        data = base_interpretation()
        second = copy.deepcopy(data["clauses"][0]["predicates"][0])
        second["predicate_id"] = "p-open"
        second["lemma"] = "open"
        data["clauses"][0]["predicates"].append(second)
        result = format_interpretation(data)
        self.assertEqual(result.status, "COMPLETE")
        self.assertEqual(len(result.cbit_inputs), 2)
        self.assertEqual(result.relationships, ())
        self.assertEqual(result.event_predicate_ids, ("p-chase", "p-open"))


    def _two_event_interpretation(self):
        data = base_interpretation()
        first = data["clauses"][0]["predicates"][0]
        second = copy.deepcopy(first)
        second["predicate_id"] = "p-open"
        second["lemma"] = "open"
        second["surface_form"] = "_open_v_1"
        second["arguments"] = [
            argument("b1", "SUBJECT", "m-dog"),
            argument("b2", "OBJECT", "m-cat"),
        ]
        data["clauses"][0]["predicates"].append(second)
        return data

    def test_formats_multiple_event_frames_and_preserves_explicit_link(self):
        data = self._two_event_interpretation()
        data["clauses"][0]["predicates"].append({
            "predicate_id": "p-because",
            "analysis_category": "OTHER",
            "analyzer_lexical_identity": "_because_x",
        })
        data["relationships"] = [{
            "relationship_id": "p-because.CAUSES",
            "type": {"name": "CAUSES", "namespace": "ELR_LINGUISTIC"},
            "directionality": "DIRECTED",
            "endpoints": {
                "source": {"object_type": "PREDICATE", "object_id": "p-chase"},
                "target": {"object_type": "PREDICATE", "object_id": "p-open"},
            },
            "evidence": [{"analyzer_reference": "_because_x ARG2=e1 ARG1=e2"}],
        }]
        result = format_interpretation(data)
        self.assertEqual(result.status, "COMPLETE")
        self.assertEqual(len(result.cbit_inputs), 2)
        self.assertEqual(
            [value.predicate for value in result.cbit_inputs],
            ["CHASE", "OPEN"],
        )
        self.assertEqual(result.event_predicate_ids, ("p-chase", "p-open"))
        self.assertEqual(len(result.relationships), 1)
        self.assertEqual(result.relationships[0].relationship_type, "CAUSES")
        self.assertIs(
            result.relationships[0].source_record,
            data["relationships"][0],
        )
        self.assertEqual(result.relationships[0].source_predicate_id, "p-chase")
        self.assertEqual(result.relationships[0].target_predicate_id, "p-open")

    def test_multi_event_formatter_rejects_unmapped_relationship_types(self):
        data = self._two_event_interpretation()
        data["relationships"] = [{
            "relationship_id": "scope1",
            "type": {"name": "SCOPE_QEQ", "namespace": "ELR_LINGUISTIC"},
            "directionality": "DIRECTED",
            "endpoints": {
                "source": {"object_type": "CLAUSE", "object_id": "c1"},
                "target": {"object_type": "PREDICATE", "object_id": "p-chase"},
            },
            "evidence": [{"analyzer_reference": "h0 qeq h1"}],
        }]
        result = format_interpretation(data)
        self.assertEqual(result.status, "NEEDS_REVIEW")
        self.assertEqual(result.cbit_inputs, ())
        self.assertIn(
            "INVALID_SCOPE_QEQ_CONSTRAINT",
            {item.code for item in result.issues},
        )

    def test_embedded_event_argument_is_accounted_for_by_explicit_link(self):
        data = self._two_event_interpretation()
        first = data["clauses"][0]["predicates"][0]
        first["arguments"].append({
            "argument_id": "embedded-arg",
            "role": {"name": "ARG2", "namespace": "ACE_ERG"},
            "value": {"kind": "VARIABLE", "value": "h2"},
            "resolution_status": "RESOLVED",
        })
        data["relationships"] = [{
            "relationship_id": "p-chase.EMBEDARG2",
            "type": {"name": "EMBEDDED_EVENT_ARGUMENT", "namespace": "ELR_LINGUISTIC"},
            "directionality": "DIRECTED",
            "endpoints": {
                "source": {"object_type": "PREDICATE", "object_id": "p-chase"},
                "target": {"object_type": "PREDICATE", "object_id": "p-open"},
            },
            "evidence": [{"analyzer_reference": "_say_v_1 ARG2=h2"}],
        }]
        result = format_interpretation(data)
        self.assertEqual(result.status, "COMPLETE")
        self.assertEqual(len(result.cbit_inputs), 2)
        self.assertEqual(result.relationships[0].relationship_type, "EMBEDDED_EVENT_ARGUMENT")


    def _two_clause_interpretation(self):
        data = base_interpretation()
        first_clause = data["clauses"][0]
        first_event = first_clause["predicates"][0]
        second_event = copy.deepcopy(first_event)
        second_event["predicate_id"] = "p-open"
        second_event["lemma"] = "open"
        second_event["surface_form"] = "_open_v_1"
        second_event["arguments"] = [
            argument("b1", "SUBJECT", "m-dog"),
            argument("b2", "OBJECT", "m-cat"),
        ]
        second_clause = copy.deepcopy(first_clause)
        second_clause["clause_id"] = "c2"
        second_clause["predicates"] = [
            second_event,
            *[
                copy.deepcopy(item)
                for item in first_clause["predicates"]
                if item.get("analysis_category") != "EVENT"
            ],
        ]
        data["clauses"] = [first_clause, second_clause]
        return data

    def test_formats_explicit_relationship_across_two_clauses(self):
        data = self._two_clause_interpretation()
        relation = {
            "relationship_id": "p-because.CAUSES",
            "type": {"name": "CAUSES", "namespace": "ELR_LINGUISTIC"},
            "directionality": "DIRECTED",
            "endpoints": {
                "source": {"object_type": "PREDICATE", "object_id": "p-chase"},
                "target": {"object_type": "PREDICATE", "object_id": "p-open"},
            },
            "evidence": [{"analyzer_reference": "explicit cross-clause MRS link"}],
        }
        data["relationships"] = [relation]
        result = format_interpretation(data)
        self.assertEqual(result.status, "COMPLETE")
        self.assertEqual([item.predicate for item in result.cbit_inputs], ["CHASE", "OPEN"])
        self.assertEqual(result.event_predicate_ids, ("p-chase", "p-open"))
        self.assertEqual(result.event_clause_ids, ("c1", "c2"))
        self.assertEqual(len(result.relationships), 1)
        self.assertEqual(result.relationships[0].source_clause_id, "c1")
        self.assertEqual(result.relationships[0].target_clause_id, "c2")
        self.assertIs(result.relationships[0].source_record, relation)
        clause_entries = {
            item.object_id: item for item in result.accounting
            if item.element_type == "CLAUSE"
        }
        self.assertEqual(clause_entries["c1"].disposition, "PRESERVED_IN_ELR")
        self.assertEqual(clause_entries["c2"].disposition, "PRESERVED_IN_ELR")

    def test_multiple_clauses_without_explicit_link_remain_unconnected(self):
        data = self._two_clause_interpretation()
        result = format_interpretation(data)
        self.assertEqual(result.status, "COMPLETE")
        self.assertEqual(result.event_clause_ids, ("c1", "c2"))
        self.assertEqual(result.relationships, ())

    def test_cross_clause_relationship_with_clause_endpoint_is_not_guessed(self):
        data = self._two_clause_interpretation()
        data["relationships"] = [{
            "relationship_id": "clause-cause",
            "type": {"name": "CAUSES", "namespace": "ELR_LINGUISTIC"},
            "directionality": "DIRECTED",
            "endpoints": {
                "source": {"object_type": "CLAUSE", "object_id": "c1"},
                "target": {"object_type": "CLAUSE", "object_id": "c2"},
            },
            "evidence": [{"analyzer_reference": "clause-level cause"}],
        }]
        result = format_interpretation(data)
        self.assertEqual(result.status, "NEEDS_REVIEW")
        self.assertEqual(result.cbit_inputs, ())
        self.assertIn("INVALID_EVENT_RELATIONSHIP_ENDPOINTS", {item.code for item in result.issues})

    def test_clause_without_event_frame_abstains_atomically(self):
        data = self._two_clause_interpretation()
        data["clauses"][1]["predicates"] = [
            item for item in data["clauses"][1]["predicates"]
            if item.get("analysis_category") != "EVENT"
        ]
        result = format_interpretation(data)
        self.assertEqual(result.status, "NEEDS_REVIEW")
        self.assertEqual(result.cbit_inputs, ())
        self.assertIn("CLAUSE_WITHOUT_EVENT", {item.code for item in result.issues})

    def test_relationship_groups_are_not_flattened_into_pairwise_links(self):
        data = self._two_clause_interpretation()
        data["relationship_groups"] = [{
            "group_id": "group-1",
            "type": {"name": "COORDINATION", "namespace": "ELR_LINGUISTIC"},
            "members": ["p-chase", "p-open"],
        }]
        result = format_interpretation(data)
        self.assertEqual(result.status, "NEEDS_REVIEW")
        self.assertEqual(result.cbit_inputs, ())
        self.assertIn("UNSUPPORTED_RELATIONSHIP_GROUPS", {item.code for item in result.issues})

    def test_duplicate_clause_ids_are_rejected(self):
        data = self._two_clause_interpretation()
        data["clauses"][1]["clause_id"] = "c1"
        result = format_interpretation(data)
        self.assertEqual(result.status, "NEEDS_REVIEW")
        self.assertIn("DUPLICATE_CLAUSE_ID", {item.code for item in result.issues})

    def test_malformed_relationship_record_is_not_ignored(self):
        data = self._two_clause_interpretation()
        data["relationships"] = ["not-a-relationship"]
        result = format_interpretation(data)
        self.assertEqual(result.status, "NEEDS_REVIEW")
        self.assertIn("RELATIONSHIP_TYPE", {item.code for item in result.issues})


    def test_single_clause_result_also_exposes_source_clause_id(self):
        result = format_interpretation(base_interpretation())
        self.assertEqual(result.status, "COMPLETE")
        self.assertEqual(result.event_clause_ids, ("c1",))
        clause_entry = next(
            item for item in result.accounting
            if item.element_type == "CLAUSE" and item.object_id == "c1"
        )
        self.assertEqual(clause_entry.disposition, "PRESERVED_IN_ELR")


class ELRDocumentFormatterTests(unittest.TestCase):

    def document(self, sentences):
        return {
            "document_id": "d1",
            "paragraphs": [{"paragraph_id": "para1", "sentence_ids": ["s1"]}],
            "document_blocks": [{
                "block_id": "block1", "block_type": "PARAGRAPH",
                "parent_block_id": None, "order": 0, "paragraph_id": "para1",
            }],
            "sentences": sentences,
            "document_relationships": [],
            "analyzer_metadata": {"analyzer_attempts": [{
                "attempt_id": "attempt1", "analyzer_id": "ace-erg", "outcome": "COMPLETE",
            }]},
        }

    def sentence(self, *, analysis_status="COMPLETE", interpretations=None):
        return {
            "sentence_id": "s1",
            "analysis_status": analysis_status,
            "interpretations": [base_interpretation()] if interpretations is None else interpretations,
        }

    def test_document_formats_sentences_without_merging_them(self):
        first, second = self.sentence(), self.sentence()
        second["sentence_id"] = "s2"
        second["interpretations"][0]["interpretation_id"] = "i2"
        result = format_document(self.document([first, second]))
        self.assertEqual((result.analysis_status, result.formatting_status), ("COMPLETE", "COMPLETE"))
        self.assertEqual([item.sentence_id for item in result.sentences], ["s1", "s2"])
        self.assertEqual(len(result.sentences[0].interpretations), 1)
        self.assertEqual(len(result.sentences[1].interpretations), 1)

    def test_analyzer_failure_is_separate_from_formatter_limitation(self):
        failed = self.sentence(analysis_status="FAILED", interpretations=[])
        result = format_document(self.document([failed]))
        self.assertEqual(result.analysis_status, "FAILED")
        self.assertEqual(result.formatting_status, "UNREPRESENTABLE")
        self.assertEqual(result.sentences[0].analysis_status, "FAILED")
        self.assertEqual(result.sentences[0].formatting_status, "UNREPRESENTABLE")
        self.assertIn("NO_INTERPRETATIONS", {
            issue.code for item in result.sentences[0].interpretations for issue in item.issues
        })

    def test_partial_analysis_can_still_have_complete_formatting(self):
        result = format_document(self.document([self.sentence(analysis_status="PARTIAL")]))
        self.assertEqual(result.analysis_status, "PARTIAL")
        self.assertEqual(result.formatting_status, "COMPLETE")

    def test_document_relationships_are_preserved_and_reported_as_unsupported(self):
        document = self.document([self.sentence()])
        relation = {
            "relationship_id": "cross-sentence-1",
            "type": {"name": "CAUSES", "namespace": "ELR_LINGUISTIC"},
            "directionality": "DIRECTED",
            "endpoints": {
                "source": {"object_type": "PREDICATE", "object_id": "p-chase"},
                "target": {"object_type": "PREDICATE", "object_id": "p-open"},
            },
            "evidence": [{"analyzer_reference": "explicit discourse link"}],
        }
        document["document_relationships"] = [relation]
        result = format_document(document)
        self.assertEqual(result.formatting_status, "PARTIAL")
        self.assertIs(result.document_relationships[0], relation)
        entry = next(item for item in result.accounting if item.object_id == "cross-sentence-1")
        self.assertEqual(entry.disposition, "UNSUPPORTED")
        self.assertIn("UNSUPPORTED_DOCUMENT_RELATIONSHIP", entry.issue_codes)

    def test_document_level_organization_and_analyzer_attempts_are_accounted(self):
        result = format_document(self.document([self.sentence()]))
        by_id = {item.object_id: item for item in result.accounting if item.object_id}
        self.assertEqual(by_id["para1"].disposition, "PRESERVED_IN_ELR")
        self.assertEqual(by_id["block1"].disposition, "PRESERVED_IN_ELR")
        self.assertEqual(by_id["s1"].disposition, "PRESERVED_IN_ELR")
        self.assertEqual(by_id["attempt1"].element_type, "ANALYZER_ATTEMPT")

    def test_malformed_sentence_does_not_abort_other_sentences(self):
        good, second = self.sentence(), self.sentence()
        second["sentence_id"] = "s2"
        result = format_document(self.document([good, "not-an-object", second]))
        self.assertEqual(len(result.sentences), 3)
        self.assertEqual(result.sentences[0].formatting_status, "COMPLETE")
        self.assertEqual(result.sentences[1].formatting_status, "UNREPRESENTABLE")
        self.assertEqual(result.sentences[2].formatting_status, "COMPLETE")
        self.assertEqual(result.formatting_status, "PARTIAL")
        self.assertIn("SENTENCE_TYPE", {issue.code for issue in result.issues})

    def test_malformed_document_relationship_is_not_silently_dropped(self):
        document = self.document([self.sentence()])
        document["document_relationships"] = ["bad-record"]
        result = format_document(document)
        self.assertEqual(result.document_relationships, ("bad-record",))
        entry = next(item for item in result.accounting if item.element_type == "DOCUMENT_RELATIONSHIP")
        self.assertEqual(entry.disposition, "UNRESOLVED")
        self.assertIn("DOCUMENT_RELATIONSHIP_TYPE", entry.issue_codes)

    def test_malformed_analysis_status_is_reported_as_unknown(self):
        sentence = self.sentence()
        sentence["analysis_status"] = ["not", "a", "status"]
        result = format_document(self.document([sentence]))
        self.assertEqual(result.sentences[0].analysis_status, "UNKNOWN")
        self.assertEqual(result.analysis_status, "PARTIAL")
        self.assertEqual(result.formatting_status, "COMPLETE")


    def test_positive_progressive_and_perfect_aspect_are_preserved_but_not_flattened(self):
        for feature_name in ("PROG", "PERF"):
            with self.subTest(feature_name=feature_name):
                data = base_interpretation()
                event = data["clauses"][0]["predicates"][0]
                event["features"].append({
                    "name": feature_name,
                    "value_type": "STRING",
                    "value": "+",
                    "value_status": "KNOWN",
                    "owner": {"object_type": "PREDICATE", "object_id": "p-chase"},
                })
                result = format_interpretation(data)
                self.assertEqual(result.status, "NEEDS_REVIEW")
                self.assertEqual(result.cbit_inputs, ())
                self.assertIn("UNSUPPORTED_ASPECT", {issue.code for issue in result.issues})


    def test_quantifier_binding_is_included_in_information_accounting(self):
        data = base_interpretation()
        data["quantifier_bindings"] = [{
            "binding_id": "c1.QB1",
            "quantifier_predicate_id": "p-the",
            "bound_variable": "x1",
            "bound_predicate_ids": ["p-dog"],
            "quantifier_lexical_identity": "_the_q",
            "restriction_handle": "h1",
            "body_handle": "h2",
            "binding_status": "IDENTIFIED",
            "provenance": [],
        }]
        result = format_interpretation(data)
        entry = next(
            item for item in result.accounting
            if item.element_type == "QUANTIFIER_BINDING"
        )
        self.assertEqual(entry.object_id, "c1.QB1")
        self.assertEqual(entry.disposition, "PRESERVED_IN_ELR")
        self.assertIn("complete scope reading", entry.reason)


    def test_quantifier_qeq_constraints_are_preserved_without_resolving_scope(self):
        data = base_interpretation()
        data["relationships"] = [{
            "relationship_id": "c1.QSCOPE1",
            "type": {"name": "SCOPE_QEQ", "namespace": "ELR_LINGUISTIC"},
            "directionality": "DIRECTED",
            "endpoints": {
                "source": {"object_type": "PREDICATE", "object_id": "p-the"},
                "target": {"object_type": "PREDICATE", "object_id": "p-dog"},
            },
            "evidence": [{"analyzer_reference": "h10 qeq h2"}],
            "extraction_status": "IDENTIFIED",
            "scope_constraint": {
                "relation": "qeq",
                "high_handle": "h10",
                "low_handle": "h2",
                "source_argument_role": "RSTR",
                "operator_type": "QUANTIFIER",
                "interpretation": "QUANTIFIER_HANDLE_CONSTRAINT_ONLY",
            },
        }]

        result = format_interpretation(data)

        self.assertEqual(result.status, "COMPLETE")
        self.assertEqual(len(result.cbit_inputs), 1)
        scope_entry = next(
            entry for entry in result.accounting
            if entry.object_id == "c1.QSCOPE1"
        )
        self.assertEqual(scope_entry.disposition, "PRESERVED_IN_ELR")


if __name__ == "__main__":
    unittest.main()
