"""Indexed, source-attributed access to the bundled Open English WordNet JSON.

This lexical resource is deliberately separate from SemanticCore: dictionary
senses are lookup evidence, not assertions that real-world propositions hold.
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import sqlite3
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SOURCE = REPOSITORY_ROOT / "english-wordnet-2025-json"
DEFAULT_DATABASE = REPOSITORY_ROOT / "data/knowledge/open_english_wordnet.sqlite3"


@dataclass(frozen=True)
class LexicalSense:
    sense_id: str
    synset_id: str
    lemma: str
    part_of_speech: str
    definition: str
    examples: tuple[str, ...]
    members: tuple[str, ...]
    relations: dict[str, tuple[str, ...]]
    sense_metadata: dict[str, Any]


@dataclass(frozen=True)
class LexicalSynset:
    synset_id: str
    part_of_speech: str
    lexfile: str
    definition: str
    examples: tuple[str, ...]
    members: tuple[str, ...]
    relations: dict[str, tuple[str, ...]]


@dataclass(frozen=True)
class HierarchyResult:
    start_synset: str
    ancestors: tuple[tuple[int, LexicalSynset], ...]
    complete: bool
    stop_reason: str | None


class OpenEnglishWordNet:
    """Read a compact SQLite index built from the repository's OEWN JSON."""

    FORMAT = "eru.open-english-wordnet-index"
    VERSION = 1

    def __init__(self, database: str | Path = DEFAULT_DATABASE) -> None:
        self.database = Path(database)
        if not self.database.is_file():
            raise FileNotFoundError(
                f"WordNet index not found: {self.database}. Build it with "
                "`.venv/bin/python -m eru.knowledge.lexical_base import-json`."
            )

    @classmethod
    def import_json(
        cls,
        source: str | Path = DEFAULT_SOURCE,
        database: str | Path = DEFAULT_DATABASE,
        *,
        replace_existing: bool = False,
    ) -> dict[str, Any]:
        """Build a local SQLite index; fail on an existing output by default."""
        source_path, database_path = Path(source), Path(database)
        if not source_path.is_dir():
            raise FileNotFoundError(f"WordNet JSON directory not found: {source_path}")
        synset_files = sorted(
            path for path in source_path.glob("*.json")
            if path.name.startswith(("noun.", "verb.", "adj.", "adv."))
        )
        entry_files = sorted(source_path.glob("entries-*.json"))
        if not synset_files or not entry_files:
            raise ValueError(f"no WordNet synset and entry JSON files found in {source_path}")
        if database_path.exists() and not replace_existing:
            raise FileExistsError(
                f"index already exists: {database_path}; pass replace_existing=True to rebuild"
            )
        database_path.parent.mkdir(parents=True, exist_ok=True)
        database_path.unlink(missing_ok=True)
        connection = sqlite3.connect(database_path)
        try:
            connection.executescript("""
                PRAGMA journal_mode=OFF;
                PRAGMA synchronous=OFF;
                CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE synsets (
                    synset_id TEXT PRIMARY KEY,
                    part_of_speech TEXT NOT NULL,
                    lexfile TEXT NOT NULL,
                    definition TEXT NOT NULL,
                    examples_json TEXT NOT NULL,
                    members_json TEXT NOT NULL,
                    relations_json TEXT NOT NULL
                );
                CREATE TABLE senses (
                    sense_id TEXT NOT NULL,
                    lemma TEXT NOT NULL,
                    lemma_key TEXT NOT NULL,
                    part_of_speech TEXT NOT NULL,
                    synset_id TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    PRIMARY KEY (sense_id, synset_id)
                );
                CREATE INDEX senses_lookup ON senses(lemma_key, part_of_speech);
                CREATE INDEX senses_synset ON senses(synset_id);
                CREATE TABLE aliases (
                    lookup_key TEXT NOT NULL,
                    sense_id TEXT NOT NULL,
                    synset_id TEXT NOT NULL,
                    PRIMARY KEY (lookup_key, sense_id, synset_id)
                );
                CREATE INDEX aliases_lookup ON aliases(lookup_key);
            """)
            synset_count = 0
            for path in synset_files:
                with path.open(encoding="utf-8") as stream:
                    records = json.load(stream)
                rows = []
                for synset_id, raw in records.items():
                    relations = {
                        key: value for key, value in raw.items()
                        if key not in {"partOfSpeech", "definition", "example", "members"}
                    }
                    rows.append((
                        synset_id,
                        str(raw.get("partOfSpeech", _pos_from_filename(path.name))),
                        path.stem,
                        _first_text(raw.get("definition")),
                        _json(raw.get("example", [])),
                        _json(raw.get("members", [])),
                        _json(relations),
                    ))
                connection.executemany("INSERT INTO synsets VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
                synset_count += len(rows)

            sense_count = 0
            for path in entry_files:
                with path.open(encoding="utf-8") as stream:
                    entries = json.load(stream)
                rows = []
                aliases = []
                for lemma, by_pos in entries.items():
                    for pos, details in by_pos.items():
                        for sense in details.get("sense", []):
                            synset_id = sense.get("synset")
                            sense_id = sense.get("id")
                            if not synset_id or not sense_id:
                                continue
                            rows.append((
                                str(sense_id), str(lemma), _normalize(lemma), str(pos),
                                str(synset_id), _json(sense),
                            ))
                            aliases.extend(
                                (_normalize(form), str(sense_id), str(synset_id))
                                for form in details.get("form", [])
                                if _normalize(form) != _normalize(lemma)
                            )
                connection.executemany("INSERT OR IGNORE INTO senses VALUES (?, ?, ?, ?, ?, ?)", rows)
                connection.executemany("INSERT OR IGNORE INTO aliases VALUES (?, ?, ?)", aliases)
                sense_count += len(rows)

            metadata = {
                "format": cls.FORMAT,
                "version": str(cls.VERSION),
                "source_name": "Open English WordNet",
                "source_release": "2025",
                "source_path": str(source_path.resolve()),
                "license": "CC BY 4.0",
                "attribution": "Open English WordNet, derived from Princeton WordNet",
                "synset_count": str(synset_count),
                "sense_count": str(sense_count),
            }
            connection.executemany("INSERT INTO metadata VALUES (?, ?)", metadata.items())
            connection.commit()
            return {**metadata, "synset_count": synset_count, "sense_count": sense_count,
                    "database": str(database_path)}
        except Exception:
            connection.close()
            database_path.unlink(missing_ok=True)
            raise
        finally:
            try:
                connection.close()
            except sqlite3.Error:
                pass

    def metadata(self) -> dict[str, str]:
        with self._connect() as connection:
            return dict(connection.execute("SELECT key, value FROM metadata"))

    def lookup(self, term: str, *, part_of_speech: str | None = None) -> tuple[LexicalSense, ...]:
        """Return all matching senses; no sense is silently selected for the user."""
        key = _normalize(term)
        if not key:
            raise ValueError("term must not be empty")
        if part_of_speech is not None and part_of_speech not in {"n", "v", "a", "s", "r"}:
            raise ValueError("part_of_speech must be one of n, v, a, s, or r")
        query = """SELECT s.sense_id, s.synset_id, s.lemma, s.part_of_speech,
                          w.definition, w.examples_json, w.members_json,
                          w.relations_json, s.metadata_json
                   FROM senses s JOIN synsets w USING (synset_id)
                   WHERE (s.lemma_key = ? OR EXISTS (
                       SELECT 1 FROM aliases a WHERE a.sense_id = s.sense_id
                         AND a.synset_id = s.synset_id AND a.lookup_key = ?
                   ))"""
        parameters: tuple[Any, ...] = (key, key)
        if part_of_speech:
            query += " AND s.part_of_speech = ?"
            parameters += (part_of_speech,)
        query += " ORDER BY s.part_of_speech, s.sense_id"
        with self._connect() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return tuple(LexicalSense(
            sense_id=row[0], synset_id=row[1], lemma=row[2], part_of_speech=row[3],
            definition=row[4], examples=tuple(_load(row[5])), members=tuple(_load(row[6])),
            relations=_relations(_load(row[7])), sense_metadata=_load(row[8]),
        ) for row in rows)

    def get_synset(self, synset_id: str) -> LexicalSynset | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT synset_id, part_of_speech, lexfile, definition, examples_json, members_json, relations_json "
                "FROM synsets WHERE synset_id = ?", (synset_id,),
            ).fetchone()
        return None if row is None else _synset(row)

    def all_synsets(self, *, part_of_speech: str | None = None) -> tuple[LexicalSynset, ...]:
        """Return source records for offline compilers, never runtime inference."""
        if part_of_speech is not None and part_of_speech not in {"n", "v", "a", "s", "r"}:
            raise ValueError("part_of_speech must be one of n, v, a, s, or r")
        query = (
            "SELECT synset_id, part_of_speech, lexfile, definition, examples_json, "
            "members_json, relations_json FROM synsets"
        )
        parameters: tuple[object, ...] = ()
        if part_of_speech is not None:
            query += " WHERE part_of_speech = ?"
            parameters = (part_of_speech,)
        query += " ORDER BY synset_id"
        with self._connect() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return tuple(_synset(row) for row in rows)

    def hypernym_closure(self, synset_id: str, *, max_nodes: int = 1000) -> HierarchyResult:
        """Walk recorded hypernym links with cycle protection and an explicit budget."""
        if max_nodes < 1:
            raise ValueError("max_nodes must be positive")
        if self.get_synset(synset_id) is None:
            raise KeyError(f"unknown WordNet synset: {synset_id}")
        queue = deque((parent, 1) for parent in self._hypernyms(synset_id))
        visited = {synset_id}
        ancestors: list[tuple[int, LexicalSynset]] = []
        while queue:
            if len(ancestors) >= max_nodes:
                return HierarchyResult(synset_id, tuple(ancestors), False, "max_nodes reached")
            current, depth = queue.popleft()
            if current in visited:
                continue
            visited.add(current)
            item = self.get_synset(current)
            if item is None:
                continue
            ancestors.append((depth, item))
            queue.extend((parent, depth + 1) for parent in self._hypernyms(current))
        return HierarchyResult(synset_id, tuple(ancestors), True, None)

    def _hypernyms(self, synset_id: str) -> tuple[str, ...]:
        item = self.get_synset(synset_id)
        if item is None:
            return ()
        return item.relations.get("hypernym", ())

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database)
        try:
            yield connection
        finally:
            connection.close()


def _synset(row: tuple[Any, ...]) -> LexicalSynset:
    return LexicalSynset(
        row[0], row[1], row[2], row[3], tuple(_load(row[4])), tuple(_load(row[5])),
        _relations(_load(row[6])),
    )


def _relations(raw: dict[str, Any]) -> dict[str, tuple[str, ...]]:
    return {key: tuple(value) if isinstance(value, list) else (str(value),)
            for key, value in raw.items()}


def _pos_from_filename(filename: str) -> str:
    return {"noun": "n", "verb": "v", "adj": "a", "adv": "r"}.get(filename.split(".", 1)[0], "?")


def _normalize(value: str) -> str:
    return " ".join(value.replace("_", " ").casefold().split())


def _first_text(value: Any) -> str:
    if isinstance(value, list):
        return str(value[0]) if value else ""
    return "" if value is None else str(value)


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _load(value: str) -> Any:
    return json.loads(value)


def main() -> None:
    parser = argparse.ArgumentParser(description="Index and query the bundled Open English WordNet data")
    subparsers = parser.add_subparsers(dest="command", required=True)
    importer = subparsers.add_parser("import-json", help="build a local SQLite index")
    importer.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    importer.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    importer.add_argument("--replace", action="store_true", help="replace an existing local index")
    lookup = subparsers.add_parser("lookup", help="look up all senses for a word")
    lookup.add_argument("term")
    lookup.add_argument("--pos", choices=("n", "v", "a", "s", "r"))
    lookup.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    args = parser.parse_args()
    if args.command == "import-json":
        result = OpenEnglishWordNet.import_json(args.source, args.database, replace_existing=args.replace)
        print(json.dumps(result, indent=2))
    else:
        resource = OpenEnglishWordNet(args.database)
        print(json.dumps([sense.__dict__ for sense in resource.lookup(args.term, part_of_speech=args.pos)], indent=2))


if __name__ == "__main__":
    main()
