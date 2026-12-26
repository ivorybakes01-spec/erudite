"""Readable memory-game scenarios for ordered color sequences.

Run with:
    python -m unittest tests.knowledge.test_sequence_memory_game -v
"""

from __future__ import annotations

import tempfile
import unittest

from pathlib import Path

from eru.knowledge.stores.sequence_memory import SequenceMemory


class SequenceMemoryGameTests(unittest.TestCase):
    def report(self, name, background, task, expected, actual, diagnosis):
        print("\\n" + "=" * 76)
        print(f"SCENARIO: {name}")
        print("BACKGROUND LOADED:")
        for item in background:
            print(f"  - {item}")
        print(f"TASK: {task}")
        print(f"EXPECTED: {expected}")
        print(f"ACTUAL: {actual}")
        print(f"DIAGNOSIS: {diagnosis}")
        print("=" * 76, flush=True)

    def test_short_term_memory_recalls_color_sequence_in_exact_order(self):
        memory = SequenceMemory(short_term_capacity=3)
        sequence = ("RED", "BLUE", "GREEN", "YELLOW")
        memory_id = memory.present(sequence, "round-1")
        result = memory.recall(memory_id)
        actual = repr(result.sequence) if result.found else "NOT FOUND"
        self.report(
            "M01 — Immediate sequence recall",
            ("The game presented RED, BLUE, GREEN, YELLOW.",),
            "Repeat the sequence immediately and preserve its order.",
            "RED -> BLUE -> GREEN -> YELLOW",
            actual,
            "A changed item or order is a short-term encoding/recall failure.",
        )
        self.assertTrue(result.found)
        self.assertEqual(result.store, "SHORT_TERM")
        self.assertEqual(result.sequence, sequence)

    def test_short_term_memory_distinguishes_repeated_colors_by_position(self):
        memory = SequenceMemory()
        sequence = ("RED", "BLUE", "RED", "GREEN", "BLUE")
        memory_id = memory.present(sequence, "repeated-colors")
        result = memory.recall(memory_id)
        self.report(
            "M02 — Repeated symbols and positions",
            ("The presented sequence was RED, BLUE, RED, GREEN, BLUE.",),
            "Recall every position, including repeated colors.",
            repr(sequence),
            repr(result.sequence),
            "Removing a repeated color or merging equal colors is a sequence-memory failure.",
        )
        self.assertEqual(result.sequence, sequence)

    def test_new_sequences_evict_old_short_term_entries(self):
        memory = SequenceMemory(short_term_capacity=2)
        memory.present(("RED", "BLUE"), "first")
        memory.present(("GREEN", "YELLOW"), "second")
        memory.present(("PURPLE", "ORANGE"), "third")
        first = memory.recall("first")
        second = memory.recall("second")
        third = memory.recall("third")
        actual = (
            f"first={first.store or 'NOT FOUND'}, "
            f"second={second.store or 'NOT FOUND'}, "
            f"third={third.store or 'NOT FOUND'}"
        )
        self.report(
            "M03 — Short-term capacity and interference",
            (
                "Short-term capacity is explicitly set to two sequences.",
                "The game presents first, then second, then third.",
                "None has been rehearsed enough for long-term consolidation.",
            ),
            "Which sequences remain immediately available?",
            "First is evicted; second and third remain in short-term memory.",
            actual,
            "Failure to evict the oldest entry violates the configured capacity. "
            "Losing a newer entry instead indicates incorrect replacement order.",
        )
        self.assertFalse(first.found)
        self.assertEqual(second.store, "SHORT_TERM")
        self.assertEqual(third.store, "SHORT_TERM")
        self.assertEqual(len(memory.short_term_ids), 2)

    def test_rehearsal_consolidates_only_after_required_repetitions(self):
        memory = SequenceMemory(consolidation_repetitions=3)
        memory_id = memory.present(("RED", "GREEN", "BLUE"), "rehearsed")
        memory.rehearse(memory_id)
        memory.rehearse(memory_id)
        before_threshold = memory.recall(memory_id)
        memory.rehearse(memory_id)
        after_threshold = memory.recall(memory_id)
        self.report(
            "M04 — Rehearsal and consolidation threshold",
            (
                "The sequence RED, GREEN, BLUE is held in short-term memory.",
                "Long-term consolidation requires three rehearsals.",
                "Only two rehearsals occur before the first check.",
            ),
            "Does rehearsal consolidate the sequence at the configured threshold?",
            "Not after two rehearsals; yes after the third.",
            (
                f"after two={before_threshold.store}; "
                f"after three={after_threshold.store}; "
                f"long-term ids={memory.long_term_ids}"
            ),
            "Early consolidation ignores the threshold; failure to consolidate "
            "after the third rehearsal is a memory-transfer failure.",
        )
        self.assertEqual(before_threshold.store, "SHORT_TERM")
        self.assertEqual(after_threshold.store, "SHORT_TERM")
        self.assertIn(memory_id, memory.long_term_ids)

    def test_consolidated_sequence_survives_interference_and_session_reload(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sequence-memory.json"
            memory = SequenceMemory(short_term_capacity=2, consolidation_repetitions=2)
            target = ("ORANGE", "BLUE", "WHITE", "GREEN")
            memory_id = memory.present(target, "long-term-target")
            memory.rehearse(memory_id)
            memory.rehearse(memory_id)
            memory.distract(("RED", "RED"), "distractor-a")
            memory.distract(("PURPLE", "YELLOW"), "distractor-b")
            before_save = memory.recall(memory_id)
            memory.save_long_term(path)
            reopened = SequenceMemory.load_long_term(path)
            after_reload = reopened.recall(memory_id)

        self.report(
            "M05 — Long-term retention across interference and restart",
            (
                "ORANGE, BLUE, WHITE, GREEN is rehearsed twice.",
                "Two newer sequences exceed the two-slot short-term capacity.",
                "The consolidated long-term store is saved and reopened.",
            ),
            "Can Eru still recall the original sequence after interference and reload?",
            repr(target),
            (
                f"before save={before_save.store}; "
                f"after reload={after_reload.store}: {after_reload.sequence!r}"
            ),
            "Failure before save means consolidation/retention failed. "
            "Failure only after reload means persistence failed.",
        )
        self.assertEqual(before_save.store, "LONG_TERM")
        self.assertEqual(after_reload.store, "LONG_TERM")
        self.assertEqual(after_reload.sequence, target)
        self.assertEqual(reopened.short_term_ids, ())

    def test_unseen_sequence_is_reported_unknown_not_guessed(self):
        memory = SequenceMemory()
        memory.present(("RED", "BLUE", "GREEN"), "known")
        result = memory.recall("never-presented")
        actual = (
            repr(result.sequence) if result.found
            else "UNKNOWN (no sequence returned)"
        )
        self.report(
            "M06 — Unknown sequence",
            ("Only RED, BLUE, GREEN has been presented.",),
            "Recall an identifier that has never been presented or consolidated.",
            "Report unknown; do not invent a sequence.",
            actual,
            "Any returned sequence is unsupported fabrication. Unknown is the correct result.",
        )
        self.assertFalse(result.found)
        self.assertIsNone(result.sequence)
        self.assertIsNone(result.store)

    def test_same_memory_id_cannot_silently_change_its_sequence(self):
        memory = SequenceMemory()
        memory.present(("RED", "BLUE"), "stable-id")
        with self.assertRaisesRegex(ValueError, "different sequence"):
            memory.present(("GREEN", "YELLOW"), "stable-id")
        result = memory.recall("stable-id")
        self.assertEqual(result.sequence, ("RED", "BLUE"))

    def test_short_term_memory_is_not_persisted_as_long_term_memory(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sequence-memory.json"
            memory = SequenceMemory()
            memory.present(("RED", "BLUE", "GREEN"), "temporary")
            memory.save_long_term(path)
            reopened = SequenceMemory.load_long_term(path)
        result = reopened.recall("temporary")
        self.report(
            "M07 — Short-term and long-term separation",
            (
                "RED, BLUE, GREEN is presented once.",
                "It is not rehearsed to the consolidation threshold.",
                "Only long-term memory is saved to disk.",
            ),
            "Should the un-consolidated sequence survive a new session?",
            "No; it should be unknown after reload.",
            "UNKNOWN" if not result.found else f"{result.store}: {result.sequence}",
            "If it survives, short-term state leaked into long-term persistence.",
        )
        self.assertFalse(result.found)


if __name__ == "__main__":
    unittest.main()
