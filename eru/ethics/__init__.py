"""Ethical principles, deliberation, bias review, and persona configuration."""

# Load the knowledge package before CBitInput is imported by the principle model.
import eru.knowledge as _knowledge_bootstrap  # noqa: F401

from eru.ethics.principles import (
    MoralPrinciple, MoralPrincipleRegistry, PrincipleActor, PrincipleStatus,
    PrincipleChallenge, PrincipleChallengeStatus,
    foundational_moral_proposals_v1, load_foundational_moral_proposals,
)
from eru.ethics.deliberation import (
    ActionOption, Consequence, DeliberationCase, DeliberationEngine,
    DeliberationReport, ImpactDirection, OptionReview, PossibleOutcome,
    PrincipleConflict, PrincipleEffect, PrincipleImpact,
    possibilities_from_scenario_run,
)
from eru.ethics.decision_integration import (
    EthicalDecisionCoordinator,
    EthicalDecisionResult,
    EthicalDecisionStatus,
)
from eru.ethics.bias_audit import (
    BiasAuditReport, BiasAuditRequest, BiasAuditor, BiasFinding, BiasFindingKind,
    BiasSource,
)
from eru.ethics.persona import (
    CoreIdentity, InteractionStyle, PersonaState, RoleSimulation,
)

__all__ = [
    "MoralPrinciple", "MoralPrincipleRegistry", "PrincipleActor", "PrincipleStatus",
    "PrincipleChallenge", "PrincipleChallengeStatus",
    "foundational_moral_proposals_v1", "load_foundational_moral_proposals",
    "ActionOption", "Consequence", "DeliberationCase", "DeliberationEngine",
    "DeliberationReport", "ImpactDirection", "OptionReview", "PossibleOutcome",
    "PrincipleConflict", "PrincipleEffect", "PrincipleImpact",
    "possibilities_from_scenario_run",
    "EthicalDecisionCoordinator", "EthicalDecisionResult", "EthicalDecisionStatus",
    "BiasAuditReport", "BiasAuditRequest", "BiasAuditor", "BiasFinding",
    "BiasFindingKind", "BiasSource",
    "CoreIdentity", "InteractionStyle", "PersonaState", "RoleSimulation",
]
