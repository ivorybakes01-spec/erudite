"""
knowledge_store.py
-------------------
Persistent cold knowledge plus an independent conversation-local cache.

The SQLite store is the source of truth. Legacy triple lookup remains
triple-only; role-preserving CBits live in additive tables and are retrieved
through ``lookup_cbits()``. The cache only avoids repeated cold lookups during
a conversation and can be discarded at any time.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

from eru.language.parser import Triple


TriplePattern = tuple[str | None, str | None, str | None]


class PersistentKnowledgeStore:
    """Persist triples and whole CBits while preserving legacy lookup behavior."""

    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        self._connection = sqlite3.connect(self.path)
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS facts (
                subject TEXT NOT NULL,
                relation TEXT NOT NULL,
                object TEXT NOT NULL,
                PRIMARY KEY (subject, relation, object)
            )
            """
        )
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS negative_facts (
                subject TEXT NOT NULL,
                relation TEXT NOT NULL,
                object TEXT NOT NULL,
                PRIMARY KEY (subject, relation, object)
            )
            """
        )
        for table in ("cbit_facts", "negative_cbit_facts"):
            self._connection.execute(
                f"""
                CREATE TABLE IF NOT EXISTS {table} (
                    subject TEXT NOT NULL,
                    relation TEXT NOT NULL,
                    object TEXT NOT NULL,
                    fourth_role TEXT,
                    fourth_component TEXT,
                    modifier TEXT,
                    PRIMARY KEY (
                        subject, relation, object, fourth_role,
                        fourth_component, modifier
                    )
                )
                """
            )
            self._migrate_cbit_component_nulls(table)
            self._connection.execute(
                f"""CREATE UNIQUE INDEX IF NOT EXISTS {table}_identity
                ON {table}(subject, relation, object,
                    COALESCE(fourth_role, ''),
                    COALESCE(fourth_component, ''), COALESCE(modifier, ''))"""
            )
        self._connection.execute(
            "CREATE INDEX IF NOT EXISTS facts_relation ON facts(relation)"
        )
        self._connection.execute(
            "CREATE INDEX IF NOT EXISTS facts_object ON facts(object)"
        )
        self._connection.commit()
        self.cold_lookup_count = 0
        self.revision = 0
        self.identity = object()
        self._changes: list[tuple[int, Triple]] = []

    def add_negative(self, fact: Triple) -> None:
        cursor = self._insert("negative", fact)
        self._connection.commit()
        if cursor.rowcount:
            self.revision += 1

    def lookup_negative(
        self,
        subject: str | None = None,
        relation: str | None = None,
        obj: str | None = None,
    ) -> tuple[Triple, ...]:
        clauses: list[str] = []
        values: list[str] = []
        for column, value in (
            ("subject", subject),
            ("relation", relation),
            ("object", obj),
        ):
            if value is not None:
                clauses.append(f"{column} = ?")
                values.append(value)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self._connection.execute(
            f"""
            SELECT subject, relation, object
            FROM negative_facts{where}
            ORDER BY subject, relation, object
            """,
            values,
        ).fetchall()
        self.cold_lookup_count += 1
        return tuple(Triple(*row) for row in rows)

    def negative_count(self) -> int:
        return int(
            self._connection.execute(
                "SELECT (SELECT COUNT(*) FROM negative_facts) + "
                "(SELECT COUNT(*) FROM negative_cbit_facts)"
            ).fetchone()[0]
        )

    def add(self, fact: Triple) -> None:
        cursor = self._insert("positive", fact)
        self._connection.commit()
        if cursor.rowcount:
            self.revision += 1
            self._changes.append((self.revision, fact))

    def add_all(self, facts: list[Triple] | tuple[Triple, ...]) -> None:
        unique_facts = list(dict.fromkeys(facts))
        changed: list[Triple] = []
        for fact in unique_facts:
            cursor = self._insert("positive", fact, commit=False)
            if cursor.rowcount:
                changed.append(fact)
        self._connection.commit()
        for fact in changed:
            self.revision += 1
            self._changes.append((self.revision, fact))

    def lookup(
        self,
        subject: str | None = None,
        relation: str | None = None,
        obj: str | None = None,
    ) -> tuple[Triple, ...]:
        clauses: list[str] = []
        values: list[str] = []
        for column, value in (
            ("subject", subject),
            ("relation", relation),
            ("object", obj),
        ):
            if value is not None:
                clauses.append(f"{column} = ?")
                values.append(value)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self._connection.execute(
            f"""
            SELECT subject, relation, object
            FROM facts{where}
            ORDER BY subject, relation, object
            """,
            values,
        ).fetchall()
        self.cold_lookup_count += 1
        return tuple(Triple(*row) for row in rows)

    def lookup_cbits(
        self,
        *,
        subject: str | None = None,
        relation: str | None = None,
        obj: str | None = None,
        fourth_role: str | None = None,
        fourth_component: str | None = None,
        modifier: str | None = None,
        negative: bool = False,
    ) -> tuple[Triple, ...]:
        """Retrieve whole role-preserving CBits from persistent storage."""
        polarity = "negative" if negative else "positive"
        clauses: list[str] = []
        values: list[str] = []
        for column, value in (
            ("subject", subject),
            ("relation", relation),
            ("object", obj),
            ("fourth_role", fourth_role),
            ("fourth_component", fourth_component),
            ("modifier", modifier),
        ):
            if value is not None:
                clauses.append(f"{column} = ?")
                values.append(value)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        table = "cbit_facts" if polarity == "positive" else "negative_cbit_facts"
        rows = self._connection.execute(
            f"""
            SELECT subject, relation, object, fourth_role, fourth_component, modifier
            FROM {table}{where}
            ORDER BY subject, relation, object, fourth_role, fourth_component, modifier
            """,
            values,
        ).fetchall()
        self.cold_lookup_count += 1
        return tuple(self._cbit_from_row(row) for row in rows)

    def lookup_pattern(self, pattern: TriplePattern) -> tuple[Triple, ...]:
        return self.lookup(*pattern)

    def count(self) -> int:
        return int(
            self._connection.execute(
                "SELECT (SELECT COUNT(*) FROM facts) + "
                "(SELECT COUNT(*) FROM cbit_facts)"
            ).fetchone()[0]
        )

    def changes_since(self, revision: int) -> tuple[Triple, ...]:
        return tuple(fact for version, fact in self._changes if version > revision)

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> "PersistentKnowledgeStore":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def _insert(self, polarity: str, fact: Triple, *, commit: bool = True):
        if polarity not in {"positive", "negative"}:
            raise ValueError(f"unsupported fact polarity: {polarity}")
        if fact.component_count == 3:
            table = "facts" if polarity == "positive" else "negative_facts"
            cursor = self._connection.execute(
                f"INSERT OR IGNORE INTO {table}(subject, relation, object) "
                "VALUES (?, ?, ?)",
                (fact.subject, fact.relation, fact.obj),
            )
        else:
            table = "cbit_facts" if polarity == "positive" else "negative_cbit_facts"
            cursor = self._connection.execute(
                f"""
                INSERT OR IGNORE INTO {table}(
                    subject, relation, object, fourth_role,
                    fourth_component, modifier
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    fact.subject,
                    fact.relation,
                    fact.obj,
                    (
                        (fact.fourth_role or "PREDICATE_DEPENDENT")
                        if fact.fourth_component is not None
                        else None
                    ),
                    fact.fourth_component,
                    fact.modifier,
                ),
            )
        if commit:
            self._connection.commit()
        return cursor

    @staticmethod
    def _cbit_from_row(row: tuple[str, ...]) -> Triple:
        fourth_role, fourth_component, modifier = row[3:]
        return Triple(
            row[0],
            row[1],
            row[2],
            fourth_component,
            fourth_role,
            modifier,
        )

    def _migrate_cbit_component_nulls(self, table: str) -> None:
        """Convert the earlier empty-string encoding to nullable component fields."""
        columns = self._connection.execute(f"PRAGMA table_info({table})").fetchall()
        nullable = {
            column[1]: not bool(column[3])
            for column in columns
            if column[1] in {"fourth_role", "fourth_component", "modifier"}
        }
        if len(nullable) != 3 or all(nullable.values()):
            return
        self._connection.execute(f"ALTER TABLE {table} RENAME TO {table}_legacy")
        self._connection.execute(
            f"""CREATE TABLE {table} (
                subject TEXT NOT NULL, relation TEXT NOT NULL, object TEXT NOT NULL,
                fourth_role TEXT, fourth_component TEXT, modifier TEXT,
                PRIMARY KEY (subject, relation, object, fourth_role,
                    fourth_component, modifier)
            )"""
        )
        self._connection.execute(
            f"""INSERT INTO {table}(
                subject, relation, object, fourth_role, fourth_component, modifier
            ) SELECT subject, relation, object,
                CASE WHEN fourth_component = '' THEN NULL
                     ELSE NULLIF(fourth_role, '') END,
                NULLIF(fourth_component, ''), NULLIF(modifier, '')
                FROM {table}_legacy"""
        )
        self._connection.execute(f"DROP TABLE {table}_legacy")

@dataclass
class WorkingMemoryCache:
    """Conversation-local cache; it is never authoritative."""

    _entries: dict[
        TriplePattern, tuple[object, int, tuple[Triple, ...]]
    ]

    def __init__(self) -> None:
        self._entries = {}
        self.cache_hits = 0
        self.cache_misses = 0

    def lookup(
        self,
        store: PersistentKnowledgeStore,
        subject: str | None = None,
        relation: str | None = None,
        obj: str | None = None,
    ) -> tuple[Triple, ...]:
        pattern = (subject, relation, obj)
        entry = self._entries.get(pattern)
        if entry is not None:
            identity, revision, facts = entry
            if identity is store.identity:
                changed = store.changes_since(revision)
                if not any(self._matches(pattern, fact) for fact in changed):
                    self._entries[pattern] = (identity, store.revision, facts)
                    self.cache_hits += 1
                    return facts
                del self._entries[pattern]
        self.cache_misses += 1
        facts = store.lookup(*pattern)
        self._entries[pattern] = (store.identity, store.revision, facts)
        return facts

    def clear(self) -> None:
        self._entries.clear()

    @staticmethod
    def _matches(pattern: TriplePattern, fact: Triple) -> bool:
        return all(
            expected is None or expected == actual
            for expected, actual in zip(
                pattern, (fact.subject, fact.relation, fact.obj)
            )
        )

    def __len__(self) -> int:
        return len(self._entries)

    @property
    def cached_fact_count(self) -> int:
        """Return unique facts currently retained by working memory."""
        return len({
            fact
            for _, _, facts in self._entries.values()
            for fact in facts
        })
