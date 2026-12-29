"""Explicit recursive pattern rules for ID-bearing triples."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
import heapq
from typing import Union, cast
from uuid import uuid4

from eru.knowledge.core.semantic_core import (
    Argument,
    Derivation,
    Polarity,
    Proposition,
    PropositionAssessment,
    PropositionId,
    Quantification,
    ReferentId,
    Scope,
)
from eru.knowledge.core.triple_reasoner import TripleReasoner


@dataclass(frozen=True)
class Variable:
    """A rule-local binding for a subject or object referent."""

    name: str

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("rule variable name must not be empty")


PatternTerm = Union[
    Variable,
    str,
    "TriplePattern",
]


@dataclass(frozen=True)
class TriplePattern:
    """A role-aware proposition pattern; original triple arguments stay compatible."""

    subject: PatternTerm
    predicate: str
    object: PatternTerm
    roles: tuple[tuple[str, PatternTerm], ...] = ()
    scope: Scope | None = None
    quantification: Quantification | None = None
    polarity: Polarity | None = None
    context: str | None = None
    context_is_set: bool = False

    def __post_init__(self) -> None:
        if not self.predicate.strip():
            raise ValueError("pattern predicate must not be empty")
        role_names = [role for role, _ in self.roles]
        if len(role_names) != len(set(role_names)):
            raise ValueError("pattern argument roles must be unique")
        if any(not role.strip() or role in {"SUBJECT", "OBJECT"} for role in role_names):
            raise ValueError("additional pattern roles must be named and cannot repeat SUBJECT/OBJECT")


class RuleSafety(str, Enum):
    """Whether a declared rule is deductive or defeasible."""

    DEDUCTIVE = "DEDUCTIVE"
    DEFEASIBLE = "DEFEASIBLE"


@dataclass(frozen=True)
class TripleRule:
    """A caller-defined inference rule with explicit premises and conclusion."""

    name: str
    premises: tuple[TriplePattern, ...]
    conclusion: TriplePattern
    safety: RuleSafety = RuleSafety.DEFEASIBLE
    exceptions: tuple[TriplePattern, ...] = ()

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("rule name must not be empty")
        object.__setattr__(self, "safety", RuleSafety(self.safety))
        object.__setattr__(self, "exceptions", tuple(self.exceptions))
        if not self.premises:
            raise ValueError("rule must have at least one premise")
        bound = set().union(*(self._variables(item) for item in self.premises))
        unbound = self._variables(self.conclusion) - bound
        if unbound:
            names = ", ".join(sorted(unbound))
            raise ValueError(f"rule conclusion has unbound variables: {names}")
        unbound_exceptions = set().union(
            *(self._variables(item) for item in self.exceptions)
        ) - bound if self.exceptions else set()
        if unbound_exceptions:
            names = ", ".join(sorted(unbound_exceptions))
            raise ValueError(f"rule exception has unbound variables: {names}")

    @property
    def variables(self) -> tuple[str, ...]:
        """Return the ordered variables used across the antecedent and conclusion."""
        ordered = []
        seen: set[str] = set()
        for pattern in (*self.premises, self.conclusion):
            for name in self._ordered_variables(pattern):
                if name not in seen:
                    seen.add(name)
                    ordered.append(name)
        return tuple(ordered)

    def review_summary(self) -> dict[str, object]:
        """Produce a rule review payload that stays inspectable and conservative."""
        premises = [self._describe_pattern(pattern) for pattern in self.premises]
        conclusion = self._describe_pattern(self.conclusion)
        return {
            "name": self.name,
            "premise_count": len(self.premises),
            "premises": premises,
            "exception_count": len(self.exceptions),
            "exceptions": [self._describe_pattern(pattern) for pattern in self.exceptions],
            "conclusion": conclusion,
            "safety": self.safety.value,
            "variables": list(self.variables),
            "predicate_scope": sorted({pattern.predicate for pattern in self.premises + (self.conclusion,)}),
            "summary": (
                f"Rule {self.name!r} matches {len(self.premises)} premise pattern(s) and concludes "
                f"{self.conclusion.predicate!r} while keeping all variable bindings explicit."
            ),
        }

    def describe(self) -> str:
        """Render the rule in a short human-readable form."""
        statements = "; ".join(self._describe_pattern(pattern) for pattern in self.premises)
        return f"{self.name}: {statements} -> {self._describe_pattern(self.conclusion)}"

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "premises": [_pattern_to_dict(pattern) for pattern in self.premises],
            "conclusion": _pattern_to_dict(self.conclusion),
            "safety": self.safety.value,
            "exceptions": [_pattern_to_dict(pattern) for pattern in self.exceptions],
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "TripleRule":
        if not isinstance(payload, dict):
            raise TypeError("rule snapshot must be an object")
        raw_premises = payload.get("premises")
        if not isinstance(raw_premises, list):
            raise TypeError("rule premises must be a list")
        raw_conclusion = payload.get("conclusion")
        if not isinstance(raw_conclusion, dict):
            raise TypeError("rule conclusion must be an object")
        raw_exceptions = payload.get("exceptions", [])
        if not isinstance(raw_exceptions, list):
            raise TypeError("rule exceptions must be a list")
        return cls(
            str(payload["name"]),
            tuple(_pattern_from_dict(item) for item in raw_premises),
            _pattern_from_dict(raw_conclusion),
            RuleSafety(payload.get("safety", RuleSafety.DEFEASIBLE.value)),
            tuple(_pattern_from_dict(item) for item in raw_exceptions),
        )

    @staticmethod
    def _describe_pattern(pattern: TriplePattern) -> str:
        def render(term: PatternTerm) -> str:
            if isinstance(term, Variable):
                return term.name
            if isinstance(term, TriplePattern):
                return f"({render(term.subject)}, {term.predicate}, {render(term.object)})"
            return str(term)

        roles = "".join(f", {role}={render(term)}" for role, term in pattern.roles)
        qualifier = ""
        if (
            pattern.scope is not None
            or pattern.quantification is not None
            or pattern.context is not None
            or pattern.context_is_set
        ):
            context = (
                pattern.context
                if pattern.context is not None
                else "UNSCOPED"
                if pattern.context_is_set
                else "*"
            )
            qualifier = (
                f" [{pattern.scope or '*'}, {pattern.quantification or '*'}, {context}]"
            )
        return f"({render(pattern.subject)}, {pattern.predicate}, {render(pattern.object)}{roles}){qualifier}"

    @classmethod
    def _ordered_variables(cls, pattern: TriplePattern) -> tuple[str, ...]:
        ordered: list[str] = []
        seen: set[str] = set()
        for term in (pattern.subject, pattern.object, *(term for _, term in pattern.roles)):
            if isinstance(term, Variable):
                if term.name not in seen:
                    seen.add(term.name)
                    ordered.append(term.name)
            elif isinstance(term, TriplePattern):
                for name in cls._ordered_variables(term):
                    if name not in seen:
                        seen.add(name)
                        ordered.append(name)
        return tuple(ordered)

    @classmethod
    def _variables(cls, pattern: TriplePattern) -> set[str]:
        return set(cls._ordered_variables(pattern))


@dataclass(frozen=True)
class ConditionalRule:
    """An explicit IF antecedents THEN consequent inference rule.

    This is a named convenience for the same conservative rule semantics: all
    variables in the consequent must be bound by the antecedents, and every
    premise remains inspectable and separately evidenced.
    """

    name: str
    antecedents: tuple[TriplePattern, ...]
    consequent: TriplePattern
    exceptions: tuple[TriplePattern, ...] = ()
    safety: RuleSafety = RuleSafety.DEFEASIBLE

    def __post_init__(self) -> None:
        object.__setattr__(self, "antecedents", tuple(self.antecedents))
        object.__setattr__(self, "exceptions", tuple(self.exceptions))
        self.as_rule()

    def as_rule(self) -> TripleRule:
        return TripleRule(
            self.name, self.antecedents, self.consequent, self.safety, self.exceptions
        )

    def review_summary(self) -> dict[str, object]:
        summary = self.as_rule().review_summary()
        summary["form"] = "IF antecedents THEN consequent"
        summary["consequent"] = summary["conclusion"]
        if self.exceptions:
            summary["form"] += " UNLESS an exception pattern matches"
        return summary


@dataclass(frozen=True)
class InferenceResult:
    conclusion: Proposition
    derivation: Derivation


@dataclass(frozen=True)
class InferenceStats:
    """Deterministic operation counts for inspecting rule-engine work."""

    registered_rules: int = 0
    candidate_rules: int = 0
    evaluated_rules: int = 0
    fact_candidates_scanned: int = 0
    pattern_match_attempts: int = 0
    exception_candidates_scanned: int = 0


@dataclass(frozen=True)
class InferenceRun:
    rounds: int
    inferences: tuple[InferenceResult, ...]
    converged: bool
    stopped_reason: str | None = None
    retracted: tuple[PropositionId, ...] = ()
    stats: InferenceStats = InferenceStats()


@dataclass(frozen=True)
class PatternMatch:
    triple_id: PropositionId
    bindings: tuple[tuple[str, ReferentId], ...]

    def binding(self, name: str) -> ReferentId:
        for variable, referent_id in self.bindings:
            if variable == name:
                return referent_id
        raise KeyError(f"unbound variable in pattern match: {name}")


Bindings = dict[str, ReferentId]


def _term_to_dict(term: PatternTerm) -> dict[str, object]:
    if isinstance(term, Variable):
        return {"type": "variable", "name": term.name}
    if isinstance(term, TriplePattern):
        return {"type": "pattern", "value": _pattern_to_dict(term)}
    return {"type": "literal", "value": term}


def _term_from_dict(raw: object) -> PatternTerm:
    if not isinstance(raw, dict):
        raise TypeError("rule term must be an object")
    kind = raw.get("type")
    if kind == "variable":
        return Variable(str(raw["name"]))
    if kind == "literal":
        value = raw.get("value")
        if not isinstance(value, str):
            raise TypeError("literal rule term must be a string")
        return value
    if kind == "pattern":
        value = raw.get("value")
        if not isinstance(value, dict):
            raise TypeError("nested rule pattern must be an object")
        return _pattern_from_dict(value)
    raise ValueError(f"unknown rule term type: {kind!r}")


def _pattern_to_dict(pattern: TriplePattern) -> dict[str, object]:
    return {
        "subject": _term_to_dict(pattern.subject),
        "predicate": pattern.predicate,
        "object": _term_to_dict(pattern.object),
        "roles": [[role, _term_to_dict(term)] for role, term in pattern.roles],
        "scope": None if pattern.scope is None else pattern.scope.value,
        "quantification": None if pattern.quantification is None else pattern.quantification.value,
        "polarity": None if pattern.polarity is None else pattern.polarity.value,
        "context": pattern.context,
        "context_is_set": pattern.context_is_set,
    }


def _pattern_from_dict(raw: object) -> TriplePattern:
    if not isinstance(raw, dict):
        raise TypeError("rule pattern must be an object")
    roles = raw.get("roles", [])
    if not isinstance(roles, list):
        raise TypeError("rule roles must be a list")
    context_is_set = raw.get("context_is_set", False)
    if not isinstance(context_is_set, bool):
        raise TypeError("rule context_is_set must be a boolean")
    return TriplePattern(
        _term_from_dict(raw["subject"]),
        str(raw["predicate"]),
        _term_from_dict(raw["object"]),
        tuple((str(role), _term_from_dict(term)) for role, term in roles),
        None if raw.get("scope") is None else Scope(str(raw["scope"])),
        None if raw.get("quantification") is None else Quantification(str(raw["quantification"])),
        None if raw.get("polarity") is None else Polarity(str(raw["polarity"])),
        None if raw.get("context") is None else str(raw["context"]),
        context_is_set,
    )


class TripleRuleEngine:
    """Apply explicit rules to supported/inferred triples."""

    def __init__(self, reasoner: TripleReasoner) -> None:
        self.reasoner = reasoner
        self.owner_id = str(uuid4())
        self._stats = {
            "registered_rules": 0,
            "candidate_rules": 0,
            "evaluated_rules": 0,
            "fact_candidates_scanned": 0,
            "pattern_match_attempts": 0,
            "exception_candidates_scanned": 0,
        }

    def _reset_stats(self, registered_rules: int = 0) -> None:
        self._stats = {
            "registered_rules": registered_rules,
            "candidate_rules": 0,
            "evaluated_rules": 0,
            "fact_candidates_scanned": 0,
            "pattern_match_attempts": 0,
            "exception_candidates_scanned": 0,
        }

    def _stats_snapshot(self) -> InferenceStats:
        return InferenceStats(**self._stats)

    @staticmethod
    def _predicate_index(
        propositions: tuple[Proposition, ...] | list[Proposition],
    ) -> dict[str, list[Proposition]]:
        index: dict[str, list[Proposition]] = {}
        for proposition in propositions:
            if proposition.subject is None or proposition.object is None:
                continue
            index.setdefault(proposition.predicate, []).append(proposition)
        return index

    @staticmethod
    def _rule_predicate_index(
        rules: tuple[TripleRule, ...],
    ) -> tuple[dict[str, set[int]], tuple[frozenset[str], ...]]:
        predicate_to_rules: dict[str, set[int]] = {}
        required_by_rule: list[frozenset[str]] = []
        for index, rule in enumerate(rules):
            required = frozenset(pattern.predicate for pattern in rule.premises)
            required_by_rule.append(required)
            for predicate in required:
                predicate_to_rules.setdefault(predicate, set()).add(index)
        return predicate_to_rules, tuple(required_by_rule)

    def _candidate_rule_indices(
        self,
        rules: tuple[TripleRule, ...],
        fact_index: Mapping[str, list[Proposition]],
        predicate_to_rules: Mapping[str, set[int]],
        required_by_rule: tuple[frozenset[str], ...],
    ) -> tuple[int, ...]:
        possible: set[int] = set()
        for predicate in fact_index:
            possible.update(predicate_to_rules.get(predicate, ()))
        available = set(fact_index)
        selected = tuple(
            index for index in sorted(possible)
            if required_by_rule[index].issubset(available)
        )
        self._stats["candidate_rules"] += len(selected)
        return selected

    def describe_rule(self, rule: TripleRule) -> str:
        """Render a rule in a reviewable, inspectable form."""
        return rule.describe()

    def rule_summary(self, rule: TripleRule) -> dict[str, object]:
        """Return a reviewable summary for a single inference rule."""
        return rule.review_summary()

    def match(
        self,
        pattern: TriplePattern,
        *,
        supported_only: bool = False,
    ) -> tuple[PatternMatch, ...]:
        """Find stored triples matching a pattern without deriving anything.

        By default this searches all structurally stored triple-shaped
        propositions. Set ``supported_only`` to exclude unknown or challenged
        records and search only supported or inferred propositions.
        """
        matches: list[PatternMatch] = []
        candidates = self._predicate_index(list(self.reasoner.triples())).get(
            pattern.predicate, []
        )
        self._stats["fact_candidates_scanned"] += len(candidates)
        for candidate in candidates:
            self._stats["pattern_match_attempts"] += 1
            assessment = self.reasoner.core.assessment_for(candidate.id)
            if supported_only and assessment not in (
                PropositionAssessment.SUPPORTED,
                PropositionAssessment.INFERRED,
            ):
                continue
            bindings = self._match_pattern(pattern, candidate, {})
            if bindings is not None:
                matches.append(
                    PatternMatch(
                        candidate.id,
                        tuple(sorted(bindings.items())),
                    )
                )
        return tuple(matches)

    def substitute(
        self,
        pattern: TriplePattern,
        bindings: Mapping[str, ReferentId],
    ) -> Proposition:
        """Substitute existing referent IDs into a pattern.

        All variables must be supplied, and every supplied or literal
        referent ID must exist in the core. Nested patterns are recursively
        materialized and referenced by their exact proposition IDs. This
        operation creates structure only; it adds no evidence or derivation.
        """
        if not isinstance(bindings, Mapping):
            raise TypeError("bindings must map variable names to referent IDs")
        variables = TripleRule._variables(pattern)
        provided_names = set(bindings)
        if not all(
            isinstance(name, str) and name.strip()
            for name in provided_names
        ):
            raise ValueError("binding variable names must be non-empty strings")
        missing = variables - provided_names
        unexpected = provided_names - variables
        if missing:
            names = ", ".join(sorted(missing))
            raise ValueError(f"pattern has unbound variables: {names}")
        if unexpected:
            names = ", ".join(sorted(unexpected))
            raise ValueError(f"bindings contain unused variables: {names}")

        normalized: Bindings = {}
        for name, referent_id in bindings.items():
            if not isinstance(referent_id, str) or not referent_id:
                raise TypeError(f"binding for {name!r} must be a non-empty referent ID")
            try:
                self.reasoner.core.resolve_referent(referent_id)
            except KeyError as error:
                raise ValueError(
                    f"binding for {name!r} is not a known referent ID: {referent_id!r}"
                ) from error
            normalized[name] = cast(ReferentId, referent_id)
        self._validate_literal_referents(pattern)
        return self._instantiate(pattern, normalized)

    def apply_conditional(self, rule: ConditionalRule) -> tuple[InferenceResult, ...]:
        """Apply an explicit IF/THEN rule using the ordinary conservative engine."""
        return self.apply(rule.as_rule())

    def apply(
        self,
        rule: TripleRule,
        *,
        max_new: int | None = None,
    ) -> tuple[InferenceResult, ...]:
        """Apply one rule, returning only newly recorded derivations.

        ``max_new`` caps newly recorded conclusions for callers enforcing a
        run-wide inference budget.
        """
        if max_new is not None and max_new < 1:
            raise ValueError("max_new must be at least 1")
        supported = self.reasoner.query(supported_only=True)
        fact_index = self._predicate_index(list(supported))
        bindings_and_premises: list[tuple[Bindings, tuple[PropositionId, ...]]] = [
            ({}, ())
        ]
        for pattern in rule.premises:
            candidates = fact_index.get(pattern.predicate, [])
            self._stats["fact_candidates_scanned"] += len(candidates)
            expanded: list[tuple[Bindings, tuple[PropositionId, ...]]] = []
            for bindings, premise_ids in bindings_and_premises:
                for candidate in candidates:
                    self._stats["pattern_match_attempts"] += 1
                    if premise_ids:
                        previous = self.reasoner.core.get_proposition(premise_ids[0])
                        if previous is not None and candidate.context != previous.context:
                            continue
                    matched = self._match_pattern(pattern, candidate, bindings)
                    if matched is not None:
                        expanded.append(
                            (matched, (*premise_ids, candidate.id))
                        )
            bindings_and_premises = expanded
            if not bindings_and_premises:
                return ()

        results: list[InferenceResult] = []
        seen: set[tuple[PropositionId, tuple[PropositionId, ...]]] = set()
        for bindings, premise_ids in bindings_and_premises:
            if max_new is not None and len(results) >= max_new:
                break
            first_premise = self.reasoner.core.get_proposition(premise_ids[0])
            if rule.exceptions and self._has_matching_exception(
                rule, bindings, None if first_premise is None else first_premise.context
            ):
                continue
            conclusion = self._instantiate(
                rule.conclusion,
                bindings,
                context=None if first_premise is None else first_premise.context,
            )
            key = (conclusion.id, premise_ids)
            if key in seen:
                continue
            seen.add(key)
            existing = next(
                (
                    derivation
                    for derivation in self.reasoner.core.derivations_for(conclusion.id)
                    if derivation.rule == rule.name
                    and derivation.premises == premise_ids
                ),
                None,
            )
            derivation = existing or self.reasoner.core.create_derivation(
                conclusion.id,
                rule.name,
                premise_ids,
                confidence=1.0 if rule.safety is RuleSafety.DEDUCTIVE else None,
                engine_managed=True,
                engine_owner_id=self.owner_id,
            )
            if existing is None:
                results.append(InferenceResult(conclusion, derivation))
        return tuple(results)

    def _has_matching_exception(
        self,
        rule: TripleRule,
        bindings: Mapping[str, ReferentId],
        context: str | None,
    ) -> bool:
        """Check explicit supported exceptions without using closed-world negation."""
        supported = self.reasoner.query(supported_only=True)
        fact_index = self._predicate_index(list(supported))
        for pattern in rule.exceptions:
            candidates = fact_index.get(pattern.predicate, [])
            self._stats["exception_candidates_scanned"] += len(candidates)
            for candidate in candidates:
                if candidate.context != context:
                    continue
                if self._match_pattern(pattern, candidate, dict(bindings)) is not None:
                    return True
        return False

    def run(
        self,
        rules: tuple[TripleRule, ...],
        *,
        max_rounds: int | None = None,
        max_inferences: int = 10_000,
        context_scope: tuple[str | None, ...] | None = None,
    ) -> InferenceRun:
        """Rebuild rule-engine conclusions, then apply rules to a fixed point.

        Each round selects only rules whose premise predicates are present in
        the supported-fact index. Predicate indexes narrow fact candidates for
        each premise. Conclusions become visible to later rules in the same
        ordered pass, preserving the established forward-chaining behavior. If the optional round budget is reached while new derivations
        are still being added, ``converged`` is false and accumulated work
        remains in the core with its provenance. Before reasoning, prior derivations created
        by this engine are removed and recomputed from current supported
        evidence and the supplied rules. Non-engine derivations are preserved.
        The default is fixed-point execution without an arbitrary reasoning-
        depth limit.
        """
        if max_rounds is not None and max_rounds < 1:
            raise ValueError("max_rounds must be at least 1")
        if max_inferences < 1:
            raise ValueError("max_inferences must be at least 1")
        self._reset_stats(len(rules))
        if context_scope is not None:
            if len(context_scope) != len(set(context_scope)):
                raise ValueError("inference context scope must not contain duplicates")
            for rule in rules:
                patterns = (*rule.premises, rule.conclusion, *rule.exceptions)
                if any(
                    not pattern.context_is_set or pattern.context not in context_scope
                    for pattern in patterns
                ):
                    raise ValueError(
                        "context-scoped inference requires every rule pattern to "
                        "explicitly match a selected context"
                    )
        previously_supported = {
            proposition.id
            for proposition in self.reasoner.core.propositions()
            if (
                (
                    context_scope is None
                    or proposition.context in context_scope
                )
                and self.reasoner.core.assessment_for(proposition.id)
                in (PropositionAssessment.SUPPORTED, PropositionAssessment.INFERRED)
            )
        }
        self.reasoner.core.remove_rule_engine_derivations(
            tuple(rule.name for rule in rules),
            context_scope=context_scope,
            engine_owner_id=self.owner_id,
        )

        def retracted_ids() -> tuple[PropositionId, ...]:
            return tuple(
                sorted(
                    (
                        proposition_id
                        for proposition_id in previously_supported
                        if self.reasoner.core.assessment_for(proposition_id)
                        not in (
                            PropositionAssessment.SUPPORTED,
                            PropositionAssessment.INFERRED,
                        )
                    ),
                    key=str,
                )
            )

        inferences: list[InferenceResult] = []
        predicate_to_rules, required_by_rule = self._rule_predicate_index(rules)
        round_number = 0
        while max_rounds is None or round_number < max_rounds:
            round_number += 1
            round_items: list[InferenceResult] = []
            supported_now = tuple(
                item for item in self.reasoner.query(supported_only=True)
                if context_scope is None or item.context in context_scope
            )
            fact_index = self._predicate_index(list(supported_now))
            candidate_indices = self._candidate_rule_indices(
                rules, fact_index, predicate_to_rules, required_by_rule
            )
            pending_indices = list(candidate_indices)
            heapq.heapify(pending_indices)
            considered_indices = set(candidate_indices)
            while pending_indices:
                rule_index = heapq.heappop(pending_indices)
                rule = rules[rule_index]
                remaining = max_inferences - len(inferences) - len(round_items)
                if remaining <= 0:
                    return InferenceRun(
                        round_number,
                        tuple((*inferences, *round_items)),
                        False,
                        "max_inferences",
                        retracted_ids(),
                        self._stats_snapshot(),
                    )
                self._stats["evaluated_rules"] += 1
                new_results = self._apply_indexed(
                    rule, fact_index, max_new=remaining
                )
                round_items.extend(new_results)
                # Make this rule's conclusions visible to later rules in the
                # same ordered pass, matching the engine's established
                # forward-chaining behavior.
                new_predicates = set()
                for inference in new_results:
                    conclusion = inference.conclusion
                    assessment = self.reasoner.core.assessment_for(conclusion.id)
                    if assessment not in (
                        PropositionAssessment.SUPPORTED,
                        PropositionAssessment.INFERRED,
                    ):
                        continue
                    predicate = conclusion.predicate
                    bucket = fact_index.setdefault(predicate, [])
                    if all(item.id != conclusion.id for item in bucket):
                        bucket.append(conclusion)
                        new_predicates.add(predicate)
                for predicate in new_predicates:
                    for dependent_index in predicate_to_rules.get(predicate, ()):
                        if (
                            dependent_index > rule_index
                            and dependent_index not in considered_indices
                            and required_by_rule[dependent_index].issubset(fact_index)
                        ):
                            considered_indices.add(dependent_index)
                            heapq.heappush(pending_indices, dependent_index)
                            self._stats["candidate_rules"] += 1
                if len(inferences) + len(round_items) >= max_inferences:
                    inferences.extend(round_items)
                    return InferenceRun(
                        round_number,
                        tuple(inferences),
                        False,
                        "max_inferences",
                        retracted_ids(),
                        self._stats_snapshot(),
                    )
            round_inferences = tuple(round_items)
            inferences.extend(round_inferences)
            if not round_inferences:
                return InferenceRun(
                    round_number,
                    tuple(inferences),
                    True,
                    retracted=retracted_ids(),
                    stats=self._stats_snapshot(),
                )
        return InferenceRun(
            round_number,
            tuple(inferences),
            False,
            "max_rounds",
            retracted_ids(),
            self._stats_snapshot(),
        )

    def _apply_indexed(
        self,
        rule: TripleRule,
        fact_index: Mapping[str, list[Proposition]],
        *,
        max_new: int | None = None,
    ) -> tuple[InferenceResult, ...]:
        """Apply a rule using a round-local predicate index."""
        if max_new is not None and max_new < 1:
            raise ValueError("max_new must be at least 1")
        # Evaluate the rarest premise first to reduce intermediate joins.
        # Preserve the rule's declared premise order in the final proof record.
        ordered_patterns = sorted(
            enumerate(rule.premises),
            key=lambda item: (
                len(fact_index.get(item[1].predicate, [])),
                item[0],
            ),
        )
        bindings_and_premises: list[tuple[Bindings, dict[int, PropositionId]]] = [
            ({}, {})
        ]
        for premise_index, pattern in ordered_patterns:
            candidates = fact_index.get(pattern.predicate, [])
            self._stats["fact_candidates_scanned"] += (
                len(candidates) * len(bindings_and_premises)
            )
            expanded: list[tuple[Bindings, dict[int, PropositionId]]] = []
            for bindings, premise_map in bindings_and_premises:
                for candidate in candidates:
                    self._stats["pattern_match_attempts"] += 1
                    if premise_map:
                        previous_id = next(iter(premise_map.values()))
                        previous = self.reasoner.core.get_proposition(previous_id)
                        if previous is not None and candidate.context != previous.context:
                            continue
                    matched = self._match_pattern(pattern, candidate, bindings)
                    if matched is not None:
                        expanded.append((
                            matched,
                            {**premise_map, premise_index: candidate.id},
                        ))
            bindings_and_premises = expanded
            if not bindings_and_premises:
                return ()
        results: list[InferenceResult] = []
        seen: set[tuple[PropositionId, tuple[PropositionId, ...]]] = set()
        for bindings, premise_map in bindings_and_premises:
            premise_ids = tuple(
                premise_map[index] for index in range(len(rule.premises))
            )
            if max_new is not None and len(results) >= max_new:
                break
            first_premise = self.reasoner.core.get_proposition(premise_ids[0])
            context = None if first_premise is None else first_premise.context
            if rule.exceptions and self._has_matching_exception_indexed(
                rule, bindings, context, fact_index
            ):
                continue
            conclusion = self._instantiate(rule.conclusion, bindings, context=context)
            key = (conclusion.id, premise_ids)
            if key in seen:
                continue
            seen.add(key)
            existing = next(
                (
                    derivation
                    for derivation in self.reasoner.core.derivations_for(conclusion.id)
                    if derivation.rule == rule.name and derivation.premises == premise_ids
                ),
                None,
            )
            derivation = existing or self.reasoner.core.create_derivation(
                conclusion.id,
                rule.name,
                premise_ids,
                confidence=1.0 if rule.safety is RuleSafety.DEDUCTIVE else None,
                engine_managed=True,
                engine_owner_id=self.owner_id,
            )
            if existing is None:
                results.append(InferenceResult(conclusion, derivation))
        return tuple(results)

    def _has_matching_exception_indexed(
        self,
        rule: TripleRule,
        bindings: Mapping[str, ReferentId],
        context: str | None,
        fact_index: Mapping[str, list[Proposition]],
    ) -> bool:
        for pattern in rule.exceptions:
            candidates = fact_index.get(pattern.predicate, [])
            self._stats["exception_candidates_scanned"] += len(candidates)
            for candidate in candidates:
                if candidate.context == context and self._match_pattern(
                    pattern, candidate, dict(bindings)
                ) is not None:
                    return True
        return False

    def _match_pattern(
        self,
        pattern: TriplePattern,
        candidate: Proposition,
        bindings: Bindings,
    ) -> Bindings | None:
        additional_roles = {
            argument.role
            for argument in candidate.arguments
            if argument.role not in {"SUBJECT", "OBJECT"}
        }
        if additional_roles - {role for role, _ in pattern.roles}:
            return None
        if (
            candidate.subject is None
            or candidate.object is None
            or candidate.predicate != pattern.predicate
            or (pattern.scope is not None and candidate.scope is not pattern.scope)
            or (pattern.quantification is not None and candidate.quantification is not pattern.quantification)
            or (pattern.polarity is not None and candidate.polarity is not pattern.polarity)
            or (
                (pattern.context_is_set or pattern.context is not None)
                and candidate.context != pattern.context
            )
        ):
            return None
        matched_subject = self._match_term(
            pattern.subject,
            candidate.subject,
            bindings,
        )
        if matched_subject is None:
            return None
        matched_object = self._match_term(
            pattern.object,
            candidate.object,
            matched_subject,
        )
        if matched_object is None:
            return None
        for role, term in pattern.roles:
            actual = candidate.referent_for_role(role)
            if actual is None:
                return None
            matched_object = self._match_term(term, actual, matched_object)
            if matched_object is None:
                return None
        return matched_object

    def _match_term(
        self,
        pattern: PatternTerm,
        actual: ReferentId,
        bindings: Bindings,
    ) -> Bindings | None:
        if isinstance(pattern, Variable):
            existing = bindings.get(pattern.name)
            if existing is not None and existing != actual:
                return None
            return {**bindings, pattern.name: actual}
        if isinstance(pattern, TriplePattern):
            referent = self.reasoner.core.resolve_referent(actual)
            if not isinstance(referent, Proposition):
                return None
            return self._match_pattern(pattern, referent, bindings)
        if pattern == actual:
            return dict(bindings)
        return None

    def _instantiate(
        self,
        pattern: TriplePattern,
        bindings: Bindings,
        *,
        context: str | None = None,
    ) -> Proposition:
        subject = self._instantiate_term(pattern.subject, bindings)
        obj = self._instantiate_term(pattern.object, bindings)
        arguments = [Argument("SUBJECT", subject), Argument("OBJECT", obj)]
        arguments.extend(
            Argument(role, self._instantiate_term(term, bindings))
            for role, term in pattern.roles
        )
        return self.reasoner.core.create_proposition(
            pattern.predicate,
            tuple(arguments),
            polarity=pattern.polarity or Polarity.POSITIVE,
            scope=pattern.scope or Scope.INDIVIDUAL,
            quantification=pattern.quantification or Quantification.NONE,
            context=pattern.context if pattern.context is not None else context,
        )

    def _validate_literal_referents(self, pattern: TriplePattern) -> None:
        for term in (pattern.subject, pattern.object, *(term for _, term in pattern.roles)):
            if isinstance(term, TriplePattern):
                self._validate_literal_referents(term)
            elif isinstance(term, str):
                self.reasoner.core.resolve_referent(term)
            elif not isinstance(term, Variable):
                raise TypeError(f"unsupported rule pattern term: {term!r}")

    def _instantiate_term(
        self,
        term: PatternTerm,
        bindings: Bindings,
    ) -> ReferentId:
        if isinstance(term, Variable):
            try:
                return bindings[term.name]
            except KeyError as error:
                raise ValueError(
                    f"unbound rule variable during inference: {term.name}"
                ) from error
        if isinstance(term, TriplePattern):
            return self._instantiate(term, bindings).id
        if isinstance(term, str):
            self.reasoner.core.resolve_referent(term)
            return cast(ReferentId, term)
        raise TypeError(f"unsupported rule pattern term: {term!r}")
