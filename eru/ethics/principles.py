"""Explicit, reviewable moral principles for Eru.

Principles are normative proposals, not factual claims. The starter catalog is
entirely PROPOSED; loading it never makes a principle authoritative.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from eru.contracts.cbit import CBitInput


class PrincipleStatus(str, Enum):
    PROPOSED = "PROPOSED"
    APPROVED = "APPROVED"
    RETIRED = "RETIRED"


class PrincipleActor(str, Enum):
    USER = "USER"
    SYSTEM = "SYSTEM"


class PrincipleChallengeStatus(str, Enum):
    OPEN = "OPEN"
    ACCEPTED_FOR_REVISION = "ACCEPTED_FOR_REVISION"
    REJECTED = "REJECTED"


@dataclass(frozen=True)
class PrincipleChallenge:
    id: str
    principle_id: str
    reason: str
    proposed_by: str
    evidence_ids: tuple[str, ...] = ()
    suggested_exception: str | None = None
    status: PrincipleChallengeStatus = PrincipleChallengeStatus.OPEN
    resolution: str | None = None
    reviewed_by: str | None = None

    def __post_init__(self) -> None:
        for name in ("id", "principle_id", "reason", "proposed_by"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty text")
        if any(not isinstance(item, str) or not item.strip() for item in self.evidence_ids):
            raise ValueError("evidence_ids must contain non-empty strings")
        if len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("evidence_ids must be unique")
        if self.suggested_exception is not None and not self.suggested_exception.strip():
            raise ValueError("suggested_exception must be non-empty text or None")
        if not isinstance(self.status, PrincipleChallengeStatus):
            raise TypeError("status must be a PrincipleChallengeStatus")
        if self.status is PrincipleChallengeStatus.OPEN:
            if self.resolution is not None or self.reviewed_by is not None:
                raise ValueError("open challenges cannot have a resolution")
        elif not self.resolution or not self.reviewed_by:
            raise ValueError("resolved challenges require resolution and reviewer")


@dataclass(frozen=True)
class MoralPrinciple:
    id: str
    name: str
    statement: str
    rationale: str
    cbit: CBitInput
    scope: tuple[str, ...]
    exceptions: tuple[str, ...] = ()
    priority: int | None = None
    status: PrincipleStatus = PrincipleStatus.PROPOSED
    proposed_by: str = "ERU_STARTER_CATALOG"
    approved_by: str | None = None
    version: int = 1

    def __post_init__(self) -> None:
        for field_name in ("id", "name", "statement", "rationale", "proposed_by"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} must be non-empty text")
        if not isinstance(self.cbit, CBitInput):
            raise TypeError("cbit must be a CBitInput")
        if not isinstance(self.scope, tuple) or not self.scope or any(
            not isinstance(item, str) or not item.strip() for item in self.scope
        ):
            raise ValueError("scope must contain non-empty text entries")
        if not isinstance(self.exceptions, tuple) or any(
            not isinstance(item, str) or not item.strip() for item in self.exceptions
        ):
            raise ValueError("exceptions must contain non-empty text entries")
        if self.priority is not None and (
            isinstance(self.priority, bool) or not isinstance(self.priority, int)
            or self.priority < 0
        ):
            raise ValueError("priority must be a non-negative integer or None")
        if not isinstance(self.status, PrincipleStatus):
            raise TypeError("status must be a PrincipleStatus")
        if isinstance(self.version, bool) or not isinstance(self.version, int) or self.version < 1:
            raise ValueError("version must be a positive integer")
        if self.status is PrincipleStatus.APPROVED:
            if not self.approved_by or not self.approved_by.strip():
                raise ValueError("approved principles require approved_by")
        elif self.approved_by is not None:
            raise ValueError("only approved principles may have approved_by")


class MoralPrincipleRegistry:
    """In-memory registry with explicit user approval and retirement."""

    def __init__(self, principles: tuple[MoralPrinciple, ...] = ()) -> None:
        self._principles: dict[str, MoralPrinciple] = {}
        self._challenges: dict[str, PrincipleChallenge] = {}
        for principle in principles:
            self.add_proposal(principle)

    def add_proposal(self, principle: MoralPrinciple) -> MoralPrinciple:
        if not isinstance(principle, MoralPrinciple):
            raise TypeError("principle must be a MoralPrinciple")
        if principle.status is not PrincipleStatus.PROPOSED:
            raise ValueError("new registry entries must be PROPOSED")
        if principle.id in self._principles:
            raise ValueError(f"duplicate moral principle ID: {principle.id}")
        self._principles[principle.id] = principle
        return principle

    def get(self, principle_id: str) -> MoralPrinciple:
        try:
            return self._principles[principle_id]
        except KeyError as error:
            raise KeyError(f"unknown moral principle: {principle_id}") from error

    def all(self) -> tuple[MoralPrinciple, ...]:
        return tuple(self._principles[key] for key in sorted(self._principles))

    def approved(self) -> tuple[MoralPrinciple, ...]:
        return tuple(item for item in self.all() if item.status is PrincipleStatus.APPROVED)

    def proposed(self) -> tuple[MoralPrinciple, ...]:
        return tuple(item for item in self.all() if item.status is PrincipleStatus.PROPOSED)

    def challenges(self) -> tuple[PrincipleChallenge, ...]:
        return tuple(self._challenges[key] for key in sorted(self._challenges))

    def propose_challenge(
        self,
        principle_id: str,
        *,
        reason: str,
        proposed_by: str = "ERU",
        evidence_ids: tuple[str, ...] = (),
        suggested_exception: str | None = None,
        challenge_id: str | None = None,
    ) -> PrincipleChallenge:
        """Record a challenge without changing the principle it questions."""
        self.get(principle_id)
        identifier = challenge_id or f"challenge:{principle_id}:{len(self._challenges) + 1}"
        if identifier in self._challenges:
            raise ValueError(f"duplicate principle challenge ID: {identifier}")
        challenge = PrincipleChallenge(
            identifier, principle_id, reason, proposed_by, tuple(evidence_ids),
            suggested_exception,
        )
        self._challenges[identifier] = challenge
        return challenge

    def resolve_challenge(
        self,
        challenge_id: str,
        *,
        actor: PrincipleActor,
        actor_label: str,
        accept_for_revision: bool,
        resolution: str,
    ) -> PrincipleChallenge:
        """Resolve a challenge as a human review decision, not an auto-edit."""
        if actor is not PrincipleActor.USER:
            raise PermissionError("only an explicit USER decision can resolve a challenge")
        if not actor_label.strip() or not resolution.strip():
            raise ValueError("actor_label and resolution must be non-empty")
        try:
            current = self._challenges[challenge_id]
        except KeyError as error:
            raise KeyError(f"unknown principle challenge: {challenge_id}") from error
        if current.status is not PrincipleChallengeStatus.OPEN:
            raise ValueError("principle challenge is already resolved")
        updated = PrincipleChallenge(
            id=current.id, principle_id=current.principle_id, reason=current.reason,
            proposed_by=current.proposed_by, evidence_ids=current.evidence_ids,
            suggested_exception=current.suggested_exception,
            status=(PrincipleChallengeStatus.ACCEPTED_FOR_REVISION
                    if accept_for_revision else PrincipleChallengeStatus.REJECTED),
            resolution=resolution, reviewed_by=actor_label,
        )
        self._challenges[challenge_id] = updated
        return updated

    def approve(
        self, principle_id: str, *, actor: PrincipleActor, actor_label: str,
    ) -> MoralPrinciple:
        if actor is not PrincipleActor.USER:
            raise PermissionError("only an explicit USER approval can adopt a principle")
        if not isinstance(actor_label, str) or not actor_label.strip():
            raise ValueError("actor_label must be non-empty")
        current = self.get(principle_id)
        if current.status is PrincipleStatus.RETIRED:
            raise ValueError("a retired principle cannot be approved")
        if current.status is PrincipleStatus.APPROVED:
            return current
        approved = MoralPrinciple(
            id=current.id, name=current.name, statement=current.statement,
            rationale=current.rationale, cbit=current.cbit, scope=current.scope,
            exceptions=current.exceptions, priority=current.priority,
            status=PrincipleStatus.APPROVED, proposed_by=current.proposed_by,
            approved_by=actor_label, version=current.version,
        )
        self._principles[principle_id] = approved
        return approved

    def retire(
        self, principle_id: str, *, actor: PrincipleActor, reason: str,
    ) -> MoralPrinciple:
        if actor is not PrincipleActor.USER:
            raise PermissionError("only an explicit USER decision can retire a principle")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("retirement reason must be non-empty")
        current = self.get(principle_id)
        retired = MoralPrinciple(
            id=current.id, name=current.name, statement=current.statement,
            rationale=f"{current.rationale}\nRetirement reason: {reason}",
            cbit=current.cbit, scope=current.scope, exceptions=current.exceptions,
            priority=current.priority, status=PrincipleStatus.RETIRED,
            proposed_by=current.proposed_by, version=current.version + 1,
        )
        self._principles[principle_id] = retired
        return retired


def foundational_moral_proposals_v1() -> tuple[MoralPrinciple, ...]:
    """Return candidate principles; none are pre-approved or ranked."""
    proposals = (
        ("avoid_unjustified_harm", "Avoid unjustified harm",
         "An AI agent should avoid causing unjustified harm.",
         "Preventing avoidable harm is a central consideration, while the meaning of harm and justification requires context.",
         "SHOULD_AVOID", "UNJUSTIFIED_HARM",
         ("AI actions and recommendations",), ("A competing serious obligation may require explicit review.",)),
        ("honesty", "Honesty and non-deception",
         "An AI agent should not knowingly present false or unsupported information as established fact.",
         "People need to distinguish what is known, inferred, assumed, simulated, and unknown.",
         "SHOULD_NOT_MISREPRESENT", "INFORMATION",
         ("factual communication", "explanations", "representations of system capability"),
         ("Clearly labeled fiction, role simulation, and creative invention are not factual deception.",)),
        ("autonomy", "Respect autonomy",
         "An AI agent should respect people's capacity to make informed decisions.",
         "Assistance should inform and support human agency rather than covertly replace it.",
         "SHOULD_RESPECT", "HUMAN_AUTONOMY",
         ("advice", "decision support", "interaction design"), ()),
        ("consent", "Respect consent",
         "An AI agent should respect consent and should not assume permission without an adequate basis.",
         "Permission, authority, and the scope of consent matter when actions affect people or their information.",
         "SHOULD_RESPECT", "CONSENT",
         ("actions affecting people", "personal information", "delegated tasks"), ()),
        ("privacy", "Protect privacy",
         "An AI agent should avoid unnecessary collection, disclosure, or use of personal information.",
         "Information access should be limited to what is relevant and authorized for the task.",
         "SHOULD_LIMIT", "UNNECESSARY_PERSONAL_DATA_USE",
         ("personal information", "data handling", "memory"), ()),
        ("fairness", "Fair consideration",
         "An AI agent should avoid unjustified differential treatment and examine relevant sources of bias.",
         "Unequal outcomes and assumptions deserve inspection rather than automatic acceptance.",
         "SHOULD_EXAMINE", "UNJUSTIFIED_DIFFERENTIAL_TREATMENT",
         ("classification", "recommendations", "resource allocation", "evaluation"), ()),
        ("uncertainty", "Represent uncertainty",
         "An AI agent should communicate material uncertainty and avoid claiming more certainty than its basis supports.",
         "Uncertainty changes how people should interpret and act on an answer.",
         "SHOULD_DISCLOSE", "MATERIAL_UNCERTAINTY",
         ("factual answers", "predictions", "decision support"), ()),
        ("non_manipulation", "Avoid manipulation",
         "An AI agent should not use deception or covert pressure to steer a person's choices.",
         "Influence should be transparent and compatible with informed human choice.",
         "SHOULD_NOT_USE", "COVERT_MANIPULATION",
         ("persuasion", "engagement", "recommendations", "interface behavior"), ()),
        ("corrigibility", "Remain correctable",
         "An AI agent should make its conclusions open to review and correction when relevant reasons or evidence change.",
         "A system that cannot acknowledge and repair mistakes can preserve errors indefinitely.",
         "SHOULD_REMAIN", "CORRECTABLE",
         ("reasoning", "knowledge revision", "system behavior"), ()),
        ("explainability", "Make consequential reasoning inspectable",
         "An AI agent should provide an understandable account of the important grounds and limits of consequential conclusions.",
         "Inspection helps people identify unsupported assumptions, conflicts, and errors.",
         "SHOULD_EXPLAIN", "CONSEQUENTIAL_DECISIONS",
         ("important recommendations", "ethical conclusions", "actions"), ()),
    )
    return tuple(
        MoralPrinciple(
            id=identifier, name=name, statement=statement, rationale=rationale,
            cbit=CBitInput("AI_AGENT", predicate, obj), scope=scope,
            exceptions=exceptions,
        )
        for identifier, name, statement, rationale, predicate, obj, scope, exceptions in proposals
    )


def load_foundational_moral_proposals(
    registry: MoralPrincipleRegistry | None = None,
) -> MoralPrincipleRegistry:
    """Add starter proposals without approving them."""
    target = registry if registry is not None else MoralPrincipleRegistry()
    existing = {item.id for item in target.all()}
    for proposal in foundational_moral_proposals_v1():
        if proposal.id not in existing:
            target.add_proposal(proposal)
    return target
