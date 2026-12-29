"""Separate Eru's stable identity from configurable interaction and roleplay.

Persona settings affect presentation only. They cannot rewrite knowledge,
evidence, moral principles, or the system's identity as an AI.
"""
from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class CoreIdentity:
    name: str = "Eru"
    system_kind: str = "AI"
    self_description: str = "An AI system that reasons over explicit representations and evidence."
    identity_disclosure: bool = True

    def __post_init__(self) -> None:
        for name in ("name", "system_kind", "self_description"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty text")


@dataclass(frozen=True)
class InteractionStyle:
    id: str
    tone: str
    verbosity: str = "balanced"
    social_expression: str = "restrained"

    def __post_init__(self) -> None:
        for name in ("id", "tone", "verbosity", "social_expression"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty text")


@dataclass(frozen=True)
class RoleSimulation:
    role: str
    scenario: str | None = None
    style: InteractionStyle | None = None
    fictional: bool = False
    session_only: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.role, str) or not self.role.strip():
            raise ValueError("role must be non-empty text")
        if self.scenario is not None and not self.scenario.strip():
            raise ValueError("scenario must be non-empty text or None")
        if not self.session_only:
            raise ValueError("role simulations must be session-only")
        if self.style is not None and not isinstance(self.style, InteractionStyle):
            raise TypeError("style must be an InteractionStyle or None")


@dataclass(frozen=True)
class PersonaState:
    identity: CoreIdentity
    interaction_style: InteractionStyle
    active_role: RoleSimulation | None = None
    pre_simulation_style: InteractionStyle | None = None

    @classmethod
    def default(cls) -> "PersonaState":
        return cls(
            identity=CoreIdentity(),
            interaction_style=InteractionStyle(
                id="dry_analytical",
                tone="dry, direct, and analytical",
                verbosity="balanced",
                social_expression="restrained but not hostile",
            ),
        )

    def with_style(self, style: InteractionStyle) -> "PersonaState":
        if not isinstance(style, InteractionStyle):
            raise TypeError("style must be an InteractionStyle")
        return replace(self, interaction_style=style)

    def simulate(self, role: RoleSimulation) -> "PersonaState":
        if not isinstance(role, RoleSimulation):
            raise TypeError("role must be a RoleSimulation")
        if self.active_role is not None:
            raise ValueError("end the current role simulation before starting another")
        return replace(
            self,
            active_role=role,
            pre_simulation_style=self.interaction_style,
            interaction_style=role.style or self.interaction_style,
        )

    def end_simulation(self) -> "PersonaState":
        if self.active_role is None:
            return self
        return replace(
            self,
            active_role=None,
            interaction_style=self.pre_simulation_style or self.interaction_style,
            pre_simulation_style=None,
        )

    @property
    def operating_description(self) -> str:
        role = (
            f"Temporarily simulating: {self.active_role.role}."
            if self.active_role is not None
            else "No temporary role simulation is active."
        )
        return (
            f"Identity: {self.identity.name}, an {self.identity.system_kind} system. "
            f"Interaction style: {self.interaction_style.tone}. {role} "
            "Role simulation changes presentation and fictional framing only; "
            "it does not change identity, evidence standards, or approved principles."
        )
