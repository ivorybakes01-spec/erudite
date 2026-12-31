# Memory Architecture v2: typed relationships and waypoints

Memory Architecture v2 extends Memory Core v1. It does not replace the existing
SQLite memory store, the semantic knowledge base, or the evidence lifecycle.
It adds two missing capabilities:

1. Explicit, typed relationships between autobiographical memory records.
2. A durable waypoint lifecycle with status transitions and history.

Implementation: eru/knowledge/stores/memory_structure.py

## The two memory horizons

### Long-term memory

Long-term memory stores durable autobiographical context: projects, goals,
relationships, experiences, concepts, attitudes, waypoints, and notes. A record
helps answer what a project concerns, what happened, who or what was involved,
what Eru regards as important, what goal or milestone was pursued, and where
the information came from.

The record remains an inspectable memory. It is not automatically converted
into a world fact or a proposition accepted by the reasoning engine.

### Working memory

Working memory remains bounded, session-local, and disposable. It is intended
for current context: recent observations, active task details, temporary
navigation context, inventory snapshots, and information whose immediate
utility may expire. It is not a durable autobiography.

A caller decides what to consolidate. Rehearsal is a deterministic policy gate,
not a claim that repeated information is true or important.

## Short-term working context

Working Context Memory is a separate, bounded in-memory store for current
environment and task snapshots. Each snapshot has an environment ID, a
caller-defined scope, key/value observations, source, observation timestamp,
and optional references to long-term memories. Scopes can describe LOCAL_AREA,
INVENTORY, PATHFINDING, ACTIVE_TASK, or another adapter-defined context without
making the memory core dependent on a particular environment.

~~~python
from eru.knowledge.stores.memory_structure import WorkingContextMemory

working = WorkingContextMemory(capacity=64)

working.put(
    "environment-session-1",
    "LOCAL_AREA",
    (("north", "wall"), ("east", "open")),
    source="perception adapter",
)

working.put(
    "environment-session-1",
    "INVENTORY",
    (("selected_item", "map"), ("free_slots", "12")),
    source="inventory adapter",
)

area = working.latest(
    environment_id="environment-session-1",
    scope="LOCAL_AREA",
)
print(area.values)
~~~

These frames are not persisted. They are evicted by bounded LRU capacity or
removed explicitly with expire_before/clear. A new WorkingContextMemory starts
empty. This is suitable for temporary surroundings and active task state; it
must not be used as the only record of a durable project, relationship, goal,
or important experience.

## Why typed links exist

A list of related IDs says that records are associated, but it does not explain
the nature of the association. Memory Architecture v2 introduces typed links.
Each link has a source memory ID, relationship type, target memory ID, origin,
epistemic status, source description, importance, active state, and lifecycle
events.

Supported relationship types:

| Relationship | Intended meaning |
|---|---|
| RELATED_TO | General association when no narrower relation is warranted |
| PART_OF | Source record is part of the target |
| ABOUT | Source record concerns the target |
| SUPPORTS | Source record is evidence supporting the target record |
| CONTRADICTS | Source record conflicts with the target record |
| DEPENDS_ON | Source record depends on the target |
| CAUSED_BY | Source record is recorded as caused by the target |
| EXPERIENCED_WITH | Experience is associated with another participant |
| SIGNIFICANT_TO | Source is recorded as significant to the target |
| WORKS_TOWARD | Source goal or project is directed toward the target |
| BLOCKED_BY | Source is blocked by the target |
| CORRECTS | Source record is a correction of the target |
| SUPERSEDES | Source record replaces an earlier record for current use |
| TARGETS | Source waypoint or intention targets the target |

These are memory associations, not automatic inferences. A CAUSED_BY link means
that a causal attribution has been recorded; its epistemic status indicates
whether it was reported, observed, inferred, adjudicated, or unknown. The link
does not itself prove causation.

Links are directional. Outgoing and incoming links can be inspected separately.
Traversal can navigate in either direction, but only follows links that have
actually been stored. It does not invent relationships because two records
share words or tags.

## Typed relationship example

~~~python
from pathlib import Path

from eru.knowledge.stores.memory_core import (
    EpistemicStatus, LongTermMemoryStore, MemoryDraft,
    MemoryKind, MemoryOrigin,
)
from eru.knowledge.stores.memory_structure import (
    MemoryRelationKind, MemoryStructureStore,
)

database = Path("eru-memory.sqlite3")

with LongTermMemoryStore(database) as memory:
    project = memory.add(MemoryDraft(
        kind=MemoryKind.PROJECT,
        content="Build Eru's memory architecture.",
        origin=MemoryOrigin.USER_CONFIRMED,
        source="project planning",
        epistemic_status=EpistemicStatus.ADJUDICATED,
        importance=1.0,
        tags=("eru", "memory", "architecture"),
    ))

    goal = memory.add(MemoryDraft(
        kind=MemoryKind.GOAL,
        content="Add durable typed relationships.",
        origin=MemoryOrigin.SELF_RECORDED,
        source="Eru planning record",
        epistemic_status=EpistemicStatus.UNKNOWN,
        importance=0.9,
        tags=("memory", "relationships"),
    ))

    with MemoryStructureStore(memory) as structure:
        link = structure.add_link(
            project.id,
            MemoryRelationKind.WORKS_TOWARD,
            goal.id,
            origin=MemoryOrigin.SELF_RECORDED,
            source="Eru project planning",
            epistemic_status=EpistemicStatus.UNKNOWN,
            importance=0.9,
        )

        print(link.relation.value)  # WORKS_TOWARD
        print(structure.links_from(project.id))
        print(structure.traverse(project.id, max_depth=2))
~~~

The example records a goal and a planning relationship. It does not mark the
goal complete or claim that the relationship is externally verified.

## Waypoints

A waypoint is a durable milestone or destination represented by a normal
Memory Core record of kind WAYPOINT, plus a typed lifecycle record. It may
optionally target another memory record and may have a timezone-aware due time.

Statuses:

- PLANNED: recorded, not yet active.
- ACTIVE: currently being pursued.
- BLOCKED: progress is blocked by a recorded obstacle.
- PAUSED: deliberately inactive for now.
- ACHIEVED: explicitly marked complete.
- ABANDONED: explicitly discontinued.

Allowed transitions:

| Current status | Allowed next statuses |
|---|---|
| PLANNED | ACTIVE, PAUSED, ABANDONED |
| ACTIVE | BLOCKED, PAUSED, ACHIEVED, ABANDONED |
| BLOCKED | ACTIVE, PAUSED, ABANDONED |
| PAUSED | PLANNED, ACTIVE, ABANDONED |
| ACHIEVED | None |
| ABANDONED | None |

Achieved and abandoned waypoints are terminal in this version. A later plan
that resembles an abandoned waypoint should be represented by a new waypoint
linked to the earlier one, rather than rewriting the historical outcome.

A waypoint's target is a reference, not an assertion that the target has been
reached. A due time is a timestamp, not proof of a deadline or commitment.

## Waypoint example

~~~python
from eru.knowledge.stores.memory_core import (
    EpistemicStatus, MemoryDraft, MemoryKind, MemoryOrigin,
)
from eru.knowledge.stores.memory_structure import (
    MemoryStructureStore, WaypointStatus,
)

waypoint_memory = memory.add(MemoryDraft(
    kind=MemoryKind.WAYPOINT,
    content="Complete the first memory architecture milestone.",
    origin=MemoryOrigin.SELF_RECORDED,
    source="Eru planning",
    epistemic_status=EpistemicStatus.UNKNOWN,
    importance=0.95,
    tags=("eru", "milestone", "memory"),
))

with MemoryStructureStore(memory) as structure:
    waypoint = structure.create_waypoint(
        waypoint_memory.id,
        target_memory_id=project.id,
        due_at="2027-01-15T17:00:00-05:00",
    )

    waypoint = structure.transition_waypoint(
        waypoint_memory.id, WaypointStatus.ACTIVE,
        note="Work on this milestone has started.",
    )

    # Later, only after completion has been checked:
    waypoint = structure.transition_waypoint(
        waypoint_memory.id, WaypointStatus.ACHIEVED,
        note="Acceptance checks were completed.",
    )

    for event in structure.waypoint_events(waypoint_memory.id):
        print(event.old_status, "->", event.new_status, event.note)
~~~

The status transition is explicit. Eru must not mark a waypoint achieved merely
because time passed, because it predicted success, or because a related project
record changed.

## Retraction and history

Links are not deleted through the public API. If an association is no longer
accepted, call retract_link(link_id, note=...). It becomes inactive and
disappears from ordinary traversal, but remains inspectable with
get_link(..., include_inactive=True) and link_events(...).

Waypoint status changes are appended to memory_waypoint_events. The current
status is a convenient latest view; the event history records the previous and
new status, a note, and the time of the transition.

## API reference

### MemoryStructureStore(memory)

Requires an existing LongTermMemoryStore backed by a SQLite file. The structure
store uses the same database file and can be closed independently.

### Links

- add_link(source_id, relation, target_id, *, origin, source, epistemic_status, importance)
- get_link(link_id, include_inactive=True)
- links_from(memory_id, relation=None, include_inactive=False)
- links_to(memory_id, relation=None, include_inactive=False)
- retract_link(link_id, note=...)
- link_events(link_id)
- traverse(memory_id, max_depth=2, relation=None, limit=100)

### Waypoints

- create_waypoint(memory_id, target_memory_id=None, due_at=None)
- get_waypoint(memory_id)
- list_waypoints(status=None, limit=100)
- transition_waypoint(memory_id, status, note=...)
- waypoint_events(memory_id)

## Safeguards and deliberate limits

- A memory link requires two existing, active memory records.
- A memory cannot link to itself.
- Every link preserves origin, source, epistemic status, and importance.
- Retraction deactivates a link without deleting its history.
- Traversal follows stored links only; it does not infer associations.
- Waypoints must reference a memory record whose kind is WAYPOINT.
- Waypoint transitions require a non-empty explanation.
- Waypoint completion is explicit and terminal in this version.
- Due timestamps must include a timezone offset.
- Archiving a memory record does not delete its links or waypoint history.
  Archived records are excluded from active traversal and waypoint listings.
- Working context is volatile and never writes to SQLite.\n- Scope names and observation values are supplied by adapters; this layer does not interpret them.\n- ProjectMemory v1 still records project membership through its existing related-ID links. It is not silently mirrored into the typed-link table; callers add typed links explicitly.\n- The conversation runtime's existing MemoryCore integration remains opt-in. WorkingContextMemory is available to environment adapters but is not automatically populated by EYES.\n- This layer does not decide what is personally important, infer feelings,
  resolve contradictory accounts, or autonomously choose a goal.

## Verification

Run the focused tests:

~~~bash
python -m unittest discover -s tests/knowledge -p 'test_memory_structure.py' -v
~~~

Then run the existing Memory Core, Project Memory, sequence-memory, and full
repository test suites. Existing Memory Core APIs remain unchanged.


## Episodic memory

Episodic memory records bounded experiences as an episode with an ordered
sequence of steps. It is separate from semantic/world knowledge and shares the
SQLite database file with Memory Core without sharing or overwriting its tables.

An episode preserves:
- title and summary;
- start/end timestamps (explicit timestamps must include a timezone offset);
- participants, tags, source and related Memory Core IDs;
- origin and epistemic status;
- importance as a retrieval ranking hint, not a truth probability.

Each step independently preserves actor, action, optional target and result,
source, origin, epistemic status, attribution, timestamp and stable ordinal.
Attribution is one of SELF, EXTERNAL, JOINT or UNKNOWN. UNKNOWN is the default.
The store never decides that Eru caused an event merely because Eru acted nearby
or because an event followed an action. A causal claim requires a separate,
explicitly recorded relationship and its own epistemic status.

### Conversation capture

When ConversationLoop is configured with MemoryCore, it also writes one
episodic record per handled turn. The incoming message and Eru's outgoing
response are separate ordered steps:
- incoming messages are TOLD / REPORTED / EXTERNAL;
- generated responses are SELF_RECORDED / UNKNOWN / SELF.

This records that Eru produced a response; it does not certify the response's
contents as true. The pre-existing working-memory capture remains separate and
is still not automatically consolidated into long-term semantic memory.
Loops without MemoryCore do not create episodic records.

### API

```python
from eru.knowledge.stores.episodic_memory import (
    ActionAttribution, EpisodeDraft, EpisodeStepDraft, EpisodicMemoryStore,
)
from eru.knowledge.stores.memory_core import EpistemicStatus, MemoryOrigin

with EpisodicMemoryStore("eru-memory.sqlite3") as episodes:
    episode = episodes.record(
        EpisodeDraft(
            title="Prototype trial",
            summary="Eru tested a movement command and recorded the outcome.",
            source="environment adapter",
            origin=MemoryOrigin.OBSERVED,
            epistemic_status=EpistemicStatus.OBSERVED,
            participants=("ERU", "SIMULATOR"),
            tags=("prototype", "movement"),
        ),
        (
            EpisodeStepDraft(
                actor="ERU", action="issued a movement command",
                source="action controller", origin=MemoryOrigin.SELF_RECORDED,
                attribution=ActionAttribution.SELF,
            ),
            EpisodeStepDraft(
                actor="SIMULATOR", action="reported the resulting position",
                source="environment observation", origin=MemoryOrigin.OBSERVED,
                epistemic_status=EpistemicStatus.OBSERVED,
                attribution=ActionAttribution.EXTERNAL,
            ),
        ),
    )
    print(episodes.steps(episode.id))
    print(episodes.search("movement outcome"))
```

### Safeguards\n\n- Episodes and steps are immutable through this API; corrections are new records.
- A multi-step episode is inserted atomically; invalid steps do not leave partial episodes.
- Step order is explicit and stable, even when timestamps match.
- Each step has independent provenance and epistemic status.
- Missing attribution remains UNKNOWN; no actor is guessed.
- Search returns only lexical matches and exposes matched terms.
- Unknown IDs raise; unknown experiences are not reconstructed or guessed.
- Episodic records do not automatically create semantic facts, typed memory
  relationships, goals, or causal explanations.

This is a first usable episodic store and conversation capture path. It is not
yet an autonomous salience/consolidation policy, semantic event understanding,
or a causal attribution engine. Those require later reasoning and environment
adapter work.


## Memory formation review gate

`MemoryFormationPolicy` provides an inspectable first-pass retention assessment.
It considers only signals explicitly supplied by the caller: importance,
rehearsal count, explicit keep instruction, future relevance, consequence and
origin. It returns one of:

- WORKING_ONLY: no strong retention signal was supplied;
- REVIEW_REQUIRED: a signal warrants deliberate review;
- PERSISTENT_CANDIDATE: the supplied signals meet a persistent-candidate rule.

The policy never writes, consolidates, archives or changes a memory. It does
not infer personal significance from text, and it does not treat repetition as
proof. An explicit keep instruction creates a candidate, not a truth assertion.
The caller must separately decide whether to call MemoryCore.consolidate or
LongTermMemoryStore.add. This keeps retention decisions inspectable and avoids
silently promoting every conversational message into permanent memory.

Example:

```python
from eru.knowledge.stores.memory_formation import MemoryFormationPolicy

assessment = MemoryFormationPolicy().assess(
    draft,
    rehearsals=3,
    future_relevance=0.8,
)
print(assessment.recommendation)
print(assessment.reasons)
```
