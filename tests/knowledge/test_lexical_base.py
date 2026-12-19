from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from eru.knowledge.lexical_base import OpenEnglishWordNet
from eru.knowledge.core.reasoning_workspace import ReasoningWorkspace


def _write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload), encoding="utf-8")


class OpenEnglishWordNetTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.database = self.root / "index.sqlite3"
        _write_json(self.source / "noun.animal.json", {
            "00000001-n": {
                "partOfSpeech": "n", "members": ["dog"],
                "definition": ["a domesticated canine"],
                "example": ["The dog barked."], "hypernym": ["00000002-n"],
            },
        })
        _write_json(self.source / "noun.Tops.json", {
            "00000002-n": {
                "partOfSpeech": "n", "members": ["animal"],
                "definition": ["a living organism"],
            },
        })
        _write_json(self.source / "entries-d.json", {
            "dog": {"n": {"form": ["dogged", "dogging"],
                            "sense": [{"id": "dog%1:05:00::", "synset": "00000001-n"}]}},
        })
        _write_json(self.source / "entries-a.json", {
            "animal": {"n": {"sense": [{"id": "animal%1:03:00::", "synset": "00000002-n"}]}},
        })

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_import_lookup_and_source_metadata(self) -> None:
        summary = OpenEnglishWordNet.import_json(self.source, self.database)
        self.assertEqual(summary["synset_count"], 2)
        self.assertEqual(summary["sense_count"], 2)
        resource = OpenEnglishWordNet(self.database)
        senses = resource.lookup("DOG", part_of_speech="n")
        self.assertEqual(len(senses), 1)
        self.assertEqual(senses[0].definition, "a domesticated canine")
        self.assertEqual(senses[0].examples, ("The dog barked.",))
        self.assertEqual(resource.lookup("DOGGED", part_of_speech="n")[0].lemma, "dog")
        self.assertEqual(resource.metadata()["license"], "CC BY 4.0")

    def test_hypernym_walk_and_explicit_budget(self) -> None:
        OpenEnglishWordNet.import_json(self.source, self.database)
        resource = OpenEnglishWordNet(self.database)
        result = resource.hypernym_closure("00000001-n")
        self.assertTrue(result.complete)
        self.assertEqual(result.ancestors[0][1].members, ("animal",))
        limited = resource.hypernym_closure("00000001-n", max_nodes=1)
        self.assertTrue(limited.complete)
        with self.assertRaises(ValueError):
            resource.hypernym_closure("00000001-n", max_nodes=0)

    def test_existing_database_is_not_replaced_accidentally(self) -> None:
        OpenEnglishWordNet.import_json(self.source, self.database)
        with self.assertRaises(FileExistsError):
            OpenEnglishWordNet.import_json(self.source, self.database)

    def test_missing_index_explains_how_to_build_it(self) -> None:
        with self.assertRaisesRegex(FileNotFoundError, "import-json"):
            OpenEnglishWordNet(self.root / "missing.sqlite3")

    def test_workspace_adds_wordnet_sense_candidates_without_resolving_them(self) -> None:
        OpenEnglishWordNet.import_json(self.source, self.database)
        workspace = ReasoningWorkspace(lexical_base=OpenEnglishWordNet(self.database))
        observation = workspace.observe_cbit("dog", "IS_A", "animal")
        candidates = observation.understanding.lexical_candidates
        self.assertIn("SUBJECT", {item.component_role for item in candidates})
        self.assertIn("OBJECT", {item.component_role for item in candidates})
        self.assertFalse(observation.understanding.predicate_recognized)
        self.assertIn("PREDICATE:IS_A", observation.understanding.unknown_parts)
        self.assertEqual(workspace.reasoner.core.evidence_for(observation.cbit.id), ())


if __name__ == "__main__":
    unittest.main()
