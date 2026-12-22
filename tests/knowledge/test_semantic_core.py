import unittest
from decimal import Decimal

from eru.knowledge.graph.graph import Edge, KnowledgeGraph
from eru.language.parser import Triple
from eru.knowledge.core.semantic_core import (
    Argument,
    ClaimStatus,
    CBit,
    CBitSize,
    ConceptId,
    EvidenceStance,
    Polarity,
    PropositionAssessment,
    Quantification,
    Scope,
    SemanticClaim,
    SemanticCore,
)
from eru.adapters.semantic_core_adapter import GraphConceptAdapter


class SemanticCoreConceptTests(unittest.TestCase):
    def setUp(self):
        self.core = SemanticCore()

    def test_concept_can_exist_without_label_or_description(self):
        concept = self.core.create_concept()

        self.assertTrue(self.core.has_concept(concept.id))
        self.assertIsNone(concept.label)
        self.assertIsNone(concept.description)
        self.assertFalse(hasattr(concept, "surface_forms"))
        self.assertEqual(self.core.propositions(), ())

    def test_concept_metadata_is_not_identity(self):
        concept = self.core.create_concept(label="Bob", description="A person")
        updated = self.core.update_concept(
            concept.id, label="Robert", description="A person named Bob"
        )

        self.assertEqual(updated.id, concept.id)
        self.assertEqual(self.core.get_concept(concept.id), updated)

    def test_duplicate_labels_do_not_merge_concepts(self):
        first = self.core.create_concept(label="bank")
        second = self.core.create_concept(label="bank")

        self.assertNotEqual(first.id, second.id)
        self.assertEqual(first.label, second.label)
        self.assertEqual(len(self.core.concepts()), 2)


class PropositionTests(unittest.TestCase):
    def setUp(self):
        self.core = SemanticCore()
        self.bob = self.core.create_concept(label="Bob")
        self.bee = self.core.create_concept(label="bee")

    def proposition(self, *, polarity=Polarity.POSITIVE, scope=Scope.INDIVIDUAL,
                    quantification=Quantification.NONE, predicate="INSTANCE_OF"):
        return self.core.create_proposition(
            predicate,
            (
                Argument("INSTANCE", self.bob.id),
                Argument("KIND", self.bee.id),
            ),
            polarity=polarity,
            scope=scope,
            quantification=quantification,
        )

    def test_proposition_uses_named_arguments_and_opaque_id(self):
        proposition = self.proposition()

        self.assertNotEqual(proposition.id, "Bob")
        self.assertEqual(
            {argument.role: argument.referent for argument in proposition.arguments},
            {"INSTANCE": self.bob.id, "KIND": self.bee.id},
        )

    def test_argument_order_does_not_duplicate_same_proposition(self):
        first = self.proposition()
        second = self.core.create_proposition(
            "INSTANCE_OF",
            (
                Argument("KIND", self.bee.id),
                Argument("INSTANCE", self.bob.id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )

        self.assertEqual(first.id, second.id)
        self.assertEqual(len(self.core.propositions()), 1)

    def test_positive_and_negative_are_distinct_propositions(self):
        positive = self.proposition()
        negative = self.proposition(polarity=Polarity.NEGATIVE)

        self.assertNotEqual(positive.id, negative.id)
        self.assertEqual(positive.predicate, negative.predicate)
        self.assertEqual(positive.arguments, negative.arguments)

    def test_absence_of_evidence_is_unknown_not_negative(self):
        positive = self.proposition()

        self.assertEqual(
            self.core.assessment_for(positive.id),
            PropositionAssessment.UNKNOWN,
        )
        self.assertEqual(len(self.core.propositions()), 1)
        self.assertEqual(positive.polarity, Polarity.POSITIVE)

    def test_individual_and_generic_scope_are_distinct(self):
        fly = self.core.create_concept(label="fly")
        individual = self.core.create_proposition(
            "CAN",
            (
                Argument("SUBJECT", self.bob.id),
                Argument("ACTION", fly.id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        generic = self.core.create_proposition(
            "CAN",
            (
                Argument("SUBJECT", self.bee.id),
                Argument("ACTION", fly.id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.KIND,
            quantification=Quantification.GENERIC,
        )

        self.assertNotEqual(individual.id, generic.id)
        self.assertEqual(individual.scope, Scope.INDIVIDUAL)
        self.assertEqual(generic.scope, Scope.KIND)

    def test_modality_is_an_independent_cbit_component(self):
        modifier = self.core.create_concept(label="PAST")
        modality = self.core.create_concept(label="CAPABILITY")
        proposition = self.core.create_proposition(
            "MOVE",
            (
                Argument("SUBJECT", self.bob.id),
                Argument("OBJECT", self.bee.id),
                Argument("MODIFIER", modifier.id),
                Argument("MODALITY", modality.id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )

        cbit = CBit(proposition)

        self.assertEqual(cbit.modifier.value, modifier.id)
        self.assertEqual(cbit.modality.value, modality.id)
        self.assertEqual(cbit.size, CBitSize.PENTA)
        self.assertEqual(cbit.components[-1].kind.value, "MODALITY")

    def test_quantification_values_remain_distinct(self):
        yellow = self.core.create_concept(label="yellow")
        propositions = {
            quantification: self.core.create_proposition(
                "HAS_PROPERTY",
                (
                    Argument("SUBJECT", self.bee.id),
                    Argument("PROPERTY", yellow.id),
                ),
                polarity=Polarity.POSITIVE,
                scope=Scope.KIND,
                quantification=quantification,
            )
            for quantification in (
                Quantification.GENERIC,
                Quantification.EVERY,
                Quantification.SOME,
                Quantification.NO,
                Quantification.UNRESOLVED,
            )
        }

        self.assertEqual(len({item.id for item in propositions.values()}), 5)
        self.assertEqual(
            {item.quantification for item in propositions.values()},
            set(propositions),
        )

    def test_same_content_is_interned_and_can_collect_multiple_evidence_items(self):
        first = self.proposition()
        second = self.proposition()
        first_evidence = self.core.create_evidence(
            first.id,
            EvidenceStance.SUPPORTS,
            "user",
            0.8,
            content="Bob is a bee.",
        )
        second_evidence = self.core.create_evidence(
            second.id,
            EvidenceStance.SUPPORTS,
            "document",
            0.6,
            content="The record identifies Bob as a bee.",
        )

        self.assertEqual(first.id, second.id)
        self.assertNotEqual(first_evidence.id, second_evidence.id)
        self.assertEqual(len(self.core.evidence_for(first.id)), 2)
        self.assertEqual(
            self.core.assessment_for(first.id),
            PropositionAssessment.SUPPORTED,
        )

    def test_conflicting_evidence_is_preserved_on_one_proposition(self):
        proposition = self.proposition()
        supporting = self.core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS, "user", 0.7
        )
        challenging = self.core.create_evidence(
            proposition.id, EvidenceStance.CHALLENGES, "document", 0.7
        )

        self.assertNotEqual(supporting.id, challenging.id)
        self.assertEqual(
            {item.stance for item in self.core.evidence_for(proposition.id)},
            {EvidenceStance.SUPPORTS, EvidenceStance.CHALLENGES},
        )
        self.assertEqual(
            self.core.assessment_for(proposition.id),
            PropositionAssessment.CONFLICTING,
        )

    def test_confidence_weighted_evidence_favors_the_stronger_side(self):
        proposition = self.proposition()
        self.core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS, "strong review", 0.9
        )
        self.core.create_evidence(
            proposition.id, EvidenceStance.CHALLENGES, "weak review", 0.4
        )

        self.assertEqual(
            self.core.assessment_for(proposition.id),
            PropositionAssessment.SUPPORTED,
        )
        balance = self.core.evidence_balance_for(proposition.id)
        self.assertEqual(balance.supporting_weight, Decimal("0.9"))
        self.assertEqual(balance.challenging_weight, Decimal("0.4"))

    def test_aggregate_confidence_can_make_the_challenging_side_stronger(self):
        proposition = self.proposition()
        self.core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS, "first source", 0.3
        )
        self.core.create_evidence(
            proposition.id, EvidenceStance.SUPPORTS, "second source", 0.3
        )
        self.core.create_evidence(
            proposition.id, EvidenceStance.CHALLENGES, "review", 0.8
        )

        self.assertEqual(
            self.core.assessment_for(proposition.id),
            PropositionAssessment.CHALLENGED,
        )

    def test_challenge_only_does_not_change_proposition_polarity(self):
        proposition = self.proposition()
        self.core.create_evidence(
            proposition.id, EvidenceStance.CHALLENGES, "observation", 0.8
        )

        self.assertEqual(proposition.polarity, Polarity.POSITIVE)
        self.assertEqual(
            self.core.assessment_for(proposition.id),
            PropositionAssessment.CHALLENGED,
        )
        self.assertEqual(len(self.core.propositions()), 1)

    def test_missing_concept_reference_is_rejected(self):
        with self.assertRaises(KeyError):
            self.core.create_proposition(
                "INSTANCE_OF",
                (
                    Argument("INSTANCE", self.bob.id),
                    Argument("KIND", ConceptId("missing")),
                ),
                polarity=Polarity.POSITIVE,
                scope=Scope.INDIVIDUAL,
                quantification=Quantification.NONE,
            )


class QuantityStateTests(unittest.TestCase):
    def setUp(self):
        from eru.knowledge.core.semantic_core import EvidenceStance
        self.core = SemanticCore()
        self.johnny = self.core.create_concept(label="Johnny")
        self.apple = self.core.create_concept(label="apple")
        self.proposition = self.core.create_proposition(
            "HAS_QUANTITY",
            (
                Argument("OWNER", self.johnny.id),
                Argument("ITEM_KIND", self.apple.id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        self.evidence = self.core.create_evidence(
            self.proposition.id,
            EvidenceStance.SUPPORTS,
            "user",
            1.0,
            content="Johnny has three apples.",
        )

    def test_observed_count_state_requires_matching_measurement(self):
        with self.assertRaisesRegex(ValueError, "matching quantity measurement"):
            self.core.record_quantity_state(
                self.johnny.id, self.apple.id,
                self.proposition.id, self.evidence.id,
            )
        self.core.record_quantity_measurement(
            self.proposition.id, self.evidence.id, 3, "ITEMS"
        )
        state = self.core.record_quantity_state(
            self.johnny.id, self.apple.id,
            self.proposition.id, self.evidence.id,
        )
        self.assertEqual(state.value, Decimal("3"))
        self.assertEqual(state.unit, "ITEMS")
        self.assertEqual(
            self.core.quantity_states_for(self.johnny.id, self.apple.id),
            (state,),
        )

    def test_quantity_state_rejects_unknown_owner_or_item_kind(self):
        self.core.record_quantity_measurement(
            self.proposition.id, self.evidence.id, 3, "ITEMS"
        )
        with self.assertRaises(KeyError):
            self.core.record_quantity_state(
                ConceptId("missing"), self.apple.id,
                self.proposition.id, self.evidence.id,
            )
        with self.assertRaises(KeyError):
            self.core.record_quantity_state(
                self.johnny.id, ConceptId("missing"),
                self.proposition.id, self.evidence.id,
            )

    def test_quantity_state_rejects_negative_measurement(self):
        self.core.record_quantity_measurement(
            self.proposition.id, self.evidence.id, -1, "ITEMS"
        )
        with self.assertRaisesRegex(ValueError, "non-negative"):
            self.core.record_quantity_state(
                self.johnny.id, self.apple.id,
                self.proposition.id, self.evidence.id,
            )

    def test_quantity_state_requires_count_unit(self):
        self.core.record_quantity_measurement(
            self.proposition.id, self.evidence.id, 3, "KG"
        )
        with self.assertRaisesRegex(ValueError, "count unit"):
            self.core.record_quantity_state(
                self.johnny.id, self.apple.id,
                self.proposition.id, self.evidence.id,
            )

    def test_quantity_state_snapshot_round_trip_preserves_evidence_links(self):
        self.core.record_quantity_measurement(
            self.proposition.id, self.evidence.id, 3, "ITEMS"
        )
        state = self.core.record_quantity_state(
            self.johnny.id, self.apple.id,
            self.proposition.id, self.evidence.id,
        )
        restored = SemanticCore.from_dict(self.core.to_dict())
        restored_states = restored.quantity_states_for(
            self.johnny.id, self.apple.id
        )
        self.assertEqual(restored_states, (state,))
        self.assertEqual(
            restored.get_evidence(state.evidence_id).proposition_id,
            state.proposition_id,
        )

    def test_event_description_does_not_automatically_change_quantity_state(self):
        self.core.record_quantity_measurement(
            self.proposition.id, self.evidence.id, 3, "ITEMS"
        )
        self.core.record_quantity_state(
            self.johnny.id, self.apple.id,
            self.proposition.id, self.evidence.id,
        )
        self.core.create_event(
            "ACQUIRE",
            (
                Argument("AGENT", self.johnny.id),
                Argument("ITEM_KIND", self.apple.id),
            ),
        )
        self.assertEqual(
            self.core.quantity_states_for(self.johnny.id, self.apple.id)[0].value,
            Decimal("3"),
        )


    def _acquisition_fixture(self):
        from eru.knowledge.core.semantic_core import EventId

        self.core.record_quantity_measurement(
            self.proposition.id, self.evidence.id, 3, "ITEMS"
        )
        starting = self.core.record_quantity_state(
            self.johnny.id, self.apple.id, self.proposition.id, self.evidence.id
        )
        event = self.core.create_event(
            "ACQUIRE",
            (
                Argument("AGENT", self.johnny.id),
                Argument("ITEM_KIND", self.apple.id),
            ),
        )

        def claim(predicate, content):
            proposition = self.core.create_proposition(
                predicate,
                (Argument("EVENT", event.id),),
                polarity=Polarity.POSITIVE,
                scope=Scope.INDIVIDUAL,
                quantification=Quantification.NONE,
            )
            evidence = self.core.create_evidence(
                proposition.id, EvidenceStance.SUPPORTS, "user", 1.0,
                content=content,
            )
            return proposition, evidence

        occurred, occurred_evidence = claim("OCCURRED", "The acquisition occurred.")
        succeeded, succeeded_evidence = claim("SUCCEEDED", "The acquisition succeeded.")
        amount, amount_evidence = claim("ACQUISITION_AMOUNT", "Four apples were acquired.")
        self.core.record_quantity_measurement(
            amount.id, amount_evidence.id, 4, "ITEMS"
        )
        args = dict(
            starting_state=starting,
            event_id=event.id,
            occurrence_proposition_id=occurred.id,
            occurrence_evidence_id=occurred_evidence.id,
            success_proposition_id=succeeded.id,
            success_evidence_id=succeeded_evidence.id,
            amount_proposition_id=amount.id,
            amount_evidence_id=amount_evidence.id,
        )
        return starting, event, args

    def test_successful_acquisition_transition_is_recorded_without_arithmetic(self):
        starting, event, args = self._acquisition_fixture()

        transition = self.core.record_acquisition_transition(**args)

        self.assertEqual(transition.event_id, event.id)
        self.assertEqual(transition.owner_id, self.johnny.id)
        self.assertEqual(transition.item_kind_id, self.apple.id)
        self.assertEqual(transition.starting_proposition_id, starting.proposition_id)
        self.assertEqual(
            self.core.quantity_states_for(self.johnny.id, self.apple.id),
            (starting,),
        )
        self.assertEqual(len(self.core.quantity_transitions()), 1)

    def test_acquisition_transition_rejects_wrong_owner(self):
        _, _, args = self._acquisition_fixture()
        other = self.core.create_concept(label="Carol")
        event = self.core.create_event(
            "ACQUIRE",
            (
                Argument("AGENT", other.id),
                Argument("ITEM_KIND", self.apple.id),
            ),
        )
        args["event_id"] = event.id

        with self.assertRaisesRegex(ValueError, "agent must match"):
            self.core.record_acquisition_transition(**args)

    def test_acquisition_transition_rejects_conflicting_occurrence_evidence(self):
        _, _, args = self._acquisition_fixture()
        self.core.create_evidence(
            args["occurrence_proposition_id"],
            EvidenceStance.CHALLENGES,
            "contrary source",
            1.0,
            content="The acquisition did not occur.",
        )

        with self.assertRaisesRegex(ValueError, "unconflicted and supported"):
            self.core.record_acquisition_transition(**args)

    def test_acquisition_transition_snapshot_round_trip(self):
        _, _, args = self._acquisition_fixture()
        transition = self.core.record_acquisition_transition(**args)

        restored = SemanticCore.from_dict(self.core.to_dict())

        self.assertEqual(restored.quantity_transitions(), (transition,))
        self.assertEqual(
            restored.quantity_states_for(self.johnny.id, self.apple.id)[0].value,
            Decimal("3"),
        )


class DerivationAndEventTests(unittest.TestCase):
    def setUp(self):
        self.core = SemanticCore()

    def test_derivation_references_conclusion_rule_and_premises(self):
        bee = self.core.create_concept(label="bee")
        animal = self.core.create_concept(label="animal")
        living_thing = self.core.create_concept(label="living thing")
        bee_is_animal = self.core.create_proposition(
            "IS_A",
            (Argument("SUBJECT", bee.id), Argument("OBJECT", animal.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.KIND,
            quantification=Quantification.NONE,
        )
        animal_is_living = self.core.create_proposition(
            "IS_A",
            (Argument("SUBJECT", animal.id), Argument("OBJECT", living_thing.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.KIND,
            quantification=Quantification.NONE,
        )
        conclusion = self.core.create_proposition(
            "IS_A",
            (Argument("SUBJECT", bee.id), Argument("OBJECT", living_thing.id)),
            polarity=Polarity.POSITIVE,
            scope=Scope.KIND,
            quantification=Quantification.NONE,
        )

        derivation = self.core.create_derivation(
            conclusion.id,
            "IS_A_TRANSITIVITY",
            (bee_is_animal.id, animal_is_living.id),
        )

        self.assertEqual(derivation.conclusion, conclusion.id)
        self.assertEqual(
            derivation.premises, (bee_is_animal.id, animal_is_living.id)
        )
        self.assertIsNone(derivation.confidence)
        self.assertEqual(
            self.core.assessment_for(conclusion.id),
            PropositionAssessment.INFERRED,
        )

    def test_event_does_not_assert_occurrence(self):
        bob = self.core.create_concept(label="Bob")
        apple = self.core.create_concept(label="apple")
        event = self.core.create_event(
            "ATE",
            (
                Argument("AGENT", bob.id),
                Argument("PATIENT", apple.id),
            ),
        )

        self.assertIsNotNone(self.core.get_event(event.id))
        self.assertEqual(self.core.propositions(), ())

    def test_occurrence_requires_a_separate_proposition_and_evidence(self):
        bob = self.core.create_concept(label="Bob")
        apple = self.core.create_concept(label="apple")
        event = self.core.create_event(
            "ATE",
            (Argument("AGENT", bob.id), Argument("PATIENT", apple.id)),
        )
        occurred = self.core.create_proposition(
            "OCCURRED",
            (Argument("EVENT", event.id),),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
        )
        self.core.create_evidence(
            occurred.id, EvidenceStance.SUPPORTS, "user", 0.8,
            content="Bob ate an apple.",
        )

        self.assertEqual(
            self.core.assessment_for(occurred.id),
            PropositionAssessment.SUPPORTED,
        )


class CompatibilityTests(unittest.TestCase):
    def test_legacy_claim_is_translated_not_stored_as_canonical_claim(self):
        core = SemanticCore()
        bob = core.create_concept(label="Bob")
        bee = core.create_concept(label="bee")
        old_claim = SemanticClaim(
            bob.id,
            "INSTANCE_OF",
            bee.id,
            ClaimStatus.DIRECT,
            0.7,
            "legacy_graph",
            evidence=("Bob is a bee.",),
        )

        core.add_claim(old_claim)

        self.assertEqual(len(core.propositions()), 1)
        proposition = core.propositions()[0]
        self.assertEqual(proposition.scope, Scope.UNRESOLVED)
        self.assertEqual(len(core.evidence_for(proposition.id)), 1)

    def test_graph_adapter_preserves_direct_evidence_in_core(self):
        core = SemanticCore()
        bee = core.create_concept(label="bee")
        animal = core.create_concept(label="animal")
        adapter = GraphConceptAdapter({"BEE": bee.id, "ANIMAL": animal.id})
        edge = Edge("BEE", "IS_A", "ANIMAL", confidence=0.7,
                    evidence=["A bee is an animal."])

        core.add_claim(adapter.adapt_edge(edge))

        proposition = core.propositions()[0]
        self.assertEqual(proposition.predicate, "IS_A")
        self.assertEqual(
            core.evidence_for(proposition.id)[0].content,
            "A bee is an animal.",
        )

    def test_graph_adapter_preserves_inference_premises_as_proposition_ids(self):
        core = SemanticCore()
        bee = core.create_concept()
        animal = core.create_concept()
        living_thing = core.create_concept()
        adapter = GraphConceptAdapter({
            "BEE": bee.id,
            "ANIMAL": animal.id,
            "LIVING_THING": living_thing.id,
        })
        edge = Edge(
            "BEE", "IS_A", "LIVING_THING",
            confidence=0.49,
            inferred=True,
            derivation="IS_A transitivity",
            premises=[
                ("BEE", "IS_A", "ANIMAL"),
                ("ANIMAL", "IS_A", "LIVING_THING"),
            ],
        )

        core.add_claim(adapter.adapt_edge(edge))

        conclusion = next(
            item for item in core.propositions()
            if item.predicate == "IS_A"
            and any(argument.referent == bee.id for argument in item.arguments)
            and any(argument.referent == living_thing.id for argument in item.arguments)
        )
        derivation = core.derivations_for(conclusion.id)[0]
        self.assertEqual(len(derivation.premises), 2)
        self.assertEqual(derivation.confidence, 0.49)
        self.assertTrue(all(core.get_proposition(item) for item in derivation.premises))

    def test_unknown_graph_symbol_is_not_silently_registered(self):
        core = SemanticCore()
        bee = core.create_concept()
        adapter = GraphConceptAdapter({"BEE": bee.id})
        edge = Edge("BEE", "IS_A", "ANIMAL", evidence=["evidence"])

        with self.assertRaisesRegex(KeyError, "ANIMAL"):
            adapter.adapt_edge(edge)

    def test_existing_graph_can_supply_edges_without_migration(self):
        graph = KnowledgeGraph()
        graph.teach_triple(Triple("BEE", "IS_A", "ANIMAL"), "A bee is an animal.")
        edge = graph.query("BEE", "IS_A", "ANIMAL")
        assert edge is not None
        core = SemanticCore()
        bee = core.create_concept()
        animal = core.create_concept()

        core.add_claim(
            GraphConceptAdapter({"BEE": bee.id, "ANIMAL": animal.id}).adapt_edge(edge)
        )

        self.assertEqual(len(core.propositions()), 1)


if __name__ == "__main__":
    unittest.main()
