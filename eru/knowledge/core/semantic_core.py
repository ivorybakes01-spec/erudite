"""Canonical, in-memory semantic objects for Eru.

This is an additive foundation. It does not parse language, infer claims,
assert event occurrence, or replace the graph, lexicon, or memory systems.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import NewType
from uuid import uuid4

from eru.knowledge.core.structured_data import StructuredData
from eru.knowledge.core.quantity_units import unit_definition
from eru.knowledge.core.quantity_state import DerivedQuantityState, QuantityChangeObservation, QuantityState, QuantityTransition


ConceptId = NewType("ConceptId", str)
PropositionId = NewType("PropositionId", str)
EvidenceId = NewType("EvidenceId", str)
EvidenceSourceId = NewType("EvidenceSourceId", str)
EvidenceOriginId = NewType("EvidenceOriginId", str)
ProvenanceRelationId = NewType("ProvenanceRelationId", str)
DerivationId = NewType("DerivationId", str)
EventId = NewType("EventId", str)
ReferentId = ConceptId | EventId | PropositionId


def _new_id() -> str:
    return str(uuid4())


@dataclass(frozen=True)
class Concept:
    """A persistent referent identity; metadata does not imply existence."""

    id: ConceptId
    label: str | None = None
    description: str | None = None


# Compatibility name retained for users of the first semantic-core slice.
SemanticConcept = Concept


class Polarity(str, Enum):
    POSITIVE = "POSITIVE"
    NEGATIVE = "NEGATIVE"
    UNRESOLVED = "UNRESOLVED"


class Scope(str, Enum):
    INDIVIDUAL = "INDIVIDUAL"
    KIND = "KIND"
    UNRESOLVED = "UNRESOLVED"


class Quantification(str, Enum):
    NONE = "NONE"
    GENERIC = "GENERIC"
    EVERY = "EVERY"
    SOME = "SOME"
    NO = "NO"
    UNRESOLVED = "UNRESOLVED"


class FrequencyQualifier(str, Enum):
    SOMETIMES = "SOMETIMES"
    OCCASIONALLY = "OCCASIONALLY"
    RARELY = "RARELY"
    OFTEN = "OFTEN"
    FREQUENTLY = "FREQUENTLY"
    USUALLY = "USUALLY"
    ALWAYS = "ALWAYS"
    NEVER = "NEVER"


class PrevalenceQualifier(str, Enum):
    MOSTLY = "MOSTLY"
    MAINLY = "MAINLY"
    PREDOMINANTLY = "PREDOMINANTLY"


@dataclass(frozen=True)
class Argument:
    role: str
    referent: ReferentId

    def __post_init__(self) -> None:
        if not self.role.strip():
            raise ValueError("argument role must not be empty")


class CBitSize(str, Enum):
    TRIPLE = "TRIPLE"
    QUAD = "QUAD"
    PENTA = "PENTA"
    HEXA = "HEXA"
    HEPTA = "HEPTA"
    OCTA = "OCTA"


class CBitComponentKind(str, Enum):
    ENTITY = "ENTITY"
    PREDICATE = "PREDICATE"
    PREDICATE_DEPENDENT = "PREDICATE_DEPENDENT"
    MODIFIER = "MODIFIER"
    FREQUENCY = "FREQUENCY"
    PREVALENCE = "PREVALENCE"
    MODALITY = "MODALITY"


@dataclass(frozen=True)
class CBitComponent:
    kind: CBitComponentKind
    role: str
    value: str | ReferentId


@dataclass(frozen=True)
class Proposition:
    """Canonical statement content, independent of evidence or belief status."""

    id: PropositionId
    predicate: str
    arguments: tuple[Argument, ...]
    polarity: Polarity
    scope: Scope
    quantification: Quantification
    context: str | None = None
    data: StructuredData | None = None

    def __post_init__(self) -> None:
        if not self.predicate.strip():
            raise ValueError("proposition predicate must not be empty")
        if not self.arguments:
            raise ValueError("proposition must have at least one argument")
        if not isinstance(self.polarity, Polarity):
            raise TypeError("proposition polarity must be a Polarity")
        if not isinstance(self.scope, Scope):
            raise TypeError("proposition scope must be a Scope")
        if not isinstance(self.quantification, Quantification):
            raise TypeError("proposition quantification must be a Quantification")
        if self.data is not None and not isinstance(self.data, StructuredData):
            raise TypeError("proposition data must be StructuredData")

    def referent_for_role(self, role: str) -> ReferentId | None:
        """Return the referent occupying a named argument role, if present."""
        return next(
            (argument.referent for argument in self.arguments if argument.role == role),
            None,
        )

    @property
    def subject(self) -> ReferentId | None:
        """Return the SUBJECT referent for triple-shaped propositions."""
        return self.referent_for_role("SUBJECT")

    @property
    def object(self) -> ReferentId | None:
        """Return the OBJECT referent for triple-shaped propositions."""
        return self.referent_for_role("OBJECT")


# Triple-shaped access is an API view over the canonical proposition model.
Triple = Proposition


@dataclass(frozen=True)
class CBit:
    """A validated three-to-eight-component view over one canonical proposition.

    The proposition remains the sole persistent object. Component roles are
    stored as named arguments, so nested references and existing proposition
    IDs remain unchanged.
    """

    proposition: Proposition

    def __post_init__(self) -> None:
        roles: dict[str, int] = {}
        for argument in self.proposition.arguments:
            roles[argument.role] = roles.get(argument.role, 0) + 1
        if roles.get("SUBJECT") != 1 or roles.get("OBJECT") != 1:
            raise ValueError("a CBit requires exactly one SUBJECT and one OBJECT")
        if any(count != 1 for count in roles.values()):
            raise ValueError("CBit component roles must be unique")

        qualifier_roles = {"MODIFIER", "FREQUENCY", "PREVALENCE", "MODALITY"}
        semantic_roles = set(roles) - {"SUBJECT", "OBJECT"} - qualifier_roles
        if len(semantic_roles) > 1:
            raise ValueError("a CBit can contain at most one predicate-dependent component")
        if "PREDICATE" in semantic_roles:
            raise ValueError("PREDICATE is a CBit component, not an argument role")
        if len(self.proposition.arguments) > 7:
            raise ValueError("a CBit cannot contain more than eight total components")

    @property
    def id(self) -> PropositionId:
        return self.proposition.id

    @property
    def subject(self) -> ReferentId:
        referent = self.proposition.referent_for_role("SUBJECT")
        if referent is None:
            raise RuntimeError("validated CBit is missing its SUBJECT")
        return referent

    @property
    def predicate(self) -> str:
        return self.proposition.predicate

    @property
    def object(self) -> ReferentId:
        referent = self.proposition.referent_for_role("OBJECT")
        if referent is None:
            raise RuntimeError("validated CBit is missing its OBJECT")
        return referent

    @property
    def fourth_component(self) -> CBitComponent | None:
        argument = next(
            (
                item
                for item in self.proposition.arguments
                if item.role
                not in {"SUBJECT", "OBJECT", "MODIFIER", "FREQUENCY", "PREVALENCE", "MODALITY"}
            ),
            None,
        )
        if argument is None:
            return None
        return CBitComponent(
            CBitComponentKind.PREDICATE_DEPENDENT,
            argument.role,
            argument.referent,
        )

    @property
    def modifier(self) -> CBitComponent | None:
        argument = next(
            (item for item in self.proposition.arguments if item.role == "MODIFIER"),
            None,
        )
        if argument is None:
            return None
        return CBitComponent(
            CBitComponentKind.MODIFIER,
            argument.role,
            argument.referent,
        )

    @property
    def frequency(self) -> CBitComponent | None:
        argument = next(
            (item for item in self.proposition.arguments if item.role == "FREQUENCY"),
            None,
        )
        if argument is None:
            return None
        return CBitComponent(
            CBitComponentKind.FREQUENCY,
            argument.role,
            argument.referent,
        )

    @property
    def prevalence(self) -> CBitComponent | None:
        argument = next(
            (item for item in self.proposition.arguments if item.role == "PREVALENCE"),
            None,
        )
        if argument is None:
            return None
        return CBitComponent(
            CBitComponentKind.PREVALENCE,
            argument.role,
            argument.referent,
        )

    @property
    def modality(self) -> CBitComponent | None:
        argument = next(
            (item for item in self.proposition.arguments if item.role == "MODALITY"),
            None,
        )
        if argument is None:
            return None
        return CBitComponent(CBitComponentKind.MODALITY, argument.role, argument.referent)

    @property
    def size(self) -> CBitSize:
        size = len(self.components)
        return {
            3: CBitSize.TRIPLE,
            4: CBitSize.QUAD,
            5: CBitSize.PENTA,
            6: CBitSize.HEXA,
            7: CBitSize.HEPTA,
            8: CBitSize.OCTA,
        }[size]

    @property
    def fourth_role_ambiguous(self) -> bool:
        component = self.fourth_component
        return component is not None and component.role == "PREDICATE_DEPENDENT"

    @property
    def components(self) -> tuple[CBitComponent, ...]:
        components = [
            CBitComponent(CBitComponentKind.ENTITY, "SUBJECT", self.subject),
            CBitComponent(CBitComponentKind.PREDICATE, "PREDICATE", self.predicate),
            CBitComponent(CBitComponentKind.ENTITY, "OBJECT", self.object),
        ]
        if self.fourth_component is not None:
            components.append(self.fourth_component)
        if self.modifier is not None:
            components.append(self.modifier)
        if self.frequency is not None:
            components.append(self.frequency)
        if self.prevalence is not None:
            components.append(self.prevalence)
        if self.modality is not None:
            components.append(self.modality)
        return tuple(components)


class EvidenceStance(str, Enum):
    SUPPORTS = "SUPPORTS"
    CHALLENGES = "CHALLENGES"


class EvidenceOrigin(str, Enum):
    """How direct evidence entered the system; never inferred from its source text."""

    UNSPECIFIED = "UNSPECIFIED"
    OBSERVATION = "OBSERVATION"
    TESTIMONY = "TESTIMONY"
    DOCUMENT = "DOCUMENT"
    TOOL_OUTPUT = "TOOL_OUTPUT"
    HUMAN_REVIEW = "HUMAN_REVIEW"


class EvidenceSourceKind(str, Enum):
    PERSON = "PERSON"
    ORGANIZATION = "ORGANIZATION"
    INSTRUMENT = "INSTRUMENT"
    PUBLICATION = "PUBLICATION"
    DATABASE = "DATABASE"
    OTHER = "OTHER"


class IdentityVerification(str, Enum):
    UNKNOWN = "UNKNOWN"
    ASSERTED = "ASSERTED"
    VERIFIED = "VERIFIED"


@dataclass(frozen=True)
class EvidenceSource:
    """Stable identity for an entity that supplied an evidence record."""

    id: EvidenceSourceId
    display_name: str
    kind: EvidenceSourceKind = EvidenceSourceKind.OTHER
    verification: IdentityVerification = IdentityVerification.UNKNOWN

    def __post_init__(self) -> None:
        if not self.display_name.strip():
            raise ValueError("evidence source display name must not be empty")
        if not isinstance(self.kind, EvidenceSourceKind):
            raise TypeError("evidence source kind must be an EvidenceSourceKind")
        if not isinstance(self.verification, IdentityVerification):
            raise TypeError("source verification must be an IdentityVerification")


class EvidenceOriginKind(str, Enum):
    OBSERVATION = "OBSERVATION"
    DOCUMENT = "DOCUMENT"
    DATASET = "DATASET"
    MEASUREMENT = "MEASUREMENT"
    EVENT = "EVENT"
    OTHER = "OTHER"


@dataclass(frozen=True)
class EvidenceOriginRecord:
    """Identity for the underlying observation, document, dataset, or event."""

    id: EvidenceOriginId
    description: str
    kind: EvidenceOriginKind = EvidenceOriginKind.OTHER

    def __post_init__(self) -> None:
        if not self.description.strip():
            raise ValueError("evidence origin description must not be empty")
        if not isinstance(self.kind, EvidenceOriginKind):
            raise TypeError("evidence origin kind must be an EvidenceOriginKind")


class ProvenanceEntityType(str, Enum):
    EVIDENCE = "EVIDENCE"
    SOURCE = "SOURCE"
    ORIGIN = "ORIGIN"


class ProvenanceRelationKind(str, Enum):
    SAME_ORIGIN = "SAME_ORIGIN"
    DERIVED_FROM = "DERIVED_FROM"
    SAME_SOURCE = "SAME_SOURCE"
    INDEPENDENCE_SUPPORTED = "INDEPENDENCE_SUPPORTED"
    POSSIBLE_DUPLICATE = "POSSIBLE_DUPLICATE"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class ProvenanceRelation:
    """An explicitly recorded provenance claim, with its basis and recorder."""

    id: ProvenanceRelationId
    subject_type: ProvenanceEntityType
    subject_id: str
    relation: ProvenanceRelationKind
    object_type: ProvenanceEntityType
    object_id: str
    basis: str
    recorded_by: str

    def __post_init__(self) -> None:
        if not isinstance(self.subject_type, ProvenanceEntityType):
            raise TypeError("provenance subject type must be a ProvenanceEntityType")
        if not isinstance(self.object_type, ProvenanceEntityType):
            raise TypeError("provenance object type must be a ProvenanceEntityType")
        if not isinstance(self.relation, ProvenanceRelationKind):
            raise TypeError("provenance relation must be a ProvenanceRelationKind")
        if not self.subject_id.strip() or not self.object_id.strip():
            raise ValueError("provenance relation endpoints must not be empty")
        if not self.basis.strip():
            raise ValueError("provenance relation basis must not be empty")
        if not self.recorded_by.strip():
            raise ValueError("provenance relation recorder must not be empty")


class EvidenceLifecycleAction(str, Enum):
    RETRACTED = "RETRACTED"
    SUPERSEDED = "SUPERSEDED"


@dataclass(frozen=True)
class EvidenceLifecycleEvent:
    """Append-only event changing whether one evidence record is active."""

    id: str
    evidence_id: EvidenceId
    action: EvidenceLifecycleAction
    actor: str
    reason: str
    replacement_evidence_id: EvidenceId | None = None

    def __post_init__(self) -> None:
        if not self.actor.strip():
            raise ValueError("evidence lifecycle actor must not be empty")
        if not self.reason.strip():
            raise ValueError("evidence lifecycle reason must not be empty")
        if self.action is EvidenceLifecycleAction.RETRACTED and self.replacement_evidence_id is not None:
            raise ValueError("retraction cannot reference replacement evidence")
        if self.action is EvidenceLifecycleAction.SUPERSEDED and self.replacement_evidence_id is None:
            raise ValueError("supersession requires replacement evidence")


@dataclass(frozen=True)
class Evidence:
    """One source occurrence bearing on a proposition.

    source remains the legacy display label. Stable identity and underlying
    origin are optional and are never inferred from that label.
    """

    id: EvidenceId
    proposition_id: PropositionId
    stance: EvidenceStance
    source: str
    confidence: float
    content: str | None = None
    origin: EvidenceOrigin = EvidenceOrigin.UNSPECIFIED
    source_id: EvidenceSourceId | None = None
    underlying_origin_id: EvidenceOriginId | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.stance, EvidenceStance):
            raise TypeError("evidence stance must be an EvidenceStance")
        if not isinstance(self.origin, EvidenceOrigin):
            raise TypeError("evidence origin must be an EvidenceOrigin")
        if not self.source.strip():
            raise ValueError("evidence source must not be empty")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("evidence confidence must be between 0 and 1")
        if self.source_id is not None and not str(self.source_id).strip():
            raise ValueError("evidence source ID must not be empty")
        if self.underlying_origin_id is not None and not str(self.underlying_origin_id).strip():
            raise ValueError("underlying evidence origin ID must not be empty")


def _finite_decimal(value: Decimal | int | float | str, label: str) -> Decimal:
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a finite number")
    try:
        normalized = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError) as error:
        raise ValueError(f"{label} must be a finite number") from error
    if not normalized.is_finite():
        raise ValueError(f"{label} must be a finite number")
    return normalized


@dataclass(frozen=True)
class QuantityMeasurement:
    """A typed numeric value attached to one proposition and its evidence."""

    proposition_id: PropositionId
    evidence_id: EvidenceId
    value: Decimal
    unit: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "value", _finite_decimal(self.value, "quantity"))
        if not self.unit.strip():
            raise ValueError("quantity unit must not be empty")


@dataclass(frozen=True)
class SpatialPosition:
    """A point in a named coordinate frame, attached to supporting evidence."""

    proposition_id: PropositionId
    evidence_id: EvidenceId
    frame: str
    coordinates: tuple[Decimal, ...]
    unit: str

    def __post_init__(self) -> None:
        coordinates = tuple(
            _finite_decimal(value, "coordinate") for value in self.coordinates
        )
        if len(coordinates) not in (2, 3):
            raise ValueError("a spatial position must be 2D or 3D")
        if not self.frame.strip():
            raise ValueError("coordinate frame must not be empty")
        if not self.unit.strip():
            raise ValueError("coordinate unit must not be empty")
        object.__setattr__(self, "coordinates", coordinates)


@dataclass(frozen=True)
class SpatialRegion:
    """An axis-aligned 2D or 3D region in a named coordinate frame."""

    proposition_id: PropositionId
    evidence_id: EvidenceId
    frame: str
    minimum: tuple[Decimal, ...]
    maximum: tuple[Decimal, ...]
    unit: str

    def __post_init__(self) -> None:
        minimum = tuple(_finite_decimal(value, "region minimum") for value in self.minimum)
        maximum = tuple(_finite_decimal(value, "region maximum") for value in self.maximum)
        if len(minimum) not in (2, 3) or len(minimum) != len(maximum):
            raise ValueError("a spatial region must have matching 2D or 3D bounds")
        if any(low > high for low, high in zip(minimum, maximum, strict=True)):
            raise ValueError("spatial region minimums must not exceed maximums")
        if not self.frame.strip():
            raise ValueError("coordinate frame must not be empty")
        if not self.unit.strip():
            raise ValueError("coordinate unit must not be empty")
        object.__setattr__(self, "minimum", minimum)
        object.__setattr__(self, "maximum", maximum)


@dataclass(frozen=True)
class Derivation:
    """A single rule application supporting a conclusion proposition."""

    id: DerivationId
    conclusion: PropositionId
    rule: str
    premises: tuple[PropositionId, ...]
    confidence: float | None = None
    engine_managed: bool = False
    engine_owner_id: str | None = None

    def __post_init__(self) -> None:
        if self.engine_owner_id is not None and not self.engine_managed:
            raise ValueError("only engine-managed derivations may have an engine owner")
        if self.engine_owner_id is not None and not self.engine_owner_id.strip():
            raise ValueError("derivation engine owner ID must not be empty")
        if not self.rule.strip():
            raise ValueError("derivation rule must not be empty")
        if not self.premises:
            raise ValueError("derivation must reference at least one premise")
        if self.confidence is not None and not 0.0 <= self.confidence <= 1.0:
            raise ValueError("derivation confidence must be between 0 and 1")


@dataclass(frozen=True)
class Event:
    """A particular event frame; its identity does not assert occurrence."""

    id: EventId
    action: str
    roles: tuple[Argument, ...]

    def __post_init__(self) -> None:
        if not self.action.strip():
            raise ValueError("event action must not be empty")


class PropositionAssessment(str, Enum):
    UNKNOWN = "UNKNOWN"
    SUPPORTED = "SUPPORTED"
    CHALLENGED = "CHALLENGED"
    CONFLICTING = "CONFLICTING"
    INFERRED = "INFERRED"


@dataclass(frozen=True)
class EvidenceBalance:
    direct_support_weight: Decimal
    supporting_weight: Decimal
    challenging_weight: Decimal
    derivation_weight: Decimal


class KnowledgeStatus(str, Enum):
    """Explicit epistemic state for a proposition.

    This remains separate from proposition structure: a proposition may be stored
    without being established, and a learned or inferred status does not imply a
    user-approved truth claim.
    """

    UNKNOWN = "UNKNOWN"
    OBSERVED = "OBSERVED"
    LEARNED = "LEARNED"
    INFERRED = "INFERRED"
    PROVISIONAL = "PROVISIONAL"
    ESTABLISHED = "ESTABLISHED"
    CONTRADICTED = "CONTRADICTED"



@dataclass(frozen=True)
class StatusSupportReview:
    """Computed view of whether an established status still has active support.

    This is not a status transition or an adjudication. It is recomputed from
    current evidence whenever requested, so new evidence can clear the review
    condition without rewriting the historical approval.
    """

    status: KnowledgeStatus
    assessment: PropositionAssessment
    requires_review: bool
    reason: str | None = None


@dataclass(frozen=True)
class ApprovalAuthority(str, Enum):
    """Authoritative actor labels for knowledge promotion and approval."""

    USER = "user"
    SYSTEM = "system"
    AUTOMATED = "automated"
    EXTERNAL = "external"


class ContradictionResolution(str, Enum):
    """Conservative disposition for an adjudicated contradiction."""

    PRESERVE_BOTH = "preserve_both"
    REQUIRE_ADJUDICATION = "require_adjudication"
    SUPERSEDE_IN_CONTEXT = "supersede_in_context"


@dataclass(frozen=True)
class ContradictionPolicy:
    """Rules for recording, reviewing, and resolving incompatible claims.

    Resolution is deliberately nonautomatic by default. Context and time are
    retained as separate metadata, and no historical claim is silently deleted.
    """

    resolution: ContradictionResolution = ContradictionResolution.REQUIRE_ADJUDICATION
    preserve_history: bool = True
    require_reason: bool = True
    require_authority: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "resolution", ContradictionResolution(self.resolution))
        if self.resolution is not ContradictionResolution.PRESERVE_BOTH and not self.preserve_history:
            raise ValueError("contradiction policies must preserve history unless both claims remain active")

    def validate(self, *, reason: str | None, authority: str | ApprovalAuthority | None = None) -> tuple[bool, str | None]:
        if self.require_reason and (reason is None or not str(reason).strip()):
            return False, "contradiction marking requires a reason"
        if self.require_authority and (authority is None or not str(authority).strip()):
            return False, "contradiction marking requires an explicit authority"
        return True, None

    def policy_summary(self) -> dict[str, object]:
        return {
            "resolution": self.resolution.value,
            "preserve_history": self.preserve_history,
            "require_reason": self.require_reason,
            "require_authority": self.require_authority,
            "automatic_resolution_allowed": False,
        }


class PredicateApprovalScope(str, Enum):
    """How a predicate-definition approval is allowed to affect dependent claims.

    The default is intentionally conservative: approving a predicate definition does
    not automatically authorize every proposition that uses that predicate. Each
    proposition must still satisfy the promotion policy and its own evidence base.
    """

    DEFINITION_ONLY = "definition_only"
    DEPENDENT_PROPOSITIONS = "dependent_propositions"
    EXPLICIT_PROPOSITIONS = "explicit_propositions"

    def review_summary(self) -> dict[str, object]:
        """Describe the conservative semantics of the predicate scope for review."""
        if self is PredicateApprovalScope.DEFINITION_ONLY:
            return {
                "scope": self.value,
                "definition_approval_affects_propositions": False,
                "dependent_claims_require_separate_review": True,
                "requires_explicit_proposition_approval": True,
                "summary": "Approving the predicate definition does not approve every proposition using the predicate; each proposition keeps its own review gate.",
            }
        if self is PredicateApprovalScope.DEPENDENT_PROPOSITIONS:
            return {
                "scope": self.value,
                "definition_approval_affects_propositions": True,
                "dependent_claims_require_separate_review": True,
                "requires_explicit_proposition_approval": True,
                "summary": "The definition may justify dependent claims only after those claims are explicitly reviewed under the active policy.",
            }
        return {
            "scope": self.value,
            "definition_approval_affects_propositions": False,
            "dependent_claims_require_separate_review": True,
            "requires_explicit_proposition_approval": True,
            "summary": "Every proposition still requires explicit proposition-level approval even if the predicate definition has already been reviewed.",
        }


def _normalize_actor_name(actor: str | ApprovalAuthority | Enum | None) -> str:
    if actor is None:
        return ""
    if isinstance(actor, Enum):
        actor = actor.value
    return str(actor).strip().casefold()


@dataclass(frozen=True)
class ApprovalScenario:
    """A user-facing approval scenario describing how a promotion may be justified."""

    name: str
    description: str
    actor: str | ApprovalAuthority | None = None
    authority: str | ApprovalAuthority | None = None
    requires_reason: bool = True
    requires_evidence: bool = True

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("approval scenario name must not be empty")
        if not self.description.strip():
            raise ValueError("approval scenario description must not be empty")

    def to_dict(self) -> dict[str, object]:
        """Return a serialized, review-friendly form for UX or persistence."""
        return {
            "name": self.name,
            "description": self.description,
            "actor": _normalize_actor_name(self.actor) if self.actor is not None else None,
            "authority": _normalize_actor_name(self.authority) if self.authority is not None else None,
            "requires_reason": self.requires_reason,
            "requires_evidence": self.requires_evidence,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "ApprovalScenario":
        """Restore an approval scenario from its serialized review form."""
        if not isinstance(payload, dict):
            raise TypeError("approval scenario payload must be a dictionary")
        return cls(
            name=str(payload.get("name", "")),
            description=str(payload.get("description", "")),
            actor=payload.get("actor"),
            authority=payload.get("authority"),
            requires_reason=bool(payload.get("requires_reason", True)),
            requires_evidence=bool(payload.get("requires_evidence", True)),
        )


@dataclass(frozen=True)
class PromotionPolicy:
    """Explicit approval policy for moving knowledge from provisional to established.

    This is intentionally conservative: promotion is not a free-form status
    assignment. It requires an authorized actor, an optional authority class, and
    enough evidence to justify the transition while preserving the original
    evidence trail.

    The actor is the entity performing the approval. The authority is the class of
    authority under which the action is considered valid (for example, a human
    user, a trusted system, or a delegated automated validator). Keeping the two
    values separate makes the promotion boundary auditable without conflating who
    acted with why the action was legitimate.
    """

    allowed_actors: tuple[str | ApprovalAuthority, ...] = ("user",)
    allowed_authorities: tuple[str | ApprovalAuthority, ...] = ()
    require_reason: bool = True
    require_evidence: bool = True
    minimum_supporting_evidence: int = 1
    minimum_confidence: float = 0.75

    def __post_init__(self) -> None:
        if not self.allowed_actors:
            raise ValueError("promotion policy requires at least one allowed actor")
        normalized = tuple(_normalize_actor_name(actor) for actor in self.allowed_actors)
        object.__setattr__(self, "allowed_actors", normalized)
        normalized_authorities = tuple(
            _normalize_actor_name(authority) for authority in self.allowed_authorities
        )
        object.__setattr__(self, "allowed_authorities", normalized_authorities)
        if self.minimum_supporting_evidence < 0:
            raise ValueError("minimum supporting evidence must be non-negative")
        if not 0.0 <= self.minimum_confidence <= 1.0:
            raise ValueError("minimum confidence must be between 0 and 1")

    @property
    def authority_taxonomy(self) -> tuple[str, ...]:
        """Return the normalized authority classes relevant to this policy."""
        candidates = self.allowed_authorities or self.allowed_actors
        normalized = []
        seen: set[str] = set()
        for candidate in candidates:
            key = _normalize_actor_name(candidate)
            if not key or key in seen:
                continue
            seen.add(key)
            normalized.append(key)
        return tuple(normalized)

    def scenarios(self) -> tuple[ApprovalScenario, ...]:
        """Return declarative approval scenarios that the policy covers."""
        return (
            ApprovalScenario(
                "user_manual_approval",
                "A human user approves the transition from provisional to established knowledge.",
                actor=ApprovalAuthority.USER,
                authority=self.allowed_authorities[0] if self.allowed_authorities else None,
                requires_reason=self.require_reason,
                requires_evidence=self.require_evidence,
            ),
            ApprovalScenario(
                "system_validated_approval",
                "A trusted system actor approves a claim only when the configured authority class is accepted.",
                actor=ApprovalAuthority.SYSTEM,
                authority=self.allowed_authorities[1] if len(self.allowed_authorities) > 1 else None,
                requires_reason=self.require_reason,
                requires_evidence=self.require_evidence,
            ),
            ApprovalScenario(
                "automated_review_approval",
                "A delegated automated reviewer may approve a transition only under the policy's explicit authority bounds.",
                actor=ApprovalAuthority.AUTOMATED,
                authority=self.allowed_authorities[2] if len(self.allowed_authorities) > 2 else None,
                requires_reason=self.require_reason,
                requires_evidence=self.require_evidence,
            ),
        )

    def policy_summary(self) -> dict[str, object]:
        """Return a structured view of the approval policy for review or UI rendering."""
        scenarios = [item.to_dict() for item in self.scenarios()]
        return {
            "allowed_actors": list(self.allowed_actors),
            "allowed_authorities": list(self.allowed_authorities),
            "authority_taxonomy": list(self.authority_taxonomy),
            "require_reason": self.require_reason,
            "require_evidence": self.require_evidence,
            "minimum_supporting_evidence": self.minimum_supporting_evidence,
            "minimum_confidence": self.minimum_confidence,
            "scenario_count": len(scenarios),
            "scenarios": scenarios,
        }

    def describe(self) -> str:
        """Render a human-readable summary of the policy boundary."""
        actors = ", ".join(repr(actor) for actor in self.allowed_actors)
        authorities = ", ".join(repr(authority) for authority in self.allowed_authorities) if self.allowed_authorities else "any authority when supplied"
        scenarios = "; ".join(
            f"{item.name}={item.actor or 'any'}:{item.authority or 'any'}"
            for item in self.scenarios()
        )
        return (
            f"Promotion requires an actor in ({actors}) and an optional authority class "
            f"from ({authorities}); the approval must include a reason when reason is required, "
            f"supporting evidence >= {self.minimum_supporting_evidence}, and confidence >= {self.minimum_confidence:.2f}. "
            f"Approval scenarios: {scenarios}."
        )

    def can_promote(
        self,
        *,
        actor: str | ApprovalAuthority | None,
        current_status: KnowledgeStatus | None = None,
        reason: str | None = None,
        evidence_count: int = 0,
        confidence: float = 0.0,
        authority: str | ApprovalAuthority | None = None,
    ) -> tuple[bool, str | None]:
        actor_key = _normalize_actor_name(actor)
        if actor_key not in self.allowed_actors:
            return False, f"actor {actor!r} is not authorized to approve knowledge"
        if authority is not None:
            authority_key = _normalize_actor_name(authority)
            if not authority_key:
                return False, "approval authority must not be empty"
            if self.allowed_authorities and authority_key not in self.allowed_authorities:
                return False, f"authority {authority!r} is not authorized to approve knowledge"
        if self.require_reason and (reason is None or not str(reason).strip()):
            return False, "promotion requires a reason"
        if current_status is KnowledgeStatus.ESTABLISHED:
            return False, "proposition is already established"
        if self.require_evidence and evidence_count < self.minimum_supporting_evidence:
            return False, "promotion requires stronger supporting evidence"
        if confidence < self.minimum_confidence:
            return False, "promotion requires minimum confidence threshold"
        return True, None


AuthorityPolicy = PromotionPolicy


@dataclass(frozen=True)
class ApprovalRecord:
    """An explicit human or system approval event for a proposition."""

    id: str
    proposition_id: PropositionId
    approved: bool
    status: KnowledgeStatus
    actor: str
    reason: str | None = None
    authority: str | None = None

    def __post_init__(self) -> None:
        if not self.actor.strip():
            raise ValueError("approval actor must not be empty")
        if not isinstance(self.status, KnowledgeStatus):
            raise TypeError("approval status must be a KnowledgeStatus")
        if self.authority is not None and not str(self.authority).strip():
            raise ValueError("approval authority must not be empty")


@dataclass(frozen=True)
class RevisionRecord:
    """A status-change record preserving the previous and new epistemic state."""

    id: str
    proposition_id: PropositionId
    previous_status: KnowledgeStatus | None
    new_status: KnowledgeStatus
    actor: str
    reason: str | None = None
    authority: str | None = None
    context: str | None = None
    valid_from: str | None = None
    valid_until: str | None = None

    def __post_init__(self) -> None:
        if not self.actor.strip():
            raise ValueError("revision actor must not be empty")
        if not isinstance(self.new_status, KnowledgeStatus):
            raise TypeError("revision new status must be a KnowledgeStatus")
        if self.previous_status is not None and not isinstance(self.previous_status, KnowledgeStatus):
            raise TypeError("revision previous status must be a KnowledgeStatus or None")
        if self.authority is not None and not str(self.authority).strip():
            raise ValueError("revision authority must not be empty")


class ClaimStatus(str, Enum):
    """Legacy status vocabulary used only by SemanticClaim compatibility."""

    DIRECT = "DIRECT"
    INFERRED = "INFERRED"


@dataclass(frozen=True)
class ClaimPremise:
    """Legacy triple-shaped premise; canonical derivations use proposition IDs."""

    subject: ConceptId
    relation: str
    object: ConceptId


@dataclass(frozen=True)
class SemanticClaim:
    """Deprecated graph-shaped compatibility value, not canonical storage."""

    subject: ConceptId
    relation: str
    object: ConceptId
    status: ClaimStatus
    confidence: float
    source: str
    evidence: tuple[str, ...] = ()
    premises: tuple[ClaimPremise, ...] = ()
    derivation: str | None = None
    additional_arguments: tuple[Argument, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.status, ClaimStatus):
            raise TypeError("claim status must be a ClaimStatus")
        if not self.relation.strip():
            raise ValueError("claim relation must not be empty")
        if not self.source.strip():
            raise ValueError("claim source must not be empty")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("claim confidence must be between 0 and 1")
        if self.status is ClaimStatus.DIRECT:
            if not self.evidence or not any(item.strip() for item in self.evidence):
                raise ValueError("direct claims must retain evidence")
            if self.premises or self.derivation is not None:
                raise ValueError("direct claims cannot have inferred derivation data")
        elif self.status is ClaimStatus.INFERRED:
            if not self.premises or not self.derivation or not self.derivation.strip():
                raise ValueError("inferred claims must retain premises and derivation")


class SemanticCore:
    """In-memory registry of concepts, propositions, evidence, derivations, events."""

    def __init__(self) -> None:
        self._concepts: dict[ConceptId, Concept] = {}
        self._propositions: dict[PropositionId, Proposition] = {}
        self._proposition_keys: dict[tuple[object, ...], PropositionId] = {}
        self._evidence: dict[EvidenceId, Evidence] = {}
        self._evidence_lifecycle: dict[str, EvidenceLifecycleEvent] = {}
        self._lifecycle_by_evidence: dict[EvidenceId, str] = {}
        self._evidence_sources: dict[EvidenceSourceId, EvidenceSource] = {}
        self._evidence_origins: dict[EvidenceOriginId, EvidenceOriginRecord] = {}
        self._provenance_relations: dict[ProvenanceRelationId, ProvenanceRelation] = {}
        self._quantity_measurements: dict[
            tuple[PropositionId, EvidenceId], QuantityMeasurement
        ] = {}
        self._quantity_states: dict[
            tuple[ConceptId, ConceptId, PropositionId, EvidenceId], QuantityState
        ] = {}
        self._quantity_transitions: dict[tuple[object, ...], QuantityTransition] = {}
        self._quantity_change_observations: dict[str, QuantityChangeObservation] = {}
        self._derived_quantity_states: dict[tuple[object, ...], DerivedQuantityState] = {}
        self._spatial_positions: dict[
            tuple[PropositionId, EvidenceId], SpatialPosition
        ] = {}
        self._spatial_regions: dict[
            tuple[PropositionId, EvidenceId], SpatialRegion
        ] = {}
        self._derivations: dict[DerivationId, Derivation] = {}
        self._events: dict[EventId, Event] = {}
        self._status_by_proposition: dict[PropositionId, KnowledgeStatus] = {}
        self._approvals: dict[str, ApprovalRecord] = {}
        self._revisions: list[RevisionRecord] = []
        self._promotion_policy = PromotionPolicy()
        self._contradiction_policy = ContradictionPolicy()

    def create_concept(
        self,
        *,
        label: str | None = None,
        description: str | None = None,
    ) -> Concept:
        concept = Concept(ConceptId(_new_id()), label, description)
        self._concepts[concept.id] = concept
        return concept

    def get_concept(self, concept_id: ConceptId) -> Concept | None:
        return self._concepts.get(concept_id)

    def has_concept(self, concept_id: ConceptId) -> bool:
        return concept_id in self._concepts

    def update_concept(
        self,
        concept_id: ConceptId,
        *,
        label: str | None = None,
        description: str | None = None,
    ) -> Concept:
        concept = self._require_concept(concept_id)
        updated = replace(
            concept,
            label=concept.label if label is None else label,
            description=concept.description if description is None else description,
        )
        self._concepts[concept_id] = updated
        return updated

    def concepts(self) -> tuple[Concept, ...]:
        return tuple(self._concepts.values())

    def create_proposition(
        self,
        predicate: str,
        arguments: tuple[Argument, ...],
        *,
        polarity: Polarity,
        scope: Scope,
        quantification: Quantification,
        context: str | None = None,
        data: StructuredData | None = None,
    ) -> Proposition:
        ordered_arguments = tuple(sorted(
            arguments,
            key=lambda argument: (argument.role, str(argument.referent)),
        ))
        key = (
            predicate,
            ordered_arguments,
            polarity,
            scope,
            quantification,
            context,
            data,
        )
        existing_id = self._proposition_keys.get(key)
        if existing_id is not None:
            return self._propositions[existing_id]
        for argument in ordered_arguments:
            self._require_referent(argument.referent)
        proposition = Proposition(
            PropositionId(_new_id()),
            predicate,
            ordered_arguments,
            polarity,
            scope,
            quantification,
            context,
            data,
        )
        self._propositions[proposition.id] = proposition
        self._proposition_keys[key] = proposition.id
        return proposition

    def create_triple(
        self,
        subject: ReferentId,
        predicate: str,
        obj: ReferentId,
        *,
        context: str | None = None,
    ) -> Triple:
        """Create or retrieve an ID-bearing subject-predicate-object triple.

        ``obj`` may be a Concept/Event ID or another Proposition ID, enabling
        arbitrary recursive triple references. Creating a triple does not add
        evidence or establish that the proposition is true.
        """
        return self.create_proposition(
            predicate,
            (
                Argument("SUBJECT", subject),
                Argument("OBJECT", obj),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            context=context,
        )

    def create_cbit(
        self,
        subject: ReferentId,
        predicate: str,
        obj: ReferentId,
        *,
        fourth_component: ReferentId | None = None,
        fourth_role: str | None = None,
        modifier: ReferentId | None = None,
        frequency: ReferentId | None = None,
        prevalence: ReferentId | None = None,
        context: str | None = None,
        data: StructuredData | None = None,
    ) -> CBit:
        """Create a three-to-seven-component CBit without empty slots.

        A fourth component with no supplied role is retained under the explicit
        ``PREDICATE_DEPENDENT`` role and is reported as ambiguous. A modifier is
        stored separately, never inferred from its position. Frequency and
        prevalence are typed by their named roles, not folded into the modifier.
        """
        if fourth_component is None and fourth_role is not None:
            raise ValueError("fourth_role requires a fourth_component")
        if fourth_role is not None and (
            not fourth_role.strip()
            or fourth_role
            in {
                "SUBJECT",
                "OBJECT",
                "MODIFIER",
                "FREQUENCY",
                "PREVALENCE",
                "PREDICATE",
            }
        ):
            raise ValueError("fourth_role must be a non-reserved semantic role")
        arguments = [Argument("SUBJECT", subject), Argument("OBJECT", obj)]
        if fourth_component is not None:
            arguments.append(
                Argument(fourth_role or "PREDICATE_DEPENDENT", fourth_component)
            )
        if modifier is not None:
            arguments.append(Argument("MODIFIER", modifier))
        if frequency is not None:
            arguments.append(Argument("FREQUENCY", frequency))
        if prevalence is not None:
            arguments.append(Argument("PREVALENCE", prevalence))
        proposition = self.create_proposition(
            predicate,
            tuple(arguments),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            context=context,
            data=data,
        )
        return CBit(proposition)

    def get_cbit(self, cbit_id: PropositionId) -> CBit | None:
        proposition = self.get_proposition(cbit_id)
        if proposition is None:
            return None
        try:
            return CBit(proposition)
        except ValueError:
            return None

    def cbits(self) -> tuple[CBit, ...]:
        """Return valid CBit views without reifying or flattening propositions."""
        return tuple(
            cbit
            for proposition in self.propositions()
            if (cbit := self.get_cbit(proposition.id)) is not None
        )

    def get_triple(self, triple_id: PropositionId) -> Triple | None:
        """Resolve an ID using the same registry as all propositions."""
        return self.get_proposition(triple_id)

    def triples(self) -> tuple[Triple, ...]:
        """Return canonical propositions through the triple-shaped API."""
        return self.propositions()

    def get_proposition(self, proposition_id: PropositionId) -> Proposition | None:
        return self._propositions.get(proposition_id)

    def propositions(self) -> tuple[Proposition, ...]:
        return tuple(self._propositions.values())

    def status_for(self, proposition_id: PropositionId) -> KnowledgeStatus:
        """Return the current epistemic state for a proposition."""
        self._require_proposition(proposition_id)
        return self._status_by_proposition.get(proposition_id, KnowledgeStatus.UNKNOWN)

    @staticmethod
    def _validate_status_authority(
        previous_status: KnowledgeStatus | None,
        new_status: KnowledgeStatus,
        actor_name: str,
        authority_name: str,
    ) -> None:
        """Enforce the user-only boundary for established-truth adjudication.

        Non-user actors may record provisional, observed, learned, or inferred
        states, but they cannot establish a proposition, contradict one, or
        change an already-established proposition to another status.
        """
        user = ApprovalAuthority.USER.value
        if new_status is KnowledgeStatus.ESTABLISHED and (
            actor_name != user or authority_name != user
        ):
            raise ValueError("only the user may establish a proposition")
        if new_status is KnowledgeStatus.CONTRADICTED and (
            actor_name != user or authority_name != user
        ):
            raise ValueError("only the user may adjudicate a proposition as contradicted")
        if (
            previous_status is KnowledgeStatus.ESTABLISHED
            and new_status is not KnowledgeStatus.ESTABLISHED
            and (actor_name != user or authority_name != user)
        ):
            raise ValueError("only the user may change an established proposition's status")

    def set_status(
        self,
        proposition_id: PropositionId,
        status: KnowledgeStatus,
        *,
        actor: str | ApprovalAuthority,
        reason: str | None = None,
        authority: str | ApprovalAuthority | None = None,
        context: str | None = None,
        valid_from: str | None = None,
        valid_until: str | None = None,
    ) -> RevisionRecord:
        """Record a status transition while preserving the prior state."""
        self._require_proposition(proposition_id)
        if not isinstance(status, KnowledgeStatus):
            raise TypeError("status must be a KnowledgeStatus")
        actor_name = _normalize_actor_name(actor)
        if not actor_name:
            raise ValueError("status actor must not be empty")
        authority_name = _normalize_actor_name(authority) or actor_name
        previous = self._status_by_proposition.get(proposition_id)
        self._validate_status_authority(previous, status, actor_name, authority_name)
        self._status_by_proposition[proposition_id] = status
        revision = RevisionRecord(
            _new_id(),
            proposition_id,
            previous,
            status,
            actor_name,
            reason,
            authority=authority_name,
            context=context,
            valid_from=valid_from,
            valid_until=valid_until,
        )
        self._revisions.append(revision)
        return revision

    def mark_contradicted(
        self,
        proposition_id: PropositionId,
        *,
        actor: str | ApprovalAuthority,
        reason: str | None = None,
        authority: str | ApprovalAuthority | None = None,
        context: str | None = None,
        valid_from: str | None = None,
        valid_until: str | None = None,
    ) -> RevisionRecord:
        """Record an explicit contradiction status without erasing the proposition."""
        self._require_proposition(proposition_id)
        allowed, detail = self._contradiction_policy.validate(reason=reason, authority=authority)
        if not allowed:
            raise ValueError(detail or "contradiction policy rejected the status change")
        return self.set_status(
            proposition_id,
            KnowledgeStatus.CONTRADICTED,
            actor=actor,
            reason=reason,
            authority=authority,
            context=context,
            valid_from=valid_from,
            valid_until=valid_until,
        )

    def revisions_for(self, proposition_id: PropositionId) -> tuple[RevisionRecord, ...]:
        """Return historical status changes for a proposition."""
        self._require_proposition(proposition_id)
        return tuple(
            item for item in self._revisions if item.proposition_id == proposition_id
        )

    def revision_history(self, proposition_id: PropositionId) -> tuple[RevisionRecord, ...]:
        """Compatibility alias for the proposition revision log."""
        return self.revisions_for(proposition_id)

    @property
    def promotion_policy(self) -> PromotionPolicy:
        return self._promotion_policy

    def policy_summary(self) -> dict[str, object]:
        """Render the configured approval policy in a reviewable dictionary form."""
        return self._promotion_policy.policy_summary()

    def describe_promotion_policy(self) -> str:
        """Return a human-readable summary of the configured approval policy."""
        return self._promotion_policy.describe()

    def set_promotion_policy(self, policy: PromotionPolicy) -> PromotionPolicy:
        if not isinstance(policy, PromotionPolicy):
            raise TypeError("promotion policy must be a PromotionPolicy")
        self._promotion_policy = policy
        return policy

    @property
    def contradiction_policy(self) -> ContradictionPolicy:
        return self._contradiction_policy

    def set_contradiction_policy(self, policy: ContradictionPolicy) -> ContradictionPolicy:
        if not isinstance(policy, ContradictionPolicy):
            raise TypeError("contradiction policy must be a ContradictionPolicy")
        self._contradiction_policy = policy
        return policy

    def contradiction_policy_summary(self) -> dict[str, object]:
        return self._contradiction_policy.policy_summary()

    def can_promote(
        self,
        proposition_id: PropositionId,
        *,
        actor: str | ApprovalAuthority,
        reason: str | None = None,
        evidence_count: int = 0,
        confidence: float = 0.0,
        authority: str | ApprovalAuthority | None = None,
    ) -> tuple[bool, str | None]:
        self._require_proposition(proposition_id)
        if _normalize_actor_name(actor) != ApprovalAuthority.USER.value:
            return False, "only the user may promote a proposition to ESTABLISHED"
        authority_name = _normalize_actor_name(authority)
        if authority_name and authority_name != ApprovalAuthority.USER.value:
            return False, "only user authority may promote a proposition to ESTABLISHED"
        return self._promotion_policy.can_promote(
            actor=actor,
            current_status=self.status_for(proposition_id),
            reason=reason,
            evidence_count=evidence_count,
            confidence=confidence,
            authority=authority,
        )

    def promote(
        self,
        proposition_id: PropositionId,
        *,
        actor: str | ApprovalAuthority,
        reason: str | None = None,
        status: KnowledgeStatus | None = None,
        evidence_count: int = 0,
        confidence: float = 0.0,
        authority: str | ApprovalAuthority | None = None,
        context: str | None = None,
        valid_from: str | None = None,
        valid_until: str | None = None,
    ) -> ApprovalRecord:
        """Promote a proposition to an approved knowledge state under the configured policy."""
        self._require_proposition(proposition_id)
        current_status = self.status_for(proposition_id)
        target_status = status or KnowledgeStatus.ESTABLISHED
        actor_name = _normalize_actor_name(actor)
        authority_name = _normalize_actor_name(authority)
        if target_status is KnowledgeStatus.ESTABLISHED:
            if actor_name != ApprovalAuthority.USER.value:
                raise ValueError("only the user may promote a proposition to ESTABLISHED")
            if authority_name and authority_name != ApprovalAuthority.USER.value:
                raise ValueError("only user authority may promote a proposition to ESTABLISHED")
        allowed, detail = self._promotion_policy.can_promote(
            actor=actor,
            current_status=current_status,
            reason=reason,
            evidence_count=evidence_count,
            confidence=confidence,
            authority=authority,
        )
        if not allowed:
            raise ValueError(detail or "promotion policy rejected the approval request")
        return self.approve(
            proposition_id,
            actor=actor,
            approved=True,
            status=target_status,
            reason=reason,
            authority=authority,
            context=context,
            valid_from=valid_from,
            valid_until=valid_until,
        )

    def approve(
        self,
        proposition_id: PropositionId,
        *,
        actor: str | ApprovalAuthority,
        approved: bool = True,
        status: KnowledgeStatus | None = None,
        reason: str | None = None,
        authority: str | ApprovalAuthority | None = None,
        context: str | None = None,
        valid_from: str | None = None,
        valid_until: str | None = None,
    ) -> ApprovalRecord:
        """Create an approval record and update proposition status when approved."""
        self._require_proposition(proposition_id)
        actor_name = _normalize_actor_name(actor)
        if not actor_name:
            raise ValueError("approval actor must not be empty")
        authority_name = _normalize_actor_name(authority) or actor_name
        final_status = status or (
            KnowledgeStatus.ESTABLISHED if approved else KnowledgeStatus.PROVISIONAL
        )
        if approved:
            self._validate_status_authority(
                self._status_by_proposition.get(proposition_id),
                final_status,
                actor_name,
                authority_name,
            )
        approval = ApprovalRecord(
            _new_id(),
            proposition_id,
            approved,
            final_status,
            actor_name,
            reason,
            authority=authority_name,
        )
        self._approvals[approval.id] = approval
        if approved:
            self.set_status(
                proposition_id,
                final_status,
                actor=actor_name,
                reason=reason,
                authority=authority_name,
                context=context,
                valid_from=valid_from,
                valid_until=valid_until,
            )
        return approval

    def record_approval(
        self,
        proposition_id: PropositionId,
        *,
        actor: str | ApprovalAuthority,
        approved: bool = True,
        status: KnowledgeStatus | None = None,
        reason: str | None = None,
    ) -> ApprovalRecord:
        """Compatibility alias for a proposition approval event."""
        return self.approve(
            proposition_id,
            actor=actor,
            approved=approved,
            status=status,
            reason=reason,
        )

    def approvals_for(self, proposition_id: PropositionId) -> tuple[ApprovalRecord, ...]:
        """Return approval events for a proposition."""
        self._require_proposition(proposition_id)
        return tuple(
            item for item in self._approvals.values() if item.proposition_id == proposition_id
        )

    def approval_history(self, proposition_id: PropositionId) -> tuple[ApprovalRecord, ...]:
        """Compatibility alias for the proposition approval log."""
        return self.approvals_for(proposition_id)

    def resolve_referent(self, referent_id: ReferentId) -> Concept | Proposition | Event:
        """Resolve a typed semantic reference without promoting its content."""
        referent_key = str(referent_id)
        if referent_key in self._concepts:
            return self._concepts[ConceptId(referent_key)]
        if referent_key in self._propositions:
            return self._propositions[PropositionId(referent_key)]
        if referent_key in self._events:
            return self._events[EventId(referent_key)]
        raise KeyError(f"unknown semantic referent ID: {referent_key}")

    def to_dict(self) -> dict[str, object]:
        """Serialize this core as a typed, reference-preserving snapshot."""
        return {
            "format_version": 10,
            "promotion_policy": {
                "allowed_actors": list(self._promotion_policy.allowed_actors),
                "allowed_authorities": list(self._promotion_policy.allowed_authorities),
                "require_reason": self._promotion_policy.require_reason,
                "require_evidence": self._promotion_policy.require_evidence,
                "minimum_supporting_evidence": self._promotion_policy.minimum_supporting_evidence,
                "minimum_confidence": self._promotion_policy.minimum_confidence,
            },
            "contradiction_policy": self._contradiction_policy.policy_summary(),
            "concepts": [
                {
                    "id": str(item.id),
                    "label": item.label,
                    "description": item.description,
                }
                for item in self._concepts.values()
            ],
            "propositions": [
                {
                    "id": str(item.id),
                    "predicate": item.predicate,
                    "arguments": [
                        {
                            "role": argument.role,
                            "referent_type": self._referent_type(argument.referent),
                            "referent_id": str(argument.referent),
                        }
                        for argument in item.arguments
                    ],
                    "polarity": item.polarity.value,
                    "scope": item.scope.value,
                    "quantification": item.quantification.value,
                    "context": item.context,
                    "data": (
                        None
                        if item.data is None
                        else {"kind": item.data.kind, "value": item.data.value}
                    ),
                }
                for item in self._propositions.values()
            ],
            "evidence_lifecycle": [
                {"id": item.id, "evidence_id": str(item.evidence_id), "action": item.action.value,
                 "actor": item.actor, "reason": item.reason,
                 "replacement_evidence_id": str(item.replacement_evidence_id) if item.replacement_evidence_id is not None else None}
                for item in self._evidence_lifecycle.values()
            ],
            "evidence": [
                {
                    "id": str(item.id),
                    "proposition_id": str(item.proposition_id),
                    "stance": item.stance.value,
                    "source": item.source,
                    "confidence": item.confidence,
                    "content": item.content,
                    "origin": item.origin.value,
                    "source_id": str(item.source_id) if item.source_id is not None else None,
                    "underlying_origin_id": str(item.underlying_origin_id) if item.underlying_origin_id is not None else None,
                }
                for item in self._evidence.values()
            ],
            "evidence_sources": [
                {
                    "id": str(item.id),
                    "display_name": item.display_name,
                    "kind": item.kind.value,
                    "verification": item.verification.value,
                }
                for item in self._evidence_sources.values()
            ],
            "evidence_origins": [
                {
                    "id": str(item.id),
                    "description": item.description,
                    "kind": item.kind.value,
                }
                for item in self._evidence_origins.values()
            ],
            "provenance_relations": [
                {
                    "id": str(item.id),
                    "subject_type": item.subject_type.value,
                    "subject_id": item.subject_id,
                    "relation": item.relation.value,
                    "object_type": item.object_type.value,
                    "object_id": item.object_id,
                    "basis": item.basis,
                    "recorded_by": item.recorded_by,
                }
                for item in self._provenance_relations.values()
            ],
            "quantity_measurements": [
                {
                    "proposition_id": str(item.proposition_id),
                    "evidence_id": str(item.evidence_id),
                    "value": str(item.value),
                    "unit": item.unit,
                }
                for item in self._quantity_measurements.values()
            ],
            "quantity_states": [
                {
                    "owner_id": str(item.owner_id),
                    "item_kind_id": str(item.item_kind_id),
                    "proposition_id": str(item.proposition_id),
                    "evidence_id": str(item.evidence_id),
                }
                for item in self._quantity_states.values()
            ],
            "quantity_change_observations": [
                {
                    "id": item.id,
                    "owner_id": str(item.owner_id),
                    "item_kind_id": str(item.item_kind_id),
                    "event_id": str(item.event_id),
                    "before_proposition_id": str(item.before_proposition_id),
                    "before_evidence_id": str(item.before_evidence_id),
                    "after_proposition_id": str(item.after_proposition_id),
                    "after_evidence_id": str(item.after_evidence_id),
                    "occurrence_proposition_id": str(item.occurrence_proposition_id),
                    "occurrence_evidence_id": str(item.occurrence_evidence_id),
                }
                for item in self._quantity_change_observations.values()
            ],
            "quantity_transitions": [
                {
                    "starting_proposition_id": str(item.starting_proposition_id),
                    "starting_evidence_id": str(item.starting_evidence_id) if item.starting_evidence_id is not None else None,
                    "starting_derived_state_id": item.starting_derived_state_id,
                    "event_id": str(item.event_id),
                    "occurrence_proposition_id": str(item.occurrence_proposition_id),
                    "occurrence_evidence_id": str(item.occurrence_evidence_id),
                    "success_proposition_id": str(item.success_proposition_id),
                    "success_evidence_id": str(item.success_evidence_id),
                    "amount_proposition_id": str(item.amount_proposition_id),
                    "amount_evidence_id": str(item.amount_evidence_id),
                }
                for item in self._quantity_transitions.values()
            ],
            "derived_quantity_states": [
                {
                    "id": item.id,
                    "owner_id": str(item.owner_id),
                    "item_kind_id": str(item.item_kind_id),
                    "starting_proposition_id": str(item.transition.starting_proposition_id),
                    "starting_evidence_id": str(item.transition.starting_evidence_id) if item.transition.starting_evidence_id is not None else None,
                    "starting_derived_state_id": item.transition.starting_derived_state_id,
                    "event_id": str(item.transition.event_id),
                    "occurrence_proposition_id": str(item.transition.occurrence_proposition_id),
                    "occurrence_evidence_id": str(item.transition.occurrence_evidence_id),
                    "success_proposition_id": str(item.transition.success_proposition_id),
                    "success_evidence_id": str(item.transition.success_evidence_id),
                    "amount_proposition_id": str(item.transition.amount_proposition_id),
                    "amount_evidence_id": str(item.transition.amount_evidence_id),
                    "value": str(item.value),
                    "unit": item.unit,
                    "conclusion_proposition_id": str(item.conclusion_proposition_id),
                    "derivation_id": str(item.derivation_id),
                    "trace": {
                        "expression": item.trace.expression,
                        "variables": [[name, str(value)] for name, value in item.trace.variables],
                        "steps": [
                            {"operator": step.operator, "operands": [str(value) for value in step.operands], "result": str(step.result)}
                            for step in item.trace.steps
                        ],
                        "result": str(item.trace.result),
                    },
                }
                for item in self._derived_quantity_states.values()
            ],
            "spatial_positions": [
                {
                    "proposition_id": str(item.proposition_id),
                    "evidence_id": str(item.evidence_id),
                    "frame": item.frame,
                    "coordinates": [str(value) for value in item.coordinates],
                    "unit": item.unit,
                }
                for item in self._spatial_positions.values()
            ],
            "spatial_regions": [
                {
                    "proposition_id": str(item.proposition_id),
                    "evidence_id": str(item.evidence_id),
                    "frame": item.frame,
                    "minimum": [str(value) for value in item.minimum],
                    "maximum": [str(value) for value in item.maximum],
                    "unit": item.unit,
                }
                for item in self._spatial_regions.values()
            ],
            "derivations": [
                {
                    "id": str(item.id),
                    "conclusion": str(item.conclusion),
                    "rule": item.rule,
                    "premises": [str(premise) for premise in item.premises],
                    "confidence": item.confidence,
                    "engine_managed": item.engine_managed,
                    "engine_owner_id": item.engine_owner_id,
                }
                for item in self._derivations.values()
            ],
            "events": [
                {
                    "id": str(item.id),
                    "action": item.action,
                    "roles": [
                        {
                            "role": role.role,
                            "referent_type": self._referent_type(role.referent),
                            "referent_id": str(role.referent),
                        }
                        for role in item.roles
                    ],
                }
                for item in self._events.values()
            ],
            "statuses": [
                {
                    "proposition_id": str(proposition_id),
                    "status": status.value,
                }
                for proposition_id, status in self._status_by_proposition.items()
            ],
            "approvals": [
                {
                    "id": str(item.id),
                    "proposition_id": str(item.proposition_id),
                    "approved": item.approved,
                    "status": item.status.value,
                    "actor": item.actor,
                    "reason": item.reason,
                    "authority": item.authority,
                }
                for item in self._approvals.values()
            ],
            "revisions": [
                {
                    "id": str(item.id),
                    "proposition_id": str(item.proposition_id),
                    "previous_status": None if item.previous_status is None else item.previous_status.value,
                    "new_status": item.new_status.value,
                    "actor": item.actor,
                    "reason": item.reason,
                    "authority": item.authority,
                    "context": item.context,
                    "valid_from": item.valid_from,
                    "valid_until": item.valid_until,
                }
                for item in self._revisions
            ],
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> SemanticCore:
        """Restore a semantic-core snapshot, including nested proposition refs."""
        version = payload.get("format_version")
        if version not in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10):
            raise ValueError("unsupported SemanticCore snapshot format")
        core = cls()

        for raw in cls._snapshot_list(payload, "concepts"):
            if not isinstance(raw, dict):
                raise TypeError("snapshot concepts must be objects")
            concept = Concept(
                ConceptId(str(raw["id"])),
                raw.get("label"),
                raw.get("description"),
            )
            if concept.id in core._concepts:
                raise ValueError(f"duplicate concept ID: {concept.id}")
            core._concepts[concept.id] = concept

        pending_propositions: list[Proposition] = []
        for raw in cls._snapshot_list(payload, "propositions"):
            if not isinstance(raw, dict):
                raise TypeError("snapshot propositions must be objects")
            arguments = tuple(
                Argument(
                    str(argument["role"]),
                    cls._snapshot_referent(argument),
                )
                for argument in cls._snapshot_dict_list(raw, "arguments")
            )
            proposition = Proposition(
                PropositionId(str(raw["id"])),
                str(raw["predicate"]),
                arguments,
                Polarity(str(raw["polarity"])),
                Scope(str(raw["scope"])),
                Quantification(str(raw["quantification"])),
                None if raw.get("context") is None else str(raw["context"]),
                cls._snapshot_structured_data(raw.get("data")),
            )
            if proposition.id in {item.id for item in pending_propositions}:
                raise ValueError(f"duplicate proposition ID: {proposition.id}")
            pending_propositions.append(proposition)

        pending_events: list[Event] = []
        for raw in cls._snapshot_list(payload, "events"):
            if not isinstance(raw, dict):
                raise TypeError("snapshot events must be objects")
            event = Event(
                EventId(str(raw["id"])),
                str(raw["action"]),
                tuple(
                    Argument(
                        str(argument["role"]),
                        cls._snapshot_referent(argument),
                    )
                    for argument in cls._snapshot_dict_list(raw, "roles")
                ),
            )
            pending_events.append(event)

        while pending_propositions or pending_events:
            unresolved_propositions = []
            unresolved_events = []
            progressed = False
            for proposition in pending_propositions:
                try:
                    for argument in proposition.arguments:
                        core._require_referent(argument.referent)
                except KeyError:
                    unresolved_propositions.append(proposition)
                    continue
                core._register_proposition(proposition)
                progressed = True
            for event in pending_events:
                try:
                    for argument in event.roles:
                        core._require_referent(argument.referent)
                except KeyError:
                    unresolved_events.append(event)
                    continue
                if event.id in core._events:
                    raise ValueError(f"duplicate event ID: {event.id}")
                core._events[event.id] = event
                progressed = True
            if not progressed:
                waiting = ", ".join(
                    str(item.id)
                    for item in (*unresolved_propositions, *unresolved_events)
                )
                raise ValueError(
                    "snapshot has unknown, cyclic, or unresolved proposition references: "
                    + waiting
                )
            pending_propositions = unresolved_propositions
            pending_events = unresolved_events

        for raw in cls._snapshot_list(payload, "evidence"):
            if not isinstance(raw, dict):
                raise TypeError("snapshot evidence must be objects")
            item = Evidence(
                EvidenceId(str(raw["id"])),
                PropositionId(str(raw["proposition_id"])),
                EvidenceStance(str(raw["stance"])),
                str(raw["source"]),
                float(raw["confidence"]),
                raw.get("content"),
                EvidenceOrigin(str(raw.get("origin", "UNSPECIFIED"))),
                EvidenceSourceId(str(raw["source_id"])) if raw.get("source_id") is not None else None,
                EvidenceOriginId(str(raw["underlying_origin_id"])) if raw.get("underlying_origin_id") is not None else None,
            )
            core._require_proposition(item.proposition_id)
            if item.id in core._evidence:
                raise ValueError(f"duplicate evidence ID: {item.id}")
            core._evidence[item.id] = item

        for raw in cls._snapshot_dict_list(payload, "evidence_sources"):
            item = EvidenceSource(
                EvidenceSourceId(str(raw["id"])),
                str(raw["display_name"]),
                EvidenceSourceKind(str(raw.get("kind", "OTHER"))),
                IdentityVerification(str(raw.get("verification", "UNKNOWN"))),
            )
            if item.id in core._evidence_sources:
                raise ValueError(f"duplicate evidence source ID: {item.id}")
            core._evidence_sources[item.id] = item

        for raw in cls._snapshot_dict_list(payload, "evidence_origins"):
            item = EvidenceOriginRecord(
                EvidenceOriginId(str(raw["id"])),
                str(raw["description"]),
                EvidenceOriginKind(str(raw.get("kind", "OTHER"))),
            )
            if item.id in core._evidence_origins:
                raise ValueError(f"duplicate evidence origin ID: {item.id}")
            core._evidence_origins[item.id] = item

        for raw in cls._snapshot_dict_list(payload, "provenance_relations"):
            item = ProvenanceRelation(
                ProvenanceRelationId(str(raw["id"])),
                ProvenanceEntityType(str(raw["subject_type"])),
                str(raw["subject_id"]),
                ProvenanceRelationKind(str(raw["relation"])),
                ProvenanceEntityType(str(raw["object_type"])),
                str(raw["object_id"]),
                str(raw["basis"]),
                str(raw["recorded_by"]),
            )
            if item.id in core._provenance_relations:
                raise ValueError(f"duplicate provenance relation ID: {item.id}")
            core._validate_provenance_endpoint(item.subject_type, item.subject_id)
            core._validate_provenance_endpoint(item.object_type, item.object_id)
            core._provenance_relations[item.id] = item

        for evidence in core._evidence.values():
            if evidence.source_id is not None and evidence.source_id not in core._evidence_sources:
                raise ValueError(f"evidence references missing source ID: {evidence.source_id}")
            if evidence.underlying_origin_id is not None and evidence.underlying_origin_id not in core._evidence_origins:
                raise ValueError(f"evidence references missing underlying origin ID: {evidence.underlying_origin_id}")

        for raw in cls._snapshot_dict_list(payload, "quantity_measurements"):
            core.record_quantity_measurement(
                PropositionId(str(raw["proposition_id"])),
                EvidenceId(str(raw["evidence_id"])),
                str(raw["value"]),
                str(raw["unit"]),
            )
        for raw in cls._snapshot_dict_list(payload, "quantity_states"):
            core.record_quantity_state(
                ConceptId(str(raw["owner_id"])),
                ConceptId(str(raw["item_kind_id"])),
                PropositionId(str(raw["proposition_id"])),
                EvidenceId(str(raw["evidence_id"])),
            )
        for raw in cls._snapshot_dict_list(payload, "quantity_change_observations"):
            before = next(
                (item for item in core.quantity_states()
                 if item.proposition_id == PropositionId(str(raw["before_proposition_id"]))
                 and item.evidence_id == EvidenceId(str(raw["before_evidence_id"]))),
                None,
            )
            after = next(
                (item for item in core.quantity_states()
                 if item.proposition_id == PropositionId(str(raw["after_proposition_id"]))
                 and item.evidence_id == EvidenceId(str(raw["after_evidence_id"]))),
                None,
            )
            if before is None or after is None:
                raise ValueError("snapshot quantity change observation has unresolved quantity states")
            observation = core.record_quantity_change_observation(
                before_state=before,
                after_state=after,
                event_id=EventId(str(raw["event_id"])),
                occurrence_proposition_id=PropositionId(str(raw["occurrence_proposition_id"])),
                occurrence_evidence_id=EvidenceId(str(raw["occurrence_evidence_id"])),
            )
            core._quantity_change_observations.pop(observation.id)
            restored = QuantityChangeObservation(
                str(raw["id"]), observation.owner_id, observation.item_kind_id,
                observation.event_id, observation.before_proposition_id,
                observation.before_evidence_id, observation.after_proposition_id,
                observation.after_evidence_id, observation.occurrence_proposition_id,
                observation.occurrence_evidence_id,
            )
            if restored.id in core._quantity_change_observations:
                raise ValueError("snapshot contains duplicate quantity change observation IDs")
            core._quantity_change_observations[restored.id] = restored

        for raw in cls._snapshot_dict_list(payload, "quantity_transitions"):
            if raw.get("starting_derived_state_id") is not None:
                continue
            start = next(
                (
                    item for item in core.quantity_states()
                    if item.proposition_id == PropositionId(str(raw["starting_proposition_id"]))
                    and item.evidence_id == EvidenceId(str(raw["starting_evidence_id"]))
                ),
                None,
            )
            if start is None:
                raise ValueError("snapshot quantity transition has no starting quantity state")
            core.record_acquisition_transition(
                starting_state=start,
                event_id=EventId(str(raw["event_id"])),
                occurrence_proposition_id=PropositionId(str(raw["occurrence_proposition_id"])),
                occurrence_evidence_id=EvidenceId(str(raw["occurrence_evidence_id"])),
                success_proposition_id=PropositionId(str(raw["success_proposition_id"])),
                success_evidence_id=EvidenceId(str(raw["success_evidence_id"])),
                amount_proposition_id=PropositionId(str(raw["amount_proposition_id"])),
                amount_evidence_id=EvidenceId(str(raw["amount_evidence_id"])),
            )
        for raw in cls._snapshot_dict_list(payload, "spatial_positions"):
            coordinates = raw.get("coordinates")
            if not isinstance(coordinates, list):
                raise TypeError("snapshot spatial coordinates must be a list")
            core.record_spatial_position(
                PropositionId(str(raw["proposition_id"])),
                EvidenceId(str(raw["evidence_id"])),
                frame=str(raw["frame"]),
                coordinates=tuple(str(value) for value in coordinates),
                unit=str(raw["unit"]),
            )
        for raw in cls._snapshot_dict_list(payload, "spatial_regions"):
            minimum = raw.get("minimum")
            maximum = raw.get("maximum")
            if not isinstance(minimum, list) or not isinstance(maximum, list):
                raise TypeError("snapshot spatial bounds must be lists")
            core.record_spatial_region(
                PropositionId(str(raw["proposition_id"])),
                EvidenceId(str(raw["evidence_id"])),
                frame=str(raw["frame"]),
                minimum=tuple(str(value) for value in minimum),
                maximum=tuple(str(value) for value in maximum),
                unit=str(raw["unit"]),
            )

        for raw in cls._snapshot_list(payload, "derivations"):
            if not isinstance(raw, dict):
                raise TypeError("snapshot derivations must be objects")
            engine_managed = raw.get("engine_managed", False)
            if not isinstance(engine_managed, bool):
                raise TypeError("snapshot derivation engine_managed must be a boolean")
            engine_owner_id = raw.get("engine_owner_id")
            if engine_owner_id is not None and not isinstance(engine_owner_id, str):
                raise TypeError("snapshot derivation engine_owner_id must be a string or null")
            item = Derivation(
                DerivationId(str(raw["id"])),
                PropositionId(str(raw["conclusion"])),
                str(raw["rule"]),
                tuple(PropositionId(str(value)) for value in raw["premises"]),
                None if raw.get("confidence") is None else float(raw["confidence"]),
                engine_managed,
                engine_owner_id,
            )
            core._require_proposition(item.conclusion)
            for premise in item.premises:
                core._require_proposition(premise)
            if item.id in core._derivations:
                raise ValueError(f"duplicate derivation ID: {item.id}")
            core._derivations[item.id] = item

        pending_derived_states = list(
            cls._snapshot_dict_list(payload, "derived_quantity_states")
        )
        while pending_derived_states:
            remaining: list[dict[str, object]] = []
            restored_any = False
            for raw in pending_derived_states:
                from eru.knowledge.core.calculator import CalculationStep, CalculationTrace

                starting_derived_id = raw.get("starting_derived_state_id")
                start_derived = (
                    next(
                        (
                            item for item in core.derived_quantity_states()
                            if item.id == starting_derived_id
                        ),
                        None,
                    )
                    if starting_derived_id is not None
                    else None
                )
                if starting_derived_id is not None and start_derived is None:
                    remaining.append(raw)
                    continue

                transition = next(
                    (
                        item for item in core.quantity_transitions()
                        if item.starting_proposition_id == PropositionId(str(raw["starting_proposition_id"]))
                        and item.starting_evidence_id == (
                            EvidenceId(str(raw["starting_evidence_id"]))
                            if raw.get("starting_evidence_id") is not None
                            else None
                        )
                        and item.starting_derived_state_id == starting_derived_id
                        and item.event_id == EventId(str(raw["event_id"]))
                        and item.occurrence_proposition_id == PropositionId(str(raw["occurrence_proposition_id"]))
                        and item.occurrence_evidence_id == EvidenceId(str(raw["occurrence_evidence_id"]))
                        and item.success_proposition_id == PropositionId(str(raw["success_proposition_id"]))
                        and item.success_evidence_id == EvidenceId(str(raw["success_evidence_id"]))
                        and item.amount_proposition_id == PropositionId(str(raw["amount_proposition_id"]))
                        and item.amount_evidence_id == EvidenceId(str(raw["amount_evidence_id"]))
                    ),
                    None,
                )
                if transition is None:
                    if start_derived is None:
                        raise ValueError(
                            "snapshot derived quantity state has no registered acquisition transition"
                        )
                    transition = core.record_acquisition_transition(
                        starting_state=start_derived,
                        event_id=EventId(str(raw["event_id"])),
                        occurrence_proposition_id=PropositionId(str(raw["occurrence_proposition_id"])),
                        occurrence_evidence_id=EvidenceId(str(raw["occurrence_evidence_id"])),
                        success_proposition_id=PropositionId(str(raw["success_proposition_id"])),
                        success_evidence_id=EvidenceId(str(raw["success_evidence_id"])),
                        amount_proposition_id=PropositionId(str(raw["amount_proposition_id"])),
                        amount_evidence_id=EvidenceId(str(raw["amount_evidence_id"])),
                    )

                trace_payload = raw.get("trace")
                if not isinstance(trace_payload, dict):
                    raise TypeError("snapshot derived quantity trace must be an object")
                variables = trace_payload.get("variables")
                steps = trace_payload.get("steps")
                if not isinstance(variables, list) or not isinstance(steps, list):
                    raise TypeError(
                        "snapshot derived quantity trace variables and steps must be lists"
                    )
                trace = CalculationTrace(
                    str(trace_payload["expression"]),
                    tuple(
                        (str(item[0]), Decimal(str(item[1])))
                        for item in variables
                    ),
                    tuple(
                        CalculationStep(
                            str(item["operator"]),
                            tuple(Decimal(str(value)) for value in item["operands"]),
                            Decimal(str(item["result"])),
                        )
                        for item in steps
                    ),
                    Decimal(str(trace_payload["result"])),
                )
                state = DerivedQuantityState(
                    str(raw["id"]),
                    ConceptId(str(raw["owner_id"])),
                    ConceptId(str(raw["item_kind_id"])),
                    transition,
                    Decimal(str(raw["value"])),
                    str(raw["unit"]),
                    PropositionId(str(raw["conclusion_proposition_id"])),
                    DerivationId(str(raw["derivation_id"])),
                    trace,
                )
                key = core._quantity_transition_key(transition)
                if key in core._derived_quantity_states:
                    raise ValueError("snapshot contains duplicate derived quantity states")
                core._derived_quantity_states[key] = state
                if not state.verify(core):
                    del core._derived_quantity_states[key]
                    raise ValueError("snapshot derived quantity state failed proof verification")
                restored_any = True

            if not restored_any:
                unresolved_ids = [
                    str(raw.get("id", "<unknown>")) for raw in remaining
                ]
                raise ValueError(
                    "snapshot derived quantity states contain unresolved dependencies: "
                    + ", ".join(unresolved_ids)
                )
            pending_derived_states = remaining

        policy_payload = payload.get("promotion_policy")
        if policy_payload is not None:
            if not isinstance(policy_payload, dict):
                raise TypeError("snapshot promotion_policy must be an object")
            core._promotion_policy = PromotionPolicy(
                allowed_actors=tuple(str(item) for item in policy_payload.get("allowed_actors", ("user", "system"))),
                allowed_authorities=tuple(str(item) for item in policy_payload.get("allowed_authorities", ())),
                require_reason=bool(policy_payload.get("require_reason", True)),
                require_evidence=bool(policy_payload.get("require_evidence", True)),
                minimum_supporting_evidence=int(policy_payload.get("minimum_supporting_evidence", 1)),
                minimum_confidence=float(policy_payload.get("minimum_confidence", 0.75)),
            )

        contradiction_payload = payload.get("contradiction_policy")
        if contradiction_payload is not None:
            if not isinstance(contradiction_payload, dict):
                raise TypeError("snapshot contradiction_policy must be an object")
            core._contradiction_policy = ContradictionPolicy(
                resolution=ContradictionResolution(str(contradiction_payload.get("resolution", "require_adjudication"))),
                preserve_history=bool(contradiction_payload.get("preserve_history", True)),
                require_reason=bool(contradiction_payload.get("require_reason", True)),
                require_authority=bool(contradiction_payload.get("require_authority", False)),
            )

        for raw in cls._snapshot_list(payload, "statuses"):
            if not isinstance(raw, dict):
                raise TypeError("snapshot statuses must be objects")
            proposition_id = PropositionId(str(raw["proposition_id"]))
            core._require_proposition(proposition_id)
            core._status_by_proposition[proposition_id] = KnowledgeStatus(str(raw["status"]))

        for raw in cls._snapshot_list(payload, "approvals"):
            if not isinstance(raw, dict):
                raise TypeError("snapshot approvals must be objects")
            item = ApprovalRecord(
                str(raw["id"]),
                PropositionId(str(raw["proposition_id"])),
                bool(raw.get("approved", True)),
                KnowledgeStatus(str(raw["status"])),
                str(raw["actor"]),
                raw.get("reason"),
                authority=raw.get("authority"),
            )
            core._require_proposition(item.proposition_id)
            if item.id in core._approvals:
                raise ValueError(f"duplicate approval ID: {item.id}")
            core._approvals[item.id] = item

        for raw in cls._snapshot_list(payload, "revisions"):
            if not isinstance(raw, dict):
                raise TypeError("snapshot revisions must be objects")
            previous_status = raw.get("previous_status")
            item = RevisionRecord(
                str(raw["id"]),
                PropositionId(str(raw["proposition_id"])),
                None if previous_status is None else KnowledgeStatus(str(previous_status)),
                KnowledgeStatus(str(raw["new_status"])),
                str(raw["actor"]),
                raw.get("reason"),
                authority=raw.get("authority"),
                context=raw.get("context"),
                valid_from=raw.get("valid_from"),
                valid_until=raw.get("valid_until"),
            )
            core._require_proposition(item.proposition_id)
            core._revisions.append(item)
        for raw in cls._snapshot_dict_list(payload, "evidence_lifecycle"):
            evidence_id = EvidenceId(str(raw["evidence_id"]))
            original = core._evidence.get(evidence_id)
            if original is None:
                raise ValueError("snapshot lifecycle event references missing evidence")
            replacement_raw = raw.get("replacement_evidence_id")
            replacement_id = EvidenceId(str(replacement_raw)) if replacement_raw is not None else None
            if replacement_id is not None:
                replacement = core._evidence.get(replacement_id)
                if replacement is None or replacement.proposition_id != original.proposition_id:
                    raise ValueError("snapshot lifecycle replacement evidence is invalid")
            event = EvidenceLifecycleEvent(str(raw["id"]), evidence_id, EvidenceLifecycleAction(str(raw["action"])), str(raw["actor"]), str(raw["reason"]), replacement_id)
            if event.id in core._evidence_lifecycle or evidence_id in core._lifecycle_by_evidence:
                raise ValueError("snapshot contains duplicate evidence lifecycle events")
            core._evidence_lifecycle[event.id] = event
            core._lifecycle_by_evidence[evidence_id] = event.id
        return core

    @staticmethod
    def _snapshot_list(payload: dict[str, object], key: str) -> list[object]:
        value = payload.get(key, [])
        if not isinstance(value, list):
            raise TypeError(f"snapshot {key} must be a list")
        return value

    @classmethod
    def _snapshot_dict_list(
        cls,
        payload: dict[str, object],
        key: str,
    ) -> list[dict[str, object]]:
        values = cls._snapshot_list(payload, key)
        if not all(isinstance(value, dict) for value in values):
            raise TypeError(f"snapshot {key} entries must be objects")
        return values

    @staticmethod
    def _snapshot_referent(argument: dict[str, object]) -> ReferentId:
        referent_id = str(argument["referent_id"])
        referent_type = argument["referent_type"]
        id_type = {
            "concept": ConceptId,
            "proposition": PropositionId,
            "event": EventId,
        }.get(str(referent_type))
        if id_type is None:
            raise ValueError(f"unsupported referent type: {referent_type!r}")
        return id_type(referent_id)

    @staticmethod
    def _snapshot_structured_data(raw: object) -> StructuredData | None:
        if raw is None:
            return None
        if not isinstance(raw, dict):
            raise TypeError("snapshot proposition data must be an object")
        return StructuredData(str(raw["kind"]), str(raw["value"]))

    def _referent_type(self, referent: ReferentId) -> str:
        referent_id = str(referent)
        if referent_id in self._propositions:
            return "proposition"
        if referent_id in self._events:
            return "event"
        if referent_id in self._concepts:
            return "concept"
        raise KeyError(f"unknown semantic referent ID: {referent_id}")

    def _register_proposition(self, proposition: Proposition) -> None:
        key = (
            proposition.predicate,
            proposition.arguments,
            proposition.polarity,
            proposition.scope,
            proposition.quantification,
            proposition.context,
            proposition.data,
        )
        existing_id = self._proposition_keys.get(key)
        if existing_id is not None and existing_id != proposition.id:
            raise ValueError(
                "snapshot contains duplicate canonical propositions with distinct IDs"
            )
        if proposition.id in self._propositions:
            raise ValueError(f"duplicate proposition ID: {proposition.id}")
        self._propositions[proposition.id] = proposition
        self._proposition_keys[key] = proposition.id

    def create_evidence_source(
        self,
        display_name: str,
        *,
        kind: EvidenceSourceKind = EvidenceSourceKind.OTHER,
        verification: IdentityVerification = IdentityVerification.UNKNOWN,
    ) -> EvidenceSource:
        source = EvidenceSource(EvidenceSourceId(_new_id()), display_name, kind, verification)
        self._evidence_sources[source.id] = source
        return source

    def create_evidence_origin(
        self,
        description: str,
        *,
        kind: EvidenceOriginKind = EvidenceOriginKind.OTHER,
    ) -> EvidenceOriginRecord:
        origin = EvidenceOriginRecord(EvidenceOriginId(_new_id()), description, kind)
        self._evidence_origins[origin.id] = origin
        return origin

    def _validate_provenance_endpoint(self, entity_type: ProvenanceEntityType, entity_id: str) -> None:
        registries = {
            ProvenanceEntityType.EVIDENCE: self._evidence,
            ProvenanceEntityType.SOURCE: self._evidence_sources,
            ProvenanceEntityType.ORIGIN: self._evidence_origins,
        }
        if entity_id not in registries[entity_type]:
            raise ValueError(f"provenance relation references missing {entity_type.value.lower()} ID: {entity_id}")

    def create_provenance_relation(
        self,
        subject_type: ProvenanceEntityType,
        subject_id: str,
        relation: ProvenanceRelationKind,
        object_type: ProvenanceEntityType,
        object_id: str,
        *,
        basis: str,
        recorded_by: str,
    ) -> ProvenanceRelation:
        self._validate_provenance_endpoint(subject_type, subject_id)
        self._validate_provenance_endpoint(object_type, object_id)
        item = ProvenanceRelation(
            ProvenanceRelationId(_new_id()), subject_type, subject_id, relation,
            object_type, object_id, basis, recorded_by,
        )
        self._provenance_relations[item.id] = item
        return item

    def evidence_sources(self) -> tuple[EvidenceSource, ...]:
        return tuple(self._evidence_sources.values())

    def evidence_origins(self) -> tuple[EvidenceOriginRecord, ...]:
        return tuple(self._evidence_origins.values())

    def provenance_relations(self) -> tuple[ProvenanceRelation, ...]:
        return tuple(self._provenance_relations.values())

    def create_evidence(
        self,
        proposition_id: PropositionId,
        stance: EvidenceStance,
        source: str,
        confidence: float,
        *,
        content: str | None = None,
        origin: EvidenceOrigin = EvidenceOrigin.UNSPECIFIED,
        source_id: EvidenceSourceId | None = None,
        underlying_origin_id: EvidenceOriginId | None = None,
    ) -> Evidence:
        self._require_proposition(proposition_id)
        if source_id is not None and source_id not in self._evidence_sources:
            raise ValueError(f"unknown evidence source ID: {source_id}")
        if underlying_origin_id is not None and underlying_origin_id not in self._evidence_origins:
            raise ValueError(f"unknown underlying evidence origin ID: {underlying_origin_id}")
        evidence = Evidence(
            EvidenceId(_new_id()),
            proposition_id,
            stance,
            source,
            confidence,
            content,
            origin,
            source_id,
            underlying_origin_id,
        )
        self._evidence[evidence.id] = evidence
        return evidence

    def record_quantity_measurement(
        self,
        proposition_id: PropositionId,
        evidence_id: EvidenceId,
        value: Decimal | int | float | str,
        unit: str,
    ) -> QuantityMeasurement:
        self._require_supporting_evidence(proposition_id, evidence_id)
        measurement = QuantityMeasurement(
            proposition_id,
            evidence_id,
            _finite_decimal(value, "quantity"),
            unit,
        )
        key = (proposition_id, evidence_id)
        existing = self._quantity_measurements.get(key)
        if existing is not None and existing != measurement:
            raise ValueError("evidence already has a different quantity measurement")
        self._quantity_measurements[key] = measurement
        return measurement

    def quantity_measurements_for(
        self, proposition_id: PropositionId
    ) -> tuple[QuantityMeasurement, ...]:
        self._require_proposition(proposition_id)
        return tuple(
            item
            for (recorded_id, evidence_id), item in self._quantity_measurements.items()
            if recorded_id == proposition_id and self.is_evidence_active(evidence_id)
        )

    def quantity_measurements(self) -> tuple[QuantityMeasurement, ...]:
        return tuple(item for item in self._quantity_measurements.values() if self.is_evidence_active(item.evidence_id))

    def record_quantity_state(
        self,
        owner_id: ConceptId,
        item_kind_id: ConceptId,
        proposition_id: PropositionId,
        evidence_id: EvidenceId,
    ) -> QuantityState:
        """Record an observed owner/item quantity backed by matching evidence."""
        self._require_concept(owner_id)
        self._require_concept(item_kind_id)
        measurement = self._quantity_measurements.get((proposition_id, evidence_id))
        if measurement is None:
            raise ValueError("quantity state requires a matching quantity measurement")
        definition = unit_definition(measurement.unit)
        if definition.dimension != "count":
            raise ValueError("quantity state requires a count unit")
        if measurement.value < 0:
            raise ValueError("quantity state value must be non-negative")
        state = QuantityState(
            owner_id,
            item_kind_id,
            proposition_id,
            evidence_id,
            measurement.value,
            measurement.unit,
        )
        key = (owner_id, item_kind_id, proposition_id, evidence_id)
        existing = self._quantity_states.get(key)
        if existing is not None and existing != state:
            raise ValueError("evidence already has a different quantity state")
        self._quantity_states[key] = state
        return state

    def quantity_states_for(
        self,
        owner_id: ConceptId,
        item_kind_id: ConceptId,
    ) -> tuple[QuantityState, ...]:
        self._require_concept(owner_id)
        self._require_concept(item_kind_id)
        return tuple(
            item for item in self._quantity_states.values()
            if item.owner_id == owner_id and item.item_kind_id == item_kind_id
            and self.is_evidence_active(item.evidence_id)
        )

    def quantity_states(self) -> tuple[QuantityState, ...]:
        return tuple(item for item in self._quantity_states.values() if self.is_evidence_active(item.evidence_id))

    def record_quantity_change_observation(
        self,
        *,
        before_state: QuantityState,
        after_state: QuantityState,
        event_id: EventId,
        occurrence_proposition_id: PropositionId,
        occurrence_evidence_id: EvidenceId,
    ) -> QuantityChangeObservation:
        """Retain an observed event-linked quantity change without inferring its cause."""
        if before_state not in self._quantity_states.values():
            raise ValueError("before quantity state is not registered in this core")
        if after_state not in self._quantity_states.values():
            raise ValueError("after quantity state is not registered in this core")
        if (before_state.owner_id, before_state.item_kind_id) != (
            after_state.owner_id, after_state.item_kind_id
        ):
            raise ValueError("before and after quantity states must describe the same owner and item kind")
        for state in (before_state, after_state):
            self._require_supporting_evidence(state.proposition_id, state.evidence_id)
            if self.assessment_for(state.proposition_id) is not PropositionAssessment.SUPPORTED:
                raise ValueError("before and after quantity states must be unconflicted and supported")
        event = self.get_event(event_id)
        if event is None:
            raise KeyError(f"unknown event ID: {event_id}")
        event_referents = {item.referent for item in event.roles}
        if before_state.owner_id not in event_referents or before_state.item_kind_id not in event_referents:
            raise ValueError("event must reference the observed owner and item kind")
        proposition = self._require_proposition(occurrence_proposition_id)
        if proposition.predicate.strip().upper() != "OCCURRED":
            raise ValueError("quantity change observation requires an OCCURRED proposition")
        if proposition.polarity is not Polarity.POSITIVE:
            raise ValueError("OCCURRED proposition must have positive polarity")
        if proposition.referent_for_role("EVENT") != event_id:
            raise ValueError("OCCURRED proposition must reference the observed event")
        self._require_supporting_evidence(occurrence_proposition_id, occurrence_evidence_id)
        if self.assessment_for(occurrence_proposition_id) is not PropositionAssessment.SUPPORTED:
            raise ValueError("event occurrence must be unconflicted and supported")
        observation = QuantityChangeObservation(
            _new_id(), before_state.owner_id, before_state.item_kind_id, event_id,
            before_state.proposition_id, before_state.evidence_id,
            after_state.proposition_id, after_state.evidence_id,
            occurrence_proposition_id, occurrence_evidence_id,
        )
        self._quantity_change_observations[observation.id] = observation
        return observation

    def quantity_change_observations(self) -> tuple[QuantityChangeObservation, ...]:
        return tuple(item for item in self._quantity_change_observations.values()
                     if self.is_evidence_active(item.before_evidence_id)
                     and self.is_evidence_active(item.after_evidence_id)
                     and self.is_evidence_active(item.occurrence_evidence_id))

    def record_acquisition_transition(
        self,
        *,
        starting_state: QuantityState | DerivedQuantityState,
        event_id: EventId,
        occurrence_proposition_id: PropositionId,
        occurrence_evidence_id: EvidenceId,
        success_proposition_id: PropositionId,
        success_evidence_id: EvidenceId,
        amount_proposition_id: PropositionId,
        amount_evidence_id: EvidenceId,
    ) -> QuantityTransition:
        """Validate and retain a successful, evidenced acquisition without arithmetic."""
        is_derived_start = isinstance(starting_state, DerivedQuantityState)
        if is_derived_start:
            if starting_state not in self._derived_quantity_states.values() or not starting_state.verify(self):
                raise ValueError("starting derived quantity state is not registered and verified in this core")
        elif starting_state not in self._quantity_states.values():
            raise ValueError("starting quantity state is not registered in this core")
        event = self.get_event(event_id)
        if event is None:
            raise KeyError(f"unknown event ID: {event_id}")
        if event.action.strip().upper() != "ACQUIRE":
            raise ValueError("quantity transition requires an ACQUIRE event")

        def one_role(role: str) -> ReferentId:
            matches = [item.referent for item in event.roles if item.role.strip().upper() == role]
            if len(matches) != 1:
                raise ValueError(f"ACQUIRE event requires exactly one {role} role")
            return matches[0]

        if one_role("AGENT") != starting_state.owner_id:
            raise ValueError("acquisition agent must match the starting quantity owner")
        if one_role("ITEM_KIND") != starting_state.item_kind_id:
            raise ValueError("acquisition item kind must match the starting quantity item kind")

        def require_supported_event_claim(
            proposition_id: PropositionId,
            evidence_id: EvidenceId,
            predicate: str,
        ) -> Proposition:
            proposition = self._require_proposition(proposition_id)
            if proposition.predicate.strip().upper() != predicate:
                raise ValueError(f"transition requires a {predicate} proposition")
            if proposition.polarity is not Polarity.POSITIVE:
                raise ValueError(f"{predicate} proposition must have positive polarity")
            if proposition.referent_for_role("EVENT") != event_id:
                raise ValueError(f"{predicate} proposition must reference the acquisition event")
            self._require_supporting_evidence(proposition_id, evidence_id)
            if self.assessment_for(proposition_id) is not PropositionAssessment.SUPPORTED:
                raise ValueError(f"{predicate} evidence must be unconflicted and supported")
            return proposition

        require_supported_event_claim(
            occurrence_proposition_id, occurrence_evidence_id, "OCCURRED"
        )
        require_supported_event_claim(
            success_proposition_id, success_evidence_id, "SUCCEEDED"
        )
        require_supported_event_claim(
            amount_proposition_id, amount_evidence_id, "ACQUISITION_AMOUNT"
        )
        measurement = self._quantity_measurements.get(
            (amount_proposition_id, amount_evidence_id)
        )
        if measurement is None:
            raise ValueError("acquisition amount requires a matching quantity measurement")
        if unit_definition(measurement.unit).dimension != "count":
            raise ValueError("acquisition amount requires a count unit")
        if measurement.value < 0:
            raise ValueError("acquisition amount must be non-negative")

        transition = QuantityTransition(
            starting_state.owner_id,
            starting_state.item_kind_id,
            starting_state.conclusion_proposition_id if is_derived_start else starting_state.proposition_id,
            None if is_derived_start else starting_state.evidence_id,
            event_id,
            occurrence_proposition_id,
            occurrence_evidence_id,
            success_proposition_id,
            success_evidence_id,
            amount_proposition_id,
            amount_evidence_id,
            starting_state.id if is_derived_start else None,
        )
        key = (
            transition.starting_proposition_id,
            transition.starting_evidence_id,
            transition.starting_derived_state_id,
            transition.event_id,
            transition.occurrence_proposition_id,
            transition.occurrence_evidence_id,
            transition.success_proposition_id,
            transition.success_evidence_id,
            transition.amount_proposition_id,
            transition.amount_evidence_id,
        )
        existing = self._quantity_transitions.get(key)
        if existing is not None and existing != transition:
            raise ValueError("acquisition transition conflicts with an existing record")
        self._quantity_transitions[key] = transition
        return transition

    def quantity_transitions(self) -> tuple[QuantityTransition, ...]:
        return tuple(item for item in self._quantity_transitions.values()
                     if (item.starting_evidence_id is None or self.is_evidence_active(item.starting_evidence_id))
                     and self.is_evidence_active(item.occurrence_evidence_id)
                     and self.is_evidence_active(item.success_evidence_id)
                     and self.is_evidence_active(item.amount_evidence_id))

    @staticmethod
    def _quantity_transition_key(transition: QuantityTransition) -> tuple[object, ...]:
        return (
            transition.starting_proposition_id,
            transition.starting_evidence_id,
            transition.starting_derived_state_id,
            transition.event_id,
            transition.occurrence_proposition_id,
            transition.occurrence_evidence_id,
            transition.success_proposition_id,
            transition.success_evidence_id,
            transition.amount_proposition_id,
            transition.amount_evidence_id,
        )

    def record_derived_quantity_state(self, result) -> DerivedQuantityState:
        """Persist one verified acquisition result as an inferred quantity state."""
        from eru.knowledge.core.acquisition_quantity_reasoner import AcquisitionQuantityReasoner

        transition = result.transition
        if transition not in self._quantity_transitions.values():
            raise ValueError("derived quantity requires a registered acquisition transition")
        verified = AcquisitionQuantityReasoner(self).evaluate(transition)
        if (
            verified.value != result.value
            or verified.unit != result.unit
            or verified.trace != result.trace
        ):
            raise ValueError("derived quantity result does not match verified acquisition arithmetic")

        key = self._quantity_transition_key(transition)
        existing = self._derived_quantity_states.get(key)
        if existing is not None:
            if not existing.verify(self):
                raise ValueError("existing derived quantity state no longer verifies")
            return existing

        conclusion = self.create_proposition(
            "HAS_QUANTITY",
            (
                Argument("SUBJECT", transition.owner_id),
                Argument("OBJECT", transition.item_kind_id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            data=StructuredData("NUMBER", str(result.value)),
        )
        premises = (
            transition.starting_proposition_id,
            transition.amount_proposition_id,
            transition.occurrence_proposition_id,
            transition.success_proposition_id,
        )
        derivation = self.create_derivation(
            conclusion.id,
            "ACQUISITION_QUANTITY_ADDITION_V1",
            premises,
        )
        state = DerivedQuantityState(
            _new_id(),
            transition.owner_id,
            transition.item_kind_id,
            transition,
            result.value,
            result.unit,
            conclusion.id,
            derivation.id,
            result.trace,
        )
        self._derived_quantity_states[key] = state
        if not state.verify(self):
            del self._derived_quantity_states[key]
            raise ArithmeticError("derived quantity state failed proof verification")
        return state

    def derived_quantity_states_for(
        self, owner_id: ConceptId, item_kind_id: ConceptId
    ) -> tuple[DerivedQuantityState, ...]:
        self._require_concept(owner_id)
        self._require_concept(item_kind_id)
        return tuple(
            item for item in self._derived_quantity_states.values()
            if item.owner_id == owner_id and item.item_kind_id == item_kind_id
            and self._quantity_transition_is_active(item.transition)
        )

    def derived_quantity_states(self) -> tuple[DerivedQuantityState, ...]:
        return tuple(item for item in self._derived_quantity_states.values()
                     if self._quantity_transition_is_active(item.transition))

    def record_spatial_position(
        self,
        proposition_id: PropositionId,
        evidence_id: EvidenceId,
        *,
        frame: str,
        coordinates: tuple[Decimal | int | float | str, ...],
        unit: str,
    ) -> SpatialPosition:
        self._require_supporting_evidence(proposition_id, evidence_id)
        position = SpatialPosition(
            proposition_id,
            evidence_id,
            frame,
            tuple(_finite_decimal(value, "coordinate") for value in coordinates),
            unit,
        )
        key = (proposition_id, evidence_id)
        existing = self._spatial_positions.get(key)
        if existing is not None and existing != position:
            raise ValueError("evidence already has a different spatial position")
        self._spatial_positions[key] = position
        return position

    def spatial_positions_for(
        self, proposition_id: PropositionId
    ) -> tuple[SpatialPosition, ...]:
        self._require_proposition(proposition_id)
        return tuple(
            item
            for (recorded_id, evidence_id), item in self._spatial_positions.items()
            if recorded_id == proposition_id and self.is_evidence_active(evidence_id)
        )

    def spatial_positions(self) -> tuple[SpatialPosition, ...]:
        return tuple(item for item in self._spatial_positions.values() if self.is_evidence_active(item.evidence_id))

    def record_spatial_region(
        self,
        proposition_id: PropositionId,
        evidence_id: EvidenceId,
        *,
        frame: str,
        minimum: tuple[Decimal | int | float | str, ...],
        maximum: tuple[Decimal | int | float | str, ...],
        unit: str,
    ) -> SpatialRegion:
        self._require_supporting_evidence(proposition_id, evidence_id)
        region = SpatialRegion(
            proposition_id,
            evidence_id,
            frame,
            tuple(_finite_decimal(value, "region minimum") for value in minimum),
            tuple(_finite_decimal(value, "region maximum") for value in maximum),
            unit,
        )
        key = (proposition_id, evidence_id)
        existing = self._spatial_regions.get(key)
        if existing is not None and existing != region:
            raise ValueError("evidence already has a different spatial region")
        self._spatial_regions[key] = region
        return region

    def spatial_regions_for(
        self, proposition_id: PropositionId
    ) -> tuple[SpatialRegion, ...]:
        self._require_proposition(proposition_id)
        return tuple(
            item
            for (recorded_id, evidence_id), item in self._spatial_regions.items()
            if recorded_id == proposition_id and self.is_evidence_active(evidence_id)
        )

    def spatial_regions(self) -> tuple[SpatialRegion, ...]:
        return tuple(item for item in self._spatial_regions.values() if self.is_evidence_active(item.evidence_id))

    def _quantity_transition_is_active(self, transition: QuantityTransition) -> bool:
        return (
            (transition.starting_evidence_id is None or self.is_evidence_active(transition.starting_evidence_id))
            and self.is_evidence_active(transition.occurrence_evidence_id)
            and self.is_evidence_active(transition.success_evidence_id)
            and self.is_evidence_active(transition.amount_evidence_id)
        )

    def _require_supporting_evidence(
        self,
        proposition_id: PropositionId,
        evidence_id: EvidenceId,
    ) -> Evidence:
        self._require_proposition(proposition_id)
        evidence = self.get_evidence(evidence_id)
        if evidence is None or evidence.proposition_id != proposition_id:
            raise ValueError("typed data must link to evidence for its proposition")
        if evidence.stance is not EvidenceStance.SUPPORTS:
            raise ValueError("typed data requires supporting evidence")
        if not self.is_evidence_active(evidence_id):
            raise ValueError("typed data requires active supporting evidence")
        return evidence

    def get_evidence(self, evidence_id: EvidenceId) -> Evidence | None:
        return self._evidence.get(evidence_id)

    def evidences(self) -> tuple[Evidence, ...]:
        """Return all source evidence records in insertion order."""
        return tuple(self._evidence.values())

    def evidence_for(self, proposition_id: PropositionId) -> tuple[Evidence, ...]:
        """Return all historical evidence records, including inactive records."""
        self._require_proposition(proposition_id)
        return tuple(item for item in self._evidence.values() if item.proposition_id == proposition_id)

    def is_evidence_active(self, evidence_id: EvidenceId) -> bool:
        """Whether a registered evidence record remains active."""
        return (
            evidence_id in self._evidence
            and evidence_id not in self._lifecycle_by_evidence
        )

    def active_evidence_for(
        self, proposition_id: PropositionId
    ) -> tuple[Evidence, ...]:
        """Return evidence not retracted or superseded."""
        return tuple(
            item for item in self.evidence_for(proposition_id)
            if self.is_evidence_active(item.id)
        )

    def evidence_lifecycle_events(self) -> tuple[EvidenceLifecycleEvent, ...]:
        return tuple(self._evidence_lifecycle.values())

    def evidence_lifecycle_for(
        self, evidence_id: EvidenceId
    ) -> tuple[EvidenceLifecycleEvent, ...]:
        if evidence_id not in self._evidence:
            raise KeyError(f"unknown evidence ID: {evidence_id}")
        event_id = self._lifecycle_by_evidence.get(evidence_id)
        return () if event_id is None else (self._evidence_lifecycle[event_id],)

    def retract_evidence(
        self,
        evidence_id: EvidenceId,
        *,
        actor: str,
        reason: str,
    ) -> EvidenceLifecycleEvent:
        """Record a retraction without deleting or editing the evidence."""
        return self._record_evidence_lifecycle(
            evidence_id,
            EvidenceLifecycleAction.RETRACTED,
            actor=actor,
            reason=reason,
        )

    def _record_evidence_lifecycle(
        self,
        evidence_id: EvidenceId,
        action: EvidenceLifecycleAction,
        *,
        actor: str,
        reason: str,
        replacement_evidence_id: EvidenceId | None = None,
    ) -> EvidenceLifecycleEvent:
        if evidence_id not in self._evidence:
            raise KeyError(f"unknown evidence ID: {evidence_id}")
        if evidence_id in self._lifecycle_by_evidence:
            raise ValueError("evidence already has a terminal lifecycle event")
        event = EvidenceLifecycleEvent(
            _new_id(),
            evidence_id,
            action,
            actor,
            reason,
            replacement_evidence_id,
        )
        self._evidence_lifecycle[event.id] = event
        self._lifecycle_by_evidence[evidence_id] = event.id
        return event

    def correct_evidence(
        self,
        evidence_id: EvidenceId,
        *,
        stance: EvidenceStance,
        source: str,
        confidence: float,
        actor: str,
        reason: str,
        content: str | None = None,
        origin: EvidenceOrigin | None = None,
        source_id: EvidenceSourceId | None = None,
        underlying_origin_id: EvidenceOriginId | None = None,
    ) -> Evidence:
        """Create a replacement and supersede the original as one operation.

        Provenance identity is carried forward by default. Callers may provide
        replacement source/origin identities when the correction changes them.
        """
        original = self._evidence.get(evidence_id)
        if original is None:
            raise KeyError(f"unknown evidence ID: {evidence_id}")
        if evidence_id in self._lifecycle_by_evidence:
            raise ValueError("only active evidence can be corrected")
        replacement_source_id = (
            original.source_id if source_id is None else source_id
        )
        replacement_origin_id = (
            original.underlying_origin_id
            if underlying_origin_id is None
            else underlying_origin_id
        )
        if (
            replacement_source_id is not None
            and replacement_source_id not in self._evidence_sources
        ):
            raise ValueError(f"unknown evidence source ID: {replacement_source_id}")
        if (
            replacement_origin_id is not None
            and replacement_origin_id not in self._evidence_origins
        ):
            raise ValueError(
                f"unknown underlying evidence origin ID: {replacement_origin_id}"
            )
        replacement = Evidence(
            EvidenceId(_new_id()),
            original.proposition_id,
            stance,
            source,
            confidence,
            content,
            original.origin if origin is None else origin,
            replacement_source_id,
            replacement_origin_id,
        )
        event = EvidenceLifecycleEvent(
            _new_id(),
            evidence_id,
            EvidenceLifecycleAction.SUPERSEDED,
            actor,
            reason,
            replacement.id,
        )
        # No registry changes occur until both immutable records validate.
        self._evidence[replacement.id] = replacement
        self._evidence_lifecycle[event.id] = event
        self._lifecycle_by_evidence[evidence_id] = event.id
        return replacement

    def create_derivation(
        self,
        conclusion: PropositionId,
        rule: str,
        premises: tuple[PropositionId, ...],
        *,
        confidence: float | None = None,
        engine_managed: bool = False,
        engine_owner_id: str | None = None,
    ) -> Derivation:
        self._require_proposition(conclusion)
        for premise_id in premises:
            self._require_proposition(premise_id)
        derivation = Derivation(
            DerivationId(_new_id()),
            conclusion,
            rule,
            premises,
            confidence,
            engine_managed,
            engine_owner_id,
        )
        self._derivations[derivation.id] = derivation
        return derivation

    def get_derivation(self, derivation_id: DerivationId) -> Derivation | None:
        return self._derivations.get(derivation_id)

    def derivations_for(self, proposition_id: PropositionId) -> tuple[Derivation, ...]:
        self._require_proposition(proposition_id)
        return tuple(
            item for item in self._derivations.values()
            if item.conclusion == proposition_id
        )

    def remove_rule_engine_derivations(
        self,
        rule_names: tuple[str, ...] = (),
        *,
        context_scope: tuple[str | None, ...] | None = None,
        engine_owner_id: str | None = None,
    ) -> tuple[Derivation, ...]:
        """Remove engine-managed outputs, optionally limited to one engine owner.

        A run rebuilds the selected owner's outputs from the supplied rule set,
        so cleanup removes all of that owner's derivations in the selected
        context. Rule names are retained as an API-compatibility argument, but
        are not an ownership boundary: filtering by the newly supplied names
        would leave stale outputs from omitted rules behind. When an owner is
        supplied, other engines' and legacy ownerless derivations are preserved.
        """
        del rule_names
        removed = tuple(
            item
            for item in self._derivations.values()
            if item.engine_managed
            and (
                engine_owner_id is None
                or item.engine_owner_id == engine_owner_id
            )
            and (
                context_scope is None
                or self._propositions[item.conclusion].context in context_scope
            )
        )
        for derivation in removed:
            del self._derivations[derivation.id]
        return removed

    def create_event(
        self,
        action: str,
        roles: tuple[Argument, ...],
    ) -> Event:
        for role in roles:
            self._require_referent(role.referent)
        event = Event(EventId(_new_id()), action, roles)
        self._events[event.id] = event
        return event

    def get_event(self, event_id: EventId) -> Event | None:
        return self._events.get(event_id)

    def events(self) -> tuple[Event, ...]:
        return tuple(self._events.values())

    def status_review_for(self, proposition_id: PropositionId) -> StatusSupportReview:
        """Report support degradation without automatically changing knowledge status.

        Established status remains an explicit user adjudication. If its current
        evidence assessment is no longer SUPPORTED, this method flags the status
        for review but does not demote, contradict, or otherwise rewrite it.
        """
        status = self.status_for(proposition_id)
        assessment = self.assessment_for(proposition_id)
        if status is not KnowledgeStatus.ESTABLISHED:
            return StatusSupportReview(status, assessment, False, None)
        if assessment is PropositionAssessment.SUPPORTED:
            return StatusSupportReview(status, assessment, False, None)

        reasons = {
            PropositionAssessment.UNKNOWN: (
                "The established proposition no longer has active supporting evidence."
            ),
            PropositionAssessment.CHALLENGED: (
                "Active evidence challenges the established proposition."
            ),
            PropositionAssessment.CONFLICTING: (
                "Active evidence is conflicting with the established proposition."
            ),
            PropositionAssessment.INFERRED: (
                "Current support is derivational rather than direct; premise support "
                "has not been reassessed by this review."
            ),
        }
        return StatusSupportReview(
            status=status,
            assessment=assessment,
            requires_review=True,
            reason=reasons[assessment],
        )

    def assessment_for(self, proposition_id: PropositionId) -> PropositionAssessment:
        """Return a confidence-weighted evidence view without changing the claim."""
        self._require_proposition(proposition_id)
        balance = self.epistemic_evidence_balance_for(proposition_id)
        raw_balance = self.evidence_balance_for(proposition_id)

        # Supporting evidence needs provenance-backed corroboration before
        # multiple records add epistemic weight. Challenges are treated
        # differently: their accumulated volume is a review-pressure signal,
        # not proof and never an automatic status transition. This preserves
        # the established-knowledge rule that substantial counterevidence
        # changes the assessment while leaving adjudication to the user.
        challenge_pressure = raw_balance.challenging_weight
        raw_support_volume = raw_balance.direct_support_weight
        has_derivation = balance.derivation_weight > 0

        # Equal raw volumes on both sides are explicitly conflicting even
        # when provenance is unresolved. This is a balanced-dispute signal,
        # not a claim that either side is independently corroborated.
        if raw_support_volume > 0 and raw_support_volume == challenge_pressure:
            return PropositionAssessment.CONFLICTING

        if balance.supporting_weight > 0 and challenge_pressure > 0:
            if balance.supporting_weight == challenge_pressure:
                return PropositionAssessment.CONFLICTING
            if balance.supporting_weight > challenge_pressure:
                return (
                    PropositionAssessment.SUPPORTED
                    if balance.direct_support_weight > 0
                    else PropositionAssessment.INFERRED
                )
            return PropositionAssessment.CHALLENGED
        if balance.direct_support_weight > 0:
            return PropositionAssessment.SUPPORTED
        if challenge_pressure > 0:
            return PropositionAssessment.CHALLENGED
        if has_derivation:
            return PropositionAssessment.INFERRED
        return PropositionAssessment.UNKNOWN

    def epistemic_evidence_balance_for(
        self, proposition_id: PropositionId
    ) -> EvidenceBalance:
        """Return provenance-adjusted evidence weight for epistemic assessment.

        Raw submission totals remain available through evidence_balance_for().
        Here, records in a known-dependent group contribute only their strongest
        confidence. Different groups add only when every cross-pair is explicitly
        supported as independent. Unknown, conflicting, or possible-duplicate
        provenance blocks additive corroboration and falls back to the strongest
        single record for that stance.
        """
        from eru.knowledge.core.evidence_independence import EvidenceIndependenceAssessor

        profile = EvidenceIndependenceAssessor(self).assess_support_profile(proposition_id)
        direct_support = profile.supporting.provenance_adjusted_weight
        challenge = profile.challenging.provenance_adjusted_weight
        derivation_weights = [
            Decimal("0.5")
            if item.confidence is None
            else Decimal(str(item.confidence))
            for item in self.derivations_for(proposition_id)
        ]
        derivation = max(derivation_weights, default=Decimal(0))
        return EvidenceBalance(
            direct_support,
            direct_support + derivation,
            challenge,
            derivation,
        )

    def evidence_balance_for(self, proposition_id: PropositionId) -> EvidenceBalance:
        """Sum source confidence by stance; count the strongest proof once.

        A derivation with explicit confidence uses that value. A defeasible
        derivation without a confidence declaration contributes a neutral 0.5.
        """
        self._require_proposition(proposition_id)
        evidence = self.active_evidence_for(proposition_id)
        direct_support = sum(
            (
                Decimal(str(item.confidence))
                for item in evidence
                if item.stance is EvidenceStance.SUPPORTS
            ),
            Decimal(0),
        )
        challenge = sum(
            (
                Decimal(str(item.confidence))
                for item in evidence
                if item.stance is EvidenceStance.CHALLENGES
            ),
            Decimal(0),
        )
        derivation_weights = [
            Decimal("0.5")
            if item.confidence is None
            else Decimal(str(item.confidence))
            for item in self.derivations_for(proposition_id)
        ]
        derivation = max(derivation_weights, default=Decimal(0))
        return EvidenceBalance(
            direct_support,
            direct_support + derivation,
            challenge,
            derivation,
        )

    def add_claim(self, claim: SemanticClaim) -> SemanticClaim:
        """Translate the old triple-shaped API into canonical records."""
        subject = self._require_concept(claim.subject)
        obj = self._require_concept(claim.object)
        proposition = self.create_proposition(
            claim.relation,
            (
                Argument("SUBJECT", subject.id),
                Argument("OBJECT", obj.id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.UNRESOLVED,
            quantification=Quantification.UNRESOLVED,
        )
        if claim.status is ClaimStatus.DIRECT:
            for text in claim.evidence:
                self.create_evidence(
                    proposition.id,
                    EvidenceStance.SUPPORTS,
                    claim.source,
                    claim.confidence,
                    content=text,
                )
        else:
            premise_ids: list[PropositionId] = []
            for premise in claim.premises:
                premise_subject = self._require_concept(premise.subject)
                premise_object = self._require_concept(premise.object)
                premise_proposition = self.create_proposition(
                    premise.relation,
                    (
                        Argument("SUBJECT", premise_subject.id),
                        Argument("OBJECT", premise_object.id),
                    ),
                    polarity=Polarity.POSITIVE,
                    scope=Scope.UNRESOLVED,
                    quantification=Quantification.UNRESOLVED,
                )
                premise_ids.append(premise_proposition.id)
            self.create_derivation(
                proposition.id,
                claim.derivation or claim.source,
                tuple(premise_ids),
                confidence=claim.confidence,
            )
        return claim

    def claims(self) -> tuple[SemanticClaim, ...]:
        """Compatibility view over canonical propositions and support records."""
        result: list[SemanticClaim] = []
        for proposition in self.propositions():
            subject = self._argument_referent(proposition, "SUBJECT")
            obj = self._argument_referent(proposition, "OBJECT")
            if subject is None or obj is None:
                continue
            direct_evidence = tuple(
                item for item in self.active_evidence_for(proposition.id)
                if item.stance is EvidenceStance.SUPPORTS
            )
            if direct_evidence:
                result.append(SemanticClaim(
                    subject,
                    proposition.predicate,
                    obj,
                    ClaimStatus.DIRECT,
                    max(item.confidence for item in direct_evidence),
                    direct_evidence[0].source,
                    tuple(item.content or item.source for item in direct_evidence),
                ))
            for derivation in self.derivations_for(proposition.id):
                premises: list[ClaimPremise] = []
                for premise_id in derivation.premises:
                    premise_proposition = self._require_proposition(premise_id)
                    premise_subject = self._argument_referent(premise_proposition, "SUBJECT")
                    premise_object = self._argument_referent(premise_proposition, "OBJECT")
                    if premise_subject is not None and premise_object is not None:
                        premises.append(ClaimPremise(
                            premise_subject,
                            premise_proposition.predicate,
                            premise_object,
                        ))
                if premises:
                    result.append(SemanticClaim(
                        subject,
                        proposition.predicate,
                        obj,
                        ClaimStatus.INFERRED,
                        (
                            derivation.confidence
                            if derivation.confidence is not None
                            else 0.0
                        ),
                        "legacy_compatibility",
                        premises=tuple(premises),
                        derivation=derivation.rule,
                    ))
        return tuple(result)

    def _argument_referent(
        self,
        proposition: Proposition,
        role: str,
    ) -> ConceptId | None:
        argument = next(
            (item for item in proposition.arguments if item.role == role),
            None,
        )
        if argument is None or argument.referent not in self._concepts:
            return None
        return ConceptId(str(argument.referent))

    def _require_concept(self, concept_id: ConceptId) -> Concept:
        concept = self.get_concept(concept_id)
        if concept is None:
            raise KeyError(f"unknown concept ID: {concept_id}")
        return concept

    def _require_proposition(self, proposition_id: PropositionId) -> Proposition:
        proposition = self.get_proposition(proposition_id)
        if proposition is None:
            raise KeyError(f"unknown proposition ID: {proposition_id}")
        return proposition

    def _require_referent(self, referent: ReferentId) -> None:
        referent_id = str(referent)
        if (
            referent_id not in self._concepts
            and referent_id not in self._events
            and referent_id not in self._propositions
        ):
            raise KeyError(f"unknown semantic referent ID: {referent_id}")
