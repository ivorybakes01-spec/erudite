import unittest

from eru.runtime.output import (
    OutputPipeline,
    OutputRule,
    ResponseBlock,
    ResponseDocument,
    RuleManager,
    ScopePolicy,
)


class OutputSystemTests(unittest.TestCase):
    def make_document(self) -> ResponseDocument:
        document = ResponseDocument(metadata={"source": "demo"})
        document.add_block(ResponseBlock(
            block_id="claim",
            kind="claim",
            text="Alice has an apple.",
            semantic_reference="fact:apple",
            metadata={"speaker": "alice"},
        ))
        return document

    def test_response_creation_round_trip_and_renderer(self) -> None:
        document = self.make_document()
        document.blocks[0].status = "SUPPORTED"
        document.blocks[0].confidence = 0.9

        self.assertIn("Alice has an apple.", document.render())
        self.assertIn("SUPPORTED", document.render())
        restored = ResponseDocument.from_dict(document.to_dict())
        self.assertEqual(restored.to_dict(), document.to_dict())

    def test_rule_manager_registration_and_scope_policy(self) -> None:
        rule = OutputRule(
            identifier="demo-rule",
            description="Demo rule",
            kind="text",
            scope_policy=ScopePolicy.TEXT_ONLY,
            parameters={"target": "a", "insert": "1"},
        )
        manager = RuleManager([rule])

        self.assertTrue(rule.is_active())
        self.assertEqual(manager.get("demo-rule"), rule)
        self.assertEqual(manager.iter_active()[0].identifier, "demo-rule")

    def test_text_rule_applies_to_text_only_and_disabling_restores_output(self) -> None:
        document = self.make_document()
        rule = OutputRule(
            identifier="insert-before-a",
            description="Insert 1 before lowercase a.",
            kind="text",
            priority=10,
            parameters={"target": "a", "insert": "1"},
        )

        result = OutputPipeline(RuleManager([rule])).apply(document)
        self.assertEqual(result.original.blocks[0].text, "Alice has an apple.")
        self.assertEqual(result.current.blocks[0].text, "Alice h1as 1an 1apple.")
        self.assertEqual(result.validate(), [])

        disabled = OutputRule(
            identifier="disabled-rule",
            description="Disabled rule",
            kind="text",
            active=False,
            priority=10,
            parameters={"target": "a", "insert": "1"},
        )
        restored = OutputPipeline(RuleManager([disabled])).apply(document)
        self.assertEqual(restored.current.blocks[0].text, "Alice has an apple.")

    def test_independent_rules_can_compose_and_ordering_affects_output(self) -> None:
        document = self.make_document()
        insert_rule = OutputRule(
            identifier="insert-before-a",
            description="Insert 1 before lowercase a.",
            kind="text",
            priority=10,
            parameters={"target": "a", "insert": "1"},
        )
        title_rule = OutputRule(
            identifier="title-case",
            description="Title-case the text",
            kind="text",
            priority=20,
            parameters={"target": "all"},
            handler=lambda text, params: text.title(),
        )

        result = OutputPipeline(RuleManager([insert_rule, title_rule])).apply(document)
        self.assertEqual(result.current.blocks[0].text, "Alice H1As 1An 1Apple.")

        lower_priority = OutputRule(
            identifier="title-case-lower",
            description="Lower-priority title-case",
            kind="text",
            priority=0,
            parameters={"target": "all"},
            handler=lambda text, params: text.title(),
        )
        result2 = OutputPipeline(RuleManager([title_rule, lower_priority])).apply(document)
        self.assertEqual(result2.current.blocks[0].text, "Alice Has An Apple.")

    def test_validation_detects_missing_semantic_reference(self) -> None:
        document = self.make_document()
        document.blocks[0].semantic_reference = "missing-block"

        issues = document.validate()
        self.assertTrue(any("missing semantic target" in issue for issue in issues))

    def test_semantic_reference_and_metadata_are_preserved_during_text_editing(self) -> None:
        document = self.make_document()
        rule = OutputRule(
            identifier="insert-before-a",
            description="Insert 1 before lowercase a.",
            kind="text",
            priority=10,
            parameters={"target": "a", "insert": "1"},
        )

        result = OutputPipeline(RuleManager([rule])).apply(document)
        block = result.current.blocks[0]
        self.assertEqual(block.semantic_reference, "fact:apple")
        self.assertEqual(block.metadata, {"speaker": "alice"})

    def test_pipeline_rejects_invalid_or_non_applicable_transformations(self) -> None:
        document = self.make_document()
        illegal_rule = OutputRule(
            identifier="no-op",
            description="Unsupported rule target",
            kind="text",
            priority=10,
            parameters={"target": "z", "insert": "1"},
        )

        result = OutputPipeline(RuleManager([illegal_rule])).apply(document)
        self.assertEqual(result.current.blocks[0].text, "Alice has an apple.")
        self.assertTrue(any(record.status == "skipped" for record in result.records))

    def test_original_response_is_preserved_for_undo(self) -> None:
        document = self.make_document()
        rule = OutputRule(
            identifier="insert-before-a",
            description="Insert 1 before lowercase a.",
            kind="text",
            priority=10,
            parameters={"target": "a", "insert": "1"},
        )

        result = OutputPipeline(RuleManager([rule])).apply(document)
        self.assertEqual(result.original.blocks[0].text, "Alice has an apple.")
        self.assertEqual(result.current.blocks[0].text, "Alice h1as 1an 1apple.")


if __name__ == "__main__":
    unittest.main()
