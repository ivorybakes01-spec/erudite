"""Tests for durable communication event history and integrity."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from eru.dev.interface import DeveloperInterface
from eru.runtime.communication import ActorAttribution, CommunicationEvent, EvidenceOrigin
from eru.runtime.communication_ledger import CommunicationLedger
from eru.runtime.conversation_loop import ConversationLoop
from eru.runtime.message import ConversationMessage, MessageAct


class CommunicationLedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "communication.sqlite3"
        self.ledger = CommunicationLedger(self.path)

    def tearDown(self):
        self.ledger.close()
        self.temp.cleanup()

    def test_append_many_is_ordered_and_round_trips_event_provenance(self):
        incoming = CommunicationEvent(
            "GREET", "USER", "ERU", origin=EvidenceOrigin.OBSERVED,
            event_id="COMMUNICATION_1",
        )
        generated = CommunicationEvent.generated_response(
            ConversationMessage(MessageAct.GREETING, "Hello.", "ERU"),
            recipient="USER", event_id="ERU_GENERATION_1",
        )
        records = self.ledger.append_many("session-a", (incoming, generated))
        self.assertEqual(tuple(item.sequence for item in records), (1, 2))
        restored = self.ledger.events("session-a")
        self.assertEqual(tuple(item.event.event_id for item in restored),
                         ("COMMUNICATION_1", "ERU_GENERATION_1"))
        self.assertEqual(restored[0].event.origin, EvidenceOrigin.OBSERVED)
        self.assertEqual(restored[1].event.origin, EvidenceOrigin.GENERATED)
        self.assertTrue(self.ledger.verify())

    def test_duplicate_event_id_rolls_back_entire_batch(self):
        first = CommunicationEvent("GREET", "USER", "ERU",
                                   origin=EvidenceOrigin.OBSERVED,
                                   event_id="COMMUNICATION_1")
        duplicate = CommunicationEvent("THANK", "USER", "ERU",
                                       origin=EvidenceOrigin.OBSERVED,
                                       event_id="COMMUNICATION_1")
        self.ledger.append_many("session-a", (first,))
        with self.assertRaises(sqlite3.IntegrityError):
            self.ledger.append_many("session-a", (
                CommunicationEvent("FAREWELL", "USER", "ERU",
                                   origin=EvidenceOrigin.OBSERVED,
                                   event_id="COMMUNICATION_2"),
                duplicate,
            ))
        self.assertEqual(len(self.ledger.events("session-a")), 1)
        self.assertTrue(self.ledger.verify())

    def test_hash_chain_detects_row_tampering(self):
        event = CommunicationEvent("GREET", "USER", "ERU",
                                   origin=EvidenceOrigin.OBSERVED,
                                   event_id="COMMUNICATION_1")
        self.ledger.append_many("session-a", (event,))
        self.assertTrue(self.ledger.verify())
        self.ledger._connection.execute(
            "UPDATE communication_ledger SET content = ? WHERE event_id = ?",
            ("altered after recording", "COMMUNICATION_1"),
        )
        self.ledger._connection.commit()
        self.assertFalse(self.ledger.verify())

    def test_hash_chain_verification_fails_closed_on_invalid_origin(self):
        event = CommunicationEvent("GREET", "USER", "ERU",
                                   origin=EvidenceOrigin.OBSERVED,
                                   event_id="COMMUNICATION_1")
        self.ledger.append_many("session-a", (event,))
        self.ledger._connection.execute(
            "UPDATE communication_ledger SET origin = ? WHERE event_id = ?",
            ("NOT_AN_ORIGIN", "COMMUNICATION_1"),
        )
        self.ledger._connection.commit()
        self.assertFalse(self.ledger.verify())

    def test_transport_lifecycle_requires_ordered_confirmations(self):
        generated = CommunicationEvent.generated_response(
            ConversationMessage(MessageAct.GREETING, "Hello.", "ERU"),
            recipient="USER", event_id="ERU_GENERATION_1",
        )
        self.ledger.append_many("session-a", (generated,))
        handoff = self.ledger.record_transport_status(
            "session-a", "ERU_GENERATION_1", "TRANSPORT_HANDOFF",
            transport="LOCAL_UI",
        )
        self.assertEqual(handoff.event.predicate, "TRANSPORT_HANDOFF")
        delivered = self.ledger.record_transport_status(
            "session-a", "ERU_GENERATION_1", "DELIVERY_CONFIRMED",
            transport="LOCAL_UI",
        )
        self.assertEqual(delivered.event.predicate, "DELIVERY_CONFIRMED")
        received = self.ledger.record_transport_status(
            "session-a", "ERU_GENERATION_1", "RECEIPT_CONFIRMED",
            transport="LOCAL_UI",
        )
        self.assertEqual(received.event.predicate, "RECEIPT_CONFIRMED")
        self.assertTrue(self.ledger.verify())

    def test_transport_lifecycle_rejects_delivery_without_handoff(self):
        generated = CommunicationEvent.generated_response(
            ConversationMessage(MessageAct.GREETING, "Hello.", "ERU"),
            recipient="USER", event_id="ERU_GENERATION_1",
        )
        self.ledger.append_many("session-a", (generated,))
        with self.assertRaisesRegex(ValueError, "invalid transport transition"):
            self.ledger.record_transport_status(
                "session-a", "ERU_GENERATION_1", "DELIVERY_CONFIRMED",
                transport="LOCAL_UI",
            )

    def test_failed_delivery_is_terminal(self):
        generated = CommunicationEvent.generated_response(
            ConversationMessage(MessageAct.GREETING, "Hello.", "ERU"),
            recipient="USER", event_id="ERU_GENERATION_1",
        )
        self.ledger.append_many("session-a", (generated,))
        self.ledger.record_transport_status(
            "session-a", "ERU_GENERATION_1", "TRANSPORT_HANDOFF",
            transport="LOCAL_UI",
        )
        self.ledger.record_transport_status(
            "session-a", "ERU_GENERATION_1", "DELIVERY_FAILED",
            transport="LOCAL_UI",
        )
        with self.assertRaisesRegex(ValueError, "invalid transport transition"):
            self.ledger.record_transport_status(
                "session-a", "ERU_GENERATION_1", "DELIVERY_CONFIRMED",
                transport="LOCAL_UI",
            )

    def test_transport_identifier_cannot_change_mid_lifecycle(self):
        generated = CommunicationEvent.generated_response(
            ConversationMessage(MessageAct.GREETING, "Hello.", "ERU"),
            recipient="USER", event_id="ERU_GENERATION_1",
        )
        self.ledger.append_many("session-a", (generated,))
        self.ledger.record_transport_status(
            "session-a", "ERU_GENERATION_1", "TRANSPORT_HANDOFF",
            transport="LOCAL_UI",
        )
        with self.assertRaisesRegex(ValueError, "cannot change"):
            self.ledger.record_transport_status(
                "session-a", "ERU_GENERATION_1", "DELIVERY_CONFIRMED",
                transport="REMOTE_API",
            )

    def test_legacy_ledger_hashes_survive_schema_migration(self):
        self.ledger.close()
        connection = sqlite3.connect(self.path)
        connection.execute("DROP TABLE communication_ledger")
        connection.execute("""
            CREATE TABLE communication_ledger (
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
                recorded_at TEXT NOT NULL,
                previous_hash TEXT NOT NULL,
                record_hash TEXT NOT NULL UNIQUE,
                UNIQUE(session_id, event_id)
            )
        """)
        recorded_at = "2026-12-30T12:00:00+00:00"
        payload = {
            "session_id": "legacy", "event_id": "COMMUNICATION_1",
            "predicate": "GREET", "actor": "USER", "recipient": "ERU",
            "content": "Hello.", "fourth_role": None, "fourth_value": None,
            "origin": "OBSERVED", "related_event_id": None,
            "recorded_at": recorded_at, "previous_hash": "GENESIS",
        }
        digest = hashlib.sha256(json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")).hexdigest()
        connection.execute("""
            INSERT INTO communication_ledger (
                session_id, event_id, predicate, actor, recipient, content,
                fourth_role, fourth_value, origin, related_event_id,
                recorded_at, previous_hash, record_hash
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            "legacy", "COMMUNICATION_1", "GREET", "USER", "ERU", "Hello.",
            None, None, "OBSERVED", None, recorded_at, "GENESIS", digest,
        ))
        connection.commit()
        connection.close()
        self.ledger = CommunicationLedger(self.path)
        self.assertTrue(self.ledger.verify())
        record = self.ledger.events("legacy")[0]
        self.assertEqual(record.event.actor_attribution, ActorAttribution.DECLARED)
        self.ledger.append_many("legacy", (
            CommunicationEvent(
                "THANK", "USER", "ERU", origin=EvidenceOrigin.OBSERVED,
                event_id="COMMUNICATION_2",
            ),
        ))
        self.assertTrue(self.ledger.verify())
        self.assertEqual(len(self.ledger.events("legacy")), 2)

    def test_speaker_label_is_declared_not_verified(self):
        from eru.runtime.message import ConversationMessage, MessageAct
        event = CommunicationEvent.from_message(
            ConversationMessage(MessageAct.GREETING, "Hello.", "ALICE"),
            origin=EvidenceOrigin.OBSERVED,
            event_id="COMMUNICATION_1",
        )
        self.assertEqual(event.actor, "ALICE")
        self.assertEqual(event.actor_attribution, ActorAttribution.DECLARED)
        self.assertTrue(event.occurrence_established)

    def test_verified_actor_requires_provenance_reference(self):
        with self.assertRaisesRegex(ValueError, "requires an evidence reference"):
            CommunicationEvent(
                "GREET", "ALICE", "ERU", origin=EvidenceOrigin.OBSERVED,
                event_id="COMMUNICATION_1",
                actor_attribution=ActorAttribution.VERIFIED,
            )
        verified = CommunicationEvent(
            "GREET", "ALICE", "ERU", origin=EvidenceOrigin.OBSERVED,
            event_id="COMMUNICATION_1",
            actor_attribution=ActorAttribution.VERIFIED,
            attribution_evidence_ref="AUTHENTICATION_42",
        )
        self.ledger.append_many("session-a", (verified,))
        self.assertEqual(
            self.ledger.events("session-a")[0].event.attribution_evidence_ref,
            "AUTHENTICATION_42",
        )
        self.assertTrue(self.ledger.verify())

    def test_next_event_number_supports_session_resume(self):
        self.ledger.append_many("session-a", (
            CommunicationEvent("GREET", "USER", "ERU",
                               origin=EvidenceOrigin.OBSERVED,
                               event_id="COMMUNICATION_4"),
        ))
        self.assertEqual(self.ledger.next_event_number("session-a"), 5)


class ConversationLedgerIntegrationTests(unittest.TestCase):
    def test_conversation_loop_restores_history_and_continues_event_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "communication.sqlite3"
            ledger = CommunicationLedger(path)
            first = ConversationLoop(
                DeveloperInterface(), communication_ledger=ledger,
                communication_session_id="session-a",
            )
            first_turn = first.handle("GREETING: HELLO")
            self.assertEqual(first_turn.communication_event.event_id, "COMMUNICATION_1")
            self.assertEqual(len(ledger.events("session-a")), 2)
            ledger.close()

            reopened = CommunicationLedger(path)
            second = ConversationLoop(
                DeveloperInterface(), communication_ledger=reopened,
                communication_session_id="session-a",
            )
            self.assertEqual(len(second.communication_history), 2)
            second_turn = second.handle("THANKS: THANK_YOU")
            self.assertEqual(second_turn.communication_event.event_id, "COMMUNICATION_2")
            self.assertEqual(
                tuple(item.event.event_id for item in reopened.events("session-a")),
                ("COMMUNICATION_1", "ERU_GENERATION_1",
                 "COMMUNICATION_2", "ERU_GENERATION_2"),
            )
            self.assertTrue(reopened.verify())
            reopened.close()

    def test_conversation_loop_exposes_transport_lifecycle(self):
        with tempfile.TemporaryDirectory() as directory:
            ledger = CommunicationLedger(Path(directory) / "communication.sqlite3")
            loop = ConversationLoop(
                DeveloperInterface(), communication_ledger=ledger,
                communication_session_id="session-a",
            )
            turn = loop.handle("GREETING: HELLO")
            generated_id = turn.outgoing_generation_event.event_id
            handoff = loop.record_transport_status(
                generated_id, "TRANSPORT_HANDOFF", transport="LOCAL_UI"
            )
            delivered = loop.record_transport_status(
                generated_id, "DELIVERY_CONFIRMED", transport="LOCAL_UI"
            )
            self.assertEqual(handoff.predicate, "TRANSPORT_HANDOFF")
            self.assertEqual(delivered.predicate, "DELIVERY_CONFIRMED")
            self.assertEqual(len(loop.communication_history), 4)
            self.assertTrue(ledger.verify())
            ledger.close()

    def test_conversation_loop_accepts_explicit_verified_actor_attribution(self):
        with tempfile.TemporaryDirectory() as directory:
            ledger = CommunicationLedger(Path(directory) / "communication.sqlite3")
            loop = ConversationLoop(
                DeveloperInterface(), communication_ledger=ledger,
                communication_session_id="session-a",
            )
            turn = loop.handle(
                "GREETING: HELLO", actor_attribution=ActorAttribution.VERIFIED,
                attribution_evidence_ref="AUTHENTICATION_42",
            )
            self.assertEqual(
                turn.communication_event.actor_attribution, ActorAttribution.VERIFIED
            )
            self.assertEqual(
                turn.communication_event.attribution_evidence_ref, "AUTHENTICATION_42"
            )
            self.assertTrue(ledger.verify())
            ledger.close()

    def test_durable_ledger_requires_explicit_session_id(self):
        with tempfile.TemporaryDirectory() as directory:
            ledger = CommunicationLedger(Path(directory) / "communication.sqlite3")
            with self.assertRaisesRegex(ValueError, "session_id is required"):
                ConversationLoop(DeveloperInterface(), communication_ledger=ledger)
            ledger.close()


if __name__ == "__main__":
    unittest.main()
