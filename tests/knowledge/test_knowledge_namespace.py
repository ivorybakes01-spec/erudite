from __future__ import annotations

import subprocess
import sys
import unittest


class KnowledgeNamespaceTests(unittest.TestCase):
    def test_importing_namespace_does_not_eagerly_import_core_modules(self) -> None:
        script = (
            "import sys; import eru.knowledge; "
            "assert not any(name.startswith('eru.knowledge.core.') "
            "for name in sys.modules)"
        )
        result = subprocess.run(
            [sys.executable, "-c", script],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_public_reasoner_export_is_loaded_on_access_and_cached(self) -> None:
        import eru.knowledge as knowledge
        from eru.knowledge.core.triple_reasoner import TripleReasoner

        self.assertIn("TripleReasoner", knowledge.__all__)
        self.assertIs(knowledge.TripleReasoner, TripleReasoner)
        self.assertIs(knowledge.TripleReasoner, TripleReasoner)

    def test_every_declared_public_export_resolves(self) -> None:
        import eru.knowledge as knowledge

        for name in knowledge.__all__:
            with self.subTest(name=name):
                self.assertIsNotNone(getattr(knowledge, name))

    def test_unknown_attribute_raises_normal_attribute_error(self) -> None:
        import eru.knowledge as knowledge

        with self.assertRaises(AttributeError):
            _ = knowledge.not_a_knowledge_export

    def test_dir_includes_lazy_public_exports(self) -> None:
        import eru.knowledge as knowledge

        self.assertIn("TripleReasoner", dir(knowledge))


if __name__ == "__main__":
    unittest.main()
