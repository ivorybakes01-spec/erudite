import unittest
from dataclasses import replace

from eru.knowledge.core.semantic_dataset import (
    CanonicalEdge,
    CanonicalGraph,
    CommunicativeAct,
    DatasetRecord,
    ReifiedStatement,
    SemanticExpression,
    SemanticCanonicalizer,
    SemanticGrader,
    canonical_entity_id,
    dataset_summary,
    expression_reified_fields,
    generate_phase2_dataset,
    graph_from_expression,
    normalize_relation,
    phase1_hand_checked_examples,
    split_dataset,
    validate_dataset_record,
)


class SemanticDatasetTests(unittest.TestCase):
    def test_relation_normalization_uses_canonical_vocabulary(self):
        self.assertEqual(normalize_relation("is able to fly"), "CAN")
        self.assertEqual(normalize_relation("cannot fly"), "CANNOT")
        self.assertEqual(normalize_relation("is a bee"), "IS_A")
        self.assertEqual(normalize_relation("loves"), "LOVES")
        self.assertEqual(normalize_relation("supports"), "SUPPORTS")
        self.assertEqual(normalize_relation("teaches"), "TEACHES")
        self.assertNotEqual(normalize_relation("can"), normalize_relation("is a"))
        self.assertNotEqual(normalize_relation("loves"), normalize_relation("likes"))
        self.assertNotEqual(normalize_relation("supports"), normalize_relation("has"))

    def test_entity_identity_canonicalizes_articles_and_variants(self):
        self.assertEqual(canonical_entity_id("The bee"), "bee")
        self.assertEqual(canonical_entity_id("a bee"), "bee")
        self.assertEqual(canonical_entity_id("Bee"), "bee")
        self.assertEqual(canonical_entity_id("THE BEE"), "bee")
        self.assertEqual(canonical_entity_id("The bee"), canonical_entity_id("Bee"))
        self.assertEqual(canonical_entity_id("the bees"), "bees")
        self.assertNotEqual(canonical_entity_id("bee"), canonical_entity_id("bees"))
        self.assertNotEqual(canonical_entity_id("my book"), canonical_entity_id("the book"))
        self.assertNotEqual(canonical_entity_id("this book"), canonical_entity_id("that book"))
        self.assertNotEqual(canonical_entity_id("she"), canonical_entity_id("he"))
        self.assertEqual(canonical_entity_id("Alice"), "alice")
        self.assertEqual(canonical_entity_id("Bob"), "bob")
        self.assertNotEqual(canonical_entity_id("Alice"), canonical_entity_id("Bob"))

    def test_graph_and_reified_statement_allow_equivalent_canonical_match(self):
        expected = DatasetRecord(
            id="bee_can_fly",
            english="The bee can fly.",
            communicative_act=CommunicativeAct.ASSERTION,
            graph=CanonicalGraph.from_edges((
                ("bee", "CAN", "fly"),
            )),
            reified=ReifiedStatement("bee", "CAN", "fly"),
        )
        predicted = DatasetRecord(
            id="alt_bee_can_fly",
            english="The bee is able to fly.",
            communicative_act="ASSERTION",
            graph=CanonicalGraph.from_edges((
                CanonicalEdge("bee", "is able to", "fly"),
            )),
            reified=ReifiedStatement("bee", "is able to", "fly"),
        )

        breakdown = SemanticGrader().grade(expected, predicted)
        self.assertTrue(breakdown.overall)
        self.assertTrue(breakdown.communicative_act)
        self.assertTrue(breakdown.reification)
        self.assertEqual(
            SemanticCanonicalizer.semantic_equivalence_key(expected),
            SemanticCanonicalizer.semantic_equivalence_key(predicted),
        )

    def test_equivalent_entity_surfaces_share_same_semantic_key(self):
        expected = DatasetRecord(
            id="bee_entity_a",
            english="The bee can fly.",
            communicative_act=CommunicativeAct.ASSERTION,
            graph=CanonicalGraph.from_edges((("The bee", "CAN", "a fly"),)),
            reified=ReifiedStatement("The bee", "CAN", "a fly"),
        )
        predicted = DatasetRecord(
            id="bee_entity_b",
            english="Bee can fly.",
            communicative_act=CommunicativeAct.ASSERTION,
            graph=CanonicalGraph.from_edges((("Bee", "CAN", "fly"),)),
            reified=ReifiedStatement("Bee", "CAN", "fly"),
        )

        self.assertTrue(SemanticGrader.semantic_equivalent(expected, predicted))

    def test_question_variable_slots_are_part_of_semantic_equivalence(self):
        expected = DatasetRecord(
            id="who_owns_bicycle",
            english="Who owns the bicycle?",
            communicative_act=CommunicativeAct.QUESTION,
            graph=CanonicalGraph.from_edges((("?owner", "OWNS", "bicycle"),)),
            reified=ReifiedStatement("?owner", "OWNS", "bicycle"),
        )
        predicted = DatasetRecord(
            id="who_owns_bicycle_alt",
            english="Who owns the bicycle?",
            communicative_act=CommunicativeAct.QUESTION,
            graph=CanonicalGraph.from_edges((("?person", "OWNS", "bicycle"),)),
            reified=ReifiedStatement("?person", "OWNS", "bicycle"),
        )

        self.assertFalse(SemanticGrader().grade(expected, predicted).overall)
        self.assertFalse(SemanticGrader.semantic_equivalent(expected, predicted))

    def test_commands_and_assertions_remain_distinct(self):
        command = DatasetRecord(
            id="command_close_door",
            english="Close the door.",
            communicative_act=CommunicativeAct.COMMAND,
            graph=CanonicalGraph.from_edges((("you", "CAUSES", "door_close"),)),
            reified=ReifiedStatement("you", "CAUSES", "door_close", modality="IMPERATIVE"),
            modality="IMPERATIVE",
        )
        assertion = DatasetRecord(
            id="assertion_closed_door",
            english="You closed the door.",
            communicative_act=CommunicativeAct.ASSERTION,
            graph=CanonicalGraph.from_edges((("you", "CAUSES", "door_closed"),)),
            reified=ReifiedStatement("you", "CAUSES", "door_closed", temporality="PAST"),
            temporality="PAST",
        )

        self.assertNotEqual(command.communicative_act, assertion.communicative_act)
        self.assertFalse(SemanticGrader().grade(command, assertion).overall)

    def test_negation_and_modality_remain_distinct(self):
        can_move = DatasetRecord(
            id="can_move",
            english="The robot can move.",
            communicative_act=CommunicativeAct.ASSERTION,
            graph=CanonicalGraph.from_edges((("robot", "CAN", "move"),)),
            reified=ReifiedStatement("robot", "CAN", "move", modality="CAN"),
            modality="CAN",
        )
        will_move = DatasetRecord(
            id="will_move",
            english="The robot will move.",
            communicative_act=CommunicativeAct.ASSERTION,
            graph=CanonicalGraph.from_edges((("robot", "WILL", "move"),)),
            reified=ReifiedStatement("robot", "WILL", "move", modality="WILL"),
            modality="WILL",
        )

        self.assertNotEqual(can_move.reified.modality, will_move.reified.modality)
        self.assertFalse(SemanticGrader().grade(can_move, will_move).overall)

    def test_negation_and_modality_are_distinct(self):
        assertion = DatasetRecord(
            id="bee_can_fly",
            english="The bee can fly.",
            communicative_act=CommunicativeAct.ASSERTION,
            graph=CanonicalGraph.from_edges((("bee", "CAN", "fly"),)),
            reified=ReifiedStatement("bee", "CAN", "fly", modality="CAN"),
        )
        negated = DatasetRecord(
            id="bee_cannot_fly",
            english="The bee cannot fly.",
            communicative_act=CommunicativeAct.ASSERTION,
            graph=CanonicalGraph.from_edges((("bee", "CANNOT", "fly"),)),
            reified=ReifiedStatement("bee", "CANNOT", "fly", modality="CANNOT"),
        )

        self.assertFalse(SemanticGrader().grade(assertion, negated).overall)
        self.assertNotEqual(assertion.reified.predicate, negated.reified.predicate)

    def test_split_dataset_keeps_family_together(self):
        records = [
            DatasetRecord(
                id=f"rec-{index}",
                english=f"Sentence {index}",
                communicative_act=CommunicativeAct.ASSERTION,
                graph=CanonicalGraph.from_edges((("bee", "CAN", f"fly-{index}"),)),
                reified=ReifiedStatement("bee", "CAN", f"fly-{index}"),
            )
            for index in range(6)
        ]

        split = split_dataset(records, validation_ratio=0.2, test_ratio=0.2)
        self.assertEqual(set(split), {"train", "validation", "test"})
        total = sum(len(items) for items in split.values())
        self.assertEqual(total, 6)

    def test_dataset_record_round_trip_and_validation(self):
        record = DatasetRecord(
            id="bee_can_fly",
            english="The bee can fly.",
            communicative_act=CommunicativeAct.ASSERTION,
            graph=CanonicalGraph.from_edges((("bee", "CAN", "fly"),)),
            reified=ReifiedStatement("bee", "CAN", "fly", context="observation"),
            context="observation",
            negation=None,
            modality=None,
            temporality="PRESENT",
            entity_references=("bee", "fly"),
            notes="canonical_round_trip",
        )

        payload = record.as_dict()
        restored = DatasetRecord.from_dict(payload)
        validate_dataset_record(restored)

        self.assertEqual(restored.id, record.id)
        self.assertEqual(restored.communicative_act, record.communicative_act)
        self.assertEqual(restored.reified.as_dict(), record.reified.as_dict())
        self.assertEqual(restored.graph.canonical_key(), record.graph.canonical_key())

    def test_graph_supports_properties_and_multiple_edges(self):
        graph = CanonicalGraph.from_edges(
            (
                {"subject": "bee", "relation": "CAN", "object": "fly", "properties": {"confidence": 0.92, "status": "direct"}},
                {"subject": "bee", "relation": "LIKES", "object": "flower", "properties": {"confidence": 0.81}},
            ),
            graph_properties={"context": "garden", "status": "observation"},
        )

        self.assertEqual(len(graph.edges), 2)
        self.assertEqual(graph.edges[0].properties["confidence"], 0.92)
        self.assertEqual(graph.properties["context"], "garden")
        self.assertEqual(
            graph.as_dict()["edges"][0]["properties"]["status"],
            "direct",
        )
        updated = graph.add_edge(("bee", "OWNS", "hive"))
        self.assertEqual(len(updated.edges), 3)
        self.assertEqual({node.id for node in updated.nodes}, {"bee", "fly", "flower", "hive"})
        self.assertTrue(any(edge.subject == "bee" and edge.relation == "OWNS" and edge.object == "hive" for edge in updated.edges))

    def test_reified_metadata_remains_in_canonical_key(self):
        expected = DatasetRecord(
            id="meta_expected",
            english="The bee can fly.",
            communicative_act=CommunicativeAct.ASSERTION,
            graph=CanonicalGraph.from_edges((("bee", "CAN", "fly"),)),
            reified=ReifiedStatement(
                "bee",
                "CAN",
                "fly",
                confidence=0.92,
                source="observation_17",
                context="field_note",
                provenance={"status": "direct", "evidence": "visual"},
            ),
        )
        predicted = DatasetRecord(
            id="meta_predicted",
            english="The bee can fly.",
            communicative_act=CommunicativeAct.ASSERTION,
            graph=CanonicalGraph.from_edges((("bee", "CAN", "fly"),)),
            reified=ReifiedStatement(
                "bee",
                "CAN",
                "fly",
                confidence=0.92,
                source="observation_17",
                context="field_note",
                provenance={"status": "direct", "evidence": "visual"},
            ),
        )

        self.assertTrue(SemanticGrader().grade(expected, predicted).overall)
        self.assertEqual(expected.reified.canonical_key(), predicted.reified.canonical_key())

    def test_minimal_pair_family_tracking(self):
        assertion = DatasetRecord(
            id="mp_assertion",
            english="The bee can fly.",
            communicative_act=CommunicativeAct.ASSERTION,
            graph=CanonicalGraph.from_edges((("bee", "CAN", "fly"),)),
            reified=ReifiedStatement("bee", "CAN", "fly"),
            context="observation",
        )
        question = DatasetRecord(
            id="mp_question",
            english="Can the bee fly?",
            communicative_act=CommunicativeAct.QUESTION,
            graph=CanonicalGraph.from_edges((("bee", "CAN", "fly"),)),
            reified=ReifiedStatement("bee", "CAN", "fly"),
            context="observation",
        )

        self.assertEqual(SemanticGrader.minimal_pair_key(assertion), SemanticGrader.minimal_pair_key(question))
        summary = dataset_summary((assertion, question))
        self.assertEqual(summary["minimal_pair_count"], 1)

    def test_dataset_record_validation_rejects_mismatched_graph(self):
        record = DatasetRecord(
            id="bad_record",
            english="The bee can fly.",
            communicative_act=CommunicativeAct.ASSERTION,
            graph=CanonicalGraph.from_edges((("bee", "IS_A", "animal"),)),
            reified=ReifiedStatement("bee", "CAN", "fly"),
        )

        with self.assertRaises(ValueError):
            validate_dataset_record(record)

    def test_dataset_record_adapts_to_eru_semantic_core(self):
        record = DatasetRecord(
            id="bee_can_fly_core",
            english="The bee can fly.",
            communicative_act=CommunicativeAct.ASSERTION,
            graph=CanonicalGraph.from_edges((("bee", "CAN", "fly"),)),
            reified=ReifiedStatement("bee", "CAN", "fly", modality="CAN", temporality="PRESENT"),
            modality="CAN",
            temporality="PRESENT",
        )

        core, proposition, evidence = record.to_semantic_core()
        self.assertEqual(proposition.predicate, "CAN")
        self.assertEqual(len(core.concepts()), 2)
        self.assertGreaterEqual(len(evidence), 1)
        self.assertIn("modality=CAN", evidence[-1].content)

    def test_nested_expression_adapter_preserves_proposition_and_fact_boundary(self):
        record = next(
            item for item in phase1_hand_checked_examples()
            if item.id == "phase1-nested-belief"
        )

        core, outer, evidence = record.to_semantic_core()
        inner = core.resolve_referent(outer.referent_for_role("OBJECT"))

        self.assertEqual(outer.predicate, "BELIEVES")
        self.assertEqual(inner.predicate, "HAS")
        self.assertEqual(core.assessment_for(inner.id).value, "UNKNOWN")
        self.assertEqual(len(evidence), 1)
        question = next(
            item for item in phase1_hand_checked_examples()
            if item.id == "phase1-bee-question"
        )
        _, _, question_evidence = question.to_semantic_core()
        self.assertEqual(question_evidence, ())

    def test_dataset_record_adapter_preserves_core_semantics_without_duplicating_logic(self):
        expected = DatasetRecord(
            id="semantic_adapter_expected",
            english="The bee can fly.",
            communicative_act=CommunicativeAct.ASSERTION,
            graph=CanonicalGraph.from_edges((("bee", "CAN", "fly"),)),
            reified=ReifiedStatement("bee", "CAN", "fly"),
        )
        predicted = DatasetRecord(
            id="semantic_adapter_predicted",
            english="Bee is able to fly.",
            communicative_act=CommunicativeAct.ASSERTION,
            graph=CanonicalGraph.from_edges((("Bee", "is able to", "fly"),)),
            reified=ReifiedStatement("Bee", "is able to", "fly"),
        )

        shared_core = expected.to_semantic_core()[0]
        expected_core, expected_prop, _ = expected.to_semantic_core(shared_core)
        predicted_core, predicted_prop, _ = predicted.to_semantic_core(shared_core)
        self.assertEqual(expected_prop.id, predicted_prop.id)
        self.assertEqual(expected_prop.predicate, predicted_prop.predicate)
        self.assertEqual(expected_core.assessment_for(expected_prop.id), predicted_core.assessment_for(predicted_prop.id))

    def test_import_has_no_dataset_generation_side_effects_and_generation_is_explicit(self):
        import eru.knowledge.core.semantic_dataset as dataset_module

        self.assertFalse(hasattr(dataset_module, "PHASE2_EXAMPLES"))
        self.assertTrue(callable(generate_phase2_dataset))

    def test_hand_checked_phase_one_examples_are_structurally_valid(self):
        examples = phase1_hand_checked_examples()
        self.assertEqual(len(examples), 9)
        self.assertEqual(
            {record.communicative_act for record in examples},
            set(CommunicativeAct),
        )
        for record in examples:
            validate_dataset_record(record)

    def test_nested_expressions_preserve_argument_order_and_ids_do_not_affect_meaning(self):
        first = SemanticExpression(
            "BELIEVES",
            ("Alice", SemanticExpression("HAS", ("Mars", "life"))),
        )
        equivalent = SemanticExpression(
            "BELIEVES",
            ("ALICE", SemanticExpression("HAS", ("Mars", "life"))),
        )
        swapped = SemanticExpression(
            "BELIEVES",
            (SemanticExpression("HAS", ("Mars", "life")), "Alice"),
        )
        first_record = self._record(first, record_id="one")
        equivalent_record = self._record(equivalent, record_id="two")
        swapped_record = self._record(swapped, record_id="three")

        self.assertTrue(SemanticGrader.semantic_equivalent(first_record, equivalent_record))
        self.assertFalse(SemanticGrader.semantic_equivalent(first_record, swapped_record))
        self.assertEqual(first_record.graph.canonical_key(), graph_from_expression(first).canonical_key())
        self.assertEqual(
            DatasetRecord.from_dict(first_record.as_dict()).graph.canonical_key(),
            first_record.graph.canonical_key(),
        )

    def test_commutative_and_ordered_arguments_have_explicit_canonicalization(self):
        and_left = SemanticExpression(
            "AND",
            (SemanticExpression("LIKES", ("Alice", "Bob")), SemanticExpression("OWNS", ("Bob", "bike"))),
        )
        and_right = SemanticExpression(
            "AND",
            (SemanticExpression("OWNS", ("Bob", "bike")), SemanticExpression("LIKES", ("Alice", "Bob"))),
        )
        ordered_left = SemanticExpression("LIKES", ("Alice", "Bob"))
        ordered_right = SemanticExpression("LIKES", ("Bob", "Alice"))

        self.assertEqual(and_left.canonical_key(), and_right.canonical_key())
        self.assertNotEqual(ordered_left.canonical_key(), ordered_right.canonical_key())
        self.assertEqual(
            SemanticCanonicalizer.semantic_equivalence_key(self._record(and_left, "and1")),
            SemanticCanonicalizer.semantic_equivalence_key(self._record(and_right, "and2")),
        )

    def test_after_is_canonicalized_as_inverse_before(self):
        before = SemanticExpression("BEFORE", ("door_opening", "alarm"))
        after = SemanticExpression("AFTER", ("alarm", "door_opening"))
        before_record = self._record(before, "before")
        after_record = self._record(after, "after")

        self.assertEqual(after.operator, "BEFORE")
        self.assertEqual(after.arguments, before.arguments)
        self.assertTrue(SemanticGrader.semantic_equivalent(before_record, after_record))

        before_flat = DatasetRecord(
            "flat-before",
            "Event one happened before event two.",
            CommunicativeAct.ASSERTION,
            CanonicalGraph.from_edges((("event_one", "BEFORE", "event_two"),)),
            ReifiedStatement("event_one", "BEFORE", "event_two"),
        )
        after_flat = DatasetRecord(
            "flat-after",
            "Event two happened after event one.",
            CommunicativeAct.ASSERTION,
            CanonicalGraph.from_edges((("event_two", "AFTER", "event_one"),)),
            ReifiedStatement("event_two", "AFTER", "event_one"),
        )
        self.assertTrue(SemanticGrader().grade(before_flat, after_flat).overall)

    def test_graph_node_edge_and_metadata_order_do_not_change_equivalence(self):
        first_graph = CanonicalGraph.from_edges(
            ({
                "subject": "Alice",
                "relation": "LIKES",
                "object": "Bob",
                "properties": {"source": "review", "confidence": 0.9},
            },),
            graph_properties={"context": "social", "version": 1},
        )
        second_graph = CanonicalGraph.from_edges(
            ({
                "subject": "alice",
                "relation": "likes",
                "object": "bob",
                "properties": {"confidence": 0.9, "source": "review"},
            },),
            graph_properties={"version": 1, "context": "social"},
        )
        first = DatasetRecord(
            "first",
            "Alice likes Bob.",
            CommunicativeAct.ASSERTION,
            first_graph,
            ReifiedStatement(
                "Alice", "LIKES", "Bob",
                confidence=0.9, source="review", context="social",
            ),
            context="social",
        )
        second = DatasetRecord(
            "second",
            "Bob is liked by Alice.",
            CommunicativeAct.ASSERTION,
            second_graph,
            ReifiedStatement(
                "alice", "likes", "bob",
                confidence=0.9, source="review", context="social",
            ),
            context="social",
        )

        self.assertEqual(first_graph.canonical_key(), second_graph.canonical_key())
        self.assertTrue(SemanticGrader.semantic_equivalent(first, second))

    def test_semantic_grader_rejects_relation_argument_and_negation_mismatches(self):
        alice_likes_bob = self._record(SemanticExpression("LIKES", ("Alice", "Bob")), "likes")
        bob_likes_alice = self._record(SemanticExpression("LIKES", ("Bob", "Alice")), "swapped")
        alice_knows_bob = self._record(SemanticExpression("KNOWS", ("Alice", "Bob")), "knows")
        not_likes = self._record(
            SemanticExpression("NOT", (SemanticExpression("LIKES", ("Alice", "Bob")),)),
            "not-likes",
            negation="NEGATED",
        )

        grader = SemanticGrader()
        self.assertTrue(grader.grade(alice_likes_bob, alice_likes_bob).semantic_correspondence)
        self.assertFalse(grader.grade(alice_likes_bob, bob_likes_alice).overall)
        self.assertFalse(grader.grade(alice_likes_bob, alice_knows_bob).overall)
        self.assertFalse(grader.grade(alice_likes_bob, not_likes).overall)

    def test_structural_validity_does_not_claim_english_semantic_alignment(self):
        target = self._record(
            SemanticExpression("LIKES", ("Alice", "Bob")),
            "target",
        )
        mislabeled_english = replace(
            self._record(
                SemanticExpression("LIKES", ("Bob", "Alice")),
                "mislabeled",
            ),
            english="Alice likes Bob.",
        )

        validate_dataset_record(mislabeled_english)
        grade = SemanticGrader().grade(target, mislabeled_english)
        self.assertTrue(grade.valid_structure)
        self.assertFalse(grade.semantic_correspondence)
        self.assertFalse(grade.overall)

    def test_invalid_graph_and_unsupported_expression_are_rejected(self):
        record = self._record(SemanticExpression("CAN", ("bee", "fly")), "valid")
        malformed = replace(record, graph=CanonicalGraph.from_edges((("bee", "IS_A", "animal"),)))
        grade = SemanticGrader().grade(record, malformed)

        self.assertFalse(grade.valid_structure)
        self.assertFalse(grade.overall)
        self.assertTrue(any("does not match" in error for error in grade.errors))
        with self.assertRaisesRegex(ValueError, "unsupported semantic operator"):
            SemanticExpression("MAGICALLY_TRANSFORMS", ("bee", "fly"))
        unsupported_graph_record = replace(
            record,
            graph=CanonicalGraph.from_edges((("bee", "MAGICALLY_TRANSFORMS", "fly"),)),
            reified=ReifiedStatement("bee", "MAGICALLY_TRANSFORMS", "fly"),
            expression=None,
        )
        with self.assertRaisesRegex(ValueError, "unsupported semantic relations"):
            validate_dataset_record(unsupported_graph_record)

    def test_ambiguity_requires_and_preserves_distinct_readings(self):
        reading_one = SemanticExpression("OWNS", ("Alex", "bicycle"))
        reading_two = SemanticExpression("BORROWS", ("Alex", "bicycle"))
        example = self._record(
            SemanticExpression("AMBIGUOUS", (reading_one, reading_two)),
            "ambiguous",
            ambiguity="CONFLICTED",
            alternatives=(reading_one, reading_two),
        )
        validate_dataset_record(example)
        malformed = replace(example, alternatives=(reading_one,))

        with self.assertRaisesRegex(ValueError, "at least two"):
            validate_dataset_record(malformed)
        selected_reading = self._record(reading_one, "selected-reading")
        grade = SemanticGrader().grade(example, selected_reading)
        self.assertTrue(grade.overall)
        self.assertEqual(grade.status, "ALTERNATIVE")
        self.assertFalse(SemanticGrader.semantic_equivalent(example, selected_reading))
        unrelated_reading = self._record(
            SemanticExpression("LIKES", ("Alex", "bicycle")),
            "unlisted-reading",
        )
        self.assertEqual(
            SemanticGrader().grade(example, unrelated_reading).status,
            "MISMATCH",
        )

    def test_flat_and_expression_records_share_one_canonical_meaning(self):
        expression_record = self._record(
            SemanticExpression("CAN", ("bee", "fly")),
            "expression",
        )
        flat_record = DatasetRecord(
            id="flat",
            english="The bee can fly.",
            communicative_act=CommunicativeAct.ASSERTION,
            graph=CanonicalGraph.from_edges((("bee", "CAN", "fly"),)),
            reified=ReifiedStatement("bee", "CAN", "fly"),
        )

        grade = SemanticGrader().grade(flat_record, expression_record)
        self.assertTrue(grade.overall)
        self.assertEqual(grade.status, "MATCH")
        self.assertEqual(
            SemanticCanonicalizer.semantic_equivalence_key(flat_record),
            SemanticCanonicalizer.semantic_equivalence_key(expression_record),
        )

    def test_nested_negation_attitude_and_modality_preserve_scope(self):
        proposition = SemanticExpression("HAS", ("Mars", "life"))
        must_not = SemanticExpression(
            "MUST",
            (SemanticExpression("NOT", (proposition,)),),
        )
        not_must = SemanticExpression(
            "NOT",
            (SemanticExpression("MUST", (proposition,)),),
        )
        nested_attitude = SemanticExpression(
            "BELIEVES",
            (
                "Alice",
                SemanticExpression(
                    "CLAIMS",
                    (
                        "Bob",
                        SemanticExpression(
                            "SAYS",
                            ("Carol", proposition),
                        ),
                    ),
                ),
            ),
        )

        self.assertNotEqual(must_not.canonical_key(), not_must.canonical_key())
        self.assertEqual(len(nested_attitude.arguments), 2)
        self.assertIsInstance(nested_attitude.arguments[1], SemanticExpression)
        nested_record = self._record(nested_attitude, "nested-attitude")
        validate_dataset_record(nested_record)
        proposition_operators = {
            node.properties.get("operator")
            for node in nested_record.graph.nodes
            if node.kind == "PROPOSITION"
        }
        self.assertTrue({"CLAIMS", "SAYS", "HAS"} <= proposition_operators)
        self.assertTrue(any(
            edge.relation == "ARGUMENT" and edge.properties.get("position") == 1
            for edge in nested_record.graph.edges
        ))
        restored = DatasetRecord.from_dict(nested_record.as_dict())
        self.assertEqual(
            restored.expression.canonical_key(),
            nested_attitude.canonical_key(),
        )
        self.assertEqual(restored.graph.canonical_key(), nested_record.graph.canonical_key())

    def test_five_level_proposition_nesting_is_fully_traversable(self):
        expression = SemanticExpression("HAS", ("Mars", "life"))
        for operator, holder in (
            ("CLAIMS", "Carol"),
            ("BELIEVES", "Bob"),
            ("KNOWS", "Eve"),
            ("SAYS", "Dan"),
            ("BELIEVES", "Alice"),
        ):
            expression = SemanticExpression(operator, (holder, expression))

        record = self._record(expression, "five-level")
        validate_dataset_record(record)
        current = expression
        expected_holders = ("Alice", "Dan", "Eve", "Bob", "Carol")
        for holder in expected_holders:
            self.assertEqual(current.arguments[0], holder.casefold())
            current = current.arguments[1]
            self.assertIsInstance(current, SemanticExpression)
        self.assertEqual(current.operator, "HAS")
        self.assertEqual(current.arguments, ("mars", "life"))
        restored = DatasetRecord.from_dict(record.as_dict())
        self.assertEqual(restored.expression.canonical_key(), expression.canonical_key())

    def test_entity_cannot_alias_a_reserved_proposition_reference(self):
        proposition = SemanticExpression("HAS", ("Mars", "life"))
        proposition_record = self._record(
            SemanticExpression("BELIEVES", ("Alice", proposition)),
            "proposition-reference",
        )
        proposition_id = next(
            node.id for node in proposition_record.graph.nodes
            if node.properties.get("operator") == "HAS"
        )
        collision = SemanticExpression(
            "BELIEVES",
            (proposition_id, proposition),
        )
        with self.assertRaisesRegex(ValueError, "collides with a reserved"):
            graph_from_expression(collision)

    def test_ordered_nary_arguments_and_nested_temporal_scope(self):
        gives = SemanticExpression("GIVES", ("Alice", "Bob", "book"))
        gives_swapped = SemanticExpression("GIVES", ("Alice", "book", "Bob"))
        past_open = SemanticExpression(
            "PAST",
            (SemanticExpression("OPEN", ("Alice", "door")),),
        )
        future_ring = SemanticExpression(
            "FUTURE",
            (SemanticExpression("HAS", ("alarm", "sound")),),
        )
        before = SemanticExpression("BEFORE", (past_open, future_ring))
        after = SemanticExpression("AFTER", (future_ring, past_open))

        self.assertNotEqual(gives.canonical_key(), gives_swapped.canonical_key())
        gives_record = self._record(gives, "nary-gives")
        validate_dataset_record(gives_record)
        gives_argument_positions = {
            edge.properties["position"]
            for edge in gives_record.graph.edges
            if edge.relation == "ARGUMENT"
        }
        self.assertEqual(gives_argument_positions, {0, 1, 2})
        self.assertEqual(before.canonical_key(), after.canonical_key())
        self.assertNotEqual(
            before.canonical_key(),
            SemanticExpression("BEFORE", (future_ring, past_open)).canonical_key(),
        )

    def test_unbound_prediction_is_incomplete_not_a_match(self):
        expected = self._record(
            SemanticExpression("LIKES", ("Alice", "Bob")),
            "complete",
        )
        predicted = self._record(
            SemanticExpression("LIKES", ("Alice", "?object")),
            "incomplete",
        )

        grade = SemanticGrader().grade(expected, predicted)
        self.assertFalse(grade.overall)
        self.assertEqual(grade.status, "INCOMPLETE")
        self.assertTrue(any("unresolved" in error for error in grade.errors))

    def test_graph_metadata_and_reified_metadata_disagreement_is_rejected(self):
        inconsistent_flat = DatasetRecord(
            id="inconsistent-metadata",
            english="Alice likes Bob.",
            communicative_act=CommunicativeAct.ASSERTION,
            graph=CanonicalGraph.from_edges(({
                "subject": "Alice",
                "relation": "LIKES",
                "object": "Bob",
                "properties": {"confidence": 0.3},
            },)),
            reified=ReifiedStatement("Alice", "LIKES", "Bob", confidence=0.9),
        )
        with self.assertRaisesRegex(ValueError, "confidence metadata disagree"):
            validate_dataset_record(inconsistent_flat)

        nested = self._record(
            SemanticExpression(
                "BELIEVES",
                ("Alice", SemanticExpression("LIKES", ("Bob", "Carol"))),
            ),
            "nested-graph",
        )
        changed_nodes = tuple(
            replace(node, properties={"operator": "CLAIMS"})
            if node.kind == "PROPOSITION"
            else node
            for node in nested.graph.nodes
        )
        changed_graph = replace(nested.graph, nodes=changed_nodes)
        with self.assertRaisesRegex(ValueError, "does not match semantic expression"):
            validate_dataset_record(replace(nested, graph=changed_graph))

    def test_grader_reports_missing_expected_metadata_and_unsupported_graphs(self):
        expected = DatasetRecord(
            id="expected-metadata",
            english="Alice likes Bob.",
            communicative_act=CommunicativeAct.ASSERTION,
            graph=CanonicalGraph.from_edges((("Alice", "LIKES", "Bob"),)),
            reified=ReifiedStatement(
                "Alice",
                "LIKES",
                "Bob",
                confidence=0.8,
                source="witness",
                provenance={"evidence": "direct"},
            ),
        )
        predicted = DatasetRecord(
            id="missing-metadata",
            english="Alice likes Bob.",
            communicative_act=CommunicativeAct.ASSERTION,
            graph=CanonicalGraph.from_edges((("Alice", "LIKES", "Bob"),)),
            reified=ReifiedStatement("Alice", "LIKES", "Bob"),
        )
        grade = SemanticGrader().grade(expected, predicted)
        self.assertFalse(grade.overall)
        self.assertEqual(grade.status, "MISMATCH")
        self.assertTrue(any("metadata" in error for error in grade.errors))

        unsupported = DatasetRecord(
            id="unsupported",
            english="Alice magically transforms Bob.",
            communicative_act=CommunicativeAct.ASSERTION,
            graph=CanonicalGraph.from_edges((("Alice", "MAGICALLY_TRANSFORMS", "Bob"),)),
            reified=ReifiedStatement("Alice", "MAGICALLY_TRANSFORMS", "Bob"),
        )
        unsupported_grade = SemanticGrader().grade(expected, unsupported)
        self.assertFalse(unsupported_grade.valid_structure)
        self.assertEqual(unsupported_grade.status, "UNSUPPORTED")

    def test_malformed_operator_arities_and_flat_compound_statements_are_rejected(self):
        proposition = SemanticExpression("LIKES", ("Alice", "Bob"))
        with self.assertRaisesRegex(ValueError, "NOT requires exactly one"):
            SemanticExpression("NOT", (proposition, "extra"))
        with self.assertRaisesRegex(ValueError, "requires at least two"):
            SemanticExpression("AND", (proposition,))
        with self.assertRaisesRegex(TypeError, "requires a proposition"):
            SemanticExpression("NOT", ("Alice",))

        flat_not = DatasetRecord(
            id="flat-not",
            english="Alice does not like Bob.",
            communicative_act=CommunicativeAct.ASSERTION,
            graph=CanonicalGraph.from_edges((("Alice", "NOT", "Bob"),)),
            reified=ReifiedStatement("Alice", "NOT", "Bob"),
        )
        with self.assertRaisesRegex(ValueError, "requires a compositional"):
            validate_dataset_record(flat_not)

    def test_ambiguity_rejects_duplicate_and_unlisted_nested_readings(self):
        first = SemanticExpression(
            "BELIEVES",
            ("Alice", SemanticExpression("LIKES", ("Bob", "Carol"))),
        )
        second = SemanticExpression(
            "BELIEVES",
            ("Alice", SemanticExpression("OWNS", ("Bob", "book"))),
        )
        duplicate = self._record(
            SemanticExpression("AMBIGUOUS", (first, first)),
            "duplicate-ambiguity",
            ambiguity="PROVISIONAL",
            alternatives=(first, first),
        )
        with self.assertRaisesRegex(ValueError, "must be distinct"):
            validate_dataset_record(duplicate)

        partial = self._record(
            SemanticExpression("AMBIGUOUS", (first, second)),
            "partial-ambiguity",
            ambiguity="PROVISIONAL",
            alternatives=(first, second),
        )
        predicted = self._record(
            SemanticExpression(
                "AMBIGUOUS",
                (
                    first,
                    SemanticExpression(
                        "BELIEVES",
                        ("Alice", SemanticExpression("LIKES", ("Bob", "?object"))),
                    ),
                ),
            ),
            "partial-prediction",
            ambiguity="PROVISIONAL",
            alternatives=(
                first,
                SemanticExpression(
                    "BELIEVES",
                    ("Alice", SemanticExpression("LIKES", ("Bob", "?object"))),
                ),
            ),
        )
        grade = SemanticGrader().grade(partial, predicted)
        self.assertEqual(grade.status, "INCOMPLETE")
        self.assertFalse(grade.overall)

    def test_nested_ambiguity_accepts_only_an_explicit_nested_reading(self):
        likes = SemanticExpression("LIKES", ("Bob", "Carol"))
        owns = SemanticExpression("OWNS", ("Bob", "book"))
        expected = self._record(
            SemanticExpression(
                "BELIEVES",
                ("Alice", SemanticExpression("AMBIGUOUS", (likes, owns))),
            ),
            "nested-ambiguous",
        )
        selected = self._record(
            SemanticExpression("BELIEVES", ("Alice", likes)),
            "nested-selected",
        )
        unlisted = self._record(
            SemanticExpression(
                "BELIEVES",
                ("Alice", SemanticExpression("HAS", ("Mars", "life"))),
            ),
            "nested-unlisted",
        )

        selected_grade = SemanticGrader().grade(expected, selected)
        self.assertTrue(selected_grade.overall)
        self.assertEqual(selected_grade.status, "ALTERNATIVE")
        self.assertEqual(
            SemanticGrader().grade(expected, unlisted).status,
            "MISMATCH",
        )
        self.assertFalse(SemanticGrader.semantic_equivalent(expected, selected))

    def test_commutative_composition_keeps_nested_alternatives_order_independent(self):
        likes = SemanticExpression("LIKES", ("Bob", "Carol"))
        owns = SemanticExpression("OWNS", ("Bob", "book"))
        separate_fact = SemanticExpression("HAS", ("Alice", "garden"))
        expected = self._record(
            SemanticExpression(
                "AND",
                (SemanticExpression("AMBIGUOUS", (likes, owns)), separate_fact),
            ),
            "ambiguous-conjunction",
        )
        selected = self._record(
            SemanticExpression("AND", (separate_fact, owns)),
            "selected-conjunction",
        )

        grade = SemanticGrader().grade(expected, selected)
        self.assertTrue(grade.overall)
        self.assertEqual(grade.status, "ALTERNATIVE")

    def test_flat_graph_expression_equivalence_is_leakage_safe_and_deterministic(self):
        flat = DatasetRecord(
            id="flat-can",
            english="The bee can fly.",
            communicative_act=CommunicativeAct.ASSERTION,
            graph=CanonicalGraph.from_edges((("bee", "CAN", "fly"),)),
            reified=ReifiedStatement("bee", "CAN", "fly"),
        )
        expression = self._record(
            SemanticExpression("CAN", ("bee", "fly")),
            "expression-can",
        )
        first_split = split_dataset((flat, expression), seed=11)
        second_split = split_dataset((flat, expression), seed=11)
        first_assignments = {
            record.id: split_name
            for split_name, records in first_split.items()
            for record in records
        }
        second_assignments = {
            record.id: split_name
            for split_name, records in second_split.items()
            for record in records
        }
        self.assertEqual(first_assignments, second_assignments)
        self.assertEqual(first_assignments["flat-can"], first_assignments["expression-can"])
        distinct_records = tuple(
            self._record(
                SemanticExpression("HAS", ("person", f"item-{index}")),
                f"distinct-{index}",
            )
            for index in range(8)
        )
        first = split_dataset(distinct_records, seed=7)
        second = split_dataset(distinct_records, seed=7)
        self.assertEqual(
            {
                name: [record.id for record in group]
                for name, group in first.items()
            },
            {
                name: [record.id for record in group]
                for name, group in second.items()
            },
        )
        duplicate_id_record = replace(
            distinct_records[1],
            id=distinct_records[0].id,
        )
        with self.assertRaisesRegex(ValueError, "IDs must be unique"):
            split_dataset((distinct_records[0], duplicate_id_record))

    def test_split_keeps_equivalent_records_and_paraphrase_groups_together(self):
        base = self._record(SemanticExpression("CAN", ("bee", "fly")), "base")
        equivalent = self._record(SemanticExpression("CAN", ("bee", "fly")), "equivalent")
        different_but_grouped = replace(
            self._record(SemanticExpression("CAN", ("bird", "fly")), "paraphrase"),
            paraphrase_group="bee-flight",
        )
        base = replace(base, paraphrase_group="bee-flight")
        records = [base, equivalent, different_but_grouped]
        split = split_dataset(records)
        assigned = {
            record.id: split_name
            for split_name, group in split.items()
            for record in group
        }

        self.assertEqual(assigned["base"], assigned["equivalent"])
        self.assertEqual(assigned["base"], assigned["paraphrase"])

    @staticmethod
    def _record(
        expression,
        record_id,
        *,
        negation=None,
        modality=None,
        temporality=None,
        ambiguity=None,
        alternatives=(),
    ):
        subject, predicate, obj = expression_reified_fields(expression)
        return DatasetRecord(
            id=record_id,
            english="hand-checked sample",
            communicative_act=CommunicativeAct.ASSERTION,
            graph=graph_from_expression(expression),
            reified=ReifiedStatement(
                subject,
                predicate,
                obj,
                negation=negation,
                modality=modality,
                temporality=temporality,
            ),
            expression=expression,
            negation=negation,
            modality=modality,
            temporality=temporality,
            ambiguity=ambiguity,
            alternatives=alternatives,
        )


if __name__ == "__main__":
    unittest.main()
