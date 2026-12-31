"""Environment-independent agency contracts and proposal-only action gate.

This module does not execute actions or connect to an environment. Adapters
must implement execution separately and report observed outcomes.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class EnvironmentScope(str, Enum):
    UNKNOWN = "UNKNOWN"
    GAME = "GAME"
    REAL_WORLD = "REAL_WORLD"


class GoalOrigin(str, Enum):
    USER_ASSIGNED = "USER_ASSIGNED"
    SELF_PROPOSED = "SELF_PROPOSED"
    ENVIRONMENTAL = "ENVIRONMENTAL"


class GoalStatus(str, Enum):
    PROPOSED = "PROPOSED"
    ACTIVE = "ACTIVE"
    PAUSED = "PAUSED"
    COMPLETED = "COMPLETED"
    REJECTED = "REJECTED"
    RETIRED = "RETIRED"


class ProposalStatus(str, Enum):
    APPROVED_FOR_ADAPTER = "APPROVED_FOR_ADAPTER"
    BLOCKED = "BLOCKED"


class AffectDimension(str, Enum):
    CURIOSITY = "CURIOSITY"
    CAUTION = "CAUTION"
    FRUSTRATION = "FRUSTRATION"
    PROGRESS_SATISFACTION = "PROGRESS_SATISFACTION"
    SIGNIFICANCE = "SIGNIFICANCE"


@dataclass(frozen=True)
class GoalRecord:
    """A durable-goal candidate; creation does not authorize execution."""

    goal_id: str
    cbit: str
    origin: GoalOrigin
    status: GoalStatus = GoalStatus.PROPOSED
    priority: float = 0.5
    source_event_id: str | None = None
    review_event_id: str | None = None

    def __post_init__(self) -> None:
        for name in ("goal_id", "cbit"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty")
        if not isinstance(self.origin, GoalOrigin):
            raise TypeError("origin must be a GoalOrigin")
        if not isinstance(self.status, GoalStatus):
            raise TypeError("status must be a GoalStatus")
        if isinstance(self.priority, bool) or not isinstance(self.priority, (int, float)):
            raise TypeError("priority must be numeric")
        if not 0.0 <= float(self.priority) <= 1.0:
            raise ValueError("priority must be between 0 and 1")
        if (
            self.origin is GoalOrigin.SELF_PROPOSED
            and self.status is not GoalStatus.PROPOSED
            and self.review_event_id is None
        ):
            raise ValueError("changing a self-proposed goal requires a review event ID")
        for name in ("source_event_id", "review_event_id"):
            value = getattr(self, name)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValueError(f"{name} must be non-empty text or None")
        if self.status is GoalStatus.ACTIVE and self.review_event_id is None:
            raise ValueError("activating a goal requires a review event ID")


@dataclass(frozen=True)
class AffectState:
    """Bounded functional control variables, not claims of subjective feeling."""

    curiosity: float = 0.0
    caution: float = 0.0
    frustration: float = 0.0
    progress_satisfaction: float = 0.0
    significance: float = 0.0

    def __post_init__(self) -> None:
        for name in AffectDimension:
            value = getattr(self, name.value.lower())
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError(f"{name.value.lower()} must be numeric")
            if not 0.0 <= float(value) <= 1.0:
                raise ValueError(f"{name.value.lower()} must be between 0 and 1")

    def apply(self, signal: "AffectSignal") -> "AffectState":
        """Apply one sourced, bounded update; no signal can alter evidence."""
        if not isinstance(signal, AffectSignal):
            raise TypeError("signal must be an AffectSignal")
        field = signal.dimension.value.lower()
        updated = min(1.0, max(0.0, getattr(self, field) + signal.delta))
        values = {
            "curiosity": self.curiosity,
            "caution": self.caution,
            "frustration": self.frustration,
            "progress_satisfaction": self.progress_satisfaction,
            "significance": self.significance,
        }
        values[field] = updated
        return AffectState(**values)


@dataclass(frozen=True)
class AffectSignal:
    dimension: AffectDimension
    delta: float
    source_event_id: str
    rationale: str

    def __post_init__(self) -> None:
        if not isinstance(self.dimension, AffectDimension):
            raise TypeError("dimension must be an AffectDimension")
        if isinstance(self.delta, bool) or not isinstance(self.delta, (int, float)):
            raise TypeError("delta must be numeric")
        if not -1.0 <= float(self.delta) <= 1.0:
            raise ValueError("delta must be between -1 and 1")
        for name in ("source_event_id", "rationale"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty")


@dataclass(frozen=True)
class CapabilitySpec:
    """An adapter-advertised primitive capability, not an executable function."""

    capability_id: str
    environment: EnvironmentScope
    version: str
    required_observations: tuple[str, ...] = ()
    reversible: bool = True
    risk_class: int = 0

    def __post_init__(self) -> None:
        for name in ("capability_id", "version"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty")
        if not isinstance(self.environment, EnvironmentScope):
            raise TypeError("environment must be an EnvironmentScope")
        if not isinstance(self.reversible, bool):
            raise TypeError("reversible must be bool")
        if isinstance(self.risk_class, bool) or not isinstance(self.risk_class, int):
            raise TypeError("risk_class must be an integer")
        if not 0 <= self.risk_class <= 5:
            raise ValueError("risk_class must be between 0 and 5")
        observations = tuple(self.required_observations)
        if any(not isinstance(item, str) or not item.strip() for item in observations):
            raise ValueError("required observations must be non-empty strings")
        if len(observations) != len(set(observations)):
            raise ValueError("required observations must be unique")
        object.__setattr__(self, "required_observations", observations)


@dataclass(frozen=True)
class ActionSpec:
    """One concrete operation composed from an adapter capability."""

    action_id: str
    capability_id: str
    environment: EnvironmentScope

    def __post_init__(self) -> None:
        for name in ("action_id", "capability_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty")
        if not isinstance(self.environment, EnvironmentScope):
            raise TypeError("environment must be an EnvironmentScope")


@dataclass(frozen=True)
class CommandSpec:
    """A task-level operation composed from ordered primitive action IDs."""

    command_id: str
    environment: EnvironmentScope
    action_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.command_id, str) or not self.command_id.strip():
            raise ValueError("command_id must be non-empty")
        if not isinstance(self.environment, EnvironmentScope):
            raise TypeError("environment must be an EnvironmentScope")
        actions = tuple(self.action_ids)
        if not actions or any(not isinstance(item, str) or not item.strip() for item in actions):
            raise ValueError("a command requires non-empty action IDs")
        object.__setattr__(self, "action_ids", actions)


class ActionRegistry:
    """Explicit catalog of concrete action definitions."""

    def __init__(self, actions: tuple[ActionSpec, ...] = ()) -> None:
        self._actions: dict[str, ActionSpec] = {}
        for action in actions:
            self.register(action)

    def register(self, action: ActionSpec) -> None:
        if not isinstance(action, ActionSpec):
            raise TypeError("action must be an ActionSpec")
        if action.action_id in self._actions:
            raise ValueError(f"duplicate action: {action.action_id}")
        self._actions[action.action_id] = action

    def get(self, action_id: str) -> ActionSpec:
        try:
            return self._actions[action_id]
        except KeyError as error:
            raise KeyError(f"unknown action: {action_id}") from error


class CommandRegistry:
    """Catalog of task-level commands; commands do not execute themselves."""

    def __init__(self, commands: tuple[CommandSpec, ...] = ()) -> None:
        self._commands: dict[str, CommandSpec] = {}
        for command in commands:
            self.register(command)

    def register(self, command: CommandSpec) -> None:
        if not isinstance(command, CommandSpec):
            raise TypeError("command must be a CommandSpec")
        if command.command_id in self._commands:
            raise ValueError(f"duplicate command: {command.command_id}")
        self._commands[command.command_id] = command

    def get(self, command_id: str) -> CommandSpec:
        try:
            return self._commands[command_id]
        except KeyError as error:
            raise KeyError(f"unknown command: {command_id}") from error


class CommandReviewStatus(str, Enum):
    READY_FOR_ACTION_REVIEW = "READY_FOR_ACTION_REVIEW"
    BLOCKED = "BLOCKED"


@dataclass(frozen=True)
class CommandReview:
    status: CommandReviewStatus
    action_ids: tuple[str, ...]
    blockers: tuple[str, ...]


@dataclass(frozen=True)
class CommandProposal:
    command_id: str
    environment: EnvironmentScope
    authorized: bool

    def __post_init__(self) -> None:
        if not isinstance(self.command_id, str) or not self.command_id.strip():
            raise ValueError("command_id must be non-empty")
        if not isinstance(self.environment, EnvironmentScope):
            raise TypeError("environment must be an EnvironmentScope")
        if not isinstance(self.authorized, bool):
            raise TypeError("authorized must be bool")


class CommandCoordinator:
    """Validate command decomposition before each primitive action is reviewed."""

    def review(
        self,
        proposal: CommandProposal,
        commands: CommandRegistry,
        actions: ActionRegistry,
        capabilities: "CapabilityRegistry",
        policy: "AgencyPolicy",
        *,
        emergency_stop: bool = False,
    ) -> CommandReview:
        if not isinstance(proposal, CommandProposal):
            raise TypeError("proposal must be a CommandProposal")
        if not isinstance(commands, CommandRegistry) or not isinstance(actions, ActionRegistry):
            raise TypeError("commands and actions must be their registry types")
        if not isinstance(capabilities, CapabilityRegistry) or not isinstance(policy, AgencyPolicy):
            raise TypeError("capabilities and policy must be their declared types")
        if not isinstance(emergency_stop, bool):
            raise TypeError("emergency_stop must be bool")
        blockers: list[str] = []
        if emergency_stop:
            blockers.append("Emergency stop is active.")
        try:
            command = commands.get(proposal.command_id)
        except KeyError:
            return CommandReview(
                CommandReviewStatus.BLOCKED, (),
                (f"Command is not registered: {proposal.command_id}.",),
            )
        if proposal.environment is not policy.environment or command.environment is not policy.environment:
            blockers.append("Command environment does not match the active policy.")
        if not proposal.authorized:
            blockers.append("Explicit command authorization is missing.")
        resolved_actions: list[str] = []
        for action_id in command.action_ids:
            try:
                action = actions.get(action_id)
            except KeyError:
                blockers.append(f"Command requires an unknown action: {action_id}.")
                continue
            if action.environment is not command.environment:
                blockers.append(f"Action has the wrong environment scope: {action_id}.")
                continue
            try:
                capability = capabilities.get(action.capability_id)
            except KeyError:
                blockers.append(
                    f"Action capability is unavailable: {action.capability_id}."
                )
                continue
            if capability.environment is not command.environment:
                blockers.append(
                    f"Action capability has the wrong environment scope: {action.capability_id}."
                )
                continue
            if capability.risk_class > policy.max_risk_class:
                blockers.append(
                    f"Action capability exceeds the active risk policy: {action.capability_id}."
                )
                continue
            if not capability.reversible and not policy.allow_irreversible:
                blockers.append(
                    f"Action capability is irreversible under this policy: {action.capability_id}."
                )
                continue
            resolved_actions.append(action_id)
        status = (
            CommandReviewStatus.BLOCKED if blockers
            else CommandReviewStatus.READY_FOR_ACTION_REVIEW
        )
        return CommandReview(status, tuple(resolved_actions) if not blockers else (), tuple(blockers))


class CapabilityRegistry:
    """Explicit allowlist of capabilities advertised by one environment adapter."""

    def __init__(self, capabilities: tuple[CapabilitySpec, ...] = ()) -> None:
        self._capabilities: dict[str, CapabilitySpec] = {}
        for capability in capabilities:
            self.register(capability)

    def register(self, capability: CapabilitySpec) -> None:
        if not isinstance(capability, CapabilitySpec):
            raise TypeError("capability must be a CapabilitySpec")
        if capability.capability_id in self._capabilities:
            raise ValueError(f"duplicate capability: {capability.capability_id}")
        self._capabilities[capability.capability_id] = capability

    def get(self, capability_id: str) -> CapabilitySpec:
        try:
            return self._capabilities[capability_id]
        except KeyError as error:
            raise KeyError(f"unavailable capability: {capability_id}") from error

    def all(self) -> tuple[CapabilitySpec, ...]:
        return tuple(self._capabilities[key] for key in sorted(self._capabilities))


@dataclass(frozen=True)
class ActionProposal:
    """A proposed adapter action with explicit context and observation freshness."""

    action_id: str
    environment: EnvironmentScope
    required_capabilities: tuple[str, ...]
    observation_sequence: int
    current_sequence: int
    available_observations: tuple[str, ...]
    preconditions_met: bool
    authorized: bool
    risk_class: int
    reversible: bool

    def __post_init__(self) -> None:
        if not isinstance(self.action_id, str) or not self.action_id.strip():
            raise ValueError("action_id must be non-empty")
        if not isinstance(self.environment, EnvironmentScope):
            raise TypeError("environment must be an EnvironmentScope")
        required = tuple(self.required_capabilities)
        if not required or any(not isinstance(item, str) or not item.strip() for item in required):
            raise ValueError("required_capabilities must contain non-empty IDs")
        if len(required) != len(set(required)):
            raise ValueError("required_capabilities must be unique")
        object.__setattr__(self, "required_capabilities", required)
        for name in ("observation_sequence", "current_sequence", "risk_class"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{name} must be an integer")
        if self.observation_sequence < 0 or self.current_sequence < 0:
            raise ValueError("observation sequences must be non-negative")
        if self.observation_sequence > self.current_sequence:
            raise ValueError("observation sequence cannot be in the future")
        observations = tuple(self.available_observations)
        if any(not isinstance(item, str) or not item.strip() for item in observations):
            raise ValueError("available observations must be non-empty strings")
        if len(observations) != len(set(observations)):
            raise ValueError("available observations must be unique")
        object.__setattr__(self, "available_observations", observations)
        if not 0 <= self.risk_class <= 5:
            raise ValueError("risk_class must be between 0 and 5")
        if not isinstance(self.preconditions_met, bool) or not isinstance(self.authorized, bool):
            raise TypeError("preconditions_met and authorized must be bool")
        if not isinstance(self.reversible, bool):
            raise TypeError("reversible must be bool")


@dataclass(frozen=True)
class AgencyPolicy:
    """Context-scoped proposal policy; never grants execution by itself."""

    environment: EnvironmentScope
    max_observation_lag: int = 0
    max_risk_class: int = 1
    allow_irreversible: bool = False
    require_authorization: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.environment, EnvironmentScope) or self.environment is EnvironmentScope.UNKNOWN:
            raise ValueError("policy requires a known environment scope")
        if isinstance(self.max_observation_lag, bool) or not isinstance(self.max_observation_lag, int):
            raise TypeError("max_observation_lag must be an integer")
        if self.max_observation_lag < 0:
            raise ValueError("max_observation_lag must be non-negative")
        if isinstance(self.max_risk_class, bool) or not isinstance(self.max_risk_class, int):
            raise TypeError("max_risk_class must be an integer")
        if not 0 <= self.max_risk_class <= 5:
            raise ValueError("max_risk_class must be between 0 and 5")
        if not isinstance(self.allow_irreversible, bool) or not isinstance(self.require_authorization, bool):
            raise TypeError("allow_irreversible and require_authorization must be bool")


@dataclass(frozen=True)
class ActionReview:
    status: ProposalStatus
    blockers: tuple[str, ...]
    validated_capabilities: tuple[str, ...]

    @property
    def may_submit_to_adapter(self) -> bool:
        return self.status is ProposalStatus.APPROVED_FOR_ADAPTER


class AgencyCoordinator:
    """Review action proposals. This class deliberately has no execution method."""

    def review(
        self,
        proposal: ActionProposal,
        capabilities: CapabilityRegistry,
        policy: AgencyPolicy,
        *,
        emergency_stop: bool = False,
    ) -> ActionReview:
        if not isinstance(proposal, ActionProposal):
            raise TypeError("proposal must be an ActionProposal")
        if not isinstance(capabilities, CapabilityRegistry):
            raise TypeError("capabilities must be a CapabilityRegistry")
        if not isinstance(policy, AgencyPolicy):
            raise TypeError("policy must be an AgencyPolicy")
        if not isinstance(emergency_stop, bool):
            raise TypeError("emergency_stop must be bool")

        blockers: list[str] = []
        approved: list[str] = []
        if emergency_stop:
            blockers.append("Emergency stop is active.")
        if proposal.environment is EnvironmentScope.UNKNOWN:
            blockers.append("Proposal environment is unknown.")
        if proposal.environment is not policy.environment:
            blockers.append("Proposal environment does not match the policy scope.")
        if proposal.current_sequence - proposal.observation_sequence > policy.max_observation_lag:
            blockers.append("Observation is stale under the active policy.")
        if not proposal.preconditions_met:
            blockers.append("One or more action preconditions are not established.")
        if policy.require_authorization and not proposal.authorized:
            blockers.append("Explicit action authorization is missing.")
        if proposal.risk_class > policy.max_risk_class:
            blockers.append("Action risk class exceeds the active policy.")
        if not proposal.reversible and not policy.allow_irreversible:
            blockers.append("Irreversible action is not permitted by the active policy.")

        for capability_id in proposal.required_capabilities:
            try:
                capability = capabilities.get(capability_id)
            except KeyError:
                blockers.append(f"Required capability is unavailable: {capability_id}.")
                continue
            if capability.environment is not proposal.environment:
                blockers.append(f"Capability has the wrong environment scope: {capability_id}.")
                continue
            missing_observations = set(capability.required_observations) - set(proposal.available_observations)
            if missing_observations:
                blockers.append(
                    f"Required observations are missing for {capability_id}: "
                    + ", ".join(sorted(missing_observations)) + "."
                )
            if capability.risk_class > proposal.risk_class:
                blockers.append(f"Proposal understates capability risk: {capability_id}.")
            if not capability.reversible and proposal.reversible:
                blockers.append(f"Proposal overstates capability reversibility: {capability_id}.")
            if capability.risk_class > policy.max_risk_class:
                blockers.append(f"Capability risk class exceeds policy: {capability_id}.")
                continue
            if not capability.reversible and not policy.allow_irreversible:
                blockers.append(f"Capability is irreversible under this policy: {capability_id}.")
                continue
            approved.append(capability_id)

        status = ProposalStatus.BLOCKED if blockers else ProposalStatus.APPROVED_FOR_ADAPTER
        return ActionReview(status, tuple(blockers), tuple(approved) if not blockers else ())
