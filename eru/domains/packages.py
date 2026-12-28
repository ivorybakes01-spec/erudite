"""Loadable, declarative knowledge packages for external domains.

A domain package describes an environment without embedding that environment in
Eru's general reasoning engine. Packages contain vocabulary, explicit inference
rules, and planning action schemas. Loading a package never asserts world facts
or executes actions.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
import json
from pathlib import Path
import re
from typing import Any

from eru.knowledge.core.planning import ActionSchema
from eru.knowledge.core.triple_rules import TriplePattern, TripleRule

_PACKAGE_ID = re.compile(r"^[a-z][a-z0-9_.-]*$")
_LABEL = re.compile(r"^[A-Z][A-Z0-9_]*$")
_SUPPORTED_SCHEMA_VERSION = 1


class DomainPackageError(ValueError):
    """A domain package is malformed or incompatible."""


@dataclass(frozen=True)
class DomainConcept:
    identifier: str
    description: str
    kind: str = "entity"


@dataclass(frozen=True)
class DomainPredicate:
    name: str
    description: str
    roles: tuple[str, ...] = ("SUBJECT", "OBJECT")
    fourth_component_role: str | None = None


@dataclass(frozen=True)
class DomainPackage:
    """Immutable, validated domain knowledge, separate from Eru's reasoner."""

    identifier: str
    name: str
    version: str
    description: str
    concepts: tuple[DomainConcept, ...]
    predicates: tuple[DomainPredicate, ...]
    rules: tuple[TripleRule, ...] = ()
    actions: tuple[ActionSchema, ...] = ()
    source: str | None = None

    @classmethod
    def from_dict(
        cls, payload: object, *, source: str | None = None
    ) -> "DomainPackage":
        if not isinstance(payload, dict):
            raise DomainPackageError("domain package root must be an object")
        allowed = {
            "schema_version", "id", "name", "version", "description",
            "concepts", "predicates", "rules", "actions",
        }
        unknown = set(payload) - allowed
        if unknown:
            raise DomainPackageError(
                "unknown domain package field(s): " + ", ".join(sorted(unknown))
            )
        schema_version = payload.get("schema_version")
        if type(schema_version) is not int or schema_version != _SUPPORTED_SCHEMA_VERSION:
            raise DomainPackageError(
                f"unsupported domain package schema_version: {schema_version!r}"
            )

        identifier = _required_string(payload, "id")
        if not _PACKAGE_ID.fullmatch(identifier):
            raise DomainPackageError("domain id must be lowercase letters, digits, '.', '_' or '-'")
        name = _required_string(payload, "name")
        version = _required_string(payload, "version")
        description = _required_string(payload, "description")

        raw_concepts = payload.get("concepts", [])
        raw_predicates = payload.get("predicates", [])
        raw_rules = payload.get("rules", [])
        raw_actions = payload.get("actions", [])
        for field, value in (
            ("concepts", raw_concepts), ("predicates", raw_predicates),
            ("rules", raw_rules), ("actions", raw_actions),
        ):
            if not isinstance(value, list):
                raise DomainPackageError(f"{field} must be a list")

        concepts = tuple(_parse_concept(item) for item in raw_concepts)
        predicates = tuple(_parse_predicate(item) for item in raw_predicates)
        _unique((item.identifier for item in concepts), "concept identifier")
        _unique((item.name for item in predicates), "predicate name")

        try:
            rules = tuple(_parse_rule(item) for item in raw_rules)
            actions = tuple(_parse_action(item) for item in raw_actions)
        except (TypeError, ValueError, KeyError) as error:
            raise DomainPackageError(f"invalid rule or action schema: {error}") from error
        _unique((item.name for item in rules), "rule name")
        _unique((item.name for item in actions), "action name")

        declared_predicates = {item.name for item in predicates}
        used_predicates = {
            pattern.predicate
            for rule in rules
            for pattern in (*rule.premises, rule.conclusion, *rule.exceptions)
        }
        used_predicates.update(
            pattern.predicate
            for action in actions
            for pattern in (*action.preconditions, *action.effects, *action.delete_effects)
        )
        undeclared = used_predicates - declared_predicates
        if undeclared:
            raise DomainPackageError(
                "rules/actions use undeclared predicate(s): " + ", ".join(sorted(undeclared))
            )

        return cls(
            identifier, name, version, description, concepts, predicates,
            rules, actions, source,
        )

    @classmethod
    def load(cls, path: str | Path) -> "DomainPackage":
        """Load JSON data only; packages cannot execute code during loading."""
        package_path = Path(path).expanduser()
        try:
            with package_path.open("r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except OSError as error:
            raise DomainPackageError(f"cannot read domain package {package_path}: {error}") from error
        except json.JSONDecodeError as error:
            raise DomainPackageError(
                f"invalid JSON in domain package {package_path}: {error}"
            ) from error
        return cls.from_dict(payload, source=str(package_path.resolve()))

    def rules_for_context(self, context: str) -> tuple[TripleRule, ...]:
        """Return copies of package rules explicitly scoped to one observation context."""
        if not isinstance(context, str) or not context.strip():
            raise ValueError("rule context must be a non-empty string")

        def scope_term(term):
            return _scope_pattern(term, context) if isinstance(term, TriplePattern) else term

        scoped = []
        for rule in self.rules:
            scoped.append(replace(
                rule,
                premises=tuple(_scope_pattern(item, context) for item in rule.premises),
                conclusion=_scope_pattern(rule.conclusion, context),
                exceptions=tuple(_scope_pattern(item, context) for item in rule.exceptions),
            ))
        return tuple(scoped)

    def summary(self) -> dict[str, object]:
        return {
            "id": self.identifier,
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "concept_count": len(self.concepts),
            "predicate_count": len(self.predicates),
            "rule_count": len(self.rules),
            "action_count": len(self.actions),
            "source": self.source,
        }


class DomainRegistry:
    """In-memory registry; registering knowledge does not assert its contents."""

    def __init__(self) -> None:
        self._packages: dict[str, DomainPackage] = {}

    def register(self, package: DomainPackage) -> None:
        if not isinstance(package, DomainPackage):
            raise TypeError("package must be a DomainPackage")
        if package.identifier in self._packages:
            raise ValueError(f"domain package already registered: {package.identifier}")
        self._packages[package.identifier] = package

    def get(self, identifier: str) -> DomainPackage:
        try:
            return self._packages[identifier]
        except KeyError as error:
            raise KeyError(f"unknown domain package: {identifier}") from error

    def packages(self) -> tuple[DomainPackage, ...]:
        return tuple(self._packages[key] for key in sorted(self._packages))


def _required_string(payload: dict[str, Any], field: str) -> str:
    value = payload.get(field)
    if not isinstance(value, str) or not value.strip():
        raise DomainPackageError(f"{field} must be a non-empty string")
    return value.strip()


def _parse_concept(raw: object) -> DomainConcept:
    if not isinstance(raw, dict) or set(raw) - {"id", "description", "kind"}:
        raise DomainPackageError("each concept must contain only id, description, and kind")
    identifier = _required_string(raw, "id")
    if not _LABEL.fullmatch(identifier):
        raise DomainPackageError(f"invalid concept id: {identifier!r}")
    return DomainConcept(
        identifier, _required_string(raw, "description"),
        _required_string(raw, "kind") if "kind" in raw else "entity",
    )


def _parse_predicate(raw: object) -> DomainPredicate:
    if not isinstance(raw, dict) or set(raw) - {
        "name", "description", "roles", "fourth_component_role"
    }:
        raise DomainPackageError(
            "each predicate must contain only name, description, roles, and fourth_component_role"
        )
    name = _required_string(raw, "name")
    if not _LABEL.fullmatch(name):
        raise DomainPackageError(f"invalid predicate name: {name!r}")
    roles_raw = raw.get("roles", ["SUBJECT", "OBJECT"])
    if not isinstance(roles_raw, list) or not all(
        isinstance(role, str) and role.strip() for role in roles_raw
    ):
        raise DomainPackageError(f"predicate {name} roles must be a list of non-empty strings")
    roles = tuple(role.strip() for role in roles_raw)
    if len(roles) != len(set(roles)) or "SUBJECT" not in roles or "OBJECT" not in roles:
        raise DomainPackageError(
            f"predicate {name} roles must be unique and include SUBJECT and OBJECT"
        )
    fourth = raw.get("fourth_component_role")
    if fourth is not None and (not isinstance(fourth, str) or not fourth.strip()):
        raise DomainPackageError(f"predicate {name} fourth_component_role must be a string")
    if fourth is not None and fourth not in roles:
        raise DomainPackageError(
            f"predicate {name} fourth_component_role must appear in roles"
        )
    return DomainPredicate(
        name, _required_string(raw, "description"), roles, fourth
    )


def _parse_rule(raw: object) -> TripleRule:
    if not isinstance(raw, dict):
        raise DomainPackageError("each rule must be an object")
    return TripleRule.from_dict(raw)


def _parse_action(raw: object) -> ActionSchema:
    if not isinstance(raw, dict):
        raise DomainPackageError("each action must be an object")
    return ActionSchema.from_dict(raw)


def _unique(values, label: str) -> None:
    seen: set[str] = set()
    duplicates: set[str] = set()
    for value in values:
        if value in seen:
            duplicates.add(value)
        seen.add(value)
    if duplicates:
        raise DomainPackageError(
            f"duplicate {label}(s): " + ", ".join(sorted(duplicates))
        )



def _scope_pattern(pattern: TriplePattern, context: str) -> TriplePattern:
    """Copy a rule pattern while pinning it to one observation context."""
    def scope_term(term):
        return _scope_pattern(term, context) if isinstance(term, TriplePattern) else term

    return replace(
        pattern,
        subject=scope_term(pattern.subject),
        object=scope_term(pattern.object),
        roles=tuple((role, scope_term(term)) for role, term in pattern.roles),
        context=context,
        context_is_set=True,
    )
