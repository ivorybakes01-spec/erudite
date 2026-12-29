from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from eru.dev.interface import DeveloperInterface
from eru.contracts.cbit import CBitInput
from eru.knowledge.core.curated_knowledge_import import main
from eru.knowledge.core.humanities_knowledge import humanities_knowledge_v1
from eru.knowledge.core.general_knowledge import general_knowledge_v1


class CuratedKnowledgeImportTests(unittest.TestCase):
    def test_cli_persists_both_catalogs_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "workspace.json"
            first_output = io.StringIO()
            with contextlib.redirect_stdout(first_output):
                self.assertEqual(main(["--workspace", str(path)]), 0)
            self.assertTrue(path.is_file())
            first = DeveloperInterface.load(str(path))
            expected = len(general_knowledge_v1()) + len(humanities_knowledge_v1())
            self.assertIn(f"Catalog entries: {expected}", first_output.getvalue())

            second_output = io.StringIO()
            with contextlib.redirect_stdout(second_output):
                self.assertEqual(main(["--workspace", str(path)]), 0)
            second = DeveloperInterface.load(str(path))
            self.assertIn("new evidence: 0", second_output.getvalue())
            self.assertIn(f"reused evidence: {expected}", second_output.getvalue())
            self.assertEqual(
                len(first.workspace.reasoner.core.propositions()),
                len(second.workspace.reasoner.core.propositions()),
            )

    def test_cli_preserves_existing_workspace_knowledge(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "workspace.json"
            interface = DeveloperInterface()
            observed = interface.observe(CBitInput("CUSTOM_ENTITY", "HAS_PROPERTY", "CUSTOM_PROPERTY"))
            original_id = str(observed.cbit.proposition.id)
            interface.save(str(path))

            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(
                    main(["--workspace", str(path), "--catalog", "humanities"]),
                    0,
                )
            restored = DeveloperInterface.load(str(path))
            self.assertEqual(
                restored.inspect(original_id).proposition.id,
                observed.cbit.proposition.id,
            )


if __name__ == "__main__":
    unittest.main()
