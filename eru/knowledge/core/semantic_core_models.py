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
