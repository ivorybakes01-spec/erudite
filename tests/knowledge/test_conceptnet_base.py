from __future__ import annotations

import gzip
import json
import tempfile
import unittest
from pathlib import Path

from eru.knowledge.conceptnet_base import ConceptNetEnglish


class ConceptNetEnglishTests(unittest.TestCase):
    def test_import_filters_english_indexes_edges_and_preserves_metadata(self) -> None:
        rows = [
            [
                "/a/test/1",
                "/r/IsA",
                "/c/en/dog/n",
                "/c/en/animal/n",
                {"weight": 2.0, "dataset": "/d/example", "license": "cc:by-sa/4.0"},
            ],
            [
                "/a/test/2",
                "/r/UsedFor",
                "/c/en/dog/n",
                "/c/en/companionship",
                {"weight": 1.5, "sources": [{"contributor": "/s/test"}]},
            ],
            [
                "/a/test/3",
                "/r/RelatedTo",
                "/c/fr/chien/n",
                "/c/en/dog/n",
                {"weight": 1.0},
            ],
            [
                "/a/test/4",
                "/r/RelatedTo",
                "/c/en/dog/n",
                "/c/fr/chien/n",
                {"weight": 1.0},
            ],
        ]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "assertions.csv.gz"
            with gzip.open(source, "wt", encoding="utf-8") as stream:
                for row in rows:
                    stream.write("\t".join([
                        row[0], row[1], row[2], row[3],
                        json.dumps(row[4], separators=(",", ":")),
                    ]) + "\n")
            database = root / "conceptnet.sqlite3"
            imported = ConceptNetEnglish.import_tsv(source, database, batch_size=1)
            resource = ConceptNetEnglish(database)

            self.assertEqual(imported["english_assertion_count"], 2)
            self.assertEqual(resource.metadata()["license"], "CC BY-SA 4.0")
            self.assertEqual(resource.metadata()["version"], "2")
            results = resource.lookup("dog")
            self.assertEqual([item["predicate"] for item in results], ["IS_A", "USED_FOR"])
            self.assertEqual(results[0]["end_term"], "animal")
            self.assertEqual(results[0]["relation_uri"], "/r/IsA")
            self.assertEqual(results[0]["metadata"]["license"], "cc:by-sa/4.0")
            filtered = resource.lookup("dog", relation="UsedFor")
            self.assertEqual(len(filtered), 1)
            self.assertEqual(resource.get_assertion("/a/test/2")["weight"], 1.5)
            self.assertEqual(resource.get_assertion("/a/test/2")["relation_uri"], "/r/UsedFor")
            self.assertEqual(resource.count_for_term("dog"), 2)
            self.assertEqual(len(resource.lookup("dog", limit=1)), 1)
            self.assertEqual(len(resource.lookup("dog", limit=None)), 2)

    def test_import_refuses_existing_index_without_replace(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "assertions.tsv"
            source.write_text("", encoding="utf-8")
            database = root / "conceptnet.sqlite3"
            ConceptNetEnglish.import_tsv(source, database)
            with self.assertRaises(FileExistsError):
                ConceptNetEnglish.import_tsv(source, database)

    def test_invalid_rows_fail_with_line_context(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "assertions.tsv"
            source.write_text("bad\trow\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "line 1"):
                ConceptNetEnglish.import_tsv(source, root / "conceptnet.sqlite3")


if __name__ == "__main__":
    unittest.main()
