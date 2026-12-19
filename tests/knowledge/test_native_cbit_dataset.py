from __future__ import annotations

import json
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.inference_rules import category_transitivity_rule
from eru.knowledge.core.semantic_core import Polarity, PropositionAssessment, Quantification, Scope
from eru.knowledge.lexical_base import OpenEnglishWordNet
from eru.knowledge.native_cbit_index import NativeCBitIndex
from eru.knowledge.native_cbit_dataset import (
    compile_noun_taxonomy,
    compile_wordnet,
    install_native_dataset,
    read_native_dataset,
    write_native_dataset,
)
from eru.runtime.interactive import handle_base


def _write(path: Path, value: object) -> None:
    path.write_text(json.dumps(value), encoding="utf-8")


class NativeCBitDatasetTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        root = Path(self.temporary.name)
        self.source_dir = root / "source"
        self.source_dir.mkdir()
        self.database = root / "source.sqlite3"
        _write(self.source_dir / "noun.lower.json", {
            "source-child-id": {
                "partOfSpeech": "n", "members": ["zorb"],
                "definition": ["a small fictional creature"],
                "hypernym": ["source-middle-id"],
            },
            "source-middle-id": {
                "partOfSpeech": "n", "members": ["narp"],
                "definition": ["a fictional category"],
                "hypernym": ["source-root-id"],
            },
            "source-root-id": {
                "partOfSpeech": "n", "members": ["entity"],
                "definition": ["something that exists"],
            },
        })
        _write(self.source_dir / "entries-z.json", {
            name: {"n": {"sense": [{"id": f"source-sense-{name}", "synset": sid}]}}
            for name, sid in (("zorb", "source-child-id"), ("narp", "source-middle-id"), ("entity", "source-root-id"))
        })
        OpenEnglishWordNet.import_json(self.source_dir, self.database)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_compile_and_load_taxonomy_as_native_cbits_without_runtime_lexicon(self) -> None:
        native = compile_noun_taxonomy(OpenEnglishWordNet(self.database))
        encoded = json.dumps(native)
        self.assertNotIn("source-child-id", encoded)
        self.assertNotIn("source-sense-zorb", encoded)
        self.assertEqual(native["counts"]["noun_synsets"], 3)
        self.assertEqual(native["counts"]["hypernym_cbits"], 2)
        taxonomy = [item for item in native["cbits"] if item["predicate"] == "IS_A"]
        self.assertTrue(all(item["scope"] == Scope.KIND.value for item in taxonomy))
        self.assertTrue(all(item["quantification"] == Quantification.EVERY.value for item in taxonomy))
        self.assertTrue(all(item["polarity"] == Polarity.POSITIVE.value for item in taxonomy))

        with tempfile.TemporaryDirectory() as directory:
            dataset_path = Path(directory) / "noun-cbits.json.gz"
            write_native_dataset(native, dataset_path)
            loaded = read_native_dataset(dataset_path)
            dev = DeveloperInterface()
            imported = dev.load_native_knowledge(str(dataset_path))
            self.assertEqual(imported["cbits"], len(native["cbits"]))
            dev.register_rule(category_transitivity_rule(predicate="IS_A"))
            result = dev.infer()

        self.assertTrue(result.converged)
        inferred = [
            item for item in result.inferences
            if item.conclusion.predicate == "IS_A"
            and dev.workspace.reasoner.core.resolve_referent(item.conclusion.subject).label.startswith("zorb [noun sense")
            and dev.workspace.reasoner.core.resolve_referent(item.conclusion.object).label.startswith("entity [noun sense")
        ]
        self.assertEqual(len(inferred), 1)
        self.assertEqual(
            dev.inspect(inferred[0].conclusion.id).assessment,
            PropositionAssessment.INFERRED,
        )
        explanation = dev.explain(inferred[0].conclusion.id)
        self.assertTrue(any("derived by universal category transitivity" in step for step in explanation.steps))
        self.assertTrue(any("no confidence" in item for item in explanation.uncertainty))
        self.assertFalse(loaded["metadata"]["runtime_source_dependency"])

    def test_compile_all_wordnet_senses_links_forms_and_relations(self) -> None:
        _write(self.source_dir / "verb.motion.json", {
            "source-run-id": {
                "partOfSpeech": "v", "members": ["run"],
                "definition": ["move at a speed faster than a walk"],
                "entails": ["source-move-id"],
            },
            "source-move-id": {
                "partOfSpeech": "v", "members": ["move"],
                "definition": ["change location"],
            },
        })
        _write(self.source_dir / "entries-r.json", {
            "run": {"v": {"sense": [{"id": "source-sense-run", "synset": "source-run-id"}]}},
            "move": {"v": {"sense": [{"id": "source-sense-move", "synset": "source-move-id"}]}},
        })
        OpenEnglishWordNet.import_json(
            self.source_dir, self.database, replace_existing=True
        )
        native = compile_wordnet(OpenEnglishWordNet(self.database))
        self.assertEqual(native["counts"]["synsets"], 5)
        self.assertEqual(native["counts"]["noun_synsets"], 3)
        self.assertEqual(native["counts"]["verb_synsets"], 2)
        self.assertEqual(native["counts"]["has_sense_cbits"], 5)
        self.assertEqual(native["counts"]["is_a_cbits"], 2)
        self.assertEqual(native["counts"]["entails_cbits"], 1)
        self.assertFalse(native["metadata"]["runtime_source_dependency"])

        dev = DeveloperInterface()
        dev.workspace.install_native_knowledge(native)
        index = NativeCBitIndex(
            dev.workspace.reasoner.core, dev.workspace.reasoner.core.cbits()
        )
        self.assertEqual(index.lookup("run", part_of_speech="v")[0].sense.label.split(" [")[0], "run")
        self.assertEqual(index.lookup("run", part_of_speech="n"), ())

    def test_import_is_idempotent_and_ambiguous_forms_keep_separate_senses(self) -> None:
        native = compile_noun_taxonomy(OpenEnglishWordNet(self.database))
        reasoner = DeveloperInterface().workspace.reasoner
        first = install_native_dataset(reasoner, native)
        second = install_native_dataset(reasoner, native)
        self.assertGreater(first["evidence"], 0)
        self.assertEqual(second["cbits"], 0)
        self.assertEqual(second["evidence"], 0)
        senses = [item for item in native["cbits"] if item["predicate"] == "HAS_SENSE"]
        self.assertEqual(len(senses), 3)

    def test_interactive_base_command_shows_matching_cbit_senses(self) -> None:
        native = compile_noun_taxonomy(OpenEnglishWordNet(self.database))
        dev = DeveloperInterface()
        dev.workspace.install_native_knowledge(native)
        output = io.StringIO()
        with redirect_stdout(output):
            handle_base(dev, "zorb")
        rendered = output.getvalue()
        self.assertIn("zorb [lexical form, noun]", rendered)
        self.assertIn("HAS_SENSE", rendered)
        self.assertIn("zorb [noun sense 1]", rendered)


if __name__ == "__main__":
    unittest.main()
