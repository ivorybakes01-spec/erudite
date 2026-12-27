"""Exploration of proposition-level dimensions that sit beyond CBit slots.

These tests distinguish statement content (polarity, scope, quantification,
context, typed data) from evidence attached to that statement. They do not
claim that the current CBit tuple parser or rule engine implements quantified
logic.
"""

from __future__ import annotations

import unittest

from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceStance,
    Polarity,
    PropositionAssessment,
    Quantification,
    Scope,
)
from eru.knowledge.core.structured_data import StructuredData


class CBitSemanticDimensionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.interface = DeveloperInterface()
        self.core = self.interface.workspace.reasoner.core
        self.reasoner = self.interface.workspace.reasoner
        self.subject = self.reasoner.entity("DOG")
        self.obj = self.reasoner.entity("ANIMAL")

    def proposition(
        self,
        *,
        polarity: Polarity = Polarity.POSITIVE,
        scope: Scope = Scope.INDIVIDUAL,
        quantification: Quantification = Quantification.NONE,
        context: str | None = None,
        data: StructuredData | None = None,
        predicate: str = "IS_A",
    ):
        return self.core.create_proposition(
            predicate,
            (
                Argument("SUBJECT", self.subject.id),
                Argument("OBJECT", self.obj.id),
            ),
            polarity=polarity,
            scope=scope,
            quantification=quantification,
            context=context,
            data=data,
        )

    def test_argument_order_does_not_change_role_labeled_proposition_identity(self) -> None:
        first = self.core.create_proposition(
            "IS_A",
            (
                Argument("SUBJECT", self.subject.id),
                Argument("OBJECT", self.obj.id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        second = self.core.create_proposition(
            "IS_A",
            (
                Argument("OBJECT", self.obj.id),
                Argument("SUBJECT", self.subject.id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        self.assertEqual(first.id, second.id)

    def test_argument_role_is_semantically_significant(self) -> None:
        normal = self.proposition()
        swapped = self.core.create_proposition(
            "IS_A",
            (
                Argument("SUBJECT", self.obj.id),
                Argument("OBJECT", self.subject.id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        self.assertNotEqual(normal.id, swapped.id)

    def test_polarity_is_part_of_statement_identity(self) -> None:
        positive = self.proposition(polarity=Polarity.POSITIVE)
        negative = self.proposition(polarity=Polarity.NEGATIVE)
        self.assertNotEqual(positive.id, negative.id)

    def test_scope_is_part_of_statement_identity(self) -> None:
        individual = self.proposition(scope=Scope.INDIVIDUAL)
        kind = self.proposition(scope=Scope.KIND)
        unresolved = self.proposition(scope=Scope.UNRESOLVED)
        self.assertEqual(len({individual.id, kind.id, unresolved.id}), 3)

    def test_each_quantification_value_has_distinct_statement_identity(self) -> None:
        propositions = {
            value: self.proposition(quantification=value)
            for value in Quantification
        }
        self.assertEqual(len({item.id for item in propositions.values()}), len(Quantification))

    def test_context_is_part_of_statement_identity(self) -> None:
        real = self.proposition(context="real-world")
        story = self.proposition(context="story")
        unspecified = self.proposition(context=None)
        self.assertEqual(len({real.id, story.id, unspecified.id}), 3)

    def test_typed_data_is_part_of_statement_identity(self) -> None:
        one = self.proposition(data=StructuredData("NUMBER", "1"))
        two = self.proposition(data=StructuredData("NUMBER", "2"))
        no_data = self.proposition()
        self.assertEqual(len({one.id, two.id, no_data.id}), 3)

    def test_predicate_is_part_of_statement_identity(self) -> None:
        is_a = self.proposition(predicate="IS_A")
        resembles = self.proposition(predicate="RESEMBLES")
        self.assertNotEqual(is_a.id, resembles.id)

    def test_evidence_occurrences_do_not_create_new_statement_identity(self) -> None:
        first = self.proposition()
        second = self.proposition()
        self.assertEqual(first.id, second.id)
        self.interface.add_evidence(
            first.id, EvidenceStance.SUPPORTS, "source-one", 0.8
        )
        self.interface.add_evidence(
            second.id, EvidenceStance.SUPPORTS, "source-two", 0.6
        )
        self.assertEqual(len(self.core.evidence_for(first.id)), 2)

    def test_supporting_evidence_for_negative_statement_does_not_make_it_positive(self) -> None:
        negative = self.proposition(polarity=Polarity.NEGATIVE)
        self.interface.add_evidence(
            negative.id, EvidenceStance.SUPPORTS, "negative-claim-source", 1.0
        )
        stored = self.core.get_proposition(negative.id)
        self.assertIsNotNone(stored)
        self.assertIs(stored.polarity, Polarity.NEGATIVE)
        self.assertIs(
            self.core.assessment_for(negative.id),
            PropositionAssessment.SUPPORTED,
        )

    def test_challenging_evidence_is_not_a_negative_statement(self) -> None:
        positive = self.proposition(polarity=Polarity.POSITIVE)
        self.interface.add_evidence(
            positive.id, EvidenceStance.CHALLENGES, "counter-source", 1.0
        )
        stored = self.core.get_proposition(positive.id)
        self.assertIsNotNone(stored)
        self.assertIs(stored.polarity, Polarity.POSITIVE)
        self.assertIs(
            self.core.assessment_for(positive.id),
            PropositionAssessment.CHALLENGED,
        )

    def test_same_statement_can_have_both_supporting_and_challenging_evidence(self) -> None:
        statement = self.proposition()
        self.interface.add_evidence(
            statement.id, EvidenceStance.SUPPORTS, "source-for", 1.0
        )
        self.interface.add_evidence(
            statement.id, EvidenceStance.CHALLENGES, "source-against", 1.0
        )
        self.assertIs(
            self.core.assessment_for(statement.id),
            PropositionAssessment.CONFLICTING,
        )
        self.assertIs(
            self.core.get_proposition(statement.id).polarity,
            Polarity.POSITIVE,
        )

    def test_unresolved_polarity_is_not_silently_normalized(self) -> None:
        unresolved = self.proposition(polarity=Polarity.UNRESOLVED)
        positive = self.proposition(polarity=Polarity.POSITIVE)
        self.assertNotEqual(unresolved.id, positive.id)
        self.assertIs(unresolved.polarity, Polarity.UNRESOLVED)

    def test_unresolved_scope_is_not_treated_as_individual_scope(self) -> None:
        unresolved = self.proposition(scope=Scope.UNRESOLVED)
        individual = self.proposition(scope=Scope.INDIVIDUAL)
        self.assertNotEqual(unresolved.id, individual.id)

    def test_unresolved_quantification_is_not_treated_as_no_quantification(self) -> None:
        unresolved = self.proposition(quantification=Quantification.UNRESOLVED)
        none = self.proposition(quantification=Quantification.NONE)
        self.assertNotEqual(unresolved.id, none.id)


if __name__ == "__main__":
    unittest.main()
