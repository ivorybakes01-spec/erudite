from __future__ import annotations

import unittest
from importlib.util import find_spec

if find_spec("torch") is None:
    raise unittest.SkipTest("optional neural tests require PyTorch; install requirements-neural.txt")

from eru.neural.generate_cbit_training_data import _stable_split, _targets


class CBitTrainingGeneratorTests(unittest.TestCase):
    def test_predicate_contrasts_share_a_group_and_split(self) -> None:
        contrast_sets = (
            (("GIVE", "SEND", "SHOW", "OFFER"), "BOOK", "Riley", "RECIPIENT"),
            (("BORROW", "RECEIVE", "TAKE"), "BOOK", "Sage", "SOURCE"),
            (("OPEN", "CLOSE"), "DOOR", None, None),
        )
        for predicates, obj, extra, role in contrast_sets:
            with self.subTest(predicates=predicates):
                groups = {
                    _targets(
                        "Avery",
                        predicate,
                        obj,
                        extra,
                        role,
                    )[1]
                    for predicate in predicates
                }
                self.assertEqual(len(groups), 1)
                self.assertEqual(len({_stable_split(group) for group in groups}), 1)

    def test_contrast_groups_keep_distinct_participants_and_roles_separate(self) -> None:
        give, give_group = _targets("Avery", "GIVE", "BOOK", "Riley", "RECIPIENT")
        send, send_group = _targets("Avery", "SEND", "BOOK", "Riley", "RECIPIENT")
        other_recipient_group = _targets(
            "Avery", "SEND", "BOOK", "Sage", "RECIPIENT"
        )[1]
        source_group = _targets("Avery", "BORROW", "BOOK", "Riley", "SOURCE")[1]

        self.assertIn("GIVE", give)
        self.assertIn("SEND", send)
        self.assertEqual(give_group, send_group)
        self.assertNotEqual(give_group, other_recipient_group)
        self.assertNotEqual(give_group, source_group)

    def test_unrelated_predicates_remain_in_separate_groups(self) -> None:
        read_group = _targets("Avery", "READ", "BOOK")[1]
        carry_group = _targets("Avery", "CARRY", "BOOK")[1]

        self.assertNotEqual(read_group, carry_group)


if __name__ == "__main__":
    unittest.main()
