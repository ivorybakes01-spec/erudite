from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from eru.knowledge.conceptnet_base import ConceptNetEnglish
from eru.knowledge.conceptnet_quality import audit_database


class ConceptNetQualityTests(unittest.TestCase):
    def _database(self, root: Path) -> Path:
        source = root / "source.tsv"
        rows = [
            ("/a/1", "/r/Antonym", "/c/en/cat/n", "/c/en/cat/n", {"weight": 9, "dataset": "/d/verbosity"}),
            ("/a/2", "/r/IsA", "/c/en/dog/n", "/c/en/animal/n", {"weight": 0.2, "dataset": "/d/wordnet"}),
            ("/a/3", "/r/Synonym", "/c/en/feline/n", "/c/en/cat/n", {"weight": 2, "dataset": "/d/wiktionary"}),
            ("/a/4", "/r/RelatedTo", "/c/en/tree/n", "/c/en/plant/n", {"weight": 5, "dataset": "/d/unknown"}),
            ("/a/5", "/r/Synonym", "/c/en/dog/n", "/c/en/animal/n", {"weight": 1, "dataset": "/d/wordnet"}),
            ("/a/6", "/r/Antonym", "/c/en/dog/n", "/c/en/animal/n", {"weight": 1, "dataset": "/d/verbosity"}),
        ]
        source.write_text("".join(
            "\t".join((uri, rel, start, end, json.dumps(meta))) + "\n"
            for uri, rel, start, end, meta in rows
        ), encoding="utf-8")
        database = root / "conceptnet.sqlite3"
        ConceptNetEnglish.import_tsv(source, database)
        return database

    def test_audit_preserves_assertions_and_flags_suspicious_semantics(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            database = self._database(Path(temporary))
            with sqlite3.connect(database) as db:
                before = db.execute("SELECT * FROM assertions ORDER BY assertion_uri").fetchall()
            report = audit_database(database, batch_size=1)
            resource = ConceptNetEnglish(database)
            with sqlite3.connect(database) as db:
                after = db.execute("SELECT * FROM assertions ORDER BY assertion_uri").fetchall()
                flags = db.execute(
                    "SELECT flags_json FROM assertion_quality WHERE assertion_uri='/a/1'"
                ).fetchone()[0]
            self.assertEqual(before, after)
            self.assertEqual(report["assertions"], 6)
            self.assertEqual(report["annotated_assertions"], 6)
            self.assertEqual(report["review_queue_open"], 3)
            self.assertIn("ANTONYM_SAME_CONCEPT", json.loads(flags))
            conflict = resource.get_assertion("/a/5")
            self.assertEqual(conflict["relation_uri"], "/r/Synonym")
            with sqlite3.connect(database) as db:
                conflict_flags = db.execute(
                    "SELECT flags_json FROM assertion_quality WHERE assertion_uri='/a/5'"
                ).fetchone()[0]
            self.assertIn("CONFLICTING_SYNONYM_ANTONYM_PAIR", json.loads(conflict_flags))
            self.assertEqual(report["approved_assertions"], 0)

    def test_source_reliability_is_separate_from_weight_and_lookup_is_stable(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            database = self._database(Path(temporary))
            audit_database(database)
            resource = ConceptNetEnglish(database)
            results = resource.lookup("cat")
            self.assertEqual([r["assertion_uri"] for r in results], ["/a/1", "/a/3"])
            self.assertEqual(results[0]["source_weight"], 9.0)
            self.assertEqual(results[0]["source_reliability"], "COMMUNITY_CONTRIBUTED")
            self.assertIn("not truth", results[0]["weight_semantics"])
            self.assertEqual(results[0]["adjudication_status"], "NOT_ADJUDICATED")
            self.assertTrue(results[0]["review_required"])
            self.assertEqual(len(resource.review_queue()), 3)
            self.assertEqual(resource.approved_assertions(), ())

    def test_invalid_review_filters_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            database = self._database(Path(temporary))
            audit_database(database)
            resource = ConceptNetEnglish(database)
            with self.assertRaises(ValueError):
                resource.review_queue(status="APPROVED")
            with self.assertRaises(ValueError):
                resource.approved_assertions(limit=0)


if __name__ == "__main__":
    unittest.main()
