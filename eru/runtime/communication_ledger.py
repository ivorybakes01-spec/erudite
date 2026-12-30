"""Durable append-only ledger for communication events.

The ledger records communication actions and generated-response representations.
It does not promote communicated content into semantic/world knowledge.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
from typing import Iterable

from eru.runtime.communication import ActorAttribution, CommunicationEvent, EvidenceOrigin


@dataclass(frozen=True)
class CommunicationLedgerRecord:
    sequence: int
    session_id: str
    event: CommunicationEvent
    recorded_at: str
    previous_hash: str
    record_hash: str


class CommunicationLedger:
    """SQLite event ledger with ordered records and a verifiable hash chain."""

    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        self._connection = sqlite3.connect(self.path)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS communication_ledger (
                sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                event_id TEXT NOT NULL,
                predicate TEXT NOT NULL,
                actor TEXT NOT NULL,
                recipient TEXT NOT NULL,
                content TEXT,
                fourth_role TEXT,
                fourth_value TEXT,
                origin TEXT NOT NULL,
                related_event_id TEXT,
                actor_attribution TEXT NOT NULL DEFAULT 'DECLARED',
                attribution_evidence_ref TEXT,
                ledger_version INTEGER NOT NULL DEFAULT 2,
                recorded_at TEXT NOT NULL,
                previous_hash TEXT NOT NULL,
                record_hash TEXT NOT NULL UNIQUE,
                UNIQUE(session_id, event_id)
            )
            """
        )
        columns = {
            row["name"] for row in self._connection.execute(
                "PRAGMA table_info(communication_ledger)"
            )
        }
        if "actor_attribution" not in columns:
            self._connection.execute(
                "ALTER TABLE communication_ledger ADD COLUMN actor_attribution "
                "TEXT NOT NULL DEFAULT 'DECLARED'"
            )
        if "attribution_evidence_ref" not in columns:
            self._connection.execute(
                "ALTER TABLE communication_ledger ADD COLUMN attribution_evidence_ref TEXT"
            )
        if "ledger_version" not in columns:
            self._connection.execute(
                "ALTER TABLE communication_ledger ADD COLUMN ledger_version "
                "INTEGER NOT NULL DEFAULT 1"
            )
        self._connection.execute(
            "CREATE INDEX IF NOT EXISTS communication_ledger_session "
            "ON communication_ledger(session_id, sequence)"
        )
        self._connection.commit()

    @staticmethod
    def _payload(session_id: str, event: CommunicationEvent, recorded_at: str,
                 previous_hash: str, *, version: int = 2) -> str:
        payload = {
            "session_id": session_id,
            "event_id": event.event_id,
            "predicate": event.predicate,
            "actor": event.actor,
            "recipient": event.recipient,
            "content": event.content,
            "fourth_role": event.fourth_role,
            "fourth_value": event.fourth_value,
            "origin": event.origin.value,
            "related_event_id": event.related_event_id,
            "recorded_at": recorded_at,
            "previous_hash": previous_hash,
        }
        if version >= 2:
            payload["actor_attribution"] = event.actor_attribution.value
            payload["attribution_evidence_ref"] = event.attribution_evidence_ref
        return json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )

    def append_many(
        self, session_id: str, events: Iterable[CommunicationEvent]
    ) -> tuple[CommunicationLedgerRecord, ...]:
        if not isinstance(session_id, str) or not session_id.strip():
            raise ValueError("session_id must be non-empty")
        session_id = session_id.strip()
        batch = tuple(events)
        if not batch:
            return ()
        if any(not isinstance(event, CommunicationEvent) for event in batch):
            raise TypeError("all ledger entries must be CommunicationEvent values")
        if any(not event.event_id for event in batch):
            raise ValueError("durable communication events require event IDs")
        if len({event.event_id for event in batch}) != len(batch):
            raise ValueError("event IDs must be unique within an append batch")

        records: list[CommunicationLedgerRecord] = []
        try:
            self._connection.execute("BEGIN IMMEDIATE")
            row = self._connection.execute(
                "SELECT record_hash FROM communication_ledger "
                "ORDER BY sequence DESC LIMIT 1"
            ).fetchone()
            previous_hash = row["record_hash"] if row else "GENESIS"
            for event in batch:
                recorded_at = datetime.now(timezone.utc).isoformat()
                payload = self._payload(
                    session_id, event, recorded_at, previous_hash, version=2
                )
                record_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
                cursor = self._connection.execute(
                    """INSERT INTO communication_ledger (
                        session_id, event_id, predicate, actor, recipient, content,
                        fourth_role, fourth_value, origin, related_event_id,
                        actor_attribution, attribution_evidence_ref, ledger_version,
                        recorded_at, previous_hash, record_hash
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        session_id.strip(), event.event_id, event.predicate,
                        event.actor, event.recipient, event.content,
                        event.fourth_role, event.fourth_value, event.origin.value,
                        event.related_event_id, event.actor_attribution.value,
                        event.attribution_evidence_ref, 2, recorded_at, previous_hash, record_hash,
                    ),
                )
                records.append(CommunicationLedgerRecord(
                    cursor.lastrowid, session_id.strip(), event, recorded_at,
                    previous_hash, record_hash,
                ))
                previous_hash = record_hash
            self._connection.commit()
        except Exception:
            self._connection.rollback()
            raise
        return tuple(records)

    def record_transport_status(
        self, session_id: str, generated_event_id: str, status: str,
        *, transport: str,
    ) -> CommunicationLedgerRecord:
        """Append a validated handoff/delivery/receipt/failure observation."""
        if status not in {
            "TRANSPORT_HANDOFF", "DELIVERY_CONFIRMED",
            "RECEIPT_CONFIRMED", "DELIVERY_FAILED",
        }:
            raise ValueError("unsupported transport status")
        if not isinstance(transport, str) or not transport.strip():
            raise ValueError("transport must be a non-empty identifier")
        history = self.events(session_id)
        generated = next(
            (record.event for record in history
             if record.event.event_id == generated_event_id),
            None,
        )
        if generated is None or generated.predicate != "GENERATE_RESPONSE":
            raise ValueError("transport status must reference a generated response")
        transport_records = [
            record.event for record in history
            if record.event.related_event_id == generated_event_id
            and record.event.predicate in {
                "TRANSPORT_HANDOFF", "DELIVERY_CONFIRMED",
                "RECEIPT_CONFIRMED", "DELIVERY_FAILED",
            }
        ]
        prior = [event.predicate for event in transport_records]
        if transport_records and any(
            event.recipient != transport.strip().upper()
            for event in transport_records
        ):
            raise ValueError("transport identifier cannot change during one response lifecycle")
        if status in prior:
            raise ValueError(f"{status} already recorded for this response")
        allowed = {
            (): {"TRANSPORT_HANDOFF"},
            ("TRANSPORT_HANDOFF",): {"DELIVERY_CONFIRMED", "DELIVERY_FAILED"},
            ("TRANSPORT_HANDOFF", "DELIVERY_CONFIRMED"): {"RECEIPT_CONFIRMED"},
        }
        state = tuple(prior)
        if status not in allowed.get(state, set()):
            raise ValueError(
                f"invalid transport transition from {state or ('GENERATED',)} to {status}"
            )
        event = CommunicationEvent.transport_event(
            status, related_event_id=generated_event_id,
            recipient=transport.strip().upper(),
            event_id=f"TRANSPORT_{max((r.sequence for r in history), default=0) + 1}",
        )
        return self.append_many(session_id, (event,))[0]

    def events(self, session_id: str) -> tuple[CommunicationLedgerRecord, ...]:
        if not isinstance(session_id, str) or not session_id.strip():
            raise ValueError("session_id must be non-empty")
        rows = self._connection.execute(
            "SELECT * FROM communication_ledger WHERE session_id = ? "
            "ORDER BY sequence",
            (session_id.strip(),),
        ).fetchall()
        return tuple(self._record(row) for row in rows)

    def all_events(self) -> tuple[CommunicationLedgerRecord, ...]:
        rows = self._connection.execute(
            "SELECT * FROM communication_ledger ORDER BY sequence"
        ).fetchall()
        return tuple(self._record(row) for row in rows)

    def next_event_number(self, session_id: str) -> int:
        """Return the next COMMUNICATION_n number for a resumed session."""
        numbers = []
        for record in self.events(session_id):
            event_id = record.event.event_id or ""
            if event_id.startswith("COMMUNICATION_"):
                suffix = event_id.removeprefix("COMMUNICATION_")
                if suffix.isdigit():
                    numbers.append(int(suffix))
        return max(numbers, default=0) + 1

    def verify(self) -> bool:
        """Verify every stored row against its payload and predecessor hash."""
        previous_hash = "GENESIS"
        for row in self._connection.execute(
            "SELECT * FROM communication_ledger ORDER BY sequence"
        ):
            if row["previous_hash"] != previous_hash:
                return False
            try:
                event = CommunicationEvent(
                    predicate=row["predicate"],
                    actor=row["actor"],
                    recipient=row["recipient"],
                    content=row["content"],
                    fourth_role=row["fourth_role"],
                    fourth_value=row["fourth_value"],
                    origin=EvidenceOrigin(row["origin"]),
                    event_id=row["event_id"],
                    related_event_id=row["related_event_id"],
                    actor_attribution=ActorAttribution(row["actor_attribution"]),
                    attribution_evidence_ref=row["attribution_evidence_ref"],
                )
                payload = self._payload(
                    row["session_id"], event, row["recorded_at"], previous_hash,
                    version=row["ledger_version"],
                )
                expected = hashlib.sha256(payload.encode("utf-8")).hexdigest()
            except (TypeError, ValueError):
                return False
            if expected != row["record_hash"]:
                return False
            previous_hash = row["record_hash"]
        return True

    @staticmethod
    def _record(row: sqlite3.Row) -> CommunicationLedgerRecord:
        event = CommunicationEvent(
            predicate=row["predicate"],
            actor=row["actor"],
            recipient=row["recipient"],
            content=row["content"],
            fourth_role=row["fourth_role"],
            fourth_value=row["fourth_value"],
            origin=EvidenceOrigin(row["origin"]),
            event_id=row["event_id"],
            related_event_id=row["related_event_id"],
            actor_attribution=ActorAttribution(row["actor_attribution"]),
            attribution_evidence_ref=row["attribution_evidence_ref"],
        )
        return CommunicationLedgerRecord(
            row["sequence"], row["session_id"], event, row["recorded_at"],
            row["previous_hash"], row["record_hash"],
        )

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> "CommunicationLedger":
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        self.close()
