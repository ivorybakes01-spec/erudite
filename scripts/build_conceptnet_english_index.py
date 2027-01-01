#!/usr/bin/env python3
"""Build and independently audit the English-English ConceptNet 5.7.0 index.

This runs in a clean CI worker so the large upstream archive never needs to be
uploaded through a chat client. ConceptNet weights are retained as source
metadata and are never interpreted as truth probabilities.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

# Running a script by filename places scripts/, not the repository root, on
# sys.path. Add the checkout root explicitly so the repository package imports.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eru.knowledge.conceptnet_quality import audit_database
from eru.knowledge.conceptnet_base import (
    DATASET_LICENSE,
    DATASET_NAME,
    DATASET_URL,
    ConceptNetEnglish,
    _english_concept,
)


def audit_source(path: Path) -> tuple[int, int]:
    total = 0
    english_english = 0
    with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
        for line_number, line in enumerate(stream, 1):
            total += 1
            fields = line.rstrip("\r\n").split("\t", 4)
            if len(fields) != 5:
                raise ValueError(f"line {line_number}: expected five TSV fields")
            if _english_concept(fields[2]) is not None and _english_concept(fields[3]) is not None:
                english_english += 1
    return total, english_english


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()

    source = args.source
    database = args.database
    report = args.report
    if not source.is_file() or source.stat().st_size == 0:
        raise FileNotFoundError(f"missing or empty source archive: {source}")

    total_rows, expected_english = audit_source(source)
    result = ConceptNetEnglish.import_tsv(
        source, database, replace_existing=False, batch_size=10000
    )

    with sqlite3.connect(database) as connection:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        actual = connection.execute("SELECT COUNT(*) FROM assertions").fetchone()[0]
        distinct_concepts = connection.execute(
            "SELECT COUNT(*) FROM (SELECT start_uri AS uri FROM assertions "
            "UNION SELECT end_uri AS uri FROM assertions)"
        ).fetchone()[0]
        distinct_predicates = connection.execute(
            "SELECT COUNT(DISTINCT predicate) FROM assertions"
        ).fetchone()[0]
        bad_language = connection.execute(
            "SELECT COUNT(*) FROM assertions "
            "WHERE start_uri NOT LIKE '/c/en/%' OR end_uri NOT LIKE '/c/en/%'"
        ).fetchone()[0]
        missing_metadata = connection.execute(
            "SELECT COUNT(*) FROM assertions WHERE metadata_json IS NULL OR metadata_json = ''"
        ).fetchone()[0]

    if integrity != "ok":
        raise RuntimeError(f"SQLite integrity check failed: {integrity}")
    if actual != expected_english or actual != result["english_assertion_count"]:
        raise RuntimeError(
            f"count mismatch: source={expected_english}, database={actual}, importer={result['english_assertion_count']}"
        )
    if bad_language or missing_metadata:
        raise RuntimeError(
            f"invalid rows: non-English endpoints={bad_language}, missing metadata={missing_metadata}"
        )

    quality_audit = audit_database(database)
    with sqlite3.connect(database) as connection:
        post_audit_integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        unverified_count = connection.execute(
            "SELECT COUNT(*) FROM assertion_quality "
            "WHERE adjudication_status != 'NOT_ADJUDICATED' "
            "OR truth_status != 'UNVERIFIED_SOURCE_ASSERTION'"
        ).fetchone()[0]
    if post_audit_integrity != "ok" or unverified_count:
        raise RuntimeError(
            f"post-audit safety check failed: integrity={post_audit_integrity}, "
            f"unexpected adjudications={unverified_count}"
        )

    manifest = {
        "format": "eru.conceptnet-ingestion-audit",
        "version": 1,
        "dataset": DATASET_NAME,
        "license": DATASET_LICENSE,
        "source_url": DATASET_URL,
        "source_archive": source.name,
        "source_archive_bytes": source.stat().st_size,
        "source_archive_sha256": sha256(source),
        "source_total_assertion_rows": total_rows,
        "english_to_english_assertions": actual,
        "english_assertion_coverage_percent": 100.0,
        "distinct_concept_uris": distinct_concepts,
        "distinct_predicates": distinct_predicates,
        "sqlite_integrity_check": integrity,
        "non_english_endpoint_rows": bad_language,
        "missing_source_metadata_rows": missing_metadata,
        "source_weights_semantics": "retained metadata only; not truth or probability",
        "adjudication": "NOT_ADJUDICATED",
        "truth_status": "UNVERIFIED_SOURCE_ASSERTION",
        "database_file": database.name,
        "database_bytes": database.stat().st_size,
        "quality_audit": quality_audit,
        "post_audit_integrity_check": post_audit_integrity,
        "unexpected_adjudicated_assertions": unverified_count,
        "provenance": "Every row retains the canonical ConceptNet assertion URI, endpoint URIs, relation-derived predicate, source weight, and full source metadata JSON.",
        "attribution": (
            "This work includes data from ConceptNet 5, compiled by the Commonsense "
            "Computing Initiative, under CC BY-SA 4.0. Contributors include "
            "Commonsense Computing projects, Wikimedia projects, Games with a Purpose, "
            "Princeton University's WordNet, DBpedia, Unicode, and OpenCyc."
        ),
    }
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
