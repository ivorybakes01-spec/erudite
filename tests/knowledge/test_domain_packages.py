"""Tests for declarative external-domain knowledge packages."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from eru.domains import DomainPackage, DomainPackageError, DomainRegistry
from eru.knowledge.core.planning import ActionSchema
from eru.knowledge.core.triple_rules import TripleRule


def sample_package() -> dict[str, object]:
    return {
        "schema_version": 1,
        "id": "test.world",
        "name": "Test World",
        "version": "1.0.0",
        "description": "A tiny fixture domain.",
        "concepts": [
            {"id": "PLAYER", "description": "The controlled player."},
            {"id": "LOCATION", "description": "A world location."},
        ],
        "predicates": [
            {"name": "AT", "description": "Relates an entity to its location."},
            {"name": "CAN_MOVE", "description": "A declared movement capability."},
        ],
        "rules": [],
        "actions": [],
    }


class DomainPackageTests(unittest.TestCase):
    def test_loads_vocabulary_without_asserting_facts(self) -> None:
        package = DomainPackage.from_dict(sample_package())
        self.assertEqual(package.identifier, "test.world")
        self.assertEqual([item.identifier for item in package.concepts], ["PLAYER", "LOCATION"])
        self.assertEqual(package.rules, ())
        self.assertEqual(package.actions, ())
        self.assertEqual(package.summary()["predicate_count"], 2)

    def test_loads_from_json_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "domain.json"
            path.write_text(json.dumps(sample_package()), encoding="utf-8")
            package = DomainPackage.load(path)
        self.assertEqual(package.source, str(path.resolve()))

    def test_compiles_explicit_action_schemas(self) -> None:
        payload = sample_package()
        payload["actions"] = [{
            "name": "MOVE",
            "preconditions": [{
                "predicate": "AT",
                "arguments": [["SUBJECT", "?PLAYER"], ["OBJECT", "?FROM"]],
            }],
            "effects": [{
                "predicate": "AT",
                "arguments": [["SUBJECT", "?PLAYER"], ["OBJECT", "?TO"]],
            }],
            "delete_effects": [{
                "predicate": "AT",
                "arguments": [["SUBJECT", "?PLAYER"], ["OBJECT", "?FROM"]],
            }],
            "cost": 1,
        }]
        package = DomainPackage.from_dict(payload)
        self.assertEqual(len(package.actions), 1)
        self.assertIsInstance(package.actions[0], ActionSchema)
        self.assertEqual(package.actions[0].name, "MOVE")

    def test_compiles_explicit_inference_rules(self) -> None:
        payload = sample_package()
        payload["rules"] = [{
            "name": "LOCATION_IMPLIES_MOVEMENT_CAPABILITY",
            "premises": [{
                "subject": {"type": "variable", "name": "PLAYER"},
                "predicate": "AT",
                "object": {"type": "variable", "name": "LOCATION"},
            }],
            "conclusion": {
                "subject": {"variable": "PLAYER"},
                "predicate": "CAN_MOVE",
                "object": {"variable": "LOCATION"},
            },
            "safety": "DEFEASIBLE",
            "exceptions": [],
        }]
        package = DomainPackage.from_dict(payload)
        self.assertEqual(len(package.rules), 1)
        self.assertIsInstance(package.rules[0], TripleRule)

    def test_rejects_unknown_schema_fields(self) -> None:
        payload = sample_package()
        payload["execute_python"] = "print('no')"
        with self.assertRaisesRegex(DomainPackageError, "unknown domain package field"):
            DomainPackage.from_dict(payload)

    def test_rejects_duplicate_identifiers(self) -> None:
        payload = sample_package()
        payload["concepts"].append({"id": "PLAYER", "description": "Duplicate."})
        with self.assertRaisesRegex(DomainPackageError, "duplicate concept"):
            DomainPackage.from_dict(payload)

    def test_rejects_undeclared_predicates(self) -> None:
        payload = sample_package()
        payload["actions"] = [{
            "name": "MOVE",
            "preconditions": [{
                "predicate": "UNKNOWN",
                "arguments": [["SUBJECT", "?PLAYER"], ["OBJECT", "?FROM"]],
            }],
            "effects": [{
                "predicate": "AT",
                "arguments": [["SUBJECT", "?PLAYER"], ["OBJECT", "?TO"]],
            }],
            "delete_effects": [],
            "cost": 1,
        }]
        with self.assertRaisesRegex(DomainPackageError, "undeclared predicate"):
            DomainPackage.from_dict(payload)

    def test_rejects_unsupported_schema_version(self) -> None:
        payload = sample_package()
        payload["schema_version"] = 99
        with self.assertRaisesRegex(DomainPackageError, "unsupported"):
            DomainPackage.from_dict(payload)

    def test_registry_rejects_duplicate_packages(self) -> None:
        package = DomainPackage.from_dict(sample_package())
        registry = DomainRegistry()
        registry.register(package)
        self.assertIs(registry.get("test.world"), package)
        with self.assertRaisesRegex(ValueError, "already registered"):
            registry.register(package)


if __name__ == "__main__":
    unittest.main()
