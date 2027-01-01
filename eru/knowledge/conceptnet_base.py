"""Indexed, source-attributed access to English ConceptNet assertions."""

from __future__ import annotations

import argparse
from contextlib import closing
import gzip
import json
import re
import sqlite3
import tempfile
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import unquote


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATABASE = REPOSITORY_ROOT / "data/knowledge/conceptnet_en.sqlite3"
DATASET_NAME = "ConceptNet 5.7.0"
DATASET_LICENSE = "CC BY-SA 4.0"
DATASET_URL = (
    "https://s3.amazonaws.com/conceptnet/downloads/2019/edges/"
    "conceptnet-assertions-5.7.0.csv.gz"
)


def _english_concept(uri: str) -> tuple[str, str] | None:
    parts = uri.split("/")
    if len(parts) < 4 or parts[1] != "c" or parts[2] != "en":
        return None
    concept_parts = parts[3:]
    if concept_parts[-1] in {"n", "v", "a", "s", "r"}:
        concept_parts = concept_parts[:-1]
    term = unquote("/".join(concept_parts))
    if not term:
        return None
    return term.replace("_", " "), uri


def _relation_predicate(uri: str) -> str:
    name = uri.rsplit("/", 1)[-1]
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
    name = re.sub(r"[^A-Za-z0-9]+", "_", name)
    predicate = name.strip("_").upper()
    if not predicate:
        raise ValueError(f"invalid ConceptNet relation URI: {uri!r}")
    return predicate


def concept_label(uri: str, term: str) -> str:
    parts = uri.split("/")
    pos_labels = {
        "n": "noun",
        "v": "verb",
        "a": "adjective",
        "s": "adjective satellite",
        "r": "adverb",
    }
    pos = pos_labels.get(parts[-1]) if len(parts) > 4 else None
    suffix = f" {pos}" if pos else ""
    return f"{term} [ConceptNet{suffix}]"


def _edge_rows(path: Path) -> Iterator[tuple[Any, ...]]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", newline="") as stream:
        for line_number, line in enumerate(stream, start=1):
            fields = line.rstrip("\r\n").split("\t", 4)
            if len(fields) != 5:
                raise ValueError(
                    f"invalid ConceptNet TSV row at line {line_number}: expected 5 fields"
                )
            assertion_uri, relation_uri, start_uri, end_uri, raw_metadata = fields
            start = _english_concept(start_uri)
            end = _english_concept(end_uri)
            if start is None or end is None:
                continue
            try:
                metadata = json.loads(raw_metadata)
            except json.JSONDecodeError as error:
                raise ValueError(
                    f"invalid ConceptNet metadata JSON at line {line_number}"
                ) from error
            if not isinstance(metadata, dict):
                raise ValueError(
                    f"ConceptNet metadata must be an object at line {line_number}"
                )
            weight = metadata.get("weight", 1.0)
            if not isinstance(weight, (int, float)) or isinstance(weight, bool):
                raise ValueError(
                    f"invalid ConceptNet weight at line {line_number}"
                )
            yield (
                assertion_uri,
                _relation_predicate(relation_uri),
                relation_uri,
                start_uri,
                start[0],
                end_uri,
                end[0],
                float(weight),
                json.dumps(metadata, ensure_ascii=False, separators=(",", ":")),
            )


class ConceptNetEnglish:
    """Read an indexed local copy of English ConceptNet assertions."""

    FORMAT = "eru.conceptnet-english-index"
    VERSION = 1

    def __init__(self, database: str | Path = DEFAULT_DATABASE) -> None:
        self.database = Path(database)
        if not self.database.is_file():
            raise FileNotFoundError(
                f"ConceptNet index not found: {self.database}. Build it with "
                "`.venv/bin/python -m eru.knowledge.conceptnet_base import-tsv "
                "--source PATH_TO_CONCEPTNET_GZ`."
            )

    @classmethod
    def import_tsv(
        cls,
        source: str | Path,
        database: str | Path = DEFAULT_DATABASE,
        *,
        replace_existing: bool = False,
        batch_size: int = 5000,
    ) -> dict[str, Any]:
        """Build an indexed database from the upstream TSV or gzipped TSV dump."""
        source_path = Path(source)
        database_path = Path(database)
        if not source_path.is_file():
            raise FileNotFoundError(f"ConceptNet assertion dump not found: {source_path}")
        if batch_size < 1:
            raise ValueError("batch_size must be positive")
        if database_path.exists() and not replace_existing:
            raise FileExistsError(
                f"ConceptNet index already exists: {database_path}; "
                "pass replace_existing=True to rebuild"
            )
        database_path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(
            prefix=f".{database_path.name}.", suffix=".tmp", dir=database_path.parent
        )
        import os

        os.close(descriptor)
        connection: sqlite3.Connection | None = None
        try:
            connection = sqlite3.connect(temporary)
            connection.executescript("""
                PRAGMA journal_mode=OFF;
                PRAGMA synchronous=OFF;
                CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE assertions (
                    assertion_uri TEXT PRIMARY KEY,
                    predicate TEXT NOT NULL,
                    relation_uri TEXT NOT NULL,
                    start_uri TEXT NOT NULL,
                    start_term TEXT NOT NULL,
                    end_uri TEXT NOT NULL,
                    end_term TEXT NOT NULL,
                    weight REAL NOT NULL,
                    metadata_json TEXT NOT NULL
                );
                CREATE INDEX assertions_start ON assertions(start_uri, predicate);
                CREATE INDEX assertions_end ON assertions(end_uri, predicate);
                CREATE INDEX assertions_start_term ON assertions(start_term COLLATE NOCASE);
                CREATE INDEX assertions_end_term ON assertions(end_term COLLATE NOCASE);
            """)
            batch: list[tuple[Any, ...]] = []
            total = 0
            for row in _edge_rows(source_path):
                batch.append(row)
                if len(batch) >= batch_size:
                    connection.executemany(
                        "INSERT INTO assertions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", batch
                    )
                    total += len(batch)
                    batch.clear()
            if batch:
                connection.executemany(
                    "INSERT INTO assertions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", batch
                )
                total += len(batch)
            metadata = {
                "format": cls.FORMAT,
                "version": str(cls.VERSION),
                "dataset": DATASET_NAME,
                "license": DATASET_LICENSE,
                "attribution": (
                    "This work includes data from ConceptNet 5, compiled by the "
                    "Commonsense Computing Initiative, under CC BY-SA 4.0. "
                    "Data contributors include Commonsense Computing projects, "
                    "Wikimedia projects, Games with a Purpose, Princeton University's "
                    "WordNet, DBPedia, Unicode, and OpenCyc."
                ),
                "source_url": DATASET_URL,
                "source_dump": source_path.name,
                "english_assertion_count": str(total),
            }
            connection.executemany("INSERT INTO metadata VALUES (?, ?)", metadata.items())
            connection.commit()
            connection.close()
            connection = None
            if database_path.exists() and not replace_existing:
                raise FileExistsError(
                    f"ConceptNet index already exists: {database_path}"
                )
            os.replace(temporary, database_path)
            return {**metadata, "english_assertion_count": total, "database": str(database_path)}
        except Exception:
            if connection is not None:
                connection.close()
            Path(temporary).unlink(missing_ok=True)
            raise

    def metadata(self) -> dict[str, str]:
        with closing(self._connect()) as connection:
            return dict(connection.execute("SELECT key, value FROM metadata"))

    def lookup(
        self, term: str, *, limit: int | None = 100, relation: str | None = None
    ) -> tuple[dict[str, Any], ...]:
        """Find exact English concepts and their direct incoming/outgoing edges."""
        normalized = " ".join(term.replace("_", " ").split())
        if not normalized:
            raise ValueError("term must not be empty")
        if limit is not None and not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000, or None for all")
        query = """
            SELECT assertion_uri, predicate, relation_uri, start_uri, start_term, end_uri,
                   end_term, weight, metadata_json
            FROM assertions
            WHERE (start_term = ? COLLATE NOCASE OR end_term = ? COLLATE NOCASE)
        """
        parameters: list[object] = [normalized, normalized]
        if relation:
            query += " AND predicate = ?"
            parameters.append(_relation_predicate(relation))
        query += " ORDER BY assertion_uri"
        if limit is not None:
            query += " LIMIT ?"
            parameters.append(limit)
        with closing(self._connect()) as connection:
            rows = connection.execute(query, parameters).fetchall()
        results = []
        with closing(self._connect()) as connection:
            has_quality = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='assertion_quality'"
            ).fetchone() is not None
            for row in rows:
                item = {
                    "assertion_uri": row[0], "predicate": row[1],
                    "relation_uri": row[2],
                    "start_uri": row[3], "start_term": row[4],
                    "end_uri": row[5], "end_term": row[6],
                    "source_weight": row[7], "weight": row[7],
                    "weight_semantics": "ConceptNet source metadata only; not truth, probability, or source reliability",
                    "metadata": json.loads(row[8]),
                    "adjudication_status": "NOT_ADJUDICATED",
                    "truth_status": "UNVERIFIED_SOURCE_ASSERTION",
                    "source_reliability": "UNKNOWN",
                    "quality_flags": (), "review_required": False,
                }
                if has_quality:
                    quality = connection.execute(
                        "SELECT adjudication_status, truth_status, source_reliability, flags_json, review_required "
                        "FROM assertion_quality WHERE assertion_uri = ?", (row[0],)
                    ).fetchone()
                    if quality:
                        item.update({
                            "adjudication_status": quality[0], "truth_status": quality[1],
                            "source_reliability": quality[2],
                            "quality_flags": tuple(json.loads(quality[3])),
                            "review_required": bool(quality[4]),
                        })
                results.append(item)
        return tuple(results)

    def review_queue(self, *, status: str = "OPEN", limit: int = 100) -> tuple[dict[str, Any], ...]:
        """Return flagged assertions awaiting human review."""
        if status not in {"OPEN", "IN_REVIEW", "RESOLVED", "DISMISSED"}:
            raise ValueError("invalid review status")
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        with closing(self._connect()) as connection:
            exists = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='review_queue'"
            ).fetchone()
            if not exists:
                return ()
            rows = connection.execute(
                """SELECT q.assertion_uri, q.reason, q.flags_json, q.status,
                          a.predicate, a.start_term, a.end_term, a.weight
                   FROM review_queue q JOIN assertions a USING(assertion_uri)
                   WHERE q.status=? ORDER BY q.assertion_uri LIMIT ?""",
                (status, limit),
            ).fetchall()
        return tuple({
            "assertion_uri": row[0], "reason": row[1],
            "quality_flags": tuple(json.loads(row[2])), "review_status": row[3],
            "predicate": row[4], "start_term": row[5], "end_term": row[6],
            "source_weight": row[7],
            "weight_semantics": "ConceptNet source metadata only; not truth confidence",
        } for row in rows)

    def approved_assertions(self, *, limit: int = 100) -> tuple[dict[str, Any], ...]:
        """Return only explicitly adjudicated and verified assertions."""
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        with closing(self._connect()) as connection:
            exists = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='assertion_quality'"
            ).fetchone()
            if not exists:
                return ()
            rows = connection.execute(
                """SELECT a.assertion_uri, a.predicate, a.relation_uri, a.start_uri, a.start_term,
                          a.end_uri, a.end_term, a.weight, a.metadata_json
                   FROM assertions a JOIN assertion_quality q USING(assertion_uri)
                   WHERE q.adjudication_status='APPROVED'
                     AND q.truth_status='VERIFIED'
                   ORDER BY a.assertion_uri LIMIT ?""",
                (limit,),
            ).fetchall()
        return tuple({
            "assertion_uri": row[0], "predicate": row[1], "relation_uri": row[2],
            "start_uri": row[3], "start_term": row[4],
            "end_uri": row[5], "end_term": row[6],
            "source_weight": row[7], "metadata": json.loads(row[8]),
            "adjudication_status": "APPROVED", "truth_status": "VERIFIED",
        } for row in rows)

    def count_for_term(
        self, term: str, *, relation: str | None = None
    ) -> int:
        """Count all direct assertions involving an exact English term."""
        normalized = " ".join(term.replace("_", " ").split())
        if not normalized:
            raise ValueError("term must not be empty")
        query = """
            SELECT COUNT(*) FROM assertions
            WHERE (start_term = ? COLLATE NOCASE OR end_term = ? COLLATE NOCASE)
        """
        parameters: list[object] = [normalized, normalized]
        if relation:
            query += " AND predicate = ?"
            parameters.append(_relation_predicate(relation))
        with closing(self._connect()) as connection:
            return int(connection.execute(query, parameters).fetchone()[0])

    def get_assertion(self, assertion_uri: str) -> dict[str, Any] | None:
        """Fetch one source assertion by its canonical source URI."""
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT assertion_uri, predicate, relation_uri, start_uri, start_term, end_uri, "
                "end_term, weight, metadata_json FROM assertions WHERE assertion_uri = ?",
                (assertion_uri,),
            ).fetchone()
        if row is None:
            return None
        return {
            "assertion_uri": row[0], "predicate": row[1], "relation_uri": row[2],
            "start_uri": row[3], "start_term": row[4],
            "end_uri": row[5], "end_term": row[6],
            "weight": row[7], "metadata": json.loads(row[8]),
        }

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database)
        connection.row_factory = sqlite3.Row
        return connection


def main() -> None:
    parser = argparse.ArgumentParser(description="Index English ConceptNet assertions")
    parser.add_argument("command", choices=("import-tsv",))
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--replace-existing", action="store_true")
    parser.add_argument("--batch-size", type=int, default=5000)
    args = parser.parse_args()
    result = ConceptNetEnglish.import_tsv(
        args.source,
        args.database,
        replace_existing=args.replace_existing,
        batch_size=args.batch_size,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
