"""Executable tests validating CBIT_MODEL_RULEBOOK.md against the real API.

Run:
    cd /home/stickfrens/Desktop/ai_arch
    .venv/bin/python -m pytest docs/CBIT_RULEBOOK_TESTS.py -v
"""

from __future__ import annotations

import pytest

from eru.knowledge.core.semantic_core import (
    Argument,
    CBit,
    CBitSize,
    FrequencyQualifier,
    Polarity,
    PrevalenceQualifier,
    Proposition,
    PropositionId,
    Quantification,
    Scope,
)
from eru.knowledge.core.triple_reasoner import TripleReasoner


class TestRulebookExamples:
    """Fixtures and helpers shared by all rulebook tests."""

    def setup_method(self) -> None:
        self.eru = TripleReasoner()

    def e(self, label: str):
        return self.eru.entity(label)

    # -- section 2: sizes -------------------------------------------------

    def test_triple_exactly_subject_predicate_object(self) -> None:
        """(ALICE READ BOOK) -> TRIPLE, 3 components."""
        cbit = self.eru.create_cbit(self.e("ALICE"), "READ", self.e("BOOK"))
        assert cbit.size == CBitSize.TRIPLE
        assert [c.role for c in cbit.components] == ["SUBJECT", "PREDICATE", "OBJECT"]

    def test_quad_modifier_only(self) -> None:
        """(ALICE READ BOOK MODIFIER=PAST) -> QUAD, modifier is the 4th."""
        cbit = self.eru.create_cbit(
            self.e("ALICE"), "READ", self.e("BOOK"), modifier=self.e("PAST")
        )
        assert cbit.size == CBitSize.QUAD
        assert [c.role for c in cbit.components] == [
            "SUBJECT", "PREDICATE", "OBJECT", "MODIFIER",
        ]

    def test_quad_fourth_only(self) -> None:
        """(TARIN BORROW KEY FOURTH=SOURCE:IVO) -> QUAD."""
        carol = self.e("IVO")
        cbit = self.eru.create_cbit(
            self.e("TARIN"), "BORROW", self.e("KEY"),
            fourth_component=carol, fourth_role="SOURCE",
        )
        assert cbit.size == CBitSize.QUAD
        assert [c.role for c in cbit.components] == [
            "SUBJECT", "PREDICATE", "OBJECT", "SOURCE",
        ]

    def test_quad_frequency_only(self) -> None:
        """(DOG BARK NA FREQUENCY=SOMETIMES) -> QUAD, frequency is the 4th."""
        cbit = self.eru.create_cbit(
            self.e("DOG"), "BARK", self.e("NOTAPPLICABLEPARTCBIT"),
            frequency=self.e(FrequencyQualifier.SOMETIMES.value),
        )
        assert cbit.size == CBitSize.QUAD
        assert cbit.frequency.role == "FREQUENCY"


    # -- section 3: components -------------------------------------------

    def test_passive_by_agent_is_subject(self) -> None:
        """(FRANKIE FEED HORSE MODIFIER=PAST) - by-agent is subject."""
        cbit = self.eru.create_cbit(
            self.e("FRANKIE"), "FEED", self.e("HORSE"), modifier=self.e("PAST")
        )
        assert cbit.size == CBitSize.QUAD
        assert cbit.subject == self.e("FRANKIE").id
        assert cbit.object == self.e("HORSE").id

    def test_intransitive_uses_notapplicable(self) -> None:
        """(FOX RUN NOTAPPLICABLEPARTCBIT MODIFIER=PAST)."""
        cbit = self.eru.create_cbit(
            self.e("FOX"), "RUN", self.e("NOTAPPLICABLEPARTCBIT"),
            modifier=self.e("PAST"),
        )
        assert cbit.size == CBitSize.QUAD
        assert cbit.object == self.e("NOTAPPLICABLEPARTCBIT").id

    def test_unregistered_fourth_role_is_ambiguous(self) -> None:
        """Unknown predicate -> PREDICATE_DEPENDENT, ambiguous."""
        cbit = self.eru.create_cbit(
            self.e("ALICE"), "UNKNOWN_PRED", self.e("BOOK"),
            fourth_component=self.e("BLUE"),
        )
        assert cbit.size == CBitSize.QUAD
        assert cbit.fourth_component.role == "PREDICATE_DEPENDENT"
        assert cbit.fourth_role_ambiguous is True

    def test_modifier_progressive(self) -> None:
        """(OMAR CARRY BOWL MODIFIER=PROGRESSIVE)."""
        cbit = self.eru.create_cbit(
            self.e("OMAR"), "CARRY", self.e("BOWL"), modifier=self.e("PROGRESSIVE")
        )
        assert cbit.size == CBitSize.QUAD
        assert cbit.modifier.role == "MODIFIER"

    def test_modifier_negated(self) -> None:
        """(DOG CAN FLY MODIFIER=NEGATED)."""
        cbit = self.eru.create_cbit(
            self.e("DOG"), "CAN", self.e("FLY"), modifier=self.e("NEGATED")
        )
        assert cbit.size == CBitSize.QUAD
        assert cbit.modifier.role == "MODIFIER"

    def test_uppercase_multiword_labels(self) -> None:
        """(ICE_CREAM HAS_FLAVOR VANILLA) - underscores, uppercase."""
        cbit = self.eru.create_cbit(
            self.e("ICE_CREAM"), "HAS_FLAVOR", self.e("VANILLA")
        )
        assert cbit.size == CBitSize.TRIPLE

    def test_recipient_plus_property_frame(self) -> None:
        """Two frames: recipient fourth component + property frame."""
        arin = self.e("ARIN")

    # -- malformed examples that must FAIL --------------------------------

    def test_missing_object_raises(self) -> None:
        """Only subject + predicate (no object) must raise ValueError."""
        core = self.eru.core
        prop = core.create_proposition(
            "BROKEN",
            (Argument("SUBJECT", self.e("ALICE").id),),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        with pytest.raises(ValueError):
            CBit(prop)

    def test_two_predicate_dependent_components_raises(self) -> None:
        """Fourth + another semantic role (SOURCE and RESULT) must raise."""
        core = self.eru.core
        prop = core.create_proposition(
            "BROKEN",
            (
                Argument("SUBJECT", self.e("ALICE").id),
                Argument("OBJECT", self.e("BOOK").id),
                Argument("SOURCE", self.e("CAROL").id),
                Argument("RESULT", self.e("BLUE").id),
                Argument("MODIFIER", self.e("PAST").id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        with pytest.raises(ValueError):
            CBit(prop)

    def test_repeated_object_role_raises(self) -> None:
        """OBJECT used as fourth role must raise."""
        with pytest.raises(ValueError):
            self.eru.create_cbit(
                self.e("ALICE"), "PAINT", self.e("CANVAS"),
                fourth_role="OBJECT", fourth_component=self.e("BLUE"),
            )

    def test_fourth_role_without_component_raises(self) -> None:
        """fourth_role without fourth_component must raise."""
        with pytest.raises(ValueError):
            self.eru.create_cbit(
                self.e("ALICE"), "PAINT", self.e("CANVAS"), fourth_role="RESULT_COLOR",
            )

    def test_eight_components_raises(self) -> None:
        """More than 7 total components must raise."""
        core = self.eru.core
        prop = core.create_proposition(
            "BROKEN",
            (
                Argument("SUBJECT", self.e("ALICE").id),
                Argument("OBJECT", self.e("BOOK").id),
                Argument("SOURCE", self.e("CAROL").id),
                Argument("MODIFIER", self.e("PAST").id),
                Argument("FREQUENCY", self.e("SOMETIMES").id),
                Argument("PREVALENCE", self.e("MOSTLY").id),
                Argument("EXTRA", self.e("BLUE").id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        with pytest.raises(ValueError):
            CBit(prop)

        frame2 = self.eru.create_cbit(self.e("MAP"), "STATE", self.e("FOLDED"))
        assert frame2.size == CBitSize.TRIPLE

    def test_time_adjunct_plus_tense(self) -> None:
        """FRAME 1: (IMANI GIVE SCARF MODIFIER=PAST); FRAME 2: (IMANI TIME YESTERDAY)."""
        frame1 = self.eru.create_cbit(
            self.e("IMANI"), "GIVE", self.e("SCARF"), modifier=self.e("PAST")
        )
        assert frame1.size == CBitSize.QUAD

        frame2 = self.eru.create_cbit(
            self.e("IMANI"), "TIME", self.e("YESTERDAY")
        )
        assert frame2.size == CBitSize.TRIPLE

    def test_nested_proposition_reference(self) -> None:
        """FRAME 2 inner proposition referenced by FRAME 1 object."""
        inner = self.eru.create_cbit(self.e("MARS"), "HAS", self.e("LIFE"))
        assert inner.size == CBitSize.TRIPLE

        outer = self.eru.create_cbit(self.e("ALICE"), "BELIEVES", inner)
        assert outer.size == CBitSize.TRIPLE
        assert outer.object == inner.id
    def test_quad_prevalence_only(self) -> None:
        """(BIRD CAN_FLY FLY PREVALENCE=MOSTLY) -> QUAD."""
        cbit = self.eru.create_cbit(
            self.e("BIRD"), "CAN_FLY", self.e("FLY"),
            prevalence=self.e(PrevalenceQualifier.MOSTLY.value),
        )
        assert cbit.size == CBitSize.QUAD
        assert cbit.prevalence.role == "PREVALENCE"

    def test_penta_fourth_plus_modifier(self) -> None:
        """(SANA PAINT MURAL FOURTH=RESULT_COLOR:EMERALD MODIFIER=PAST) -> PENTA."""
        self.eru.register_predicate_definition("PAINT", fourth_component_role="RESULT_COLOR")
        cbit = self.eru.create_cbit(
            self.e("SANA"), "PAINT", self.e("MURAL"),
            fourth_component=self.e("EMERALD"), modifier=self.e("PAST"),
        )
        assert cbit.size == CBitSize.PENTA
        assert [c.role for c in cbit.components] == [
            "SUBJECT", "PREDICATE", "OBJECT", "RESULT_COLOR", "MODIFIER",
        ]

    def test_hexa_three_qualifiers(self) -> None:
        """(BIRD FLY SOUTH MODIFIER=PAST FREQUENCY=SOMETIMES PREVALENCE=MOSTLY) -> HEXA."""
        cbit = self.eru.create_cbit(
            self.e("BIRD"), "FLY", self.e("SOUTH"),
            modifier=self.e("PAST"),
            frequency=self.e(FrequencyQualifier.SOMETIMES.value),
            prevalence=self.e(PrevalenceQualifier.MOSTLY.value),
        )
        assert cbit.size == CBitSize.HEXA
        assert [c.role for c in cbit.components] == [
            "SUBJECT", "PREDICATE", "OBJECT", "MODIFIER", "FREQUENCY", "PREVALENCE",
        ]

    def test_hepta_all_four_optionals(self) -> None:
        """(BIRD FLY SOUTH FOURTH=SEASON:WINTER MODIFIER=PAST FREQUENCY=SOMETIMES PREVALENCE=MOSTLY) -> HEPTA."""
        cbit = self.eru.create_cbit(
            self.e("BIRD"), "FLY", self.e("SOUTH"),
            fourth_component=self.e("WINTER"), fourth_role="SEASON",
            modifier=self.e("PAST"),
            frequency=self.e(FrequencyQualifier.SOMETIMES.value),
            prevalence=self.e(PrevalenceQualifier.MOSTLY.value),
        )
        assert cbit.size == CBitSize.HEPTA
        assert [c.role for c in cbit.components] == [
            "SUBJECT", "PREDICATE", "OBJECT", "SEASON", "MODIFIER",
            "FREQUENCY", "PREVALENCE",
        ]