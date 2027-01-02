"""Integrated experience extraction and long-term learning evolution.

All discoveries are review candidates over canonical SemanticCore records.
This module deliberately does not create propositions, evidence, concepts,
rules, or promotions. It composes existing learning/situation services and
keeps its own append-only audit journal.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
import sqlite3
from pathlib import Path
from typing import Any, Iterable

from eru.knowledge.core.adaptation import snapshot_reasoning_trace
from eru.knowledge.core.semantic_core import (
    EvidenceId, EvidenceStance, KnowledgeStatus, PropositionAssessment,
    PropositionId,
)
from eru.knowledge.situation_model import SituationSnapshot, compare_situations


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _nonempty(value: str, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value.strip()


def _reward(value: Decimal | int | float | str) -> Decimal:
    if isinstance(value, bool):
        raise ValueError("reward must be finite and between -1 and 1")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError) as error:
        raise ValueError("reward must be finite and between -1 and 1") from error
    if not result.is_finite() or not Decimal("-1") <= result <= Decimal("1"):
        raise ValueError("reward must be finite and between -1 and 1")
    return result


@dataclass(frozen=True)
class ExperienceRecord:
    event_id: str
    context: str
    proposition_ids: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    source: str
    outcome: str | None
    notes: str | None
    created_at: str


@dataclass(frozen=True)
class ConceptDiscoveryCandidate:
    candidate_id: str
    context: str | None
    member_referent_ids: tuple[str, ...]
    observed_predicates: tuple[str, ...]
    supporting_proposition_ids: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    shared_role: str
    confidence_basis: str
    disposition: str = "PROVISIONAL_CANDIDATE"
    requires_adjudication: bool = True


@dataclass(frozen=True)
class GeneralizationCandidate:
    candidate_id: str
    predicate: str
    context: str | None
    role_signature: tuple[str, ...]
    example_proposition_ids: tuple[str, ...]
    exception_proposition_ids: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    transfer_contexts: tuple[str, ...]
    disposition: str
    explanation: str
    requires_adjudication: bool = True


@dataclass(frozen=True)
class EnvironmentChangeAssessment:
    change_key: str
    proposition_id: str
    change_kind: str
    occurrences: int
    classification: str
    first_seen: str
    last_seen: str
    explanation: str
    requires_adjudication: bool = True


@dataclass(frozen=True)
class MistakeDiagnosis:
    diagnosis_id: str
    expected_proposition_id: str
    observed_proposition_id: str
    classification: str
    confidence: str
    supporting_evidence_ids: tuple[str, ...]
    challenging_evidence_ids: tuple[str, ...]
    explanation: str
    next_steps: tuple[str, ...]
    correction_candidate_id: str | None = None


@dataclass(frozen=True)
class CorrectionValidation:
    candidate_id: str
    proposed_proposition_id: str
    matched_cases: tuple[str, ...]
    counterexample_cases: tuple[str, ...]
    inconclusive_cases: tuple[str, ...]
    disposition: str
    explanation: str
    requires_adjudication: bool = True


@dataclass(frozen=True)
class LearningStrategyAssessment:
    task_family: str
    strategy: str
    observations: int
    mean_reward: Decimal
    variance: Decimal
    disposition: str


@dataclass(frozen=True)
class InformationAcquisitionCandidate:
    candidate_id: str
    target_id: str
    kind: str
    context: str | None
    priority: int
    expected_information_value: Decimal
    reason: str
    suggested_question: str
    source_requirements: tuple[str, ...]
    stop_condition: str
    requires_adjudication: bool = True


@dataclass(frozen=True)
class SourceAssessment:
    source: str
    reviewer: str
    reliability: Decimal
    evidence_ids: tuple[str, ...]
    reason: str
    created_at: str


@dataclass(frozen=True)
class DependentConclusionReview:
    premise_proposition_id: str
    dependent_proposition_ids: tuple[str, ...]
    affected_derivation_ids: tuple[str, ...]
    supported_dependents: tuple[str, ...]
    unresolved_dependents: tuple[str, ...]
    warning: str


@dataclass(frozen=True)
class DependentConclusionReplay:
    conclusion_id: str
    root_assessment: str
    trace_proposition_ids: tuple[str, ...]
    unresolved_premise_ids: tuple[str, ...]
    challenged_premise_ids: tuple[str, ...]
    disposition: str
    trace: Any
    failure_reason: str | None = None


@dataclass(frozen=True)
class KnowledgeRetentionReview:
    checked_proposition_ids: tuple[str, ...]
    missing_proposition_ids: tuple[str, ...]
    duplicate_origin_groups: tuple[tuple[str, ...], ...]
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class PropositionHistory:
    proposition_id: str
    status_revisions: tuple[Any, ...]
    evidence_lifecycle: tuple[Any, ...]
    derivations: tuple[Any, ...]


@dataclass(frozen=True)
class LearningEvolutionReport:
    experience_count: int
    concept_candidates: tuple[ConceptDiscoveryCandidate, ...]
    generalization_candidates: tuple[GeneralizationCandidate, ...]
    environment_changes: tuple[EnvironmentChangeAssessment, ...]
    knowledge_retention: KnowledgeRetentionReview
    dependent_reviews: tuple[DependentConclusionReview, ...]
    dependent_replays: tuple[DependentConclusionReplay, ...]
    acquisition_candidates: tuple[InformationAcquisitionCandidate, ...]
    strategy_assessments: tuple[LearningStrategyAssessment, ...]
    warnings: tuple[str, ...]


class LearningEvolutionEngine:
    """Experience-to-knowledge, change, correction, meta-learning and retention.

    Input evidence must already be authenticated and stored in SemanticCore.
    The engine only records references and produces candidates/reviews.
    """

    FORMAT = "eru.learning-evolution"
    VERSION = 1

    def __init__(self, continuous_learning, database_path: str | Path) -> None:
        self.continuous = continuous_learning
        self.interface = continuous_learning.interface
        self.core = continuous_learning.core
        self.learning = continuous_learning.learning
        self._db = sqlite3.connect(str(database_path), timeout=30)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA busy_timeout=30000")
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS evolution_events(
                event_id TEXT PRIMARY KEY, kind TEXT NOT NULL,
                created_at TEXT NOT NULL, payload_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS environment_change_observations(
                change_key TEXT NOT NULL, proposition_id TEXT NOT NULL,
                change_kind TEXT NOT NULL, observed_at TEXT NOT NULL,
                PRIMARY KEY(change_key, observed_at)
            );
            CREATE TABLE IF NOT EXISTS strategy_trials(
                trial_id TEXT PRIMARY KEY, task_family TEXT NOT NULL,
                strategy TEXT NOT NULL, reward TEXT NOT NULL,
                context TEXT NOT NULL, evidence_ids_json TEXT NOT NULL,
                source TEXT NOT NULL, created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS source_assessments(
                assessment_id TEXT PRIMARY KEY, source TEXT NOT NULL,
                reviewer TEXT NOT NULL, reliability TEXT NOT NULL,
                evidence_ids_json TEXT NOT NULL, reason TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS retention_snapshots(
                snapshot_id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
                proposition_ids_json TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_evolution_events_kind
                ON evolution_events(kind, created_at);
            CREATE INDEX IF NOT EXISTS idx_strategy_trials_family
                ON strategy_trials(task_family, strategy, context);
        """)
        self._db.commit()
        self._closed = False

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("learning evolution engine is closed")

    def _append(self, event_id: str, kind: str, payload: dict[str, Any]) -> None:
        self._ensure_open()
        event_id = _nonempty(event_id, "event_id")
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        try:
            self._db.execute(
                "INSERT INTO evolution_events VALUES(?,?,?,?)",
                (event_id, kind, _now(), encoded),
            )
            self._db.commit()
        except sqlite3.IntegrityError as error:
            row = self._db.execute(
                "SELECT kind,payload_json FROM evolution_events WHERE event_id=?",
                (event_id,),
            ).fetchone()
            if row is not None and row["kind"] == kind and row["payload_json"] == encoded:
                return
            raise ValueError(f"evolution event ID already used: {event_id}") from error

    def record_experience(
        self, event_id: str, context: str, proposition_ids: Iterable[str],
        evidence_ids: Iterable[str], *, source: str,
        outcome: str | None = None, notes: str | None = None,
    ) -> ExperienceRecord:
        """Store an episode only when every reference resolves to active direct evidence."""
        event_id, context, source = (
            _nonempty(event_id, "event_id"), _nonempty(context, "context"),
            _nonempty(source, "source"),
        )
        pids = tuple(dict.fromkeys(str(value) for value in proposition_ids))
        eids = tuple(dict.fromkeys(str(value) for value in evidence_ids))
        if not pids or not eids:
            raise ValueError("experience requires propositions and exact evidence references")
        if outcome is not None:
            outcome = _nonempty(outcome, "outcome")
        if notes is not None:
            notes = _nonempty(notes, "notes")
        checked = []
        for raw in eids:
            evidence = self.core.get_evidence(EvidenceId(raw))
            if evidence is None or not self.core.is_evidence_active(evidence.id):
                raise ValueError(f"experience evidence is missing or inactive: {raw}")
            if evidence.stance is not EvidenceStance.SUPPORTS:
                raise ValueError("experience extraction requires direct supporting evidence")
            if str(evidence.proposition_id) not in pids:
                raise ValueError("every evidence record must belong to a listed proposition")
            if evidence.source != source:
                raise ValueError("experience source must match canonical evidence source")
            checked.append(evidence)
        for raw in pids:
            if self.core.get_proposition(PropositionId(raw)) is None:
                raise KeyError(f"unknown experience proposition: {raw}")
        payload = {
            "context": context, "proposition_ids": list(pids),
            "evidence_ids": sorted(eids), "source": source,
            "outcome": outcome, "notes": notes,
        }
        self._append(event_id, "EXPERIENCE", payload)
        row = self._db.execute(
            "SELECT created_at FROM evolution_events WHERE event_id=?", (event_id,)
        ).fetchone()
        return ExperienceRecord(
            event_id, context, pids, tuple(sorted(eids)), source,
            outcome, notes, row["created_at"],
        )

    def experiences(self, *, context: str | None = None, limit: int = 1000) -> tuple[ExperienceRecord, ...]:
        self._ensure_open()
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit must be a positive integer")
        rows = self._db.execute(
            "SELECT * FROM evolution_events WHERE kind='EXPERIENCE' ORDER BY created_at,event_id"
        ).fetchall()
        result = []
        for row in rows:
            item = json.loads(row["payload_json"])
            if context is not None and item["context"] != context:
                continue
            result.append(ExperienceRecord(
                row["event_id"], item["context"], tuple(item["proposition_ids"]),
                tuple(item["evidence_ids"]), item["source"], item["outcome"],
                item["notes"], row["created_at"],
            ))
        return tuple(result[-limit:])

    @staticmethod
    def _role_signature(proposition) -> tuple[str, ...]:
        return tuple(sorted(argument.role for argument in proposition.arguments))

    def _experienced_proposition_ids(self) -> set[str]:
        return {
            proposition_id
            for experience in self.experiences()
            for proposition_id in experience.proposition_ids
        }

    def discover_concepts(self, *, minimum_predicates: int = 2, minimum_examples: int = 2) -> tuple[ConceptDiscoveryCandidate, ...]:
        """Find recurring referent roles across distinct supported predicates.

        These are candidate groupings, not newly-created SemanticCore concepts.
        """
        if min(minimum_predicates, minimum_examples) < 2:
            raise ValueError("concept discovery thresholds must be at least two")
        experienced_ids = self._experienced_proposition_ids()
        populations: dict[tuple[str | None, str], dict[str, set[str]]] = {}
        proposition_ids: dict[tuple[str | None, str, str], set[str]] = {}
        evidence_ids: dict[tuple[str | None, str, str], set[str]] = {}
        for proposition in self.core.propositions():
            if str(proposition.id) not in experienced_ids:
                continue
            if self.core.assessment_for(proposition.id) is not PropositionAssessment.SUPPORTED:
                continue
            for argument in proposition.arguments:
                key = (proposition.context, argument.role)
                ref = str(argument.referent)
                populations.setdefault(key, {}).setdefault(ref, set()).add(proposition.predicate)
                proposition_ids.setdefault((proposition.context, argument.role, ref), set()).add(str(proposition.id))
                evidence_ids.setdefault((proposition.context, argument.role, ref), set()).update(
                    str(item.id) for item in self.core.active_evidence_for(proposition.id)
                    if item.stance is EvidenceStance.SUPPORTS
                )
        candidates = []
        for (context, role), members in sorted(populations.items(), key=lambda item: repr(item[0])):
            for ref, predicates in sorted(members.items()):
                ids = proposition_ids[(context, role, ref)]
                if len(predicates) < minimum_predicates or len(ids) < minimum_examples:
                    continue
                candidates.append(ConceptDiscoveryCandidate(
                    f"CONCEPT-CANDIDATE:{context or 'UNSCOPED'}:{role}:{ref}",
                    context, (ref,), tuple(sorted(predicates)), tuple(sorted(ids)),
                    tuple(sorted(evidence_ids[(context, role, ref)])), role,
                    "One referent participates in multiple directly supported predicates; "
                    "this supports a role/profile candidate, not a new ontological class.",
                ))
        # Also form multi-member clusters where distinct referents share
        # the same observed predicate profile in the same role and context.
        profile_groups: dict[tuple[str | None, str, tuple[str, ...]], list[str]] = {}
        for (context, role), members in populations.items():
            for ref, predicates in members.items():
                signature = tuple(sorted(predicates))
                if len(signature) >= minimum_predicates:
                    profile_groups.setdefault((context, role, signature), []).append(ref)
        for (context, role, signature), refs in sorted(profile_groups.items(), key=lambda item: repr(item[0])):
            if len(refs) < 2:
                continue
            member_ids = tuple(sorted(refs))
            prop_ids = tuple(sorted({
                pid for ref in refs
                for pid in proposition_ids[(context, role, ref)]
            }))
            ev_ids = tuple(sorted({
                eid for ref in refs
                for eid in evidence_ids[(context, role, ref)]
            }))
            candidates.append(ConceptDiscoveryCandidate(
                f"CONCEPT-CLUSTER:{context or 'UNSCOPED'}:{role}:{','.join(member_ids)}",
                context, member_ids, signature, prop_ids, ev_ids, role,
                "Distinct referents share a repeated supported predicate profile "
                "in one argument role and context; class membership remains unadjudicated.",
            ))
        return tuple(candidates)

    def discover_generalizations(self, *, minimum_examples: int = 2) -> tuple[GeneralizationCandidate, ...]:
        """Group repeated predicate/role patterns and preserve explicit exceptions."""
        if isinstance(minimum_examples, bool) or not isinstance(minimum_examples, int) or minimum_examples < 2:
            raise ValueError("minimum_examples must be at least two")
        experienced_ids = self._experienced_proposition_ids()
        groups: dict[tuple[str, str | None, tuple[str, ...]], list[Any]] = {}
        for proposition in self.core.propositions():
            if str(proposition.id) not in experienced_ids:
                continue
            if self.core.assessment_for(proposition.id) is not PropositionAssessment.SUPPORTED:
                continue
            key = (proposition.predicate, proposition.context, self._role_signature(proposition))
            groups.setdefault(key, []).append(proposition)
        result = []
        for (predicate, context, roles), examples in sorted(groups.items(), key=lambda item: repr(item[0])):
            if len(examples) < minimum_examples:
                continue
            evidence = tuple(sorted({
                str(item.id) for proposition in examples
                for item in self.core.active_evidence_for(proposition.id)
                if item.stance is EvidenceStance.SUPPORTS
            }))
            exceptions = []
            for proposition in self.core.propositions():
                if proposition.predicate != predicate or proposition.context != context:
                    continue
                if self._role_signature(proposition) == roles and self.core.assessment_for(proposition.id) in {
                    PropositionAssessment.CHALLENGED, PropositionAssessment.CONFLICTING,
                }:
                    exceptions.append(str(proposition.id))
            result.append(GeneralizationCandidate(
                f"GENERALIZATION:{predicate}:{context or 'UNSCOPED'}:{','.join(roles)}",
                predicate, context, roles,
                tuple(sorted(str(item.id) for item in examples)),
                tuple(sorted(exceptions)), evidence, (),
                "EXCEPTION_CHALLENGED" if exceptions else "OBSERVATIONAL_PATTERN",
                "Repeated supported instances share predicate, context, and argument-role shape. "
                "No universal rule or transfer to another context is inferred.",
            ))
        return tuple(result)

    def review_transfer(self, candidate: GeneralizationCandidate, target_context: str) -> GeneralizationCandidate:
        """Assess transfer only from explicit supported target-context instances."""
        self._ensure_open()
        if not isinstance(candidate, GeneralizationCandidate):
            raise TypeError("candidate must be a GeneralizationCandidate")
        for raw_id in candidate.example_proposition_ids:
            example = self.core.get_proposition(PropositionId(raw_id))
            if (
                example is None or example.predicate != candidate.predicate
                or example.context != candidate.context
                or self._role_signature(example) != candidate.role_signature
                or self.core.assessment_for(example.id) is not PropositionAssessment.SUPPORTED
            ):
                raise ValueError("generalization candidate examples are stale or do not match its signature")
        target_context = _nonempty(target_context, "target_context")
        experienced_ids = self._experienced_proposition_ids()
        matching = tuple(
            item for item in self.core.propositions()
            if str(item.id) in experienced_ids
            and item.predicate == candidate.predicate and item.context == target_context
            and self._role_signature(item) == candidate.role_signature
        )
        supported = tuple(
            str(item.id) for item in matching
            if self.core.assessment_for(item.id) is PropositionAssessment.SUPPORTED
        )
        challenged = tuple(
            str(item.id) for item in matching
            if self.core.assessment_for(item.id) in {
                PropositionAssessment.CHALLENGED, PropositionAssessment.CONFLICTING,
            }
        )
        return GeneralizationCandidate(
            candidate.candidate_id, candidate.predicate, candidate.context,
            candidate.role_signature, candidate.example_proposition_ids,
            tuple(sorted(set((*candidate.exception_proposition_ids, *challenged)))),
            candidate.evidence_ids, (target_context,),
            "TRANSFER_SUPPORTED" if supported and not challenged else
            "TRANSFER_CHALLENGED" if challenged else "TRANSFER_UNTESTED",
            f"Target context contains {len(supported)} supported and {len(challenged)} challenged "
            "instances. Transfer remains context-local and requires adjudication.",
        )

    def assess_environment_change(self, event_id: str, earlier: SituationSnapshot, later: SituationSnapshot) -> tuple[EnvironmentChangeAssessment, ...]:
        """Classify a change as recurring only after repeated observed comparisons."""
        self._ensure_open()
        event_id = _nonempty(event_id, "event_id")
        for snapshot in (earlier, later):
            for observation in snapshot.observations:
                canonical = self.core.get_proposition(observation.proposition.id)
                if canonical is None or canonical != observation.proposition:
                    raise ValueError("environment snapshot contains a non-canonical proposition")
        if self._db.execute(
            "SELECT 1 FROM evolution_events WHERE event_id=?", (event_id,)
        ).fetchone() is not None:
            raise ValueError("environment assessment event ID has already been used")
        comparison = compare_situations(earlier, later)
        observed_at = later.captured_at.isoformat(timespec="microseconds")
        result = []
        for change in comparison.changes:
            item = change.later or change.earlier
            if item is None or change.kind in {"UNCHANGED", "NOT_COMPARABLE"}:
                continue
            pid = str(item.proposition.id)
            key = f"{pid}|{change.kind}"
            self._db.execute(
                "INSERT OR IGNORE INTO environment_change_observations VALUES(?,?,?,?)",
                (key, pid, str(change.kind), observed_at),
            )
            rows = self._db.execute(
                "SELECT observed_at FROM environment_change_observations WHERE change_key=? ORDER BY observed_at",
                (key,),
            ).fetchall()
            count = len(rows)
            classification = "RECURRING_PERSISTENT_CANDIDATE" if count >= 3 else (
                "REPEATED_CHANGE_CANDIDATE" if count == 2 else "SINGLE_OBSERVATION_UNCONFIRMED"
            )
            result.append(EnvironmentChangeAssessment(
                key, pid, str(change.kind), count, classification,
                rows[0]["observed_at"], rows[-1]["observed_at"],
                change.explanation + " Repetition is temporal persistence evidence, "
                "not proof that the cause or mechanism is known.",
            ))
        self._db.commit()
        self._append(event_id, "ENVIRONMENT_CHANGE_ASSESSMENT", {
            "change_keys": [item.change_key for item in result],
            "classifications": [item.classification for item in result],
            "earlier_scope": earlier.scope, "later_scope": later.scope,
        })
        return tuple(result)

    def diagnose_mistake(self, diagnosis_id: str, expected_id: str, observed_id: str) -> MistakeDiagnosis:
        """Diagnose an expected/observed mismatch without changing either proposition."""
        expected_id, observed_id = _nonempty(expected_id, "expected_id"), _nonempty(observed_id, "observed_id")
        expected = self.core.get_proposition(PropositionId(expected_id))
        observed = self.core.get_proposition(PropositionId(observed_id))
        if expected is None or observed is None:
            raise KeyError("expected and observed proposition IDs must both exist")
        expected_assessment = self.core.assessment_for(expected.id)
        observed_assessment = self.core.assessment_for(observed.id)
        support = tuple(str(item.id) for item in self.core.active_evidence_for(observed.id)
                        if item.stance is EvidenceStance.SUPPORTS)
        challenges = tuple(str(item.id) for item in self.core.active_evidence_for(expected.id)
                           if item.stance is EvidenceStance.CHALLENGES)
        same_shape = (
            expected.predicate == observed.predicate
            and self._role_signature(expected) == self._role_signature(observed)
            and expected.context == observed.context
        )
        if expected_assessment is not PropositionAssessment.SUPPORTED:
            classification = "EXPECTED_PREMISE_UNSUPPORTED_OR_STALE"
            confidence = "HIGH" if expected_assessment in {
                PropositionAssessment.CHALLENGED, PropositionAssessment.CONFLICTING,
            } else "LIMITED"
            next_steps = ("RECHECK_EXPECTED_PREMISES", "REVIEW_ACTIVE_EVIDENCE", "DO_NOT_APPLY_CORRECTION_YET")
        elif observed_assessment is not PropositionAssessment.SUPPORTED:
            classification = "OBSERVATION_NOT_ESTABLISHED"
            confidence = "LIMITED"
            next_steps = ("GATHER_INDEPENDENT_OBSERVATION", "CHECK_PERCEPTION_OR_INGRESS", "KEEP_RESULT_UNRESOLVED")
        elif not same_shape:
            classification = "PREDICTION_OR_MODEL_SCOPE_MISMATCH"
            confidence = "MEDIUM"
            next_steps = ("CHECK_CONTEXT_AND_ARGUMENT_ROLES", "REVIEW_MODEL_ASSUMPTIONS", "VALIDATE_ALTERNATIVE_EXPLANATIONS")
        else:
            classification = "SUPPORTED_CONFLICT_REQUIRES_RULE_OR_CONTEXT_REVIEW"
            confidence = "MEDIUM"
            next_steps = ("INSPECT_DERIVATION_TRACE", "CHECK_RULE_PRECONDITIONS", "SEARCH_FOR_COUNTEREXAMPLES")
        diagnosis = MistakeDiagnosis(
            _nonempty(diagnosis_id, "diagnosis_id"), expected_id, observed_id,
            classification, confidence, support, challenges,
            f"Expected assessment={expected_assessment.value}; observed assessment={observed_assessment.value}; "
            f"same predicate/context/role shape={same_shape}. This diagnosis is provisional.",
            next_steps,
        )
        self._append(diagnosis.diagnosis_id, "MISTAKE_DIAGNOSIS", {
            "expected": expected_id, "observed": observed_id,
            "classification": classification, "support": list(support),
            "challenges": list(challenges),
        })
        return diagnosis

    def validate_correction(self, candidate_id: str, proposed_id: str, cases: Iterable[tuple[str, str]]) -> CorrectionValidation:
        """Validate a correction candidate against explicit held-out expected/observed pairs."""
        candidate_id, proposed_id = _nonempty(candidate_id, "candidate_id"), _nonempty(proposed_id, "proposed_id")
        proposed = self.core.get_proposition(PropositionId(proposed_id))
        if proposed is None:
            raise KeyError(f"unknown proposed correction: {proposed_id}")
        matched, counter, inconclusive = [], [], []
        for expected_raw, observed_raw in cases:
            expected = self.core.get_proposition(PropositionId(str(expected_raw)))
            observed = self.core.get_proposition(PropositionId(str(observed_raw)))
            if expected is None or observed is None:
                raise KeyError("held-out correction cases must reference known propositions")
            if self.core.assessment_for(observed.id) is not PropositionAssessment.SUPPORTED:
                inconclusive.append(f"{expected.id}->{observed.id}")
            elif (
                observed.predicate == proposed.predicate
                and observed.arguments == proposed.arguments
                and observed.context == proposed.context
            ):
                matched.append(f"{expected.id}->{observed.id}")
            else:
                counter.append(f"{expected.id}->{observed.id}")
        disposition = "VALIDATED_CANDIDATE" if matched and not counter and not inconclusive else (
            "CHALLENGED_CANDIDATE" if counter else "INSUFFICIENT_VALIDATION"
        )
        report = CorrectionValidation(
            candidate_id, proposed_id, tuple(matched), tuple(counter),
            tuple(inconclusive), disposition,
            f"held-out matches={len(matched)}, counterexamples={len(counter)}, "
            f"inconclusive={len(inconclusive)}; no correction was automatically applied.",
        )
        self._append(candidate_id, "CORRECTION_VALIDATION", {
            "proposed_id": proposed_id, "matched": list(matched),
            "counterexamples": list(counter), "inconclusive": list(inconclusive),
            "disposition": disposition,
        })
        return report

    def record_strategy_trial(self, trial_id: str, task_family: str, strategy: str, reward: Decimal | int | float | str,
                              *, context: str, source: str, evidence_ids: Iterable[str] = ()) -> LearningStrategyAssessment:
        self._ensure_open()
        trial_id, task_family, strategy = _nonempty(trial_id, "trial_id"), _nonempty(task_family, "task_family"), _nonempty(strategy, "strategy")
        if self._db.execute("SELECT 1 FROM strategy_trials WHERE trial_id=?", (trial_id,)).fetchone() is not None:
            raise ValueError("strategy trial ID has already been used")
        context, source = _nonempty(context, "context"), _nonempty(source, "source")
        value = _reward(reward)
        eids = tuple(dict.fromkeys(str(item) for item in evidence_ids))
        for raw in eids:
            evidence = self.core.get_evidence(EvidenceId(raw))
            if evidence is None or not self.core.is_evidence_active(evidence.id):
                raise ValueError(f"strategy evidence missing or inactive: {raw}")
            if evidence.source != source:
                raise ValueError("strategy evidence source mismatch")
        created = _now()
        self._db.execute(
            "INSERT INTO strategy_trials VALUES(?,?,?,?,?,?,?,?)",
            (trial_id, task_family, strategy, str(value), context,
             json.dumps(eids), source, created),
        )
        self._db.commit()
        return self.assess_strategy(task_family, strategy, context=context)

    def assess_strategy(self, task_family: str, strategy: str, *, context: str) -> LearningStrategyAssessment:
        self._ensure_open()
        rows = self._db.execute(
            "SELECT reward FROM strategy_trials WHERE task_family=? AND strategy=? AND context=? ORDER BY created_at",
            (task_family, strategy, context),
        ).fetchall()
        values = [Decimal(row["reward"]) for row in rows]
        if not values:
            raise KeyError("no strategy trials match this task family, strategy, and context")
        mean = sum(values, Decimal(0)) / len(values)
        variance = sum(((value - mean) ** 2 for value in values), Decimal(0)) / len(values)
        disposition = "EVALUATED" if len(values) >= 3 else "INSUFFICIENT_EXPERIENCE"
        return LearningStrategyAssessment(task_family, strategy, len(values), mean, variance, disposition)

    def compare_strategies(self, task_family: str, *, context: str) -> tuple[LearningStrategyAssessment, ...]:
        rows = self._db.execute(
            "SELECT DISTINCT strategy FROM strategy_trials WHERE task_family=? AND context=? ORDER BY strategy",
            (task_family, context),
        ).fetchall()
        return tuple(self.assess_strategy(task_family, row["strategy"], context=context) for row in rows)

    def assess_source(self, assessment_id: str, source: str, reliability: Decimal | int | float | str,
                      *, reviewer: str, evidence_ids: Iterable[str], reason: str) -> SourceAssessment:
        self._ensure_open()
        assessment_id, source = _nonempty(assessment_id, "assessment_id"), _nonempty(source, "source")
        reviewer, reason = _nonempty(reviewer, "reviewer"), _nonempty(reason, "reason")
        if self._db.execute(
            "SELECT 1 FROM source_assessments WHERE assessment_id=?", (assessment_id,)
        ).fetchone() is not None or self._db.execute(
            "SELECT 1 FROM evolution_events WHERE event_id=?", (assessment_id,)
        ).fetchone() is not None:
            raise ValueError("source assessment ID has already been used")
        score = _reward(reliability)
        if not Decimal("0") <= score <= Decimal("1"):
            raise ValueError("source reliability must be between 0 and 1")
        eids = tuple(dict.fromkeys(str(item) for item in evidence_ids))
        for raw in eids:
            evidence = self.core.get_evidence(EvidenceId(raw))
            if evidence is None:
                raise KeyError(f"unknown source-assessment evidence: {raw}")
            if evidence.source != source:
                raise ValueError("source assessment evidence must match the assessed source")
        created = _now()
        self._db.execute(
            "INSERT INTO source_assessments VALUES(?,?,?,?,?,?,?)",
            (assessment_id, source, reviewer, str(score), json.dumps(eids), reason, created),
        )
        self._db.commit()
        self._append(assessment_id, "SOURCE_ASSESSMENT", {
            "source": source, "reviewer": reviewer, "reliability": str(score),
            "evidence_ids": list(eids), "reason": reason,
        })
        return SourceAssessment(source, reviewer, score, eids, reason, created)

    def source_assessments(self, *, source: str | None = None) -> tuple[SourceAssessment, ...]:
        self._ensure_open()
        query = "SELECT * FROM source_assessments"
        args: tuple[Any, ...] = ()
        if source is not None:
            query += " WHERE source=?"
            args = (source,)
        query += " ORDER BY created_at,assessment_id"
        rows = self._db.execute(query, args).fetchall()
        return tuple(SourceAssessment(
            row["source"], row["reviewer"], Decimal(row["reliability"]),
            tuple(json.loads(row["evidence_ids_json"])), row["reason"], row["created_at"],
        ) for row in rows)

    def proposition_history(self, proposition_id: str) -> PropositionHistory:
        """Expose existing canonical revision/evidence/derivation history read-only."""
        proposition_id = _nonempty(proposition_id, "proposition_id")
        pid = PropositionId(proposition_id)
        if self.core.get_proposition(pid) is None:
            raise KeyError(f"unknown proposition: {proposition_id}")
        evidence = self.core.evidence_for(pid)
        lifecycle = tuple(
            event for item in evidence
            for event in self.core.evidence_lifecycle_for(item.id)
        )
        return PropositionHistory(
            proposition_id, self.core.revisions_for(pid), lifecycle,
            self.core.derivations_for(pid),
        )

    def acquire_information(self, *, limit: int = 20) -> tuple[InformationAcquisitionCandidate, ...]:
        """Turn existing learning gaps/questions into ranked, bounded requests."""
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
            raise ValueError("limit must be a non-negative integer")
        review = self.learning.review()
        candidates = []
        for index, gap in enumerate(review.learning_gaps):
            priority = max(1, int(gap.priority))
            value = Decimal(priority) / Decimal(10)
            candidates.append(InformationAcquisitionCandidate(
                f"ACQUIRE:{gap.kind}:{gap.target_id}:{gap.context or 'UNSCOPED'}",
                gap.target_id, gap.kind, gap.context, priority, value,
                gap.reason,
                f"Obtain evidence relevant to {gap.target_id} ({gap.kind}) in "
                f"{gap.context or 'unscoped context'}.",
                ("AUTHENTICATED_SOURCE", "PROVENANCE", "INDEPENDENCE_REVIEW"),
                "Stop when the target is resolved, evidence is unavailable, or the configured budget is exhausted.",
            ))
        candidates.sort(key=lambda item: (-item.priority, item.kind, item.target_id))
        return tuple(candidates[:limit])

    def dependent_conclusions(self, premise_id: str) -> DependentConclusionReview:
        """Find direct and transitive derivation dependents for reassessment."""
        premise_id = _nonempty(premise_id, "premise_id")
        if self.core.get_proposition(PropositionId(premise_id)) is None:
            raise KeyError(f"unknown premise: {premise_id}")
        raw_derivations = self.core.to_dict().get("derivations", [])
        by_premise: dict[str, list[dict[str, Any]]] = {}
        if isinstance(raw_derivations, list):
            for raw in raw_derivations:
                if not isinstance(raw, dict):
                    continue
                for raw_premise in raw.get("premises", []):
                    by_premise.setdefault(str(raw_premise), []).append(raw)
        queue = [premise_id]
        visited = {premise_id}
        dependents: set[str] = set()
        derivation_ids: set[str] = set()
        while queue:
            current = queue.pop(0)
            for raw in by_premise.get(current, []):
                conclusion_id = str(raw.get("conclusion", ""))
                derivation_id = str(raw.get("id", ""))
                if not conclusion_id:
                    continue
                if derivation_id:
                    derivation_ids.add(derivation_id)
                dependents.add(conclusion_id)
                if conclusion_id not in visited:
                    visited.add(conclusion_id)
                    queue.append(conclusion_id)
        supported, unresolved = [], []
        for conclusion_id in sorted(dependents):
            assessment = self.core.assessment_for(PropositionId(conclusion_id))
            (supported if assessment is PropositionAssessment.SUPPORTED else unresolved).append(conclusion_id)
        return DependentConclusionReview(
            premise_id, tuple(sorted(dependents)), tuple(sorted(derivation_ids)),
            tuple(supported), tuple(unresolved),
            "Direct and transitive derivation dependents are listed for replay/reassessment. "
            "Current support is reported separately; this review does not retract or rewrite conclusions.",
        )

    def replay_dependent_conclusions(self, premise_id: str) -> tuple[DependentConclusionReplay, ...]:
        """Rebuild current proof traces for all direct/transitive dependents.

        This is a read-only replay through the existing reasoner. It does not
        mutate a derivation or retract a conclusion.
        """
        dependency_review = self.dependent_conclusions(premise_id)
        reasoner = self.interface.workspace.reasoner
        results = []
        for conclusion_id in dependency_review.dependent_proposition_ids:
            try:
                trace = snapshot_reasoning_trace(reasoner, PropositionId(conclusion_id))
            except (KeyError, ValueError, RuntimeError) as error:
                # A derivation can be present in SemanticCore before the
                # reasoner has a replayable rule-specific trace (for example,
                # imported or manually recorded provenance). Fall back to a
                # clearly labelled provenance replay, never to an invented
                # inference trace.
                trace_nodes: dict[str, dict[str, Any]] = {}
                trace_derivations: list[dict[str, Any]] = []
                queue = [conclusion_id]
                while queue:
                    current_id = queue.pop(0)
                    if current_id in trace_nodes:
                        continue
                    current_pid = PropositionId(current_id)
                    current_proposition = self.core.get_proposition(current_pid)
                    if current_proposition is None:
                        continue
                    current_assessment = self.core.assessment_for(current_pid)
                    trace_nodes[current_id] = {
                        "proposition_id": current_id,
                        "predicate": current_proposition.predicate,
                        "context": current_proposition.context,
                        "assessment": current_assessment.value,
                    }
                    for derivation in self.core.derivations_for(current_pid):
                        premise_ids = tuple(str(item) for item in derivation.premises)
                        trace_derivations.append({
                            "derivation_id": str(derivation.id),
                            "conclusion_id": current_id,
                            "rule": derivation.rule,
                            "premise_ids": premise_ids,
                            "confidence": derivation.confidence,
                        })
                        queue.extend(premise_ids)
                if conclusion_id not in trace_nodes:
                    results.append(DependentConclusionReplay(
                        conclusion_id, "UNKNOWN", (), (), (),
                        "TRACE_UNAVAILABLE", None, str(error),
                    ))
                    continue
                unresolved_fallback = tuple(sorted(
                    proposition_id for proposition_id, node in trace_nodes.items()
                    if proposition_id != conclusion_id
                    and node["assessment"] not in {
                        PropositionAssessment.SUPPORTED.value,
                        PropositionAssessment.INFERRED.value,
                    }
                ))
                challenged_fallback = tuple(sorted(
                    proposition_id for proposition_id, node in trace_nodes.items()
                    if proposition_id != conclusion_id
                    and node["assessment"] in {
                        PropositionAssessment.CHALLENGED.value,
                        PropositionAssessment.CONFLICTING.value,
                    }
                ))
                root_assessment = trace_nodes[conclusion_id]["assessment"]
                disposition = (
                    "REASSESSMENT_REQUIRED"
                    if unresolved_fallback or challenged_fallback
                    or root_assessment not in {
                        PropositionAssessment.SUPPORTED.value,
                        PropositionAssessment.INFERRED.value,
                    }
                    else "CURRENT_TRACE_CONSISTENT"
                )
                provenance_trace = {
                    "trace_kind": "SEMANTIC_CORE_PROVENANCE_REPLAY",
                    "reasoner_trace_unavailable": str(error),
                    "nodes": tuple(trace_nodes[key] for key in sorted(trace_nodes)),
                    "derivations": tuple(trace_derivations),
                }
                results.append(DependentConclusionReplay(
                    conclusion_id, root_assessment,
                    tuple(sorted(trace_nodes)), unresolved_fallback,
                    challenged_fallback, disposition, provenance_trace,
                    "Rule-specific reasoner trace unavailable; replayed canonical SemanticCore provenance.",
                ))
                continue
            root = next(
                (node for node in trace.nodes if node.proposition_id == conclusion_id),
                None,
            )
            if root is None:
                results.append(DependentConclusionReplay(
                    conclusion_id, "UNKNOWN", (), (), (),
                    "TRACE_UNAVAILABLE", trace, "root proposition absent from trace",
                ))
                continue
            unresolved = tuple(sorted(
                node.proposition_id for node in trace.nodes
                if node.proposition_id != conclusion_id
                and node.assessment not in {
                    PropositionAssessment.SUPPORTED,
                    PropositionAssessment.INFERRED,
                }
            ))
            challenged = tuple(sorted(
                node.proposition_id for node in trace.nodes
                if node.proposition_id != conclusion_id
                and node.assessment in {
                    PropositionAssessment.CHALLENGED,
                    PropositionAssessment.CONFLICTING,
                }
            ))
            disposition = (
                "REASSESSMENT_REQUIRED" if unresolved or challenged
                or root.assessment not in {
                    PropositionAssessment.SUPPORTED,
                    PropositionAssessment.INFERRED,
                }
                else "CURRENT_TRACE_CONSISTENT"
            )
            results.append(DependentConclusionReplay(
                conclusion_id, root.assessment.value,
                tuple(node.proposition_id for node in trace.nodes),
                unresolved, challenged, disposition, trace,
            ))
        return tuple(results)

    def review_retention(self, proposition_ids: Iterable[str] | None = None) -> KnowledgeRetentionReview:
        """Compare the current workspace with an explicit or prior durable baseline.

        When proposition_ids is supplied it is the expected baseline, not the
        current inventory. Otherwise the previous checkpoint is used.
        """
        current_ids = tuple(sorted(str(item.id) for item in self.core.propositions()))
        previous = self._db.execute(
            "SELECT proposition_ids_json FROM retention_snapshots ORDER BY created_at DESC,snapshot_id DESC LIMIT 1"
        ).fetchone()
        baseline_ids = (
            set(str(value) for value in proposition_ids)
            if proposition_ids is not None
            else set(json.loads(previous["proposition_ids_json"])) if previous
            else set(current_ids)
        )
        missing = tuple(sorted(baseline_ids - set(current_ids)))
        created = _now()
        snapshot_id = f"RETENTION:{created}"
        self._db.execute(
            "INSERT INTO retention_snapshots VALUES(?,?,?)",
            (snapshot_id, created, json.dumps(current_ids)),
        )
        self._db.commit()
        groups: dict[str, list[str]] = {}
        for proposition in self.core.propositions():
            for item in self.core.active_evidence_for(proposition.id):
                origin = getattr(item, "underlying_origin_id", None)
                if origin is not None:
                    groups.setdefault(str(origin), []).append(str(item.id))
        duplicates = tuple(tuple(sorted(values)) for values in groups.values() if len(values) > 1)
        warnings = []
        if previous is None and proposition_ids is None:
            warnings.append("FIRST_RETENTION_CHECKPOINT_ESTABLISHED")
        if missing:
            warnings.append("CANONICAL_PROPOSITIONS_MISSING_SINCE_BASELINE")
        if duplicates:
            warnings.append("MULTIPLE_EVIDENCE_RECORDS_SHARE_UNDERLYING_ORIGIN")
        warnings.append("CANONICAL_KNOWLEDGE_IS_NOT_DELETED_OR_OVERWRITTEN_BY_THIS_ENGINE")
        return KnowledgeRetentionReview(current_ids, missing, duplicates, tuple(warnings))

    def review(self, *, acquisition_limit: int = 20) -> LearningEvolutionReport:
        """Run a complete, read-only evolution audit across all connected capabilities."""
        self._ensure_open()
        concepts = self.discover_concepts()
        generalizations = self.discover_generalizations()
        retention = self.review_retention()
        # Reassess every premise appearing in a recorded derivation.
        payload = self.core.to_dict()
        premise_ids = sorted({
            str(value) for item in payload.get("derivations", [])
            if isinstance(item, dict) for value in item.get("premises", [])
        }) if isinstance(payload.get("derivations", []), list) else []
        dependent = tuple(self.dependent_conclusions(value) for value in premise_ids)
        replay_by_conclusion: dict[str, DependentConclusionReplay] = {}
        for premise in premise_ids:
            for replay in self.replay_dependent_conclusions(premise):
                replay_by_conclusion[replay.conclusion_id] = replay
        dependent_replays = tuple(
            replay_by_conclusion[key] for key in sorted(replay_by_conclusion)
        )
        strategies = []
        rows = self._db.execute(
            "SELECT DISTINCT task_family,strategy,context FROM strategy_trials ORDER BY task_family,strategy,context"
        ).fetchall()
        for row in rows:
            strategies.append(self.assess_strategy(row["task_family"], row["strategy"], context=row["context"]))
        changes = []
        rows = self._db.execute(
            "SELECT change_key,proposition_id,change_kind,COUNT(*) AS n,MIN(observed_at) AS first_seen,MAX(observed_at) AS last_seen "
            "FROM environment_change_observations GROUP BY change_key,proposition_id,change_kind ORDER BY change_key"
        ).fetchall()
        for row in rows:
            count = int(row["n"])
            classification = "RECURRING_PERSISTENT_CANDIDATE" if count >= 3 else "REPEATED_CHANGE_CANDIDATE" if count == 2 else "SINGLE_OBSERVATION_UNCONFIRMED"
            changes.append(EnvironmentChangeAssessment(
                row["change_key"], row["proposition_id"], row["change_kind"], count,
                classification, row["first_seen"], row["last_seen"],
                "Temporal recurrence is a candidate signal only; cause and persistence remain unproven.",
            ))
        return LearningEvolutionReport(
            len(self.experiences()), concepts, generalizations, tuple(changes),
            retention, dependent, dependent_replays,
            self.acquire_information(limit=acquisition_limit), tuple(strategies),
            (
                "DISCOVERIES_ARE_CANDIDATES_NOT_ASSERTIONS",
                "GENERALIZATION_DOES_NOT_IMPLY_UNIVERSALITY_OR_CROSS_CONTEXT_TRANSFER",
                "NO_AUTOMATIC_CORRECTION_OR_PROMOTION",
                "UNOBSERVED_IS_NOT_FALSE",
                "SOURCE_RELIABILITY_IS_SEPARATE_FROM_CONCEPT_IDENTITY",
                "DEPENDENT_CONCLUSIONS_REQUIRE_REPLAY_BEFORE_REUSE",
            ),
        )

    def close(self) -> None:
        if not self._closed:
            self._db.close()
            self._closed = True
