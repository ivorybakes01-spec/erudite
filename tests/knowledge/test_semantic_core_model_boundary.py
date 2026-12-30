from __future__ import annotations

import unittest

from eru.knowledge.core import semantic_core as public_core
from eru.knowledge.core import semantic_core_models as models


class SemanticCoreModelBoundaryTests(unittest.TestCase):
    def test_value_types_remain_available_from_legacy_module(self) -> None:
        names = (
            "Concept",
            "Proposition",
            "CBit",
            "Evidence",
            "Derivation",
            "Event",
            "PromotionPolicy",
            "ContradictionPolicy",
            "ApprovalScenario",
            "QuantityMeasurement",
            "SpatialPosition",
        )
        for name in names:
            with self.subTest(name=name):
                self.assertIs(getattr(public_core, name), getattr(models, name))

    def test_identifier_and_compatibility_aliases_are_preserved(self) -> None:
        for name in (
            "ConceptId",
            "PropositionId",
            "EvidenceId",
            "ReferentId",
            "SemanticConcept",
            "Triple",
            "AuthorityPolicy",
        ):
            with self.subTest(name=name):
                self.assertIs(getattr(public_core, name), getattr(models, name))

    def test_registry_remains_in_semantic_core_module(self) -> None:
        self.assertEqual(public_core.SemanticCore.__module__, "eru.knowledge.core.semantic_core")


if __name__ == "__main__":
    unittest.main()
