from __future__ import annotations

import unittest

from eru.knowledge.core.scientific_learning import ScientificLearningSystem
from eru.knowledge.core.temporal_outcome_shift_detector import (
    TemporalOutcomeShiftDetector,
    TemporalShiftClassification,
)


class TemporalOutcomeShiftDetectorTests(unittest.TestCase):
    def _observations(self, trials):
        learning = ScientificLearningSystem()
        for index, (state, action, outcome) in enumerate(trials):
            learning.record_observation(
                "drift-lab", state, action, outcome, source=f"trial-{index}"
            )
        return learning.observations()

    def test_detects_stable_outcome_change_for_same_visible_state(self):
        observations = self._observations([
            ({"surface": "rough"}, "sample", "resonant"),
            ({"surface": "rough"}, "sample", "resonant"),
            ({"surface": "rough"}, "sample", "silent"),
            ({"surface": "rough"}, "sample", "silent"),
        ])
        report = TemporalOutcomeShiftDetector.analyze(
            observations, environment_id="drift-lab", action="sample"
        )

        self.assertEqual(report.detected_count, 1)
        shift = report.shifts[0]
        self.assertEqual(shift.previous_outcome, "resonant")
        self.assertEqual(shift.recent_outcome, "silent")
        self.assertEqual(len(shift.previous_observation_ids), 2)
        self.assertEqual(len(shift.recent_observation_ids), 2)
        self.assertEqual(shift.classification, TemporalShiftClassification.UNCONFIRMED)
        self.assertEqual(shift.confirmation_observation_ids, ())
        print(
            "\nTEMPORAL CHANGE REPORT TOS01\n"
            "GIVEN: The same visible state/action yields two stable outcomes in sequence.\n"
            "EXPECTED: Flag a suspected temporal shift and preserve both evidence windows.\n"
            "ACTUAL: resonant -> silent; 2 prior and 2 recent observations identified.\n"
            "BOUNDARY: This detects a sample-level shift, not its cause or exact change time.\n"
            "RESULT: PASS"
        )

    def test_shift_remains_detectable_after_new_regime_stabilizes(self):
        observations = self._observations([
            ({"surface": "rough"}, "sample", "resonant"),
            ({"surface": "rough"}, "sample", "resonant"),
            ({"surface": "rough"}, "sample", "silent"),
            ({"surface": "rough"}, "sample", "silent"),
            ({"surface": "rough"}, "sample", "silent"),
            ({"surface": "rough"}, "sample", "silent"),
        ])
        report = TemporalOutcomeShiftDetector.analyze(
            observations, environment_id="drift-lab", action="sample"
        )
        self.assertEqual(report.detected_count, 1)
        self.assertEqual(report.shifts[0].previous_outcome, "resonant")
        self.assertEqual(report.shifts[0].recent_outcome, "silent")
        self.assertEqual(report.shifts[0].classification, TemporalShiftClassification.PERSISTENT)
        self.assertEqual(len(report.shifts[0].confirmation_observation_ids), 2)


    def test_temporary_anomaly_is_distinguished_from_persistent_change(self):
        observations = self._observations([
            ({"surface": "rough"}, "sample", "resonant"),
            ({"surface": "rough"}, "sample", "resonant"),
            ({"surface": "rough"}, "sample", "silent"),
            ({"surface": "rough"}, "sample", "silent"),
            ({"surface": "rough"}, "sample", "resonant"),
            ({"surface": "rough"}, "sample", "resonant"),
        ])
        report = TemporalOutcomeShiftDetector.analyze(
            observations, environment_id="drift-lab", action="sample"
        )

        temporary = [
            shift for shift in report.shifts
            if shift.previous_outcome == "resonant"
            and shift.recent_outcome == "silent"
        ]
        self.assertEqual(len(temporary), 1)
        self.assertEqual(
            temporary[0].classification,
            TemporalShiftClassification.TEMPORARY,
        )
        self.assertEqual(len(temporary[0].confirmation_observation_ids), 2)

    def test_third_outcome_does_not_confirm_either_regime(self):
        observations = self._observations([
            ({"surface": "rough"}, "sample", "resonant"),
            ({"surface": "rough"}, "sample", "resonant"),
            ({"surface": "rough"}, "sample", "silent"),
            ({"surface": "rough"}, "sample", "silent"),
            ({"surface": "rough"}, "sample", "unknown"),
            ({"surface": "rough"}, "sample", "unknown"),
        ])
        report = TemporalOutcomeShiftDetector.analyze(
            observations, environment_id="drift-lab", action="sample"
        )
        shift = next(
            item for item in report.shifts
            if item.previous_outcome == "resonant"
            and item.recent_outcome == "silent"
        )
        self.assertEqual(
            shift.classification,
            TemporalShiftClassification.UNCONFIRMED,
        )
        self.assertEqual(len(shift.confirmation_observation_ids), 2)


    def test_unstable_confirmation_evidence_is_preserved(self):
        observations = self._observations([
            ({"surface": "rough"}, "sample", "resonant"),
            ({"surface": "rough"}, "sample", "resonant"),
            ({"surface": "rough"}, "sample", "silent"),
            ({"surface": "rough"}, "sample", "silent"),
            ({"surface": "rough"}, "sample", "unknown"),
            ({"surface": "rough"}, "sample", "silent"),
        ])
        report = TemporalOutcomeShiftDetector.analyze(
            observations, environment_id="drift-lab", action="sample"
        )
        shift = next(
            item for item in report.shifts
            if item.previous_outcome == "resonant"
            and item.recent_outcome == "silent"
        )
        self.assertEqual(
            shift.classification,
            TemporalShiftClassification.UNCONFIRMED,
        )
        self.assertEqual(len(shift.confirmation_observation_ids), 2)

    def test_unstable_windows_do_not_trigger_shift(self):
        observations = self._observations([
            ({"surface": "rough"}, "sample", "resonant"),
            ({"surface": "rough"}, "sample", "silent"),
            ({"surface": "rough"}, "sample", "silent"),
            ({"surface": "rough"}, "sample", "resonant"),
        ])
        report = TemporalOutcomeShiftDetector.analyze(
            observations, environment_id="drift-lab", action="sample"
        )
        self.assertEqual(report.detected_count, 0)

    def test_other_states_and_actions_are_isolated(self):
        observations = self._observations([
            ({"surface": "rough"}, "sample", "resonant"),
            ({"surface": "smooth"}, "sample", "silent"),
            ({"surface": "rough"}, "pull", "alarm"),
            ({"surface": "rough"}, "sample", "resonant"),
            ({"surface": "smooth"}, "sample", "silent"),
            ({"surface": "rough"}, "pull", "alarm"),
            ({"surface": "rough"}, "sample", "silent"),
            ({"surface": "rough"}, "sample", "silent"),
        ])
        report = TemporalOutcomeShiftDetector.analyze(
            observations, environment_id="drift-lab", action="sample"
        )
        self.assertEqual(report.detected_count, 1)
        self.assertEqual(report.shifts[0].state_before, (("surface", "rough"),))

    def test_rejects_invalid_window_size(self):
        with self.assertRaises(ValueError):
            TemporalOutcomeShiftDetector.analyze(
                (), environment_id="drift-lab", action="sample", window_size=1
            )
        with self.assertRaises(ValueError):
            TemporalOutcomeShiftDetector.analyze(
                (), environment_id="drift-lab", action="sample", window_size=True
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
