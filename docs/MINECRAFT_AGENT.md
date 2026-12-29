# Minecraft agent bridge

The Fabric telemetry adapter binds a loopback TCP listener on
`127.0.0.1:25580`. Each client connection receives a stream of newline-delimited
JSON snapshots; the mod does not implement HTTP or parse the client's request
bytes. The integrated Eru console connects to that existing listener by
default, reads one complete JSON object, and feeds each new timestamped sample
through the normal observation/archive pipeline. Eru does not open a
competing listener in this mode.

The poller opens a loopback socket every 0.25 seconds by default, reads until a
complete JSON object arrives, validates the payload, and ignores duplicate
timestamps. It closes its connection after one sample; the mod accepts the
next connection for the next poll. This is a bounded TCP client, not an HTTP
client. A persistent reader such as `reader.py` can instead stay connected
and consume successive newline-delimited snapshots.

## Start the receiver

From the repository root:

```bash
.venv/bin/python -m eru.runtime.minecraft_agent
```

The default receiver is:

```text
http://127.0.0.1:25580/
```

The mod should send an HTTP POST with a JSON body. The bridge also accepts
`/snapshot`. A successful payload receives HTTP 204. Invalid JSON, invalid
coordinates, oversized requests, and unexpected types receive an HTTP error.
The server refuses non-loopback bind addresses.

If the mod uses a different transport (for example raw TCP or UDP rather than
HTTP POST), this receiver is not the matching transport and the mod adapter
must be adjusted. The receiver does not silently guess a protocol.

## What Eru records

The bridge validates the fields needed for event comparison while retaining
the entire original JSON object—including inventory, block state strings,
entity UUIDs, screen data, chat, and fields added by later mod versions—in
`data/minecraft_agent.sqlite`.

Each new sample is compared with the previous sample:

- Player position, view direction, health, hunger, armor, air, XP, dimension,
  biome, light, time, selected slot, inventory, and effects.
- Block IDs and state strings at coordinates present in both samples.
- Entity positions for UUIDs present in both samples.
- Chat entries appended since the prior sample.

The block/entity arrays are visibility samples, not complete world maps.
A block or entity entering/leaving the sample is recorded as a visibility
change, not as proof that a block was placed, a mob died, or an entity despawned.
A changed block is reported only when the same coordinate is present in both
consecutive samples and its ID/state differs.

## Attribution rules

- A player-state change observed while an Eru action is active is labelled
  `ERU_ACTION_CORRELATED` and carries that action ID, unless a distinct
  non-Eru keypress is detected during the same action; then it is labelled
  `MIXED_OR_EXTERNAL_INPUT`. These are attribution clues, not proof of
  causation. Simultaneous physical and synthetic presses of the exact same key
  cannot be distinguished reliably by the OS-level listener.
- A player-state change with no active Eru action is labelled
  `OUTSIDE_ERU_ACTION`.
- Block/entity changes are `WORLD_CHANGE_UNATTRIBUTED`; the snapshot alone
  cannot establish who or what caused them.
- New chat is labelled `EXTERNAL_MESSAGE`.
- Changes caused only by an object entering/leaving the mod's sampled view are
  labelled `VISIBILITY_WINDOW`.

The first snapshot is a baseline and does not generate change claims.

Action attempts are separately recorded with their action ID, requested keys,
duration, reason, expected planner effects, start/end times, and status.
`COMPLETED_INPUT` means the
keyboard input finished; it does **not** mean Minecraft accepted the input or
that the intended world effect occurred. The next snapshots are the evidence
used to assess whether an expected change followed.

## Keyboard safety

Keyboard injection is disabled by default. The observation receiver does not
need `pynput`.

For local keyboard-control development on Linux Mint/X11, install the
optional Python dependency and the window-focus utility:

```bash
.venv/bin/pip install -r requirements-minecraft.txt
sudo apt install xdotool
```

The controller checks that the focused window title contains "Minecraft"
before sending keys and keeps checking while keys are held. Normal actions
refuse to start unless Minecraft is already focused. Force movement instead
queues after approval and waits until Minecraft becomes focused; no movement
keys are pressed while waiting. F8 cancels the queued action. If focus changes
while keys are held, it triggers the emergency stop. If `xdotool` is missing
or the focused window cannot be verified, it refuses to send input.

Then start with:

```bash
.venv/bin/python -m eru.runtime.minecraft_agent --enable-actions
```

The controller accepts only the small allowlist `W A S D SPACE SHIFT E 1-9`.
Normal planner and navigation actions remain duration-bounded. Force movement
has no duration cap, but accepts only a finite positive duration; only one
action can run at once, and all held keys are released in a `finally` path.
Press **F8** for an independent emergency stop. **Ctrl+C** in the terminal
also interrupts execution and releases held keys. An emergency stop is latched
for that process; restart Eru to re-arm it.

The `MinecraftPlanExecutor` accepts an existing Eru `PlanResult` plus explicit
action-name-to-key bindings. It executes **only the first plan step**. The
caller must wait for a fresh Minecraft snapshot, assess the observed result,
and replan before any next step; it never blindly runs a multi-step plan.

## Domain knowledge

The reasoning console loads `domains/minecraft/domain.json` by default. This is a declarative domain package: it defines the vocabulary used by the telemetry adapter and explicit inference rules. The `domain` console command prints its contents, and `--domain PATH` selects another package. See [DOMAIN_PACKAGES.md](DOMAIN_PACKAGES.md) for the package schema and the distinction between declared rules, observed evidence, derived conclusions, and provisional candidates.

## Integrated reasoning console

A new session adapter connects the actual Fabric payload to Eru's existing
`TripleReasoner` and least-cost planner:

```bash
.venv/bin/python -m eru.runtime.minecraft_reasoning --enable-actions
```

By default, this polls the Minecraft mod's existing loopback JSON server at
`127.0.0.1:25580`; it does not bind that port itself. Use
`--poll-interval 0.25` to change the polling cadence. Every new sample becomes
direct `OBSERVATION` evidence in a unique world/dimension/sample context.
Telemetry reception and semantic reasoning run on separate threads: incoming
snapshots are archived immediately, while a one-item latest-snapshot queue
feeds the reasoner. If reasoning falls behind, intermediate reasoning work is
coalesced in favor of the newest sample; the raw snapshots and their event
records remain in SQLite. The console reports how many intermediate samples
were coalesced. Force-move freshness is measured from actual telemetry
reception, not from when the slower reasoning worker finishes processing it.
A delayed queued sample therefore cannot falsely refresh the stale-data timer.
The console exposes:

- `domain` — show the loaded domain package, its vocabulary, and its rule/action counts.
- `status` — latest player position, biome, and visible object counts.
- `action NAME (PRECONDITION) => (EFFECT) [DELETE (OLD_FACT)]` — register an
  explicit planning action schema.
- `bind ACTION key[,key] seconds` — register a guarded keyboard mapping.
- `goal (SUBJECT PREDICATE OBJECT)` — ask Eru to plan for a grounded CBit goal.
- `explain` — inspect the plan, costs, effects, and search count.
- `execute` — separately approve and execute only the first step.
- `assess` — compare the expected effects with the next telemetry sample.
- `step X Y Z [seconds]` — propose one route hop, translate it through the current camera yaw, and execute only after a separate `YES` confirmation.
- `force DIRECTION [seconds] [--delay seconds]` — send an explicitly approved movement input (`forward`, `backward`, `left`, `right`, or `jump`) without route or terrain verification. It is labelled `UNVERIFIED_MOVEMENT`, has no duration cap, supports an optional cancellable start delay, and requires a fresh telemetry sample before another force move.
- `quit` — stop the bridge and release held keys.

The console is read-only by default. Keyboard execution requires starting with
`--enable-actions` and typing `YES` for each execution. For `force`, after
typing `YES`, switch to the Minecraft window; Eru waits for Minecraft focus
before pressing any movement key. F8 cancels even while waiting. Normal planner
and navigation actions still require Minecraft to be focused when execution
begins. F8 and Ctrl+C remain available as emergency stops (Ctrl+C while the
terminal is focused).

A planning schema is an explicit model, not a discovered game mechanic. For
example, a deliberately simple one-block movement model can be registered with:

```text
action STEP_EAST (MINECRAFT_PLAYER PLAYER_AT MC_POS_XP0_YP64_ZP0) => (MINECRAFT_PLAYER PLAYER_AT MC_POS_XP1_YP64_ZP0) DELETE (MINECRAFT_PLAYER PLAYER_AT MC_POS_XP0_YP64_ZP0)
bind STEP_EAST d 0.15
goal (MINECRAFT_PLAYER PLAYER_AT MC_POS_XP1_YP64_ZP0)
```

That example only demonstrates the planner interface. It does not check for
walls, hazards, movement speed, or whether the player is facing the intended
direction. Do not enable its keyboard binding as a general navigation policy.

Planning uses only the latest sample's context, so old player positions do not
remain current facts when a new sample arrives. Observations carry explicit
source IDs and `EvidenceOrigin.OBSERVATION`; they are not promoted to timeless
truth. A plan is a proposal based on the registered action schemas, not proof
that the action is possible in the live world. The first-step execution guard
and next-sample assessment are mandatory.

The integrated planner is intentionally not an autonomous Minecraft player
yet. It does not invent action schemas, discover all game mechanics, or choose
its own long-term goals. An operator must define the available actions and
goal. It is now a working telemetry-to-evidence-to-plan-to-approved-input
path, ready for local-world validation and iterative expansion.

Use this only in a local test world initially. Do not enable keyboard control
on a public server until the action policy and its stop behavior have been
tested. Start with the default short hold and an empty, controlled area.

## Observation-grounded local navigation

The integrated console also loads `domains/minecraft/navigation.json`, a data-only
block classification profile. Use:

```text
navigate X Y Z
```

This produces a route preview inside the latest sampled block window. The first
version is deliberately narrow: four-direction horizontal walking at the current
height. A cell is considered walkable only when the sample explicitly contains a
non-hazardous support block plus two known-passable blocks for feet and head
clearance. Missing blocks are unknown, not air. Conflicting reports, observed
entities, known hazards, and fluids block a cell. The search is bounded and
reports when the destination is outside the confirmed walkable area.

The profile is external JSON knowledge, not code in Eru's general reasoner.
Review its classifications before relying on it in a different Minecraft
version or modpack. This is not yet a full physics engine: it does not model
jumping, falling, swimming, doors, collision shapes, moving hazards, or server
latency. The `step X Y Z [seconds]` command now connects this route preview to guarded
movement. It uses the player's current yaw (Minecraft yaw 0 faces +Z) calculate the forward/back and strafe key combination for the next cardinal
world-space hop. It only sends a key or equal-strength diagonal combination
when the current yaw aligns within 8 degrees of that exact route direction;
otherwise it refuses and asks for the camera to be turned before requesting a
fresh step. The default hold is 0.12 seconds and every hop is capped at
0.25 seconds, including at the execution boundary. The controller refuses
missing/non-finite yaw, stale proposals, changed routes, and unsupported
destinations.

Each hop is still a separate operation: Eru prints the proposed route and keys,
requires the operator to type `YES`, sends one short input, and then waits for
fresh telemetry. Use `assess` to compare the expected next position with the
new observation, then issue `step` again to replan from the updated snapshot.
There is no multi-hop loop or unattended route execution. F8 and Ctrl+C remain
available, and keyboard control remains disabled unless `--enable-actions`
was explicitly supplied. Camera-relative key selection is a movement estimate;
it does not model acceleration, collisions, knockback, server latency, or
terrain changes between sampling and input.

## Explicit force movement override

The `force DIRECTION [seconds] [--delay seconds]` console command is separate
from route-based navigation. It sends one camera-relative key (`W`, `S`,
`A`, `D`, or `SPACE`) without requiring a verified route, sampled
clearance, or a known destination. The command requires `--enable-actions`,
an explicit `YES` confirmation, and recent telemetry (the latest sample must
have arrived within two seconds). Because force movement is direction-based,
new samples arriving while the CLI waits for the user's confirmation do not
invalidate that approval. Its hold duration may be any finite positive number;
an optional `--delay seconds` waits before pressing the key. The delay is
cancellable and checks Minecraft window focus. Only one force input may be
sent per telemetry sample. The next sample is recorded for inspection, but
the adapter does not claim that movement occurred:
assessment reports `NEW_OBSERVATION_RECEIVED_NO_MOVEMENT_GUARANTEE`. The
normal keyboard focus check, allowlist, held-key release, F8 stop, and Ctrl+C
stop remain in force.

Force movement deliberately bypasses route, block, hazard, and clearance
checks. A long hold can continue moving until its timer expires or F8/Ctrl+C
interrupts it; do not rely on telemetry to stop the key automatically. Use it
only in a controlled local test area; it can move into a void, wall, fluid,
hostile area, or other unsafe location. It is not a substitute for correct
block sampling or observation-grounded navigation.

Examples:

```text
force forward 5
force left 2 --delay 1.5
force jump 0.5
```

The adapter maps Fabric's `food` and `xpLevel` player fields to Eru's
hunger and experience predicates (while accepting the older snake_case aliases
used in test fixtures). It also records well-formed inventory stacks as
player-owned stack observations with item type, count, and slot, plus the
selected hotbar slot and active status effects. Invalid inventory entries are
skipped rather than repaired or guessed.
