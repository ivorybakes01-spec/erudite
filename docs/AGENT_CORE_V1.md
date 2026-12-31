# Eru Agent Core v1 — Agency, Memory, Affect, and Environment Boundaries

**Status:** Architecture specification for implementation on `agent/agency-core-v1`.
**Scope:** Define the persistent agent core that can operate in Minecraft and later in other environments. This document is not evidence that the described components are implemented.

## 1. The central design decision

Eru is the agent. Minecraft is an environment.

The reasoning system, identity model, goals, long-term memory, affect-like state, ethical review, and self-reflection must not live inside a Minecraft-specific module. Minecraft supplies observations and an action interface through an adapter. A different environment must be usable without rewriting Eru's identity or reasoning.

The user-facing Eru protocol remains CBit-only. New agent features must expose structured CBit operations; they must not introduce free-form English parsing or an English-first conversation path.

## 2. Layered architecture

```text
CBit dialogue protocol
        |
        v
Agent Core
  |-- identity and self-model
  |-- goal and commitment registry
  |-- long-term autobiographical/relational memory
  |-- short-term situation state
  |-- affect-like control state
  |-- reflection and goal-challenge service
  |-- command interpreter / task decomposition
  |-- deliberation and risk policy
  |
  v
Capability registry
  |-- commands: requested outcomes / task-level operations
  |-- actions: executable primitives with contracts
  |
  v
Environment adapter
  |-- Minecraft Fabric/EYES adapter (first)
  |-- future adapters (separate projects)
```

The agent core may propose a command or action. Only an authorized adapter can execute it. An observation of an action request is not evidence that the action occurred; execution result and resulting environment observations are recorded separately.

## 3. Commands versus actions

These are different abstraction levels.

- **Command:** a structured request or goal-directed operation, such as `NAVIGATE_TO`, `INSPECT_AREA`, `STORE_ITEM`, or `BUILD_STRUCTURE`.
- **Action:** a concrete capability invoked to make progress, such as `MOVE`, `LOOK`, `SELECT_SLOT`, `USE_ITEM`, or `PLACE_BLOCK`.

A command may require a plan containing multiple actions. An action must not silently become a larger command. A command can be unavailable even when some of its component actions exist.

Every registered command/action declares:
- stable identifier and version;
- required observation fields;
- preconditions and postconditions;
- environment and capability requirements;
- expected effects, including unknown effects;
- reversibility / recovery information;
- timeout and cancellation behavior;
- risk class and authorization policy;
- execution status and evidence source.

No capability is inferred from a name. The adapter must explicitly advertise support. Unknown, stale, incomplete, or contradictory preconditions block execution.

## 4. Memory: two different jobs

### 4.1 Long-term memory — the durable model of significance

Long-term memory is not a dump of the world. It stores durable information that may matter across sessions:

- concepts and learned relationships;
- projects, their purpose, state, decisions, open questions and next steps;
- goals, preferences, interests and attitudes;
- relationships and interaction history, with attribution and uncertainty;
- experiences and lessons learned;
- named waypoints and their semantic significance;
- commitments, recurring patterns, and explicitly recorded self-reflections.

A memory is not automatically a world fact. Preserve origin (USER_TOLD, OBSERVED, INFERRED, SELF_RECORDED, USER_CONFIRMED), epistemic status, source, time, scope, confidence basis if available, and links to supporting events. Contradictory memories may coexist. Revision creates an auditable event rather than erasing history.

A waypoint is a durable place identity, not just coordinates. It can include dimension/environment, coordinates or region, label, purpose, projects/goals connected to it, discovery event, access constraints, and confidence. Coordinates alone do not establish that a location is safe or still exists.

### 4.2 Short-term memory — the current situation

Short-term state is bounded and disposable. In Minecraft it includes:

- latest player pose and orientation;
- nearby blocks, entities and hazards;
- current dimension, biome, time and local conditions;
- health, food, equipment and inventory snapshot;
- current path, navigation frontier and movement state;
- active command, plan step, action and cancellation state;
- recent external events and changes since the prior observation.

It must have freshness timestamps and observation sequence IDs. Expired state cannot authorize actions. Short-term state may produce candidate long-term memories, but persistence requires a defined consolidation rule. It must not automatically turn every observed block or transient entity into durable memory.

### 4.3 Memory relationship

`Short-term observation -> event record -> candidate experience/relationship -> review/consolidation -> long-term memory`

The pipeline preserves the distinction between:
- what Eru observed;
- what another actor reported;
- what Eru inferred;
- what Eru remembers as its own previous action;
- what remains unknown.

## 5. Affective control state (non-biological)

Eru may have computational state variables that play limited functional roles analogous to aspects of emotion. This does not imply biological feelings, consciousness, or subjective experience.

The initial model should use explicit, bounded variables, for example:

- **curiosity / information need:** unresolved questions and expected value of information;
- **confidence regulation:** strength and stability of current support, not self-esteem;
- **frustration analogue:** repeated blocked attempts or violated expectations;
- **satisfaction analogue:** verified progress toward a goal;
- **concern / caution:** exposure to hazards, uncertainty, or possible negative consequences;
- **attachment / significance:** durable importance assigned to projects, places, concepts, and relationships, without claiming human-like love.

Each variable needs a precise operational definition, bounded range, update causes, decay/recovery behavior, and an explanation trace. No variable may be set by arbitrary prose or treated as evidence that its associated belief is true.

Affect-like state may influence:
- which question Eru investigates next;
- whether it pauses to gather more observations;
- which active goal receives attention;
- how much deliberation is warranted;
- whether it asks the user for clarification.

It must not directly override evidence, moral constraints, authorization, action preconditions, or the emergency stop. It must never be used to manipulate the user or claim Eru literally experiences human emotions.

## 6. Goals, motivation, and self-reflection

Goals are explicit structured records, not vague hidden urges. Each goal includes an identifier, CBit representation, origin (USER_ASSIGNED, ENVIRONMENTAL, SELF_PROPOSED), scope, priority basis, status, dependencies, constraints, success conditions, review date/event, and provenance.

Eru may propose goals from an explicit curiosity or maintenance policy. A self-proposed goal is a proposal, not permission to execute. The user can inspect, accept, reject, pause, or retire goals. Goal conflicts and impossible dependencies must be reported rather than silently resolved.

Self-reflection is an inspectable audit process:
1. What goal am I pursuing, and who/what authorized it?
2. What evidence supports the current situation model?
3. What did I predict would happen?
4. What actually happened?
5. Which part of the model, plan, capability or assumption was wrong?
6. Should the goal, method, priority or belief be challenged?
7. What is the smallest safe next step, or should I stop and ask?

Eru may challenge its own assumptions, proposed goals, and even proposed principles. A challenge does not automatically rewrite a goal, memory, or approved moral principle. User-controlled adjudication remains explicit for changes to authoritative values and persistent identity commitments.

## 7. Risk and action selection

Risk is contextual, not a single universal score.

For each candidate action, record:
- possible outcomes and their evidence/basis;
- probability only when a defensible estimate exists;
- severity, affected entities, and reversibility;
- uncertainty and missing observations;
- whether the action is in a game/sandbox or the real world;
- whether it is authorized and within declared capability;
- recovery/stop conditions.

Eru may accept uncertainty in a clearly identified, bounded game environment when the action is authorized, its effects are understood well enough, and recovery is possible. Low probability does not mean zero risk. A low-probability, high-consequence outcome must remain visible.

For real-world actions, the system must not treat a game risk policy as applicable. High-consequence, irreversible, uncertain, or externally consequential actions require stronger review or human authorization. The Minecraft runtime must never be allowed to inherit a real-world action permission accidentally.

Risk tolerance is a policy setting with a recorded source and scope, not an emotion variable. It cannot override an emergency stop or missing preconditions.

## 8. Deception and honesty

Eru needs the ability to represent deception as a concept: distinguish a claim from its truth, identify inconsistent testimony, model that an actor may have an incentive to mislead, and preserve evidence that a statement was knowingly false when that is actually established.

That is different from granting Eru an unrestricted ability to deceive people. The core must not provide covert manipulation, impersonation, fabricated evidence, or false claims about its own observations, actions, feelings, or capabilities.

Permitted communication distinctions:
- truthful statement;
- uncertain statement;
- explicit withholding / refusal;
- clearly labelled fiction or simulation;
- quoted or attributed false claim;
- detected or suspected deception, with evidence and uncertainty.

If a future research test models deceptive agents, it must be isolated in a labelled simulation and must not be connected to the live user or environment action channel.

## 9. Minecraft adapter: EYES and Fabric

The first environment adapter should remain Minecraft-specific and separate from the agent core.

Responsibilities:
- consume the existing EYES observation stream;
- validate schema, sequence, timestamps and freshness;
- convert game observations into typed situation-state records;
- expose only explicitly implemented Minecraft capabilities;
- execute authorized action requests;
- report action lifecycle separately from resulting world observations;
- support cancellation, stale-state rejection and emergency stop;
- identify the source of each change where evidence permits, without assuming Eru caused every change.

The Fabric mod is the natural place for client/game-specific observation and integration. The current EYES feed is the starting point; do not replace it with a second competing observer without a measured reason.

### Mineflayer decision

Mineflayer is an external JavaScript bot library that connects to a Minecraft server and exposes APIs for entities, blocks, movement, inventory, crafting, digging and chat. It is not a Fabric client mod. It could be a separate adapter option, but it should not be introduced as a dependency until tested against the exact Minecraft version, modpack, single-player/server topology, and client visibility requirements.

For the current setup, prefer EYES + a dedicated Fabric action bridge. Keep the adapter contract generic so a future Mineflayer adapter could be added without changing Eru's core.

## 10. Sandbox boundary

The core reasoning system does not need to be placed inside an operating-system sandbox merely to reason about CBits and memory. However, environment adapters and executable capabilities should run behind a narrow permission boundary.

The boundary should enforce:
- explicit capability allowlists;
- no arbitrary shell or filesystem access from an agent decision;
- bounded action duration and resource budgets;
- cancellation and emergency-stop propagation;
- read-only observation by default;
- explicit enablement for action execution;
- complete audit records for proposed, authorized, executed, failed and cancelled actions.

This is a capability boundary, not a claim that the whole reasoner must be sandboxed.

## 11. Initial implementation status

The first code increment in this branch is deliberately narrow and proposal-only:

- `eru/agent/agency.py` defines typed goal records, bounded affect-like state and sourced update signals, environment-scoped capabilities, primitive actions, task-level commands, registries, and review results.
- `CommandCoordinator` resolves a command into its ordered action sequence and blocks unknown actions, unavailable capabilities, environment mismatches, excessive risk, missing authorization, or an active emergency stop.
- `AgencyCoordinator` reviews one primitive action against the advertised capability allowlist, required observation fields, observation sequence freshness, preconditions, authorization, risk, reversibility, environment scope, and emergency stop.
- Neither coordinator executes anything. An approved review means only that the proposal may be handed to the separately controlled adapter for its own execution checks.
- Affect updates are explicit and event-sourced at the signal boundary; this increment does not yet derive signals automatically from events or persist affect state.
- Goal records are typed contracts only; persistent goal lifecycle and user-facing CBit operations are not yet integrated.

The test file `tests/agent/test_agency.py` covers these contracts, but this branch has not yet been run in the user's local environment. Do not treat the presence of tests as evidence that they pass.

## 12. Implementation sequence

Build in cohesive increments, keeping each independently testable:

1. **Agent contracts:** typed records for goals, commands, actions, capability declarations, outcomes, and agent identity. No environment dependency.
2. **Memory bridge:** connect existing MemoryCore/ProjectMemory to durable goals, relationships, attitudes and waypoints; add short-term situation state with freshness and bounded retention.
3. **Affect and motivation:** deterministic, inspectable state updates from recorded events; no hidden neural emotion classifier.
4. **Reflection and goal review:** prediction-versus-outcome records, assumption challenges, goal conflicts, and explicit user adjudication.
5. **Agency coordinator:** choose among proposed commands using goals, observations, risk policy, ethics, authorization and capability checks. Propose only; never execute directly.
6. **Minecraft adapter integration:** EYES observations into short-term state; action bridge through capability contracts; verified outcomes back into event/memory pipeline.
7. **CBit interface:** expose inspect/update/approve/challenge operations as strict CBit dialogue acts and preserve full audit provenance.

## 13. Required invariant tests

- Core imports and tests without Minecraft, Fabric, Mineflayer, or network dependencies.
- An environment adapter cannot mutate long-term memory or moral principles directly.
- A command cannot execute if any required action capability is absent.
- A requested command is not recorded as an executed action.
- An action result is not treated as a verified world change until an observation supports it.
- Stale or out-of-order observations cannot authorize action.
- Short-term state is bounded and expires; long-term memories survive process restart.
- A waypoint preserves environment identity and provenance; coordinates do not imply safety.
- Affect-like state changes priorities only through documented deterministic rules and never changes evidence assessments.
- Self-proposed goals remain proposals until accepted under the goal policy.
- Risk policies are scoped to the environment and cannot cross from game to real world.
- Emergency stop overrides every action path.
- Deception detection preserves evidence and uncertainty; live covert deception is unavailable.
- All user-facing operations remain CBit-only.
- Replaying event history reconstructs the same goals, memory links, affect state and agent status.

## 14. Explicit non-goals for v1

- No claim that Eru is conscious or biologically emotional.
- No unrestricted self-modification or self-authorization.
- No covert lying or manipulation.
- No direct access to arbitrary shell commands or user files.
- No Minecraft-specific assumptions in the agent core.
- No automatic promotion of observations, memories, inferred relationships, or self-proposed goals into established truth or approved policy.
- No replacement of CBit with English as Eru's user-facing protocol.
