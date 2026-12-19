"""End-to-end semantic answer generation over existing proof machinery."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.retrieval.cold_hot_query import ColdHotProofQuery, SUPPORTED
from eru.runtime.discourse import InformationNeed
from eru.runtime.generation import generate
from eru.knowledge.stores.knowledge_store import PersistentKnowledgeStore
from eru.semantics.semantic import SemanticStatus, proposition_from_triple


class SemanticAnswerTests(unittest.TestCase):
    def test_inferred_proof_becomes_self_generated_sentence(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with PersistentKnowledgeStore(Path(directory) / "knowledge.sqlite") as store:
                from eru.language.parser import Triple

                store.add_all([
                    Triple("DOG", "IS_A", "ANIMAL"),
                    Triple("ANIMAL", "CAN", "BREATHE"),
                ])
                answer = ColdHotProofQuery(store).answer(
                    InformationNeed("DOG", "CAN", "BREATHE")
                )
                self.assertEqual(answer.state, SUPPORTED)
                inferred = proposition_from_triple(
                    answer.proofs[0].conclusion,
                    status=SemanticStatus.INFERRED,
                )
                generated = generate(inferred)
                self.assertEqual(generated.text, "The dog can breathe.")
                self.assertEqual(generated.status.value, "INFERRED")


if __name__ == "__main__":
    unittest.main()
