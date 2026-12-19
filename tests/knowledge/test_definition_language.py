from __future__ import annotations

import unittest

from eru.dev.interface import CBitInput, DeveloperInterface
from eru.knowledge.core.definition_language import (
    compile_definition_sentence,
    parse_definition_sentence,
)


class DefinitionLanguageTests(unittest.TestCase):
    def test_supported_sentence_maps_to_native_conditions(self) -> None:
        parsed = parse_definition_sentence("A zorb is a narp that is glinting.")
        self.assertTrue(parsed.supported)
        self.assertEqual(parsed.definition.concept, "ZORB")
        self.assertEqual(
            [(item.relation, item.value) for item in parsed.definition.conditions],
            [("IS_A", "NARP"), ("HAS_PROPERTY", "GLINTING")],
        )

    def test_definition_translation_then_application(self) -> None:
        dev = DeveloperInterface()
        translated = compile_definition_sentence(
            dev.workspace.reasoner,
            "A zorb is a narp that is glinting.",
            source="test-definition",
        )
        self.assertIsNotNone(translated.compiled)
        self.assertEqual([item.size.value for item in translated.compiled.definition_cbites], ["QUAD", "QUAD"])
        dev.register_rule(translated.compiled.rule)
        dev.assert_cbit(CBitInput("KIVA", "IS_A", "NARP"), source="test:kiva")
        dev.assert_cbit(CBitInput("KIVA", "HAS_PROPERTY", "GLINTING"), source="test:kiva")
        result = dev.infer()
        self.assertEqual(len(result.inferences), 1)
        self.assertEqual(result.inferences[0].conclusion.predicate, "IS_A")
        target = dev.workspace.reasoner.core.resolve_referent(
            result.inferences[0].conclusion.object
        )
        self.assertEqual(target.label, "ZORB")

    def test_unsupported_language_is_not_guessed(self) -> None:
        parsed = parse_definition_sentence("A zorb may sometimes become a narp.")
        self.assertFalse(parsed.supported)
        self.assertIsNone(parsed.definition)
        self.assertTrue(parsed.unresolved_text)


if __name__ == "__main__":
    unittest.main()
