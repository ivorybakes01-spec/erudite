"""Non-destructive quality annotations for imported ConceptNet assertions.

Original assertion rows and source metadata are immutable. This module adds
separate audit annotations and a human review queue; it never promotes claims.
"""
from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1"
UNVERIFIED = "UNVERIFIED_SOURCE_ASSERTION"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS assertion_quality (
    assertion_uri TEXT PRIMARY KEY,
    adjudication_status TEXT NOT NULL DEFAULT 'NOT_ADJUDICATED',
    truth_status TEXT NOT NULL DEFAULT 'UNVERIFIED_SOURCE_ASSERTION',
    source_reliability TEXT NOT NULL DEFAULT 'UNKNOWN',
    source_reliability_basis TEXT NOT NULL,
    flags_json TEXT NOT NULL,
    review_required INTEGER NOT NULL CHECK (review_required IN (0, 1))
);
CREATE INDEX IF NOT EXISTS assertion_quality_review
    ON assertion_quality(review_required, adjudication_status);
CREATE TABLE IF NOT EXISTS source_reliability (
    source_key TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    basis TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS review_queue (
    assertion_uri TEXT PRIMARY KEY,
    reason TEXT NOT NULL,
    flags_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'OPEN'
        CHECK (status IN ('OPEN', 'IN_REVIEW', 'RESOLVED', 'DISMISSED'))
);
"""

# These are provenance classes, not truth ratings. No class implies approval.
_SOURCE_CLASSES = (
    ("/d/wordnet", "CURATED_LEXICAL_RESOURCE", "Named WordNet lexical resource in source metadata."),
    ("/d/wiktionary", "COMMUNITY_LEXICAL_RESOURCE", "Wiktionary-derived lexical source; community-edited."),
    ("/d/dbpedia", "STRUCTURED_KNOWLEDGE_BASE", "DBpedia-derived structured source."),
    ("/d/opencyc", "ONTOLOGY_SOURCE", "OpenCyc-derived ontology source."),
    ("/d/wikipedia", "ENCYCLOPEDIA_DERIVED", "Wikipedia-derived source; article quality varies."),
    ("/d/verbosity", "COMMUNITY_CONTRIBUTED", "ConceptNet verbosity/community contribution source."),
    ("/d/conceptnet", "COMMUNITY_CONTRIBUTED", "ConceptNet community assertion source."),
)

def _normalise(term: str) -> str:
    value = unicodedata.normalize("NFKC", term).casefold()
    return re.sub(r"[^\\w]+", " ", value, flags=re.UNICODE).strip()

def _source_class(metadata_json: str) -> tuple[str, str]:
    try:
        metadata = json.loads(metadata_json)
    except (TypeError, json.JSONDecodeError):
        return "UNKNOWN", "Source metadata could not be parsed."
    dataset = str(metadata.get("dataset", ""))
    sources = metadata.get("sources", [])
    searchable = dataset + " " + json.dumps(sources, ensure_ascii=False)
    for key, category, basis in _SOURCE_CLASSES:
        if key in searchable.casefold():
            return category, basis
    return "UNKNOWN", "No recognised source family; reliability not inferred."

def _flags(row: tuple[Any, ...]) -> list[str]:
    assertion_uri, predicate, start_uri, start_term, end_uri, end_term = row
    p = str(predicate).upper()
    flags: list[str] = []
    same_uri = start_uri == end_uri
    same_term = _normalise(start_term) == _normalise(end_term)
    if same_uri:
        flags.append("SELF_REFERENCE")
    if same_term and not same_uri:
        flags.append("SAME_NORMALISED_TERM_DIFFERENT_URI")
    if p == "ANTONYM" and (same_uri or same_term):
        flags.append("ANTONYM_SAME_CONCEPT")
    if p in {"IS_A", "PART_OF", "HAS_PART", "HAS_MEMBER", "HAS_SUBSTANCE",
             "HAS_A", "HAS_PROPERTY", "CAUSES", "ENTAILS", "HAS_PREREQUISITE",
             "DERIVED_FROM", "FORM_OF", "MANNER_OF", "INSTANCE_OF"} and same_uri:
        flags.append("IRREFLEXIVE_RELATION_SELF_LINK")
    if p == "SYNONYM" and same_uri:
        flags.append("REDUNDANT_SELF_SYNONYM")
    if p == "DISTINCT_FROM" and (same_uri or same_term):
        flags.append("DISTINCT_FROM_SAME_CONCEPT")
    return sorted(set(flags))

def audit_database(database: str | Path, *, batch_size: int = 10000) -> dict[str, Any]:
    """Annotate every assertion, retaining source rows byte-for-byte unchanged."""
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    path = Path(database)
    if not path.is_file():
        raise FileNotFoundError(path)
    counts: Counter[str] = Counter()
    source_counts: Counter[str] = Counter()
    reviewed = 0
    with sqlite3.connect(path) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(_SCHEMA)
        db.execute("DELETE FROM assertion_quality")
        db.execute("DELETE FROM review_queue")
        db.execute("DELETE FROM source_reliability")
        cursor = db.execute(
            "SELECT assertion_uri, predicate, start_uri, start_term, end_uri, end_term, metadata_json "
            "FROM assertions ORDER BY assertion_uri"
        )
        quality_batch = []
        review_batch = []
        source_rows = set()
        for assertion_uri, predicate, start_uri, start_term, end_uri, end_term, metadata_json in cursor:
            category, basis = _source_class(metadata_json)
            source_key = "UNKNOWN"
            try:
                metadata = json.loads(metadata_json)
                dataset = metadata.get("dataset")
                if isinstance(dataset, str) and dataset:
                    source_key = dataset
            except (TypeError, json.JSONDecodeError):
                pass
            source_rows.add((source_key, category, basis))
            flags = _flags((assertion_uri, predicate, start_uri, start_term, end_uri, end_term))
            counts.update(flags)
            source_counts[category] += 1
            needs_review = bool(flags)
            quality_batch.append((
                assertion_uri, category, basis,
                json.dumps(flags, separators=(",", ":")), int(needs_review)
            ))
            if needs_review:
                reason = "; ".join(flags)
                review_batch.append((assertion_uri, reason, json.dumps(flags, separators=(",", ":"))))
                reviewed += 1
            if len(quality_batch) >= batch_size:
                db.executemany(
                    "INSERT INTO assertion_quality(assertion_uri, source_reliability, source_reliability_basis, flags_json, review_required) VALUES (?, ?, ?, ?, ?)",
                    quality_batch,
                )
                if review_batch:
                    db.executemany("INSERT INTO review_queue(assertion_uri, reason, flags_json) VALUES (?, ?, ?)", review_batch)
                quality_batch.clear()
                review_batch.clear()
        if quality_batch:
            db.executemany(
                "INSERT INTO assertion_quality(assertion_uri, source_reliability, source_reliability_basis, flags_json, review_required) VALUES (?, ?, ?, ?, ?)",
                quality_batch,
            )
        if review_batch:
            db.executemany("INSERT INTO review_queue(assertion_uri, reason, flags_json) VALUES (?, ?, ?)", review_batch)

        # A pair asserted as both synonym and antonym is suspicious, but not
        # automatically false: polysemy and source-specific senses need review.
        conflicting_pairs = db.execute("""
            SELECT CASE WHEN start_uri < end_uri THEN start_uri ELSE end_uri END AS left_uri,
                   CASE WHEN start_uri < end_uri THEN end_uri ELSE start_uri END AS right_uri
            FROM assertions
            WHERE predicate IN ('SYNONYM', 'ANTONYM')
            GROUP BY left_uri, right_uri
            HAVING SUM(CASE WHEN predicate='SYNONYM' THEN 1 ELSE 0 END) > 0
               AND SUM(CASE WHEN predicate='ANTONYM' THEN 1 ELSE 0 END) > 0
        """).fetchall()
        for left_uri, right_uri in conflicting_pairs:
            conflict_rows = db.execute(
                """SELECT assertion_uri, flags_json FROM assertions
                   JOIN assertion_quality USING(assertion_uri)
                   WHERE predicate IN ('SYNONYM', 'ANTONYM')
                     AND ((start_uri=? AND end_uri=?) OR (start_uri=? AND end_uri=?))""",
                (left_uri, right_uri, right_uri, left_uri),
            ).fetchall()
            for assertion_uri, raw_flags in conflict_rows:
                flags = sorted(set(json.loads(raw_flags)) | {"CONFLICTING_SYNONYM_ANTONYM_PAIR"})
                encoded = json.dumps(flags, separators=(",", ":"))
                db.execute(
                    "UPDATE assertion_quality SET flags_json=?, review_required=1 WHERE assertion_uri=?",
                    (encoded, assertion_uri),
                )
                db.execute(
                    """INSERT INTO review_queue(assertion_uri, reason, flags_json)
                       VALUES (?, ?, ?)
                       ON CONFLICT(assertion_uri) DO UPDATE SET
                         reason=excluded.reason, flags_json=excluded.flags_json""",
                    (assertion_uri, "; ".join(flags), encoded),
                )
                counts["CONFLICTING_SYNONYM_ANTONYM_PAIR"] += 1
                reviewed += 1

        db.executemany(
            "INSERT INTO source_reliability(source_key, category, basis) VALUES (?, ?, ?)",
            sorted(source_rows),
        )
        db.execute("INSERT OR REPLACE INTO metadata(key, value) VALUES ('quality_audit_schema_version', ?)", (SCHEMA_VERSION,))
        db.execute("INSERT OR REPLACE INTO metadata(key, value) VALUES ('adjudication_policy', 'All imported assertions remain NOT_ADJUDICATED and UNVERIFIED_SOURCE_ASSERTION; quality flags never approve or reject claims.')")
        total = db.execute("SELECT COUNT(*) FROM assertions").fetchone()[0]
        annotated = db.execute("SELECT COUNT(*) FROM assertion_quality").fetchone()[0]
        open_reviews = db.execute("SELECT COUNT(*) FROM review_queue WHERE status='OPEN'").fetchone()[0]
        db.commit()
    if total != annotated:
        raise RuntimeError(f"quality annotation coverage mismatch: {annotated}/{total}")
    return {
        "assertions": total,
        "annotated_assertions": annotated,
        "review_queue_open": open_reviews,
        "flag_counts": dict(sorted(counts.items())),
        "source_reliability_counts": dict(sorted(source_counts.items())),
        "approved_assertions": 0,
        "policy": "unverified assertions are never returned as approved knowledge",
    }
