from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eru.dev.interface import CBitInput, DeveloperInterface
from eru.knowledge.core.hypotheses import HypothesisStatus


class HypothesisPersistenceTests(unittest.TestCase):
    def test_evidence_adjudication_and_revision_survive_file_restart(self) -> None:
        dev = DeveloperInterface()
        fact, evidence = dev.assert_cbit(
            CBitInput("NORI", "GLORP", "CRATE"), source="field-note:17"
        )
        old = dev.hypothesize(
            "PREDICATE", "GLORP", "means transports", context="warehouse"
        )
        dev.attach_hypothesis_evidence(old.id, str(evidence.id), supports=True)
        replacement = dev.hypothesize(
            "PREDICATE", "GLORP", "means stores temporarily", context="warehouse"
        )
        dev.supersede_hypothesis(
            old.id, replacement.id, reason="later observations distinguish storage from transport"
        )
        rejected = dev.hypothesize(
            "PREDICATE", "GLORP", "means destroys", context="warehouse"
        )
        dev.attach_hypothesis_evidence(rejected.id, str(evidence.id), supports=False)
        dev.adjudicate_hypothesis(
            rejected.id, HypothesisStatus.REJECTED,
            reason="the observed object remains intact after the event",
        )

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "knowledge" / "developer-state.json"
            dev.save(path)
            restored = DeveloperInterface.load(path)

        restored_old = restored.workspace.hypotheses.get(old.id)
        restored_new = restored.workspace.hypotheses.get(replacement.id)
        restored_rejected = restored.workspace.hypotheses.get(rejected.id)
        self.assertEqual(restored_old.status, HypothesisStatus.SUPERSEDED)
        self.assertEqual(restored_old.superseded_by, replacement.id)
        self.assertEqual(len(restored_old.history), 2)
        self.assertEqual(restored_old.evidence[0].evidence_id, str(evidence.id))
        self.assertEqual(restored_new.status, HypothesisStatus.CANDIDATE)
        self.assertEqual(restored_rejected.status, HypothesisStatus.REJECTED)
        self.assertEqual(len(restored_rejected.history), 2)
        self.assertEqual(restored.inspect(fact.id).evidence[0].source, "field-note:17")

    def test_supersession_cannot_cross_target_or_context(self) -> None:
        dev = DeveloperInterface()
        original = dev.hypothesize("PREDICATE", "GLORP", "means carries", context="lab")
        different = dev.hypothesize("PREDICATE", "GLORP", "means carries", context="home")
        with self.assertRaisesRegex(ValueError, "same target and context"):
            dev.supersede_hypothesis(original.id, different.id, reason="changed context")


if __name__ == "__main__":
    unittest.main()
