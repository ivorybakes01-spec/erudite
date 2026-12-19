from __future__ import annotations

import tempfile
import sqlite3
import unittest
from pathlib import Path

from eru.knowledge.graph.graph import KnowledgeGraph
from eru.knowledge.stores.knowledge_store import PersistentKnowledgeStore
from eru.knowledge.stores.memory import MemoryStore
from eru.language.lexicon import Lexicon
from eru.language.parser import Triple, parse


class CBitStorageTests(unittest.TestCase):
    def test_language_parser_emits_all_three_cbit_sizes(self) -> None:
        cases = (
            ("Alice borrows the book.", "TRIPLE"),
            ("Alice borrows the book in the past.", "QUAD"),
            ("Alice paints the canvas blue.", "QUAD"),
            ("Alice paints the canvas blue in the past.", "PENTA"),
            ("Alice borrows the book from Carol in the past.", "PENTA"),
        )
        for sentence, expected_size in cases:
            with self.subTest(sentence=sentence):
                result = parse(sentence)
                self.assertIsNotNone(result)
                self.assertEqual(result.size, expected_size)
                self.assertEqual(result.component_count, len(result.components))

    def test_graph_keeps_a_penta_as_one_direct_edge_without_binary_inference(self) -> None:
        graph = KnowledgeGraph()
        parsed = parse("Alice borrows the book from Carol in the past.")
        stored = graph.teach_triple(parsed, "Alice borrowed a book from Carol.")

        self.assertEqual(stored.size, "PENTA")
        self.assertEqual(len(graph.all_edges()), 1)
        edge = graph.query_cbit(
            "ALICE",
            "BORROW",
            "BOOK",
            fourth_component="CAROL",
            fourth_role="SOURCE",
            modifier="PAST",
        )
        self.assertIsNotNone(edge)
        self.assertEqual(edge.size, "PENTA")
        self.assertEqual(edge.fourth_role, "SOURCE")

    def test_sqlite_persists_triples_and_cbits_without_legacy_migration(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "knowledge.sqlite"
            with PersistentKnowledgeStore(path) as store:
                store.add(Triple("ALICE", "BORROW", "BOOK"))
                store.add(
                    Triple(
                        "ALICE",
                        "BORROW",
                        "BOOK",
                        "CAROL",
                        "SOURCE",
                        "PAST",
                    )
                )
                self.assertEqual(store.count(), 2)
                self.assertEqual(len(store.lookup("ALICE", "BORROW", "BOOK")), 1)
                self.assertEqual(
                    store.lookup_cbits(
                        subject="ALICE",
                        relation="BORROW",
                        obj="BOOK",
                    ),
                    (
                        Triple(
                            "ALICE",
                            "BORROW",
                            "BOOK",
                            "CAROL",
                            "SOURCE",
                            "PAST",
                        ),
                    ),
                )

                store.add(Triple("ALICE", "BORROW", "BOOK", modifier="PAST"))
                stored_fields = store._connection.execute(
                    "SELECT fourth_role, fourth_component, modifier "
                    "FROM cbit_facts WHERE modifier = 'PAST' "
                    "AND fourth_component IS NULL"
                ).fetchone()
                self.assertEqual(stored_fields, (None, None, "PAST"))
                self.assertIn(
                    Triple("ALICE", "BORROW", "BOOK", modifier="PAST"),
                    store.lookup_cbits(modifier="PAST"),
                )

    def test_legacy_cbit_empty_slots_migrate_to_null_without_losing_meaning(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "legacy-cbits.sqlite"
            connection = sqlite3.connect(path)
            for table in ("cbit_facts", "negative_cbit_facts"):
                connection.execute(
                    f"""CREATE TABLE {table} (
                        subject TEXT NOT NULL, relation TEXT NOT NULL,
                        object TEXT NOT NULL, fourth_role TEXT NOT NULL,
                        fourth_component TEXT NOT NULL, modifier TEXT NOT NULL,
                        PRIMARY KEY (subject, relation, object, fourth_role,
                            fourth_component, modifier)
                    )"""
                )
            connection.execute(
                "INSERT INTO cbit_facts VALUES "
                "('ALICE', 'BORROW', 'BOOK', 'PREDICATE_DEPENDENT', '', 'PAST')"
            )
            connection.execute(
                "INSERT INTO cbit_facts VALUES "
                "('ALICE', 'PAINT', 'CANVAS', 'RESULT_COLOR', 'BLUE', '')"
            )
            connection.commit()
            connection.close()

            with PersistentKnowledgeStore(path) as store:
                self.assertEqual(
                    store.lookup_cbits(relation="BORROW"),
                    (Triple("ALICE", "BORROW", "BOOK", modifier="PAST"),),
                )
                self.assertEqual(
                    store.lookup_cbits(relation="PAINT"),
                    (Triple("ALICE", "PAINT", "CANVAS", "BLUE", "RESULT_COLOR"),),
                )
                nullable = store._connection.execute(
                    "PRAGMA table_info(cbit_facts)"
                ).fetchall()
                component_columns = {
                    column[1]: column[3]
                    for column in nullable
                    if column[1] in {"fourth_role", "fourth_component", "modifier"}
                }
                self.assertTrue(all(not required for required in component_columns.values()))

    def test_existing_sqlite_triples_remain_readable_after_additive_schema_update(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "legacy.sqlite"
            connection = sqlite3.connect(path)
            connection.execute(
                "CREATE TABLE facts (subject TEXT NOT NULL, relation TEXT NOT NULL, "
                "object TEXT NOT NULL, PRIMARY KEY (subject, relation, object))"
            )
            connection.execute(
                "INSERT INTO facts VALUES ('ALICE', 'BORROW', 'BOOK')"
            )
            connection.commit()
            connection.close()

            with PersistentKnowledgeStore(path) as store:
                self.assertEqual(
                    store.lookup("ALICE", "BORROW", "BOOK"),
                    (Triple("ALICE", "BORROW", "BOOK"),),
                )
                store.add(
                    Triple(
                        "ALICE",
                        "BORROW",
                        "BOOK",
                        "CAROL",
                        "SOURCE",
                        "PAST",
                    )
                )
                self.assertEqual(store.count(), 2)

            with PersistentKnowledgeStore(path) as reopened:
                restored = reopened.lookup_cbits(
                    subject="ALICE",
                    relation="BORROW",
                    obj="BOOK",
                    fourth_role="SOURCE",
                    fourth_component="CAROL",
                    modifier="PAST",
                )
                self.assertEqual(
                    restored,
                    (
                        Triple(
                            "ALICE",
                            "BORROW",
                            "BOOK",
                            "CAROL",
                            "SOURCE",
                            "PAST",
                        ),
                    ),
                )

    def test_memory_replay_persists_and_retrieves_penta_components(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "memory.json"
            memory = MemoryStore(KnowledgeGraph(), Lexicon())
            memory.teach("Alice borrows the book from Carol in the past.")
            memory.save(str(path))

            restored = MemoryStore.load(
                str(path),
                KnowledgeGraph(),
                Lexicon(),
            )
            records = restored.query(
                subject="ALICE",
                relation="BORROW",
                obj="BOOK",
                fourth_component="CAROL",
                fourth_role="SOURCE",
                modifier="PAST",
            )

        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].cbit_size, "PENTA")
        self.assertEqual(records[0].key[-3:], ("SOURCE", "CAROL", "PAST"))


if __name__ == "__main__":
    unittest.main()
