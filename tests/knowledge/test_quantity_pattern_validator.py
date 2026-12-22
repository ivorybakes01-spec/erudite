from __future__ import annotations

import unittest

from eru.knowledge.core.hypotheses import HypothesisRegistry
from eru.knowledge.core.quantity_pattern_discoverer import (
    QuantityChangeDirection,
    QuantityPatternDiscoverer,
)
from eru.knowledge.core.quantity_pattern_validator import (
    QuantityPatternValidator,
    QuantityValidationStatus,
)
from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceStance,
    Polarity,
    Quantification,
    Scope,
    SemanticCore,
)


class QuantityPatternValidatorTests(unittest.TestCase):
    def setUp(self):
        self.core = SemanticCore()
        self.hypotheses = HypothesisRegistry()
        self.owner = self.core.create_concept(label="person")
        self.items = self.core.create_concept(label="objects")
        self.before = self._state(3, "initial measurement")

    def _state(self, value, source):
        proposition = self.core.create_proposition(
            "HAS_QUANTITY",
            (
                Argument("SUBJECT", self.owner.id),
                Argument("OBJECT", self.items.id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        evidence = self.core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS, source, 1.0
        )
        self.core.record_quantity_measurement(
            proposition.id, evidence.id, value, "ITEMS"
        )
        return self.core.record_quantity_state(
            self.owner.id, self.items.id, proposition.id, evidence.id
        )

    def _record(self, after_value, *, action="SHIFT"):
        after = self._state(
            after_value, f"after-{len(self.core.quantity_states())}"
        )
        event = self.core.create_event(
            action,
            (
                Argument("AGENT", self.owner.id),
                Argument("ITEM_KIND", self.items.id),
            ),
        )
        occurred = self.core.create_proposition(
            "OCCURRED",
            (Argument("EVENT", event.id),),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        evidence = self.core.create_evidence(
            occurred.id,
            EvidenceStance.SUPPORTS,
            f"occurrence-{len(self.core.quantity_change_observations())}",
            1.0,
        )
        observation = self.core.record_quantity_change_observation(
            before_state=self.before,
            after_state=after,
            event_id=event.id,
            occurrence_proposition_id=occurred.id,
            occurrence_evidence_id=evidence.id,
        )
        return observation, evidence, event, occurred

    def _candidate(self):
        first, _, _, _ = self._record(5)
        second, _, _, _ = self._record(8)
        discovery = QuantityPatternDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        ).discover()
        hypothesis = discovery.groups[0].hypotheses[0]
        return hypothesis, (first, second)

    def _duplicate_observation(self, original, evidence, event, occurred, after_value):
        after = self._state(
            after_value, f"duplicate-after-{len(self.core.quantity_states())}"
        )
        return self.core.record_quantity_change_observation(
            before_state=self.before,
            after_state=after,
            event_id=event.id,
            occurrence_proposition_id=occurred.id,
            occurrence_evidence_id=evidence.id,
        )

    def test_validates_against_new_examples_and_reports_mismatches(self):
        hypothesis, _ = self._candidate()
        matching, _, _, _ = self._record(6)
        mismatch, _, _, _ = self._record(1)

        result = QuantityPatternValidator(self.core, self.hypotheses).validate(
            hypothesis.id, (matching.id, mismatch.id)
        )

        self.assertEqual(result.expected_direction, QuantityChangeDirection.INCREASE)
        self.assertEqual(result.independent_validation_count, 2)
        self.assertEqual(result.match_count, 1)
        self.assertEqual(result.mismatch_count, 1)
        self.assertEqual(result.ambiguous_count, 0)
        self.assertEqual(
            {case.status for case in result.cases},
            {QuantityValidationStatus.MATCH, QuantityValidationStatus.MISMATCH},
        )

    def test_discovery_evidence_is_excluded_from_validation(self):
        hypothesis, discovery_observations = self._candidate()
        new_observation, _, _, _ = self._record(6)

        result = QuantityPatternValidator(self.core, self.hypotheses).validate(
            hypothesis.id,
            (discovery_observations[0].id, new_observation.id),
        )

        self.assertEqual(result.independent_validation_count, 1)
        self.assertEqual(result.match_count, 1)
        self.assertEqual(len(result.excluded_observations), 1)
        self.assertIn("overlaps", result.excluded_observations[0].reason)

    def test_new_evidence_attached_by_later_discovery_is_not_validation(self):
        hypothesis, _ = self._candidate()
        later_observation, _, _, _ = self._record(6)

        QuantityPatternDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        ).discover()

        result = QuantityPatternValidator(self.core, self.hypotheses).validate(
            hypothesis.id, (later_observation.id,)
        )

        self.assertEqual(result.independent_validation_count, 0)
        self.assertEqual(len(result.excluded_observations), 1)
        self.assertIn("overlaps", result.excluded_observations[0].reason)

    def test_nonmatching_signature_is_excluded(self):
        hypothesis, _ = self._candidate()
        different_action, _, _, _ = self._record(6, action="TRANSFER")

        result = QuantityPatternValidator(self.core, self.hypotheses).validate(
            hypothesis.id, (different_action.id,)
        )

        self.assertEqual(result.cases, ())
        self.assertEqual(len(result.excluded_observations), 1)
        self.assertIn("signature and scope", result.excluded_observations[0].reason)

    def test_repeated_observation_of_one_occurrence_counts_once(self):
        hypothesis, _ = self._candidate()
        original, evidence, event, occurred = self._record(6)
        duplicate = self._duplicate_observation(
            original, evidence, event, occurred, 7
        )

        result = QuantityPatternValidator(self.core, self.hypotheses).validate(
            hypothesis.id, (original.id, duplicate.id)
        )

        self.assertEqual(result.independent_validation_count, 1)
        self.assertEqual(result.match_count, 1)
        self.assertEqual(len(result.cases[0].observation_ids), 2)

    def test_conflicting_directions_for_one_occurrence_are_ambiguous(self):
        hypothesis, _ = self._candidate()
        original, evidence, event, occurred = self._record(6)
        conflicting = self._duplicate_observation(
            original, evidence, event, occurred, 1
        )

        result = QuantityPatternValidator(self.core, self.hypotheses).validate(
            hypothesis.id, (original.id, conflicting.id)
        )

        self.assertEqual(result.independent_validation_count, 1)
        self.assertEqual(result.ambiguous_count, 1)
        self.assertEqual(result.match_count, 0)
        self.assertIsNone(result.cases[0].observed_direction)

    def test_duplicate_requested_observation_ids_are_rejected(self):
        hypothesis, _ = self._candidate()
        observation, _, _, _ = self._record(6)

        with self.assertRaisesRegex(ValueError, "must be unique"):
            QuantityPatternValidator(self.core, self.hypotheses).validate(
                hypothesis.id, (observation.id, observation.id)
            )

    def test_single_discovery_example_cannot_be_validated_as_a_pattern(self):
        hypothesis, _ = self._candidate()
        one_example = self.hypotheses.propose(
            hypothesis.target_kind,
            hypothesis.target_id,
            hypothesis.interpretation,
            context=hypothesis.context,
        )
        self.hypotheses.attach_evidence(
            one_example.id, hypothesis.evidence[0].evidence_id, supports=True
        )
        observation, _, _, _ = self._record(6)

        with self.assertRaisesRegex(ValueError, "at least two independent"):
            QuantityPatternValidator(self.core, self.hypotheses).validate(
                one_example.id, (observation.id,)
            )


    def test_explicit_discovery_snapshot_survives_later_discovery_pass(self):
        self._record(5)
        self._record(8)
        discovery = QuantityPatternDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        ).discover()
        group = discovery.groups[0]
        hypothesis = group.hypotheses[0]
        frozen_discovery_ids = group.occurrence_evidence_ids

        later_observation, _, _, _ = self._record(6)
        # A later discovery pass may add this evidence to the hypothesis.
        QuantityPatternDiscoverer(
            self.core, self.hypotheses, minimum_examples=2
        ).discover()

        result = QuantityPatternValidator(self.core, self.hypotheses).validate(
            hypothesis.id,
            (later_observation.id,),
            discovery_evidence_ids=frozen_discovery_ids,
        )

        self.assertEqual(result.discovery_evidence_ids, frozen_discovery_ids)
        self.assertEqual(result.independent_validation_count, 1)
        self.assertEqual(result.match_count, 1)
        self.assertEqual(result.excluded_observations, ())


if __name__ == "__main__":
    unittest.main()
