from __future__ import annotations

import unittest

from eru.knowledge.core.semantic_core import (
    Argument,
    CBit,
    CBitComponentKind,
    CBitSize,
    EvidenceStance,
    FrequencyQualifier,
    Polarity,
    PrevalenceQualifier,
    PropositionId,
    Quantification,
    Scope,
)
from eru.knowledge.core.triple_reasoner import TripleInspection, TripleReasoner
from eru.knowledge.core.triple_rules import TriplePattern, TripleRuleEngine, Variable


class CBitArchitectureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.reasoner = TripleReasoner()
        self.alice = self.reasoner.entity("ALICE")
        self.book = self.reasoner.entity("BOOK_SPECIFIC")
        self.canvas = self.reasoner.entity("CANVAS_SPECIFIC")
        self.blue = self.reasoner.entity("BLUE")
        self.carol = self.reasoner.entity("CAROL")
        self.past = self.reasoner.entity("PAST")
        self.reasoner.register_predicate_definition(
            "PAINT", fourth_component_role="RESULT_COLOR"
        )
        self.reasoner.register_predicate_definition(
            "BORROW", fourth_component_role="SOURCE"
        )

    def test_authoritative_triple_quad_and_penta_fixtures(self) -> None:
        cases = (
            (
                "A",
                self.reasoner.create_cbit(self.alice, "BORROW", self.book),
                CBitSize.TRIPLE,
                ("SUBJECT", "PREDICATE", "OBJECT"),
            ),
            (
                "B",
                self.reasoner.create_cbit(
                    self.alice, "BORROW", self.book, modifier=self.past
                ),
                CBitSize.QUAD,
                ("SUBJECT", "PREDICATE", "OBJECT", "MODIFIER"),
            ),
            (
                "C",
                self.reasoner.create_cbit(
                    self.alice, "PAINT", self.canvas, fourth_component=self.blue
                ),
                CBitSize.QUAD,
                ("SUBJECT", "PREDICATE", "OBJECT", "RESULT_COLOR"),
            ),
            (
                "D",
                self.reasoner.create_cbit(
                    self.alice,
                    "PAINT",
                    self.canvas,
                    fourth_component=self.blue,
                    modifier=self.past,
                ),
                CBitSize.PENTA,
                ("SUBJECT", "PREDICATE", "OBJECT", "RESULT_COLOR", "MODIFIER"),
            ),
            (
                "E",
                self.reasoner.create_cbit(
                    self.alice,
                    "BORROW",
                    self.book,
                    fourth_component=self.carol,
                    modifier=self.past,
                ),
                CBitSize.PENTA,
                ("SUBJECT", "PREDICATE", "OBJECT", "SOURCE", "MODIFIER"),
            ),
        )
        for label, cbit, size, roles in cases:
            with self.subTest(fixture=label):
                self.assertEqual(cbit.size, size)
                self.assertEqual(
                    tuple(component.role for component in cbit.components), roles
                )
                self.assertEqual(
                    tuple(component.kind for component in cbit.components[:3]),
                    (
                        CBitComponentKind.ENTITY,
                        CBitComponentKind.PREDICATE,
                        CBitComponentKind.ENTITY,
                    ),
                )
                self.assertIs(
                    self.reasoner.core.get_proposition(cbit.id), cbit.proposition
                )

    def test_unregistered_fourth_role_is_retained_as_ambiguous(self) -> None:
        cbit = self.reasoner.create_cbit(
            self.alice,
            "UNKNOWN_PREDICATE",
            self.book,
            fourth_component=self.blue,
        )

        self.assertEqual(cbit.size, CBitSize.QUAD)
        self.assertEqual(cbit.fourth_component.role, "PREDICATE_DEPENDENT")
        self.assertTrue(cbit.fourth_role_ambiguous)

    def test_one_optional_component_is_a_quad_without_padding(self) -> None:
        modifier_quad = self.reasoner.create_cbit(
            self.alice, "BORROW", self.book, modifier=self.past
        )
        semantic_quad = self.reasoner.create_cbit(
            self.alice, "PAINT", self.canvas, fourth_component=self.blue
        )

        self.assertEqual(modifier_quad.size, CBitSize.QUAD)
        self.assertIsNone(modifier_quad.fourth_component)
        self.assertEqual(len(modifier_quad.components), 4)
        self.assertEqual(semantic_quad.size, CBitSize.QUAD)
        self.assertIsNone(semantic_quad.modifier)
        self.assertEqual(len(semantic_quad.components), 4)

    def test_tense_frequency_and_prevalence_are_independent_components(self) -> None:
        cbit = self.reasoner.create_cbit(
            self.alice,
            "PAINT",
            self.canvas,
            fourth_component=self.blue,
            modifier=self.past,
            frequency=self.reasoner.entity(FrequencyQualifier.SOMETIMES.value),
            prevalence=self.reasoner.entity(PrevalenceQualifier.MOSTLY.value),
        )

        self.assertEqual(cbit.size, CBitSize.HEPTA)
        self.assertEqual(
            tuple(component.role for component in cbit.components),
            (
                "SUBJECT",
                "PREDICATE",
                "OBJECT",
                "RESULT_COLOR",
                "MODIFIER",
                "FREQUENCY",
                "PREVALENCE",
            ),
        )
        self.assertIs(cbit.frequency.kind, CBitComponentKind.FREQUENCY)
        self.assertIs(cbit.prevalence.kind, CBitComponentKind.PREVALENCE)

    def test_malformed_component_counts_and_roles_are_rejected(self) -> None:
        core = self.reasoner.core
        fewer = core.create_proposition(
            "BROKEN",
            (Argument("SUBJECT", self.alice.id),),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        with self.assertRaises(ValueError):
            CBit(fewer)

        more = core.create_proposition(
            "BROKEN",
            (
                Argument("SUBJECT", self.alice.id),
                Argument("OBJECT", self.book.id),
                Argument("SOURCE", self.carol.id),
                Argument("RESULT", self.blue.id),
                Argument("MODIFIER", self.past.id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        with self.assertRaises(ValueError):
            CBit(more)
        with self.assertRaises(ValueError):
            self.reasoner.create_cbit(
                self.alice,
                "PAINT",
                self.canvas,
                fourth_component=self.blue,
                fourth_role="OBJECT",
            )

    def test_component_and_whole_cbit_references_preserve_one_event(self) -> None:
        cbit = self.reasoner.create_cbit(
            self.alice,
            "BORROW",
            self.book,
            fourth_component=self.carol,
            modifier=self.past,
        )
        belief = self.reasoner.create_triple(self.alice, "BELIEVES", cbit)

        self.assertEqual(belief.object, cbit.id)
        self.assertIsInstance(self.reasoner.inspect(belief.id).object, TripleInspection)
        self.assertEqual(
            tuple(component.role for component in self.reasoner.inspect(cbit.id).components),
            ("SUBJECT", "PREDICATE", "OBJECT", "SOURCE", "MODIFIER"),
        )
        self.assertEqual(
            self.reasoner.query_cbits(component=self.carol.id, role="SOURCE"),
            (cbit,),
        )
        self.assertEqual(
            {
                connection.other_role
                for connection in self.reasoner.connections(self.carol.id)
                if connection.triple_id == cbit.id
            },
            {"SUBJECT", "OBJECT", "MODIFIER"},
        )

    def test_reasoning_and_snapshot_round_trip_keep_penta_coherent(self) -> None:
        cbit = self.reasoner.create_cbit(
            self.alice,
            "BORROW",
            self.book,
            fourth_component=self.carol,
            modifier=self.past,
        )
        self.reasoner.add_evidence(
            cbit.id, EvidenceStance.SUPPORTS, "fixture", 1.0
        )
        snapshot = self.reasoner.to_dict()
        restored = TripleReasoner.from_dict(snapshot)
        matches = restored.query_cbits(
            predicate="BORROW",
            component=self.carol.id,
            role="SOURCE",
            size=CBitSize.PENTA,
            supported_only=True,
        )

        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].id, cbit.id)
        self.assertEqual(len(restored.core.propositions()), 1)
        self.assertEqual(
            restored.predicate_definition("BORROW").fourth_component_role,
            "SOURCE",
        )
        self.assertEqual(restored.to_dict(), snapshot)

    def test_triple_rules_do_not_fragment_penta_into_triple_premises(self) -> None:
        self.reasoner.create_cbit(
            self.alice,
            "BORROW",
            self.book,
            fourth_component=self.carol,
            modifier=self.past,
        )
        matches = TripleRuleEngine(self.reasoner).match(
            TriplePattern(Variable("person"), "BORROW", Variable("item"))
        )

        self.assertEqual(matches, ())

    def test_triple_rules_do_not_drop_frequency_qualifiers(self) -> None:
        self.reasoner.create_cbit(
            self.alice,
            "BARK",
            self.book,
            frequency=self.reasoner.entity(FrequencyQualifier.SOMETIMES.value),
        )
        matches = TripleRuleEngine(self.reasoner).match(
            TriplePattern(Variable("person"), "BARK", Variable("sound"))
        )

        self.assertEqual(matches, ())

    def test_existing_triples_keep_their_ids_and_triple_behavior(self) -> None:
        triple = self.reasoner.create_triple(self.alice, "BORROW", self.book)
        cbit = self.reasoner.core.get_cbit(triple.id)

        self.assertEqual(triple.id, cbit.id)
        self.assertEqual(cbit.size, CBitSize.TRIPLE)
        self.assertEqual(cbit.subject, triple.subject)
        self.assertEqual(cbit.object, triple.object)
        self.assertEqual(
            self.reasoner.core.get_triple(PropositionId(str(triple.id))).id,
            triple.id,
        )


if __name__ == "__main__":
    unittest.main()
